"""Inventario exploratorio por ISSN. No clasifica ausencias ni actualiza producción."""
import os, json
from cosechador.openalex import ClienteOpenAlex
c=ClienteOpenAlex(os.environ['OPENALEX_API_KEY'],'DEmasAudit/2.0 (mailto:cienciaenlaciudad@somosdemas.com)')
rows={}
cursor='*'
for _ in range(30):
    p=c._get('/works',{'filter':'primary_location.source.issn:0123-3432|2145-566X','per_page':100,'cursor':cursor,'select':'id,doi,title,publication_year,authorships'})
    for o in p['results']:
        rows[o['id']]={'doi':o['doi'],'title':o['title'],'year':o['publication_year'],
                       'countries':[sorted({i['country_code'] for i in a['institutions'] if i.get('country_code')}) for a in o['authorships']]}
    cursor=p['meta'].get('next_cursor')
    if not cursor or not p['results']:break
else:
    raise RuntimeError('Límite de paginación')
print(len(rows))
with open('oa.json','w') as f:json.dump(rows,f)
