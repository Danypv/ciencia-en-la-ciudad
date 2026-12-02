"""Listas de indexación de juguete para las pruebas y la demo (la revista simulada usa el ISSN 1234-5679).

Publindex: categoría B. SCImago: Q3, en Scopus en 2015 y de 2019 a 2025; así, los artículos de
2016 a 2018 son anteriores a su entrada «definitiva» y los de 2019 en adelante ya estaban en Scopus.
"""

from pathlib import Path

COBERTURA = "2015, 2019-2025"


def escribir(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "indexacion.toml").write_text(
        '[publindex]\narchivo = "publindex.csv"\nfuente = "Minciencias, Publindex: convocatoria 999 de 2026"\n'
        'etiqueta = "2026"\n\n[scimago]\narchivo = "scimago.csv"\n'
        'fuente = "SCImago Journal Rank 2025, con datos de Scopus"\nedicion = "2025"\n', encoding="utf-8")
    (carpeta / "publindex.csv").write_text(
        "numero,titulo,issn_impreso,issn_electronico,issn_l,editoras,categoria,mecanismo\n"
        "1,REVISTA DE PRUEBA,-,1234-5679,-,UNIVERSIDAD DE PRUEBA,B,Índices Bibliográficos Citacionales\n"
        "2,OTRA REVISTA,2222-3333,-,-,OTRA,Reconocida,Reconocimiento\n", encoding="utf-8")
    (carpeta / "scimago.csv").write_text(
        "sourceid,titulo,issn,cuartil,sjr,categorias,cobertura,pais,editorial\n"
        f'1,Revista de Prueba,12345679,Q3,0.200,Urban Studies (Q3),"{COBERTURA}",Colombia,Universidad de Prueba\n',
        encoding="utf-8")
    return carpeta
