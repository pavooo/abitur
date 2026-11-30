// Chip-Zeile für die Themen-Mehrfachauswahl der Suche: zeigt die aktuell gewählten
// Themen UND-verknüpft an (z. B. „Exponentialfunktion UND Integral“, siehe CLAUDE.md
// Abschnitt Suche) und hält sie synchron mit den Checkboxen im Themenbaum. Ein Klick
// auf das „×“ einer Chip entfernt nur die zugehörige Checkbox und löst dafür ein
// normales change-Event aus – das bestehende htmx-Formular (hx-trigger="change")
// übernimmt den Rest (siehe suche.html).
function themenChipsAktualisieren(behaelter) {
  const baum = document.getElementById(behaelter.dataset.themenChips);
  if (!baum) {
    return;
  }
  const ausgewaehlt = Array.from(baum.querySelectorAll('input[type="checkbox"]:checked'));

  behaelter.replaceChildren();
  behaelter.hidden = ausgewaehlt.length === 0;

  ausgewaehlt.forEach((checkbox, index) => {
    if (index > 0) {
      const verknuepfung = document.createElement("span");
      verknuepfung.className = "text-xs font-semibold text-slate-400";
      verknuepfung.textContent = "UND";
      behaelter.appendChild(verknuepfung);
    }

    const chip = document.createElement("button");
    chip.type = "button";
    chip.dataset.entferntCheckbox = checkbox.id;
    chip.className =
      "flex items-center gap-1 rounded-full bg-brand-dark px-3 py-1 text-xs text-white hover:bg-brand-dark/90";
    chip.setAttribute("aria-label", `${checkbox.dataset.themaName} entfernen`);

    const beschriftung = document.createElement("span");
    beschriftung.textContent = checkbox.dataset.themaName;
    chip.appendChild(beschriftung);
    chip.appendChild(document.createTextNode(" ×"));

    behaelter.appendChild(chip);
  });
}

function alleThemenChipsAktualisieren() {
  document.querySelectorAll("[data-themen-chips]").forEach(themenChipsAktualisieren);
}

alleThemenChipsAktualisieren();

document.addEventListener("change", (ev) => {
  if (ev.target.matches('input[type="checkbox"][data-thema-name]')) {
    alleThemenChipsAktualisieren();
  }
});

document.addEventListener("click", (ev) => {
  const entfernen = ev.target.closest("[data-entfernt-checkbox]");
  if (!entfernen) {
    return;
  }
  const checkbox = document.getElementById(entfernen.dataset.entferntCheckbox);
  if (checkbox) {
    checkbox.checked = false;
    checkbox.dispatchEvent(new Event("change", { bubbles: true }));
  }
});
