"""`textauszug` (archiv_extras): wie truncatewords, aber nie mitten in einer
$...$-Formel abgeschnitten (sonst zeigt KaTeX-Auto-Render den rohen LaTeX-Quelltext
statt gerenderter Mathematik, siehe _treffer_liste.html)."""

from archiv.templatetags.archiv_extras import textauszug


def test_kuerzt_nicht_wenn_text_kurz_genug_ist():
    assert textauszug("Eins zwei drei", 5) == "Eins zwei drei"


def test_kuerzt_normalen_text_wie_truncatewords():
    text = " ".join(f"wort{i}" for i in range(1, 11))
    assert textauszug(text, 5) == "wort1 wort2 wort3 wort4 wort5 …"


def test_laesst_eine_vollstaendige_formel_am_ende_stehen():
    text = "Berechnen Sie $x^2$ für alle x"
    assert textauszug(text, 3) == "Berechnen Sie $x^2$ …"


def test_nimmt_eine_offen_abgeschnittene_formel_bis_zum_schluss_mit():
    text = (
        "Betrachtet wird die Pyramide $OABS$ mit der Spitze $S$. Die Pyramide "
        "hat das Volumen $100$ VE und erfüllt folgende Eigenschaft: "
        r"$\overrightarrow{OS} \circ \overrightarrow{OA} = 0$ und "
        r"$\overrightarrow{OS} \circ \overrightarrow{OB} = 0$. Bestimmen Sie "
        r"$|\overrightarrow{OS}|$."
    )
    ergebnis = textauszug(text, 30)
    assert ergebnis.count("$") % 2 == 0
    assert r"\overrightarrow{OS} \circ \overrightarrow{OB} = 0$" in ergebnis
    assert "Bestimmen Sie" not in ergebnis
    assert ergebnis.endswith("…")


def test_funktioniert_mit_mehreren_vollstaendigen_formeln_direkt_vor_dem_schnitt():
    text = "Gegeben $f(x)=x$ und $g(x)=2x$ und noch mehr Text danach"
    ergebnis = textauszug(text, 4)
    assert ergebnis == "Gegeben $f(x)=x$ und $g(x)=2x$ …"


def test_laesst_text_unveraendert_wenn_kein_schliessendes_dollarzeichen_existiert():
    """Absicherung für fehlerhafte Daten (sollte die Zerlegung nie liefern): kein
    Absturz, nur kein Verlängern ins Leere, wenn gar kein schließendes `$` mehr
    im restlichen Text vorkommt."""
    text = "Eins zwei $kaputt drei vier fünf"
    ergebnis = textauszug(text, 3)
    assert ergebnis == "Eins zwei $kaputt …"
