// Vue « Cours » : importer un PDF et suivre la génération des questions.
import { api, escape, plural, render } from "./api.js";

const form = document.querySelector("#import-form");
const list = document.querySelector("#course-list");
const modelState = document.querySelector("#model-state");
const LANGUAGES = { fr: "français", en: "anglais", ar: "arabe", es: "espagnol", de: "allemand" };

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  const message = form.querySelector(".message");
  button.disabled = true;
  message.className = "message";
  message.textContent = "Import en cours…";
  try {
    const course = await api("/document/documents", { method: "POST", body: new FormData(form) });
    message.textContent = `« ${course.title} » est importé. Les questions arrivent au fur et à mesure.`;
    form.reset();
    refreshCourses();
  } catch (error) {
    message.classList.add("error");
    message.textContent = error.message;
  }
  button.disabled = false;
});

list.addEventListener("click", async (event) => {
  const jobId = event.target.dataset.retry;
  if (!jobId) return;
  event.target.disabled = true;
  await api(`/llm/jobs/${jobId}/retry`, { method: "POST" }).catch(() => {});
  refreshCourses();
});

function modelHtml(model) {
  if (model?.status === "ready") return "";
  const text = {
    downloading: `Téléchargement du modèle ${escape(model?.model ?? "")} : ${model?.progress} %.`,
    waiting: "Le modèle démarre.",
    loading: "Le modèle se charge en mémoire (une à deux minutes).",
    unavailable: "Le modèle ne répond pas encore. Les cours importés attendent leur tour.",
  }[model?.status] ?? "La génération est arrêtée. Les quiz déjà prêts restent utilisables.";
  return `<p role="status">${text}</p>`;
}

function generationHtml(job, count, secondsPerQuestion) {
  if (!job) return count ? "" : "<p>Génération en attente</p>"; // événement pas encore reçu
  if (job.status === "done") return "";
  const finished = job.done + job.failed;
  if (finished === job.total) {
    return `<p class="error">${plural(job.failed, "page")} sans question.
      <button class="secondary" data-retry="${job.id}">Réessayer</button></p>`;
  }
  const minutes = Math.ceil((job.total - finished) * 2 * secondsPerQuestion / 60);
  const remaining = minutes ? `, encore ${minutes} min environ` : "";
  const text = job.status === "pending"
    ? "Génération en attente"
    : `Génération des questions : page ${finished + 1} sur ${job.total}${remaining}`;
  return `<p>${text}</p><progress max="${job.total}" value="${finished}" aria-label="Avancement"></progress>`;
}

export async function refreshCourses() {
  // Chaque service peut être arrêté : la page affiche ce qui est disponible.
  const [courses, jobs, model, stats, questions] = await Promise.all([
    api("/document/documents").catch((error) => error),
    api("/llm/jobs").catch(() => []),
    api("/llm/model").catch(() => null),
    api("/llm/stats").catch(() => null),
    api("/quiz/questions").catch(() => []),
  ]);
  if (courses instanceof Error) {
    render(list, `<p class="error">Cours indisponibles : ${escape(courses.message)}</p>`);
    return;
  }
  render(modelState, modelHtml(model));
  if (courses.length === 0) {
    render(list, "<p>Aucun cours pour l'instant. Choisis un PDF ci-dessus pour créer tes premières questions.</p>");
    return;
  }
  render(list, `<ul class="rows">${courses.map((course) => {
    const job = jobs.find((item) => item.document_id === course.id);
    const count = questions.filter((question) => question.document_id === course.id).length;
    return `<li>
      <div>
        <h3>${escape(course.title)}</h3>
        <p class="soft">${plural(course.page_count, "page")} en ${LANGUAGES[course.language] ?? course.language},
          ${count ? plural(count, "question") : "aucune question"}</p>
        ${generationHtml(job, count, stats?.seconds_per_question ?? 0)}
      </div>
      ${count ? `<a class="button" href="#quiz" data-course="${course.id}">S'entraîner</a>` : ""}
    </li>`;
  }).join("")}</ul>`);
}
