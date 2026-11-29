// Konto-Menü in der Kopfzeile: Klick auf den Auslöser öffnet/schließt das Panel, ein
// Klick außerhalb oder Escape schließt es wieder. Reines Vanilla-JS (CLAUDE.md,
// Abschnitt Bereichsmarkierung: "JavaScript so schlank wie möglich").
function schliesseKontoMenues(ausser) {
  document.querySelectorAll("[data-konto-menue-panel]").forEach((panel) => {
    if (panel !== ausser) {
      panel.classList.add("hidden");
    }
  });
}

document.addEventListener("click", (ev) => {
  const trigger = ev.target.closest("[data-konto-menue-trigger]");
  if (trigger) {
    const panel = trigger.closest("[data-konto-menue]").querySelector("[data-konto-menue-panel]");
    const istOffen = !panel.classList.contains("hidden");
    schliesseKontoMenues(null);
    panel.classList.toggle("hidden", istOffen);
    trigger.setAttribute("aria-expanded", String(!istOffen));
    return;
  }

  if (!ev.target.closest("[data-konto-menue-panel]")) {
    schliesseKontoMenues(null);
  }
});

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") {
    schliesseKontoMenues(null);
  }
});
