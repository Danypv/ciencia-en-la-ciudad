"""
Cliente OAI-PMH para portales de Open Journal Systems (OJS).

OAI-PMH es el protocolo que los portales OJS traen de fábrica para que otros
servicios recojan los metadatos de lo que publican. Este cliente lo usa con
cuatro reglas de cortesía:

1. Se presenta con un User-Agent que dice quién cosecha y cómo escribirle.
2. Lee el robots.txt del portal antes de empezar y no entra si se lo prohíbe.
3. Espera entre peticiones y respeta las pausas que pida el servidor (Retry-After).
4. Ante errores, reintenta pocas veces y se detiene, en lugar de insistir.

Además tolera los defectos más comunes de las respuestas de OJS: caracteres de control pegados
desde Word, entidades HTML como &nbsp; y algún registro con XML roto. Repara lo que se puede
reparar sin cambiar el contenido y, si un registro sigue ilegible, lo omite y sigue con los
demás de la página (lo cuenta para el informe).

Solo usa la biblioteca estándar de Python, para que sea fácil de revisar y de instalar.
"""

from __future__ import annotations

import html
import gzip
import io
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Callable

OAI = "{http://www.openarchives.org/OAI/2.0/}"

# Respuestas más grandes que esto no se procesan (una página de OAI suele pesar menos de 2 MB).
TAMANO_MAXIMO = 50 * 1024 * 1024


class ErrorCosecha(Exception):
    """Problema al hablar con un portal (red, HTTP, respuesta inesperada)."""


class BloqueadoPorRobots(ErrorCosecha):
    """El robots.txt del portal no permite que este cosechador lea la ruta OAI."""


class SinConexion(ErrorCosecha):
    """No se pudo establecer la conexión o el servidor no respondió a tiempo."""


class TiempoAgotado(ErrorCosecha):
    """Se acabó el tiempo máximo que se le da a un portal (por ejemplo, en el diagnóstico)."""


class RespuestaNoOAI(ErrorCosecha):
    """El portal respondió algo que no es OAI-PMH, por ejemplo una página anti-bots."""

    def __init__(self, mensaje: str, muestra: bytes = b""):
        super().__init__(mensaje)
        self.muestra = muestra  # comienzo de lo que llegó, para el diagnóstico


class XMLDanado(RespuestaNoOAI):
    """El portal respondió OAI-PMH, pero con XML que ni reparado se puede leer entero."""

    def __init__(self, mensaje: str, contenido: bytes):
        super().__init__(mensaje, contenido)
        self.contenido = contenido


class ErrorOAI(ErrorCosecha):
    """El portal respondió con un error del propio protocolo OAI-PMH."""

    def __init__(self, codigo: str, mensaje: str):
        super().__init__(f"{codigo}: {mensaje}")
        self.codigo = codigo


