"""Prototipo experimental: productos dispersos en lotes acotados."""
import numpy as np
from scipy.sparse import csr_matrix

def preparar(motor):
    claves=sorted(motor.fichas)
    vocab={t:i for i,t in enumerate(sorted(motor.postings))}
    indices=[]; valores=[]; punteros=[0]
    for k in claves:
        for t,x in motor.vectores[k].items():
            indices.append(vocab[t]); valores.append(x)
        punteros.append(len(indices))
    matriz=csr_matrix((np.asarray(valores,dtype=np.float64),np.asarray(indices,dtype=np.int32),np.asarray(punteros,dtype=np.int32)),shape=(len(claves),len(vocab)))
    matriz.sort_indices()
    return claves,matriz

def candidatos(motor,claves,matriz,origenes,umbral=.15,lote=8):
    """Preselección conservadora; el motor original verifica los candidatos."""
    posiciones={k:i for i,k in enumerate(claves)}
    transpuesta=matriz.T.tocsr()
    for inicio in range(0,len(origenes),lote):
        grupo=origenes[inicio:inicio+lote]
        scores=(matriz[[posiciones[k] for k in grupo]] @ transpuesta).tocsr()
        for i,k in enumerate(grupo):
            fila=scores.getrow(i)
            # Margen para diferencias de redondeo en la suma.
            yield k,[claves[j] for j,s in zip(fila.indices,fila.data) if j!=posiciones[k] and s>=umbral-1e-10]

def verificar(motor,k,cs,umbral=.15):
    from heapq import nlargest
    v=motor.vectores[k]
    resultados=[]
    for c in cs:
        w=motor.vectores[c]
        comunes=[t for t in v if t in w]
        if len(comunes)<2: continue
        s=sum(v[t]*w[t] for t in comunes)
        if s>=umbral: resultados.append((c,s))
    return [{"id":c,"similitud":round(min(1,s),6),"anio":motor.fichas[c].get("anio"),
             "terminos_compartidos":sorted(v.keys() & motor.vectores[c].keys(),key=lambda t:(-v[t]*motor.vectores[c][t],t))[:8]}
            for c,s in nlargest(15,resultados,key=lambda p:(p[1],p[0]))]
