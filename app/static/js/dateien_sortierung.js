// Drag & Drop zum Umsortieren der PDF-Teildateien in Schritt 2 (CLAUDE.md, Abschnitt
// Mehrdatei-Upload). Reine Zusatzfunktion: die Pfeil-Buttons bleiben die Grundlage und
// funktionieren unverändert ohne Maus. Nach dem Ablegen wird die neue Reihenfolge an
// den `dateien_sortieren`-Endpunkt gesendet, der serverseitig neu zusammenführt und
// betroffene Bereiche anpasst – dieselbe Logik wie bei den Pfeil-Buttons.
document.querySelectorAll("[data-dateien-sortierung]").forEach((panel) => {
  const liste = panel.querySelector("ol");
  const formular = panel.querySelector("[data-sortieren-formular]");
  if (!liste || !formular) {
    return;
  }

  let gezogenes_element = null;

  liste.querySelectorAll("li[draggable]").forEach((element) => {
    element.addEventListener("dragstart", () => {
      gezogenes_element = element;
      element.classList.add("opacity-50");
    });

    element.addEventListener("dragend", () => {
      element.classList.remove("opacity-50");
      gezogenes_element = null;
    });

    element.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      if (!gezogenes_element || gezogenes_element === element) {
        return;
      }
      const rechteck = element.getBoundingClientRect();
      const nach_unten = ev.clientY - rechteck.top > rechteck.height / 2;
      element.parentElement.insertBefore(
        gezogenes_element,
        nach_unten ? element.nextSibling : element
      );
    });
  });

  liste.addEventListener("drop", (ev) => {
    ev.preventDefault();
    const reihenfolge = [...liste.querySelectorAll("li[data-teildatei-id]")]
      .map((element) => element.dataset.teildateiId)
      .join(",");
    formular.querySelector('[name="reihenfolge"]').value = reihenfolge;
    formular.requestSubmit();
  });
});
