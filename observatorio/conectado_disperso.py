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
