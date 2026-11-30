// Fortschrittsanzeige beim Hochladen eines Import-Pakets: htmx verwendet für Formulare
// mit Datei-Upload intern XHR und feuert dabei "htmx:xhr:progress" mit Byte-Ständen
// (siehe htmx-Doku zu Datei-Uploads) – hier nur in eine sichtbare Leiste übersetzt,
// sonst sieht man bei den teils über 30 MB großen Paketen außer dem Tab-Indikator
// nichts vom Hochladen (siehe Vorfall).
document.addEventListener("htmx:beforeRequest", (ev) => {
  if (ev.target.id !== "import-formular") {
    return;
  }
  const leiste = document.getElementById("import-fortschritt");
  if (leiste) {
    leiste.hidden = false;
  }
  const knopf = ev.target.querySelector('button[type="submit"]');
  if (knopf) {
    knopf.disabled = true;
  }
});

document.addEventListener("htmx:xhr:progress", (ev) => {
  if (ev.target.id !== "import-formular" || !ev.detail.lengthComputable) {
    return;
  }
  const prozent = Math.round((ev.detail.loaded / ev.detail.total) * 100);
  const leiste = document.getElementById("import-fortschritt");
  if (!leiste) {
    return;
  }
  leiste.querySelector("progress").value = prozent;
  leiste.querySelector("[data-fortschritt-text]").textContent = `${prozent} %`;
});

document.addEventListener("htmx:responseError", (ev) => {
  if (ev.target.id !== "import-formular") {
    return;
  }
  const knopf = ev.target.querySelector('button[type="submit"]');
  if (knopf) {
    knopf.disabled = false;
  }
});

document.addEventListener("htmx:sendError", (ev) => {
  if (ev.target.id !== "import-formular") {
    return;
  }
  const leiste = document.getElementById("import-fortschritt");
  if (leiste) {
    leiste.hidden = true;
  }
  const knopf = ev.target.querySelector('button[type="submit"]');
  if (knopf) {
    knopf.disabled = false;
  }
});
