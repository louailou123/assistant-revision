// Vue « Progression » : boîtes de Leitner, points faibles, planning, historique.
import { api, escape, pageLink, plural, render } from "./api.js";

const content = document.querySelector("#progress-content");
const DAYS = [1, 2, 4, 7, 15]; // délai de chaque boîte, comme dans leitner.py

function dayName(isoDay, today) {
  const days = Math.round((new Date(isoDay) - new Date(today)) / 86400000);
  if (days === 0) return "Aujourd'hui";
  if (days === 1) return "Demain";
  const text = new Date(isoDay + "T12:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }).replace(" 1 ", " 1er ");
  return text[0].toUpperCase() + text.slice(1);
}

function boxesHtml(cards) {
  return `<ol class="boxes">${DAYS.map((days, index) => {
    const count = cards.filter((card) => card.box === index + 1).length;
    return `<li class="box">
      <div class="stack" aria-hidden="true">${`<span class="fiche"></span>`.repeat(Math.min(count, 12))}</div>
      <div class="front"><strong>${count}</strong>revue après<br>${plural(days, "jour")}</div>
    </li>`;
  }).join("")}</ol>`;
}

function chapterHtml(chapter) {
  const pages = chapter.pages_to_review.map((page) => pageLink(chapter.document_id, page, page)).join(", ");
  return `<li>
    <div>
      <h3>${escape(chapter.chapter)}</h3>
      <p class="soft">${escape(chapter.document_title)}</p>
      ${pages ? `<p>À relire : ${chapter.pages_to_review.length > 1 ? "pages" : "page"} ${pages}</p>` : ""}
    </div>
    <div>
      <p>${chapter.success_rate} % de réussite sur ${plural(chapter.question_count, "question")}</p>
      <progress max="100" value="${chapter.success_rate}" aria-label="Réussite"></progress>
    </div>
  </li>`;
}

export async function refreshProgress() {
  let due, cards, chapters, schedule;
  try {
    [due, cards, chapters, schedule] = await Promise.all([
      api("/planning/due"), api("/planning/cards"), api("/planning/progress"), api("/planning/schedule"),
    ]);
  } catch (error) {
    render(content, `<p class="error">Progression indisponible : ${escape(error.message)}</p>`);
    return;
  }
  if (cards.length === 0) {
    render(content, `<p>Ta progression apparaît après ton premier quiz.</p>
      <p class="actions"><a class="button" href="#quiz">Faire un quiz</a></p>`);
    return;
  }
  const quizzes = (await api("/quiz/quizzes").catch(() => [])).filter((quiz) => quiz.submitted_at);
  const weak = chapters.filter((chapter) => chapter.is_weak);
  const others = chapters.filter((chapter) => !chapter.is_weak);

  render(content, `
    <p>${due.total ? `${plural(due.total, "question")} à revoir aujourd'hui.` : "Rien à réviser aujourd'hui."}</p>
    ${due.total ? `<p class="actions"><button data-review>Réviser maintenant</button></p>` : ""}
    ${boxesHtml(cards)}
    <p class="soft">Une bonne réponse au bon moment fait avancer la fiche d'une boîte. Une erreur la ramène dans la première.</p>

    <h2>Points faibles</h2>
    ${weak.length ? `<ul class="rows">${weak.map(chapterHtml).join("")}</ul>`
      : "<p>Aucun chapitre sous 60 % de réussite.</p>"}
    ${others.length ? `<h2>Chapitres réussis</h2><ul class="rows">${others.map(chapterHtml).join("")}</ul>` : ""}

    <h2>Prochaines révisions</h2>
    <ul class="rows">${schedule.map((day) => `<li>
      <h3>${dayName(day.day, due.day)}</h3>
      <div>${day.chapters.map((chapter) =>
        `<p>${escape(chapter.chapter)} : ${plural(chapter.question_count, "question")}</p>`).join("")}</div>
    </li>`).join("")}</ul>

    ${quizzes.length ? `<h2>Derniers quiz</h2>
      <ul class="rows">${quizzes.slice(0, 5).map((quiz) => `<li>
        <span>${new Date(quiz.submitted_at).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" })}</span>
        <strong>${quiz.score} sur ${quiz.total}</strong>
      </li>`).join("")}</ul>` : ""}`);
}
