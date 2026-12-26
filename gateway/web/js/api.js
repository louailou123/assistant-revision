// Appels à la gateway et petites fonctions partagées.

export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch("/api" + path, options);
  } catch {
    throw new Error("Le serveur ne répond pas. Vérifie que docker compose est lancé.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : `Erreur ${response.status}.`;
    throw new Error(detail);
  }
  return data;
}

export function postJson(path, body) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Neutralise le HTML : les textes viennent des PDF et du modèle.
export function escape(text) {
  const element = document.createElement("div");
  element.textContent = text;
  return element.innerHTML.replaceAll('"', "&quot;");
}

// Remplace le contenu seulement s'il a changé, pour ne pas gêner la lecture.
const lastHtml = new WeakMap();
export function render(element, html) {
  if (lastHtml.get(element) !== html) {
    element.innerHTML = html;
    lastHtml.set(element, html);
  }
}

export function plural(count, word) {
  return `${count} ${word}${count > 1 ? "s" : ""}`;
}

// Lien vers la page source dans le PDF d'origine.
export function pageLink(documentId, page, text) {
  return `<a href="/api/document/documents/${documentId}/file#page=${page}" target="_blank" rel="noopener">${text}</a>`;
}
