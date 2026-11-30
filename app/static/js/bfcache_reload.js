// Erzwingt einen frischen Serverabruf, wenn eine Seite aus dem Back/Forward-Cache
// (bfcache) des Browsers wiederhergestellt wird. Der `Cache-Control: no-store`-Header
// (siehe KeinCacheFuerAngemeldeteMiddleware) verhindert das bfcache in aktuellen
// Chrome-Versionen NICHT mehr (seit Chrome 109 ist no-store kein Ausschlussgrund für
// bfcache mehr) – daher hier zusätzlich die vom Spezifikations-Standard empfohlene
// pageshow/persisted-Prüfung, damit nach einer Abmeldung kein alter angemeldeter
// Zustand (Navigationsleiste mit E-Mail-Adresse bzw. Fach des Zugangscodes) über die
// Zurück-Taste erneut sichtbar wird.
window.addEventListener("pageshow", (ev) => {
  if (ev.persisted) {
    window.location.reload();
  }
});
