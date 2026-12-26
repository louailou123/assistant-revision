"""Envoi des événements à RabbitMQ sans perte (méthode « outbox »).

1. save_event() écrit l'événement dans SQLite, dans la même transaction
   que les données.
2. Un thread lit les événements non envoyés, les publie, puis les marque
   « envoyés » seulement quand RabbitMQ a confirmé.
Si RabbitMQ est arrêté, l'événement reste dans la base et part plus tard.
"""
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

import pika

from app.db import connect

EXCHANGE = "events"
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://soa:soa@rabbitmq:5672/")
log = logging.getLogger("uvicorn.error")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_event(db, event_type: str, data: dict):
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "occurred_at": now(),
        "data": data,
    }
    db.execute(
        "INSERT INTO outbox (event_type, body) VALUES (?, ?)",
        (event_type, json.dumps(event, ensure_ascii=False)),
    )


def publish_pending():
    """Publie les événements en attente, du plus ancien au plus récent."""
    with connect() as db:
        pending = db.execute("SELECT * FROM outbox WHERE sent_at IS NULL ORDER BY id").fetchall()
    if not pending:
        return
    connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
    try:
        channel = connection.channel()
        channel.confirm_delivery()  # basic_publish échoue si RabbitMQ ne confirme pas
        for event in pending:
            channel.basic_publish(
                exchange=EXCHANGE,
                routing_key=event["event_type"],
                body=event["body"].encode("utf-8"),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=pika.DeliveryMode.Persistent,
                ),
                mandatory=True,  # échoue si aucune file ne reçoit l'événement
            )
            with connect() as db:
                db.execute("UPDATE outbox SET sent_at = ? WHERE id = ?", (now(), event["id"]))
            log.info("Événement %s envoyé", event["event_type"])
    finally:
        if connection.is_open:
            connection.close()


def start_publisher() -> threading.Event:
    """Lance le thread d'envoi. Renvoie le signal qui permet de l'arrêter."""
    stop = threading.Event()

    def loop():
        while not stop.wait(1):
            try:
                publish_pending()
            except Exception as error:
                log.warning("RabbitMQ injoignable, nouvel essai dans 5 s (%r)", error)
                stop.wait(5)

    threading.Thread(target=loop, daemon=True).start()
    return stop