@dataclass
class ClienteOAI:
    endpoint: str                  # p. ej. https://revistas.ejemplo.edu.co/index.php/index/oai
    agente: str                    # User-Agent completo, con sitio y correo de contacto
    nombre_agente: str             # nombre corto con el que se consulta el robots.txt
    pausa: float = 2.0             # segundos entre peticiones
    intentos: int = 3
    espera_reintento: float = 10.0
    tiempo_espera: float = 60.0
    limite: float | None = None    # instante (time.monotonic) a partir del cual no se pide nada más
    al_pedir: Callable[[str], None] | None = field(default=None, repr=False)  # aviso de progreso
    # Contadores para el informe: páginas que hubo que reparar o rescatar y registros ilegibles.
    paginas_reparadas: int = 0
    paginas_rescatadas: int = 0
    registros_omitidos: int = 0
    _ultima_peticion: float = field(default=0.0, repr=False)

    # ------------------------------------------------------------------ robots.txt

    def robots_permite(self) -> bool:
        """True si el robots.txt del portal deja leer la ruta OAI (o si no hay robots.txt)."""
        partes = urllib.parse.urlsplit(self.endpoint)
        url_robots = f"{partes.scheme}://{partes.netloc}/robots.txt"
        try:
            # Un solo intento y espera corta: si el robots.txt no responde, lo dirá la petición OAI.
            contenido = self._descargar(url_robots, aceptar_404=True, intentos=1,
                                        tiempo_espera=min(self.tiempo_espera, 20.0))
        except TiempoAgotado:
            raise
        except ErrorCosecha as e:
            # Solo un 404 explícito permite continuar sin reglas. No asumir permiso
            # ante fallos de red, restricciones o errores del servidor.
            raise ErrorCosecha(f"No se pudieron comprobar las reglas robots.txt: {e}") from e
        if contenido is None:
            return True
        lector = urllib.robotparser.RobotFileParser()
        texto = contenido.decode("utf-8", errors="replace")
        if texto.lstrip().startswith("<"):
            raise ErrorCosecha("robots.txt devolvió HTML/XML inesperado; no se cosecha.")
        lector.parse(texto.splitlines())
        return lector.can_fetch(self.nombre_agente, self.endpoint + "?verb=Identify")

    # ------------------------------------------------------------------ verbos OAI

    def identify(self) -> dict[str, str]:
        """Datos básicos del repositorio: nombre, versión del protocolo, fecha más antigua."""
        raiz = self._pedir(verb="Identify")
        nodo = raiz.find(OAI + "Identify")
        if nodo is None:
            raise RespuestaNoOAI("La respuesta a Identify no trae el bloque <Identify>.")
        campos = ("repositoryName", "baseURL", "protocolVersion", "earliestDatestamp", "granularity")
        return {c: (nodo.findtext(OAI + c) or "").strip() for c in campos}

    def list_sets(self) -> dict[str, str]:
        """Conjuntos del portal. En OJS hay uno por revista («dyna») y uno por sección («dyna:ART»)."""
        conjuntos: dict[str, str] = {}
        for pagina in self._paginas("ListSets"):
            for s in pagina.findall(OAI + "set"):
                spec = (s.findtext(OAI + "setSpec") or "").strip()
                if spec:
                    conjuntos[spec] = (s.findtext(OAI + "setName") or spec).strip()
        return conjuntos

    def list_records(self, prefijo: str = "oai_dc", desde: str | None = None,
                     conjunto: str | None = None) -> Iterator[ET.Element]:
        """Entrega uno a uno los <record> del portal, siguiendo las páginas (resumptionToken)."""
        for pagina in self._paginas("ListRecords", metadataPrefix=prefijo, set=conjunto,
                                    **{"from": desde}):
            yield from pagina.findall(OAI + "record")

    # ------------------------------------------------------------------ mecánica

    def _paginas(self, verbo: str, **parametros: str | None) -> Iterator[ET.Element]:
        """Pide la primera página de un verbo y luego las siguientes con el resumptionToken."""
        parametros = {k: v for k, v in parametros.items() if v}
        token: str | None = None
        vistos: set[str] = set()
        while True:
            consulta = {"verb": verbo, "resumptionToken": token} if token else {"verb": verbo, **parametros}
            completa = True
            try:
                contenedor = self._pedir(**consulta).find(OAI + verbo)
            except ErrorOAI as e:
                # «No hay registros» o «no hay conjuntos» no son fallas: simplemente no hay nada.
                if e.codigo in ("noRecordsMatch", "noSetHierarchy"):
                    return
                raise
            except XMLDanado as e:
                if verbo != "ListRecords":
                    raise
                # Se rescatan uno a uno los registros legibles y el token para seguir con la página siguiente.
                contenedor, omitidos, completa = rescatar_registros(e.contenido)
                self.paginas_rescatadas += 1
                self.registros_omitidos += omitidos
            if contenedor is None:
                return
            yield contenedor
            if not completa:
                raise ErrorCosecha("Una página llegó cortada: se guardó lo que se pudo leer y esta revista "
                                   "queda pendiente para la próxima cosecha.")
            nodo = contenedor.find(OAI + "resumptionToken")
            token = (nodo.text or "").strip() if nodo is not None and nodo.text else None
            if not token:
                return
            if token in vistos:
                raise ErrorCosecha("El portal repitió un resumptionToken: se detiene para no dar vueltas.")
            vistos.add(token)

    def _pedir(self, **parametros: str) -> ET.Element:
        """Pide una página OAI y la interpreta.

        Si llega algo que no es OAI (una página anti-bots, un error pasajero del portal), espera
        y lo vuelve a pedir: primero 3 veces la espera de reintento, luego 6. Si llega OAI con
        XML dañado, lo pide una vez más (pudo cortarse en el camino) antes de rendirse.
        """
        url = self.endpoint + "?" + urllib.parse.urlencode(parametros)
        for intento in range(1, self.intentos + 1):
            contenido = self._descargar(url)
            if contenido is None:
                raise ErrorCosecha(f"El portal no devolvió nada en {url}")
            try:
                return self._interpretar(contenido)
            except XMLDanado:
                if intento >= min(2, self.intentos):
                    raise
                self._dormir(self.espera_reintento)
            except RespuestaNoOAI:
                if intento >= self.intentos:
                    raise
                self._dormir(self.espera_reintento * 3 * intento)
        raise ErrorCosecha(f"No se pudo leer {url}")  # solo si intentos < 1

    def _interpretar(self, contenido: bytes) -> ET.Element:
        # Una respuesta OAI no necesita DOCTYPE ni entidades; si las trae, no se procesa.
        if b"<!DOCTYPE" in contenido[:4096] or b"<!ENTITY" in contenido:
            raise RespuestaNoOAI("La respuesta trae DOCTYPE o entidades: no parece OAI-PMH"
                                 + _pista(contenido) + ".", contenido)
        try:
            raiz = ET.fromstring(contenido)
        except ET.ParseError:
            reparado = reparar_xml(contenido)
            try:
                raiz = ET.fromstring(reparado)
                self.paginas_reparadas += 1
            except ET.ParseError as e:
                if b"<OAI-PMH" in contenido:
                    raise XMLDanado(f"El portal respondió OAI-PMH con XML dañado ({e}).", reparado) from e
                raise RespuestaNoOAI(
                    "La respuesta no es XML. Suele ser una página anti-bots o de error del portal"
                    + _pista(contenido) + ".", contenido
                ) from e
        if raiz.tag != OAI + "OAI-PMH":
            raise RespuestaNoOAI(f"El XML no es OAI-PMH (raíz: {raiz.tag}).", contenido)
        error = raiz.find(OAI + "error")
        if error is not None:
            raise ErrorOAI(error.get("code", "desconocido"), (error.text or "").strip())
        return raiz

    def _restante(self) -> float | None:
        return None if self.limite is None else self.limite - time.monotonic()

    def _dormir(self, segundos: float) -> None:
        """Espera, sin pasarse del tiempo máximo del portal."""
        restante = self._restante()
        if restante is not None:
            if restante <= 0:
                raise TiempoAgotado("Se agotó el tiempo máximo para este portal.")
            segundos = min(segundos, restante)
        if segundos > 0:
            time.sleep(segundos)

    def _esperar_turno(self) -> None:
        transcurrido = time.monotonic() - self._ultima_peticion
        if transcurrido < self.pausa:
            self._dormir(self.pausa - transcurrido)

    def _descargar(self, url: str, aceptar_404: bool = False, intentos: int | None = None,
                   tiempo_espera: float | None = None) -> bytes | None:
        """Descarga una dirección con pausas y pocos reintentos. Devuelve None si es 404 aceptado."""
        ultimo_error: ErrorCosecha | None = None
        for intento in range(1, (intentos or self.intentos) + 1):
            self._esperar_turno()
            espera = tiempo_espera or self.tiempo_espera
            restante = self._restante()
            if restante is not None:
                if restante <= 0:
                    raise TiempoAgotado("Se agotó el tiempo máximo para este portal.")
                espera = max(1.0, min(espera, restante))
            if self.al_pedir:
                self.al_pedir(url)
            peticion = urllib.request.Request(url, headers={
                "User-Agent": self.agente,
                "Accept": "text/xml, application/xml;q=0.9, */*;q=0.1",
            })
            try:
                with urllib.request.urlopen(peticion, timeout=espera) as respuesta:
                    datos = respuesta.read(TAMANO_MAXIMO + 1)
                    codificacion = respuesta.headers.get("Content-Encoding", "").lower().strip()
                self._ultima_peticion = time.monotonic()
                if len(datos) > TAMANO_MAXIMO:
                    raise ErrorCosecha("La respuesta es demasiado grande para ser una página OAI.")
                # Algunos intermediarios comprimen dos veces una respuesta OAI.
                # Cada capa tiene el mismo límite de tamaño y como máximo se abren dos.
                for capa in range(2):
                    if not ((capa == 0 and codificacion == "gzip") or datos.startswith(b"\x1f\x8b")):
                        break
                    try:
                        with gzip.GzipFile(fileobj=io.BytesIO(datos)) as flujo:
                            datos = flujo.read(TAMANO_MAXIMO + 1)
                    except (OSError, EOFError) as e:
                        raise ErrorCosecha("Respuesta gzip inválida o incompleta.") from e
                    if len(datos) > TAMANO_MAXIMO:
                        raise ErrorCosecha("Respuesta OAI descomprimida demasiado grande.")
                if datos.startswith(b"\x1f\x8b"):
                    raise ErrorCosecha("Respuesta con más de dos capas gzip; se detiene.")
                return datos
            except urllib.error.HTTPError as e:
                self._ultima_peticion = time.monotonic()
                if e.code == 404 and aceptar_404:
                    return None
                if e.code in (429, 503):
                    # El servidor pide calma: se espera lo que diga Retry-After (con un tope).
                    pausa = _segundos(e.headers.get("Retry-After"), self.espera_reintento * intento)
                    ultimo_error = ErrorCosecha(f"HTTP {e.code}: el portal pidió esperar.")
                    if pausa > 300 or intento >= (intentos or self.intentos):
                        raise ultimo_error
                    self._dormir(pausa)
                    continue
                if 500 <= e.code < 600:
                    ultimo_error = ErrorCosecha(f"HTTP {e.code}: error del servidor.")
                    self._dormir(self.espera_reintento * intento)
                    continue
                # 401, 403, 404...: no se insiste.
                raise ErrorCosecha(f"HTTP {e.code} al pedir {url}. Puede ser un bloqueo del portal.") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                self._ultima_peticion = time.monotonic()
                razon = getattr(e, "reason", e)
                if isinstance(razon, (TimeoutError,)) or "timed out" in str(razon):
                    razon = f"el servidor no respondió en {espera:.0f} s"
                elif "CERTIFICATE_VERIFY_FAILED" in str(razon):
                    razon = "falló la validación del certificado TLS; revisar cadena y vigencia sin desactivar la verificación"
                ultimo_error = SinConexion(f"No se pudo conectar: {razon}")
                if intento < (intentos or self.intentos):
                    self._dormir(self.espera_reintento * intento)
        assert ultimo_error is not None
        raise ultimo_error


