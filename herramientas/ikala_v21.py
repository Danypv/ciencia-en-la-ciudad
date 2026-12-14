"""Ensayo de lectura. Ejecutar python -m herramientas.ikala_v2 datos."""
import re, json, sys, time, gzip
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from collections import Counter, defaultdict
from cosechador.doi import identificador, texto, firma

ISSN = {'2145-566X','0123-3432'}

def catalogo(issn):
    cursor = '*'
    for _ in range(20):
        query = urlencode(dict(rows=250, cursor=cursor, mailto='cienciaenlaciudad@somosdemas.com',
                               select='DOI,title,author,ISSN,published,published-print,published-online,type'))
        url = f'https://api.crossref.org/journals/{issn}/works?{query}'
        for pause in [1,4,12]:
            time.sleep(pause)
            try:
                req = Request(url, headers={'User-Agent':'DEmasAudit/2.0 (mailto:cienciaenlaciudad@somosdemas.com)'})
                with urlopen(req,timeout=35) as r:
                    m = json.load(r)['message']
                break
            except (OSError, ValueError, KeyError) as e:
                if pause == 12:
                    raise RuntimeError(str(e)) from e
        yield from m['items']
        if len(m['items']) < 250:
            return
        cursor = m['next-cursor']
    raise RuntimeError('Paginación incompleta')

def titulo(t):
    return texto(re.sub("[’‘ʼ]", "'", t))

def indexar(obras):
    idx = defaultdict(list)
    for o in obras:
        if o.get('type') != 'journal-article' or not ISSN.intersection(o.get('ISSN',[])):
            continue
        for title in o.get('title',[]):
            idx[titulo(title)].append(o)
    return idx

def cotejar(f,idx):
    fuertes, posibles = set(), set()
    for t in f['titulo'].values():
        for o in idx.get(titulo(t),[]):
            d = identificador(o.get('DOI',''))
            if not d:
                continue
            posibles.add(d)
            years = {str(a[0]) for k in ('published','published-print','published-online')
                     for a in o.get(k,{}).get('date-parts',[]) if a}
            autor = next((texto(a['family']) for a in o.get('author',[]) if a.get('family')), '')
            local = texto((f['autores'] or [''])[0].split(',')[0])
            if (len(texto(t)) >= 20 and local and autor == local and str(f['anio']) in years
                    and ISSN.intersection(f.get('issn',[])).intersection(o['ISSN'])):
                fuertes.add(d)
    return (next(iter(fuertes)) if len(fuertes)==len(posibles)==1 else ''), sorted(posibles)

def ejecutar(raiz):
    fichas = [f for f in map(json.loads,gzip.open(raiz/'registros/udea.jsonl.gz'))
              if f.get('revista_ruta')=='ikala' and not f.get('borrado')]
    obras = {}
    for issn in sorted(ISSN):
        try:
            lote = list(catalogo(issn))
        except RuntimeError as e:
            print(issn, str(e))
            continue
        obras.update({o['DOI'].lower():o for o in lote})
        if lote and all(ISSN.issubset(o.get('ISSN',[])) for o in lote):
            break
    if not obras:
        raise RuntimeError('Sin catálogo usable')
    idx = indexar(obras.values())
    out = {}
    for f in fichas:
        d, candidatos = cotejar(f,idx)
        out[f['id'].split('/')[-1]] = dict(doi=d,candidatos=candidatos,firma=firma(f),anio=f['anio'])
    freq = Counter(r['doi'] for r in out.values() if r['doi'])
    for k,r in out.items():
        if freq[r['doi']] > 1:
            r['doi']=''
        if r['anio']==2023 or k in ('20502','328222'):
            print('CONTROL', k, r['doi'] or '-', r['candidatos'])
    print('RESUMEN',len(obras),len(out),sum(bool(r['doi']) for r in out.values()))
    Path('resultado.json').write_text(json.dumps(out,indent=2))
    Path('catalogo.json').write_text(json.dumps(obras))
if __name__ == '__main__':
    ejecutar(Path(sys.argv[1]))
