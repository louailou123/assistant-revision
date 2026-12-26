"""Réception des événements de RabbitMQ, sans perte ni doublon.

Un message est confirmé (ack) seulement quand il est enregistré dans SQLite.
Un message mal formé est rejeté : RabbitMQ le range dans events.errors.
Ce service n'envoie aucun événement, il n'a donc pas de table outbox.
"""
import json
import logging
import os
import sqlite3
import threading
import time

import pika

from app.db import connect

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://soa:soa@rabbitmq:5672/")
log = logging.getLogger("uvicorn.error")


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
        handler(db, event)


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
