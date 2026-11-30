// Fortschrittsanzeige beim Hochladen eines Import-Pakets (teils über 30 MB groß –
// ohne das hier sieht man beim Hochladen außer dem Tab-Indikator nichts, siehe
// Vorfall). Bewusst mit XMLHttpRequest statt htmx: htmx verlangt für eine komplette
// Seitenantwort (hier rendert die View direkt die Vorschau- bzw. bei Fehlern wieder
// die Formularseite) einen Austausch des <body>-Elements per "outerHTML" – das
// Ersetzen des echten document.body ist browserübergreifend nicht zuverlässig und
// führte zu einer leeren Seite (siehe Vorfall). Die einfache, robuste Alternative:
// die komplette Antwort-Seite nach Abschluss per document.write() einsetzen, wie es
// auch eine normale (nicht per JS abgefangene) Formular-Übermittlung ergäbe.
document.addEventListener("submit", (ev) => {
  const formular = ev.target.closest("#import-formular");
  if (!formular) {
    return;
  }
  ev.preventDefault();

  const leiste = document.getElementById("import-fortschritt");
  const balken = leiste.querySelector("[data-fortschritt-balken]");
  const text = leiste.querySelector("[data-fortschritt-text]");
  const knopf = formular.querySelector('button[type="submit"]');

  leiste.hidden = false;
  knopf.disabled = true;

  const xhr = new XMLHttpRequest();
  xhr.open("POST", formular.action);

  xhr.upload.addEventListener("progress", (fortschritt) => {
    if (!fortschritt.lengthComputable) {
      return;
    }
    const prozent = Math.round((fortschritt.loaded / fortschritt.total) * 100);
    balken.style.width = `${prozent}%`;
    text.textContent = `${prozent} %`;
  });

  xhr.addEventListener("load", () => {
    document.open();
    document.write(xhr.responseText);
    document.close();
  });

  xhr.addEventListener("error", () => {
    leiste.hidden = true;
    knopf.disabled = false;
  });

  xhr.send(new FormData(formular));
});
