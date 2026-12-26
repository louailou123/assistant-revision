"""Échanges avec RabbitMQ, sans perte.

ENVOI (méthode « outbox »)
1. save_event() écrit l'événement dans SQLite, dans la même transaction
   que les données.
2. Un thread lit les événements non envoyés, les publie, puis les marque
   « envoyés » seulement quand RabbitMQ a confirmé.
Si RabbitMQ est arrêté, l'événement reste dans la base et part plus tard.

RÉCEPTION
Un message est confirmé (ack) seulement quand il est enregistré dans SQLite.
Un message mal formé est rejeté : RabbitMQ le range dans events.errors.
"""
import json
import logging
import os
import sqlite3
import threading
import time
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


def handle_message(body: bytes, handler):
    """Traite un événement une seule fois, même s'il est reçu deux fois."""
    event = json.loads(body)
    with connect() as db:
        already_done = db.execute(
            "SELECT 1 FROM processed_events WHERE event_id = ?", (event["event_id"],)
        ).fetchone()
        if already_done:
            return
        db.execute("INSERT INTO processed_events (event_id) VALUES (?)", (event["event_id"],))
        handler(db, event["data"])


def consume(queue: str, handler):
    connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
    try:
        channel = connection.channel()
        channel.basic_qos(prefetch_count=1)  # un message à la fois
        log.info("En attente d'événements dans %s", queue)
        for method, _, body in channel.consume(queue):
            try:
                handle_message(body, handler)
            except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as error:
                log.error("Message mal formé, envoyé dans events.errors (%r)", error)
                channel.basic_reject(method.delivery_tag, requeue=False)
            else:
                channel.basic_ack(method.delivery_tag)
    finally:
        if connection.is_open:
            connection.close()  # un message non confirmé retourne dans la file


def start_consumer(queue: str, handler):
    """Lance le thread de réception, qui se reconnecte en cas de coupure."""
    def loop():
        while True:
            try:
                consume(queue, handler)
            except Exception as error:
                log.warning("Réception interrompue, nouvel essai dans 5 s (%r)", error)
            time.sleep(5)

    threading.Thread(target=loop, daemon=True).start()
