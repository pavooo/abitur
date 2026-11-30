import re

from django import template

register = template.Library()

_WORT = re.compile(r"\S+")


@register.filter
def textauszug(text, anzahl_woerter):
    """Wie Djangos `truncatewords`, kürzt aber nie mitten in einer `$...$`-Formel
    (Teilaufgaben-Texte enthalten LaTeX, siehe KaTeX-Auto-Render in
    `static/js/mathe-rendering.js`). Eine ungerade Anzahl `$` am Wort-Schnitt
    bedeutet, dass die letzte Formel offen abgeschnitten wäre – sie würde dann
    unrenderbar als Rohtext samt Dollarzeichen und Befehlen angezeigt. In dem Fall
    wird nicht zurück-, sondern bis zum schließenden `$` dieser Formel
    weitergekürzt, damit sie vollständig und gerendert stehen bleibt."""
    woerter = list(_WORT.finditer(text))
    if len(woerter) <= anzahl_woerter:
        return text
    schnitt = woerter[anzahl_woerter - 1].end()
    gekuerzt = text[:schnitt]
    if gekuerzt.count("$") % 2 == 1:
        naechstes_dollar = text.find("$", schnitt)
        if naechstes_dollar != -1:
            gekuerzt = text[: naechstes_dollar + 1]
    return gekuerzt + " …"
