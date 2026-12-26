// Vue « Quiz » : choisir un quiz, répondre, voir la correction.
import { api, escape, pageLink, plural, postJson, render } from "./api.js";

const setup = document.querySelector("#quiz-setup");
const form = document.querySelector("#quiz-form");
const offer = document.querySelector("#review-offer");
const message = setup.querySelector(".message");
const content = document.querySelector("#quiz-content");
let questions = []; // banque de questions, sans les bonnes réponses

// Bouton « S'entraîner » d'un cours : présélectionne ce cours
let wantedCourse = null;
document.addEventListener("click", (event) => {
  if (event.target.dataset?.course) {
    wantedCourse = event.target.dataset.course;
    closeQuiz();
  }
  if (event.target.matches?.("[data-review]")) startReview();
});

function showError(error) {
  message.className = "message error";
  message.textContent = error.message;
}

function closeQuiz() {
  content.innerHTML = "";
  setup.hidden = false;
}

// --- Choix du quiz ---

export async function openQuizView() {
  if (setup.hidden) return; // un quiz est ouvert : on le garde
  message.textContent = "";
  const due = await api("/planning/due").catch(() => null);
  render(offer, due?.total
    ? `<p>${plural(due.total, "question")} à revoir aujourd'hui.</p>
       <p class="actions"><button data-review>Réviser maintenant</button></p><h2>Ou choisir un quiz</h2>`
    : due ? `<p>Rien à réviser aujourd'hui.</p>` : "");
  try {
    questions = await api("/quiz/questions");
  } catch (error) {
    showError(error);
    return;
  }
  form.hidden = questions.length === 0;
  if (questions.length === 0) {
    message.className = "message";
    message.innerHTML = `Aucune question pour l'instant. <a href="#cours">Importe un cours</a> pour en créer.`;
    return;
  }
  const courses = new Map(questions.map((question) => [question.document_id, question.document_title]));
  const selected = wantedCourse ?? form.elements.document.value;
  form.elements.document.innerHTML = [...courses].map(([id, title]) => `<option value="${id}">${escape(title)}</option>`).join("");
  if (courses.has(Number(selected))) form.elements.document.value = selected;
  wantedCourse = null;
  fillChapters();
}

function fillChapters() {
  const chapters = new Set(questions
    .filter((question) => question.document_id === Number(form.elements.document.value))
    .map((question) => question.chapter));
  form.elements.chapter.innerHTML = `<option value="">Tous les chapitres</option>`
    + [...chapters].map((chapter) => `<option>${escape(chapter)}</option>`).join("");
}

form.elements.document.addEventListener("change", fillChapters);

form.addEventListener("submit", (event) => {
  event.preventDefault();
  startQuiz({
    document_id: Number(form.elements.document.value),
    chapter: form.elements.chapter.value || null,
    count: Number(form.elements.count.value),
  });
});

// Révision : le planning donne les identifiants, le Quiz Service crée la session.
async function startReview() {
  try {
    const due = await api("/planning/due");
    location.hash = "#quiz";
    if (due.total) await startQuiz({ question_ids: due.question_ids });
  } catch (error) {
    showError(error);
  }
}

async function startQuiz(request) {
  try {
    showQuiz(await postJson("/quiz/quizzes", request));
  } catch (error) {
    closeQuiz();
    showError(error);
  }
}

// --- Quiz en cours ---

function showQuiz(quiz) {
  setup.hidden = true;
  content.innerHTML = `
    <h1>${plural(quiz.total, "question")}</h1>
    <form>
      ${quiz.questions.map((question) => `
        <fieldset class="card" aria-labelledby="question-${question.id}">
          <p class="chapter">${escape(question.chapter)}</p>
          <h3 id="question-${question.id}">${escape(question.question)}</h3>
          ${question.choices.map((choice, index) => `
            <label class="choice"><input type="radio" name="${question.id}" value="${index}">
              <span>${escape(choice)}</span></label>`).join("")}
        </fieldset>`).join("")}
      <div class="actions">
        <button>Corriger mes réponses</button>
        <span class="soft" id="answered" role="status"></span>
      </div>
      <p class="message" role="alert"></p>
    </form>`;
  const quizForm = content.querySelector("form");
  const answers = () => [...new FormData(quizForm)].map(([id, index]) =>
    ({ question_id: Number(id), choice_index: Number(index) }));
  const showCount = () => {
    content.querySelector("#answered").textContent = `${answers().length} sur ${quiz.total} avec une réponse`;
  };
  showCount();
  quizForm.addEventListener("change", showCount);
  quizForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = quizForm.querySelector("button");
    button.disabled = true;
    try {
      showCorrection(await postJson(`/quiz/quizzes/${quiz.id}/submit`, { answers: answers() }));
    } catch (error) {
      const alert = quizForm.querySelector(".message");
      alert.classList.add("error");
      alert.textContent = error.message;
      button.disabled = false;
    }
  });
  window.scrollTo(0, 0);
}

// --- Correction ---

function correctedChoice(question, choice, index) {
  const isRight = index === question.correct_index;
  const isChosen = index === question.chosen_index;
  const verdict = isRight ? (isChosen ? "Ta réponse, juste" : "Bonne réponse") : isChosen ? "Ta réponse, fausse" : "";
  const style = isRight ? "is-right" : isChosen ? "is-wrong" : "";
  return `<div class="choice ${style}"><span>${escape(choice)}</span><span class="verdict">${verdict}</span></div>`;
}

function showCorrection(quiz) {
  const wrong = quiz.total - quiz.score;
  content.innerHTML = `
    <h1 class="score" tabindex="-1">${quiz.score} sur ${quiz.total}</h1>
    <p>${wrong ? `${plural(wrong, "question")} à revoir demain.` : "Tout est juste. Ces questions reviendront plus tard."}</p>
    <div class="actions">
      <button data-close>Faire un autre quiz</button>
      <a href="#progression">Voir ma progression</a>
    </div>
    ${quiz.questions.map((question) => `
      <article class="card">
        <p class="chapter">${escape(question.chapter)}</p>
        <h3>${escape(question.question)}</h3>
        ${question.choices.map((choice, index) => correctedChoice(question, choice, index)).join("")}
        <p class="source">${question.chosen_index === null ? "Tu n'as pas répondu. " : ""}Source :
          ${pageLink(question.document_id, question.page, `${escape(question.document_title)}, page ${question.page}`)}</p>
      </article>`).join("")}`;
  content.querySelector("[data-close]").addEventListener("click", () => {
    closeQuiz();
    openQuizView();
  });
  window.scrollTo(0, 0);
  content.querySelector("h1").focus({ preventScroll: true });
}
