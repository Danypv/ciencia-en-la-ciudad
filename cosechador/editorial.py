"""Reglas editoriales aplicadas antes de generar cualquier salida pública."""
import json
import html
import re
from pathlib import Path
from . import configuracion


def seleccionar(fichas, portales, reglas):
    if reglas.get('withdraw_all'):return []
    activos={p['id']:p for p in portales if p.get('activo',True)}
    omitidos=set((reglas.get('exclude_portals') or []))
    revistas=set((reglas.get('exclude_journals') or []))
    articulos={str(x).strip().lower().removeprefix('https://doi.org/') for x in (reglas.get('exclude_articles') or [])}
    salida=[]
    for f in fichas:
        portal=f.get('portal',''); revista=f.get('revista_ruta',''); p=activos.get(portal)
        if p is None or portal in omitidos or f'{portal}/{revista}' in revistas:continue
        if revista in p.get('excluir',[]) or (p.get('modo')=='sets' and revista not in p.get('sets',[])):continue
        if any(str(x).lower() in articulos for x in [f.get('doi',''),f.get('url',''),f"{portal}/{f.get('id','')}"] if x):continue
        f = {**f, 'institucion':p.get('institucion',f.get('institucion','')), 'municipio':p.get('municipio',f.get('municipio',''))}
        salida.append(f)
    for item in (reglas.get('articles') or []):
        if item.get('enabled',True) is False:continue
        if not item.get('id') or not item.get('title') or not item.get('url','').startswith('https://'):raise ValueError('Artículo editorial: faltan identificador, título o enlace HTTPS')
        salida.append({'portal':'editorial','id':item['id'],'titulo':{'es':item['title']},'autores':(item.get('authors') or []),'anio':item.get('year'),'fecha':str(item.get('year','')),'revista':(item.get('journal') or ''),'institucion':(item.get('institution') or ''),'municipio':(item.get('municipality') or ''),'url':item['url'],'doi':(item.get('doi') or ''),'resumen':{'es':(item.get('abstract') or '')},'idioma':'es','palabras_clave':{'es':(item.get('keywords') or [])}})
    return salida


def cargar(ruta_proyecto=None):
    path=Path(ruta_proyecto).parent/'editorial.json' if ruta_proyecto is not None else configuracion.RAIZ/'config/editorial.json'
    return json.loads(path.read_text()) if path.exists() else ({} if ruta_proyecto is not None else {'withdraw_all':True})


def actualizar_textos(sitio, reglas):
    path=Path(sitio)/'index.html'
    if not path.exists():return
    texto=path.read_text()
    if reglas:
        description=html.escape(reglas.get('description') or '')
        texto=re.sub(r'(<p class="bajada">)[\s\S]*?(</p>)',lambda m:m[1]+description+m[2],texto)
        texto=re.sub(r'(<meta (?:name="description"|property="og:description") content=")[^"]*(")',lambda m:m[1]+description+m[2],texto)
    path.write_text(texto)
