"""
Crea sitio/vendor/csl/apa-es.csl: APA 7.ª edición con la adaptación al español más
extendida, «y» en lugar de «&» y sin coma antes del último autor:

    Gómez, L., Restrepo, A. M. y Vélez, C. (2024).

Parte del estilo oficial apa.csl del proyecto Citation Style Language (licencia CC BY-SA 3.0)
y solo cambia lo necesario. Por esa licencia, el estilo derivado conserva los créditos
originales, dice de dónde viene y se comparte con la misma licencia.

Uso (desde la carpeta del proyecto, cada vez que se actualice apa.csl):
    python herramientas/derivar_apa_es.py
"""

from pathlib import Path

CARPETA = Path(__file__).resolve().parent.parent / "sitio" / "vendor" / "csl"


def derivar(original: str) -> str:
    cambios = [
        ("<title>APA Style 7th edition</title>",
         "<title>APA 7.ª edición, adaptación al español (con «y» entre autores)</title>"),
        ("<id>http://www.zotero.org/styles/apa</id>",
         "<id>urn:ciencia-en-la-ciudad:estilos:apa-es</id>"),
        ('<link href="http://www.zotero.org/styles/apa" rel="self"/>',
         '<link href="http://www.zotero.org/styles/apa" rel="template"/>'),
        ("<summary>Author-date system of the Publication Manual of the American Psychological Association (2020)</summary>",
         "<summary>Derivado de apa.csl (Citation Style Language). Único cambio: «y» en lugar de «&amp;» y sin coma "
         "antes del último autor, como en las adaptaciones de APA al español.</summary>"),
        # Entre autores: «y» (término «and» del idioma) en vez del signo «&», sin coma antes.
        ('and="symbol" delimiter-precedes-last="always"', 'and="text" delimiter-precedes-last="never"'),
        ('and="symbol"', 'and="text"'),
    ]
    resultado = original
    for viejo, nuevo in cambios:
        if viejo not in resultado:
            raise SystemExit(f"apa.csl cambió y ya no contiene: {viejo!r}. Revisa el script antes de seguir.")
        resultado = resultado.replace(viejo, nuevo)
    return resultado


if __name__ == "__main__":
    original = (CARPETA / "apa.csl").read_text(encoding="utf-8")
    (CARPETA / "apa-es.csl").write_text(derivar(original), encoding="utf-8")
    print(f"Escrito {CARPETA / 'apa-es.csl'}")
