"""Appels HTTP à Ollama. C'est le seul fichier du projet qui lui parle."""
import json
import os

import httpx

MODEL = os.getenv("OLLAMA_MODEL") or "qwen2.5:3b"
CONTEXT_SIZE = 2048  # petite fenêtre de contexte = moins de RAM
client = httpx.Client(
    base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    timeout=httpx.Timeout(900, connect=5),  # la génération est lente sans GPU
)

# État du modèle, affiché par GET /model
model_state = {"model": MODEL, "status": "waiting", "progress": 0}


class OllamaUnavailable(Exception):
    """Ollama ne répond pas ou le modèle n'est pas encore prêt : on réessaiera."""


def ensure_model():
    """Télécharge le modèle s'il manque (premier lancement)."""
    try:
        installed = [model["name"] for model in client.get("/api/tags").raise_for_status().json()["models"]]
        if MODEL not in installed:
            download_model()
        load_model()
    except httpx.HTTPError as error:
        model_state["status"] = "unavailable"
        raise OllamaUnavailable(repr(error))
    model_state.update(status="ready", progress=100)


def load_model():
    """Charge le modèle en mémoire dès le démarrage : la première question arrive plus vite.

    Un échec ici (RAM insuffisante) n'est pas bloquant : l'erreur sera
    enregistrée sur la tâche au moment de la génération.
    """
    model_state["status"] = "loading"
    client.post("/api/generate", json={"model": MODEL, "options": {"num_ctx": CONTEXT_SIZE}})


def download_model():
    model_state.update(status="downloading", progress=0)
    with client.stream("POST", "/api/pull", json={"model": MODEL}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            step = json.loads(line)
            if "error" in step:
                raise OllamaUnavailable(step["error"])
            if step.get("total"):
                model_state["progress"] = round(100 * step.get("completed", 0) / step["total"])


def generate(prompt: str, schema: dict, temperature: float) -> str:
    """Envoie une consigne et renvoie le texte produit (du JSON, imposé par schema)."""
    try:
        response = client.post("/api/generate", json={
            "model": MODEL,
            "prompt": prompt,
            "format": schema,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": CONTEXT_SIZE,
                "num_predict": 600,  # évite une réponse sans fin
            },
        })
    except httpx.TransportError as error:
        raise OllamaUnavailable(repr(error))
    if response.status_code == 404:
        raise OllamaUnavailable("modèle absent")
    if response.is_error:
        raise ValueError(f"Ollama : {response.text[:200]}")  # par exemple RAM insuffisante
    return response.json()["response"]


def loaded_memory_mb() -> int | None:
    """RAM occupée par le modèle, ou None s'il n'est pas chargé."""
    try:
        models = client.get("/api/ps", timeout=5).raise_for_status().json()["models"]
    except httpx.HTTPError:
        return None
    return round(sum(model["size"] for model in models) / 1024**2) if models else None
