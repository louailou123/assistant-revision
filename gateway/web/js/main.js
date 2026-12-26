// Affiche une vue selon l'adresse (#cours, #quiz, #progression) et la rafraîchit.
import { refreshCourses } from "./cours.js";
import { openQuizView } from "./quiz.js";
import { refreshProgress } from "./progression.js";

const views = {
  cours: { open: refreshCourses, refresh: refreshCourses },
  quiz: { open: openQuizView },
  progression: { open: refreshProgress, refresh: refreshProgress },
};

const currentView = () => (location.hash.slice(1) in views ? location.hash.slice(1) : "cours");

function showView() {
  const name = currentView();
  for (const section of document.querySelectorAll("main > section")) {
    section.hidden = section.id !== name;
  }
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  views[name].open();
}

// Suivi en direct : génération des questions et mise à jour du planning.
async function refreshLoop() {
  await views[currentView()].refresh?.();
  setTimeout(refreshLoop, 3000);
}

window.addEventListener("hashchange", showView);
showView();
setTimeout(refreshLoop, 3000);
