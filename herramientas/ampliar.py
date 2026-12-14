import sys, re, json, csv
from pathlib import Path
from collections import defaultdict,Counter
from cosechador.construir_indice import Almacen,configuracion,editorial,publicables
from herramientas import ikala_v21 as v
def valido(s):
 s=s.replace('-','').upper()
 if re.fullmatch('[0-9]{7}[0-9X]',s) and s!='00000000' and sum(i*(10 if c=='X' else int(c)) for i,c in zip(range(8,0,-1),s))%11==0:
  return s[:4]+'-'+s[4:]
def preparar(path):
 a=Almacen(path).todos(crudos=True)
 b=editorial.seleccionar(a,configuracion.leer(None)[1],editorial.cargar(None))
 groups=defaultdict(list)
 for f in publicables(b,Counter()): groups[f['portal'],f['revista_ruta']].append(f)
 ids={k:{valido(s) for f in g for s in f.get('issn',[]) if valido(s)} for k,g in groups.items()}
 freq=Counter(i for s in ids.values() for i in s)
 with open('inventario.csv','w',encoding='utf-8-sig') as out:
  w=csv.writer(out,delimiter=';')
  w.writerow(['Portal','Ruta','Revista','Fichas','ISSN válidos','Estado'])
  for k,g in sorted(groups.items()):
   s=ids[k]
   state='apto' if 0<len(s)<=2 and all(freq[i]==1 for i in s) else 'revisar'
   if state!='apto':ids[k]=set()
   w.writerow([*k,g[0]['revista'],len(g),' '.join(sorted(s)),state])
 return groups,ids
if __name__=='__main__':
 groups,ids=preparar(Path(sys.argv[1]))
 if len(sys.argv)==2:sys.exit()
 taken={f['doi'].lower() for g in groups.values() for f in g if f.get('doi')}
 rows=[]
 with open('estado.csv','w',encoding='utf-8-sig') as fp:
  w=csv.writer(fp,delimiter=';')
  w.writerow(['Portal','Ruta','Catálogo','Incidencias'])
  for k,g in sorted(groups.items(),key=lambda x:x[0][0]!='udea'):
   if not ids[k] or not any(not f.get('doi') for f in g): continue
   v.ISSN=ids[k]
   obras={}
   errors=[]
   for i in sorted(v.ISSN):
    try:
     lote=list(v.catalogo(i))
     obras.update({o['DOI'].lower():o for o in lote})
     if lote and all(v.ISSN.issubset(o.get('ISSN',[])) for o in lote):break
    except (RuntimeError,KeyError,TypeError) as e:
     errors.append(i+' '+str(e)[:80])
   w.writerow([*k,len(obras),' | '.join(errors)])
   fp.flush()
   print(k,len(obras),errors,flush=True)
   idx=v.indexar(obras.values())
   for f in g:
    if f.get('doi') or not f.get('titulo') or not f.get('autores') or not f.get('anio'):continue
    d,_=v.cotejar(f,idx)
    if d:rows.append([*k,f['id'],f['anio'],d,v.firma(f)])
 freq=Counter(x[4] for x in rows)
 with open('propuestas.csv','w',encoding='utf-8-sig') as fp:
  w=csv.writer(fp,delimiter=';')
  w.writerow(['Portal','Ruta','ID','Año','DOI','Firma','Estado'])
  for x in rows:w.writerow(x+['colisión' if x[4] in taken or freq[x[4]]>1 else 'candidato'])
