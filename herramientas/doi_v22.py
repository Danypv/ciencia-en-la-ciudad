"""Cotejo experimental sin escrituras en el observatorio. Python 3.12."""
import re, unicodedata, json, csv, gzip, sys
from collections import defaultdict, Counter
from difflib import SequenceMatcher

def norm(s):
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))))

def doi(s):
    d=re.sub(r'^(?:https?://(?:dx\.)?doi.org/|doi:\s*)','',s.strip().lower())
    return re.sub(r'^(10\.\d{4,9})/+',r'\1/',d) if re.fullmatch(r'10\.\d{4,9}/+[^/\s]\S*',d) else ''

def resolver(propuesta,html='',pdf=''):
    fuentes={k:doi(v) for k,v in [('Crossref',propuesta),('HTML',html),('PDF',pdf)] if v}
    if '' in fuentes.values():return 'formato pendiente'
    if len(set(fuentes.values()))>1:return 'conflicto'
    if len(fuentes)>1:return 'acuerdo documental'
    return 'una fuente' if fuentes else 'sin evidencia'

def indice(obras):
    idx=defaultdict(dict)
    for o in obras:
        d=doi(o.get('DOI',''))
        if not d or o.get('type')!='journal-article':continue
        autores=o.get('author') or []
        personal=next((a['family'] for a in autores if a.get('family')), '')
        nombres=[personal] if personal else [a.get('name','') for a in autores]
        for issn in o.get('ISSN',[]):
            for campo in ['published','published-online','published-print']:
                for fecha in o.get(campo,{}).get('date-parts',[]):
                    if not fecha:continue
                    for nombre in nombres:
                        if norm(nombre):idx[issn.upper(),str(fecha[0]),norm(nombre)][d]=o
    return idx

def cotejar(f,idx):
    autores=f.get('autores') or ['']
    apellido=norm(autores[0].split(',')[0])
    if not apellido:return '', 'sin autor',0
    obras={}
    for i in f.get('issn',[]):obras.update(idx.get((i.upper(),str(f.get('anio')),apellido),{}))
    scores={}
    for d,o in obras.items():
        for a in map(norm,f['titulo'].values()):
            for b in map(norm,o.get('title',[])):
                if min(len(a),len(b))<20:continue
                sim=SequenceMatcher(None,a,b,autojunk=False).ratio()
                if sim==1 or (min(len(a),len(b))>=35 and sim>=.93):
                    scores[d]=max(scores.get(d,0),sim)
    if len(scores)!=1:return '', 'ambiguo' if scores else 'sin propuesta',0
    d,s=next(iter(scores.items()))
    return d,'exacto' if s==1 else 'variante para revisar',round(s,5)

if __name__=='__main__':
    idx=indice(json.load(open(sys.argv[1])).values())
    rows=[]
    for f in map(json.loads,gzip.open(sys.argv[2])):
        if f.get('revista_ruta')==sys.argv[3] and not f.get('borrado'):
            rows.append([f['id'].split('/')[-1],f['anio'],*cotejar(f,idx)])
    freq=Counter(x[2] for x in rows if x[2])
    w=csv.writer(sys.stdout,delimiter=';')
    w.writerow(['OJS','Año','DOI','Clase','Similitud'])
    for x in rows:
        if freq[x[2]]>1:x[2:4]=['','colisión']
        w.writerow(x)
