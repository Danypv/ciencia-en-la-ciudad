"""Extrae afiliaciones explícitas de metadatos HTML, sin inferir nacionalidad."""
from html.parser import HTMLParser

class Metadatos(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.autores=[]
        self.actual=None
        self.sueltas=[]
    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a=dict(attrs)
        nombre=(a.get("name") or "").lower()
        valor=" ".join((a.get("content") or "").split())
        if not valor:
            return
        if nombre=="citation_author":
            self.actual={"nombre":valor,"afiliaciones_declaradas":[]}
            self.autores.append(self.actual)
        elif nombre=="citation_author_institution":
            destino=self.actual["afiliaciones_declaradas"] if self.actual is not None else self.sueltas
            if valor not in destino:
                destino.append(valor)

def extraer(html):
    parser=Metadatos()
    parser.feed(html)
    return {"fuente":"metadatos HTML editoriales", "autores":parser.autores,
            "afiliaciones_sin_autor":parser.sueltas}
