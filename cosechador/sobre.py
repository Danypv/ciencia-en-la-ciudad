"""Una fuente editorial para la página de método y sus enlaces compartidos."""
import html
import json
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from . import configuracion


class Fragmento(HTMLParser):
    tags={'p','a','strong','em','b','i','ul','ol','li','blockquote','br','dl','dt','dd','span','code','h3','h4','div','details','summary'}
    def __init__(self):
        super().__init__(convert_charrefs=True);self.out=[];self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in {'script','style','iframe','object'}:self.ignore+=1;return
        if self.ignore or tag not in self.tags:return
        safe=[]
        for key,value in attrs:
            if value is None:continue
            if key in {'id','class','title'}:safe.append((key,value))
            elif tag=='a' and key=='href' and urlsplit(value).scheme.lower() in {'','https','http','mailto'}:safe.append((key,value))
        self.out.append('<'+tag+''.join(' '+k+'="'+html.escape(v,quote=True)+'"' for k,v in safe)+'>')
    def handle_endtag(self,tag):
        if tag in {'script','style','iframe','object'}:
            self.ignore=max(0,self.ignore-1);return
        if not self.ignore and tag in self.tags and tag!='br':self.out.append('</'+tag+'>')
    def handle_data(self,data):
        if not self.ignore:self.out.append(html.escape(data))


def limpiar(value):
    parser=Fragmento();parser.feed(value or '');result=''.join(parser.out)
    return result if html.unescape(re.sub('<[^>]+>','',result)).strip() else ''


def anclas(text, ids, local):
    def missing(href):
        if href.startswith('metodo.html#'):return href.split('#',1)[1] not in ids
        return local and href.startswith('#') and href[1:] not in ids
    pattern=r'<a\b([^>]*\bhref="([^"]+)"[^>]*)>([\s\S]*?)</a>'
    def clean(block,drop):return re.sub(pattern,lambda m:('' if drop else m[3]) if missing(m[2]) else m[0],block)
    text=re.sub(r'<nav\b[\s\S]*?</nav>',lambda m:clean(m[0],True),text)
    text=re.sub(r'<p class="(?:enlaces|enlace-metodo)"[^>]*>[\s\S]*?</p>',lambda m:clean(m[0],True),text)
    text=re.sub(r'<a\b[^>]*class="fuente-dato"[^>]*>[\s\S]*?</a>',lambda m:clean(m[0],True),text)
    return clean(text,False)


def render(sitio, data=None):
    sitio=Path(sitio);templates=configuracion.RAIZ/'plantillas'
    if data is None:
        file=configuracion.RAIZ/'config/sobre.json';data=json.loads(file.read_text()) if file.exists() else {}
    automatic=json.loads((templates/'metodo-datos.json').read_text())
    sections=[];contents=[];seen=set()
    for section in data.get('sections') or []:
        if section.get('enabled',True) is False:continue
        title=str(section.get('title') or '').strip();key=section.get('id')
        if not key:
            key=re.sub(r'[^a-z0-9]+','-',unicodedata.normalize('NFKD',title).encode('ascii','ignore').decode().lower()).strip('-')
        if not key:continue
        if not re.fullmatch(r'[a-z][a-z0-9-]*',key) or key in seen:raise ValueError('Sobre el buscador: identificador de apartado inválido o repetido')
        seen.add(key);before=limpiar(section.get('body'));after=limpiar(section.get('continuation'));dynamic=automatic.get(key,'') if section.get('automatic_enabled',True) is not False else ''
        if key=='revistas' and dynamic:
            options=data.get('journals') or {}
            if options.get('show_summary',True) is False:
                dynamic=re.sub(r'<p id="revistas-resumen">[\s\S]*?</p>','',dynamic)
            if options.get('show_table',True) is False:
                dynamic=re.sub(r'<div class="tabla-desplazable"[\s\S]*?</div>','',dynamic)
            columns=options.get('columns') or {}
            keys=iter(['journal','institution','city','years','articles','doi','publindex','scopus'])
            def column(match):
                field=next(keys)
                value=columns[field] if field in columns else match[2]
                return match[1]+html.escape(str(value or ''))+'</th>'
            dynamic=re.sub(r'(<th\b[^>]*>)([^<]*)</th>',column,dynamic)
        dynamic=dynamic.strip()
        if not before and not after and not dynamic:continue
        sections.append(f'<section id="{key}">'+(f'<h2>{html.escape(title)}</h2>' if title else '')+before+dynamic+after+'</section>')
        if title:contents.append(f'<li><a href="#{key}">{html.escape(title)}</a></li>')
    title=str(data.get('title') or '');lines=title.split('\n',1)
    heading=html.escape(lines[0])+(('<br><span>'+html.escape(lines[1])+'</span>') if len(lines)>1 else '')
    intro=str(data.get('intro') or '');eyebrow=str(data.get('eyebrow') or '')
    import tomllib
    project=tomllib.loads((configuracion.RAIZ/'config/proyecto.toml').read_text()).get('proyecto',{})
    document_title=' '.join(title.split())
    if project.get('nombre'):document_title+=((' · ' if document_title else '')+project['nombre'])
    values={'DOCUMENT_TITLE':html.escape(document_title),'DESCRIPTION':html.escape(intro,quote=True),'TITLE':f'<h1 id="titulo">{heading}</h1>',
            'EYEBROW':f'<p class="etiqueta">{html.escape(eyebrow)}</p>' if eyebrow else '',
            'INTRO':f'<p class="bajada">{html.escape(intro)}</p>' if intro else '',
            'CONTENTS':'<nav class="indice-metodo" aria-label="En esta página"><ol>'+''.join(contents)+'</ol></nav>' if contents else '',
            'SECTIONS':'\n'.join(sections)}
    method=re.sub(r'@@([A-Z_]+)@@',lambda m:values[m[1]],(templates/'metodo.html').read_text())
    contact=project.get('contacto') or ''
    method=re.sub(r'<a\b[^>]*id="contacto"[^>]*>[\s\S]*?</a>', lambda m: '<a id="contacto" href="mailto:'+html.escape(contact,quote=True)+'">'+html.escape(contact)+'</a>' if contact else '',method)
    ids=set(re.findall(r'\bid="([^"]+)"',method))
    label=str(data.get('navigation_label') or '')
    def labels(text):
        return re.sub(r'(<a\b[^>]*href="metodo.html"[^>]*>)[\s\S]*?</a>',lambda m:m[0] if 'Fuentes y metodología' in m[0] else (m[1]+html.escape(label)+'</a>' if label else ''),text)
    if (sitio/'metodo.html').exists():(sitio/'metodo.html').write_text(anclas(labels(method),ids,True))
    if (sitio/'index.html').exists():
        index=(templates/'buscador.html').read_text()
        index=re.sub(r'(<!-- SOBRE_NOTA:START -->)[\s\S]*?(<!-- SOBRE_NOTA:END -->)',lambda m:m[1]+limpiar(data.get('footer_note'))+m[2],index)
        index=anclas(labels(index),ids,False)
        index=re.sub(r'<p class="enlace-metodo">\s*</p>','',index)
        (sitio/'index.html').write_text(index)
