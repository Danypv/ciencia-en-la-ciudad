"""Restaura la cosecha dividida para su importación inicial a GitHub."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys


def digest(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def restaurar(carpeta: Path) -> int:
    carpeta = carpeta.resolve()
    manifiesto = carpeta / 'importacion.json'
    if not manifiesto.exists():
        return 0
    contenido = json.loads(manifiesto.read_text(encoding='utf-8'))

    def local(nombre: str) -> Path:
        p = (carpeta / nombre).resolve()
        if not p.is_relative_to(carpeta) or p == carpeta:
            raise ValueError('Ruta fuera de la cosecha')
        return p

    archivos = contenido['archivos']
    for archivo in archivos:
        destino = local(archivo['archivo'])
        partes = [local(n) for n in archivo['fragmentos']]
        esperado = archivo['sha256']
        if destino.exists():
            if digest(destino) != esperado:
                raise ValueError(f'El archivo existente no coincide: {destino.name}')
        else:
            destino.parent.mkdir(parents=True, exist_ok=True)
            temporal = destino.with_name(destino.name + '.importando')
            try:
                with temporal.open('wb') as salida:
                    for parte in partes:
                        with parte.open('rb') as entrada:
                            while bloque := entrada.read(1024 * 1024):
                                salida.write(bloque)
                if temporal.stat().st_size != archivo['bytes'] or digest(temporal) != esperado:
                    raise ValueError(f'La suma de fragmentos no coincide: {destino.name}')
                os.replace(temporal, destino)
            finally:
                temporal.unlink(missing_ok=True)
        print(f'Restaurado y verificado: {archivo["archivo"]}')

    for nombre, esperado in contenido['verificacion'].items():
        if digest(local(nombre)) != esperado:
            raise ValueError(f'La cosecha importada no coincide: {nombre}')
    for archivo in archivos:
        for parte in archivo['fragmentos']:
            local(parte).unlink(missing_ok=True)
    manifiesto.unlink()
    print(f'Cosecha completa verificada: {len(contenido["verificacion"])} archivos originales')
    return len(archivos)


if __name__ == '__main__':
    restaurar(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('datos'))