def _segundos(valor: str | None, por_defecto: float) -> float:
    """Interpreta la cabecera Retry-After cuando trae segundos; si no, usa el valor por defecto."""
    try:
        return max(0.0, float(valor)) if valor is not None else por_defecto
    except ValueError:
        try:
            fecha = parsedate_to_datetime(valor)
            if fecha.tzinfo is None:
                fecha = fecha.replace(tzinfo=timezone.utc)
            return max(0.0, (fecha - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return por_defecto


# ---------------------------------------------------------------------- reparación de XML

# Controles que XML 1.0 no admite (todos los menores de 0x20 salvo tabulador y saltos de línea).
# Llegan pegados desde Word en títulos y resúmenes, y uno solo invalida la página entera.
_CONTROLES = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_REFERENCIA_NUMERICA = re.compile(r"&#(x[0-9a-fA-F]+|[0-9]+);")
_ENTIDAD_CON_NOMBRE = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")
_AMPERSAND_SUELTO = re.compile(r"&(?![A-Za-z][A-Za-z0-9]*;|#[0-9]+;|#x[0-9a-fA-F]+;)")
_ENTIDADES_XML = {"amp", "lt", "gt", "quot", "apos"}
_CODIFICACION = re.compile(rb"""<\?xml[^>]*encoding=["']([^"']+)["']""")

_RE_RAIZ = re.compile(r"<OAI-PMH\b[^>]*>")
_RE_REGISTRO = re.compile(r"<record\b.*?</record>", re.DOTALL)
_RE_TOKEN = re.compile(r"<resumptionToken\b[^>]*?(?:/>|>(.*?)</resumptionToken>)", re.DOTALL)
_RE_ETIQUETA = re.compile(r"<[^>]*>")


def _caracter_valido(codigo: int) -> bool:
    return (codigo in (0x9, 0xA, 0xD) or 0x20 <= codigo <= 0xD7FF or 0xE000 <= codigo <= 0xFFFD
            or 0x10000 <= codigo <= 0x10FFFF)


def reparar_xml(contenido: bytes) -> bytes:
    """Corrige los defectos de XML más comunes en las respuestas de OJS sin cambiar el contenido:

    · quita lo que el servidor escriba antes de la declaración XML o después del cierre de
      </OAI-PMH> (avisos de PHP como «Deprecated: …», un problema conocido de OJS)
    · quita los caracteres de control que XML no admite, escritos tal cual o como &#11;
    · reemplaza las entidades de HTML (&nbsp;, &eacute;...) por el carácter que representan
    · escapa los & sueltos
    · cambia por «�» los bytes que no son UTF-8 válido

    Solo actúa sobre respuestas en UTF-8 (la codificación de OJS); otra codificación se deja igual.
    """
    declarada = _CODIFICACION.search(contenido[:4096])
    if declarada and declarada.group(1).lower().replace(b"-", b"") != b"utf8":
        return contenido
    texto = _CONTROLES.sub(b"", contenido).decode("utf-8", errors="replace")
    inicio = texto.find("<?xml")
    if inicio == -1:
        inicio = texto.find("<OAI-PMH")
    if inicio > 0:
        texto = texto[inicio:]
    fin = texto.rfind("</OAI-PMH>")
    if fin != -1:
        texto = texto[:fin + len("</OAI-PMH>")]

    def numerica(m: re.Match) -> str:
        valor = m.group(1)
        codigo = int(valor[1:], 16) if valor.startswith("x") else int(valor)
        return m.group(0) if _caracter_valido(codigo) else ""

    def con_nombre(m: re.Match) -> str:
        if m.group(1) in _ENTIDADES_XML:
            return m.group(0)
        valor = html.unescape(m.group(0))
        if valor == m.group(0):  # entidad desconocida: se deja como texto
            return "&amp;" + m.group(0)[1:]
        return valor.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    texto = _REFERENCIA_NUMERICA.sub(numerica, texto)
    texto = _ENTIDAD_CON_NOMBRE.sub(con_nombre, texto)
    texto = _AMPERSAND_SUELTO.sub("&amp;", texto)
    return texto.encode("utf-8")


def rescatar_registros(contenido: bytes) -> tuple[ET.Element, int, bool]:
    """Lee uno a uno los <record> de una página ListRecords que no se pudo leer entera.

    Devuelve un <ListRecords> con los registros legibles y el resumptionToken, cuántos registros
    se omitieron y si la página llegó completa (si no, falta el final y quizá el token).
    """
    texto = contenido.decode("utf-8", errors="replace")
    raiz = _RE_RAIZ.search(texto)
    if not raiz:
        raise RespuestaNoOAI("La página no trae la raíz OAI-PMH: no se pudo rescatar nada.", contenido)
    contenedor = ET.Element(OAI + "ListRecords")
    omitidos = 0
    for trozo in _RE_REGISTRO.findall(texto):
        try:
            documento = ET.fromstring(f"{raiz.group(0)}<ListRecords>{trozo}</ListRecords></OAI-PMH>")
        except ET.ParseError:
            omitidos += 1
            continue
        contenedor.extend(list(documento.find(OAI + "ListRecords")))
    token = _RE_TOKEN.search(texto)
    if token:
        ET.SubElement(contenedor, OAI + "resumptionToken").text = html.unescape((token.group(1) or "").strip()) or None
    return contenedor, omitidos, "</ListRecords>" in texto


def _pista(contenido: bytes) -> str:
    """Comienzo legible de una respuesta inesperada, para que el informe diga qué llegó."""
    texto = " ".join(_RE_ETIQUETA.sub(" ", contenido[:3000].decode("utf-8", errors="replace")).split())
    if not texto:
        return " (llegó vacía)" if not contenido.strip() else ""
    return f" (empieza: «{texto[:100]}»)"
