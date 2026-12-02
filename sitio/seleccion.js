// «Mi selección»: las referencias que el investigador va marcando mientras busca.
// Se guardan solo en este navegador (localStorage); nada sale de su equipo.

const CLAVE = "ciencia-en-la-ciudad:seleccion:v1";
const oyentes = new Set();
let memoria = null; // respaldo si el navegador no deja guardar (modo privado, permisos)

export function leer() {
  if (memoria) return memoria;
  try {
    return JSON.parse(localStorage.getItem(CLAVE)) || [];
  } catch {
    return [];
  }
}

function guardar(lista) {
  try {
    localStorage.setItem(CLAVE, JSON.stringify(lista));
    memoria = null;
  } catch {
    memoria = lista;
  }
  oyentes.forEach((fn) => fn(lista));
}

export const tiene = (id) => leer().some((it) => it.id === id);

/** Añade o quita un registro CSL-JSON. Devuelve true si quedó seleccionado. */
export function alternar(item) {
  const lista = leer();
  const i = lista.findIndex((it) => it.id === item.id);
  if (i >= 0) lista.splice(i, 1);
  else lista.push(item);
  guardar(lista);
  return i < 0;
}

export const quitar = (id) => guardar(leer().filter((it) => it.id !== id));
export const vaciar = () => guardar([]);
export const alCambiar = (fn) => oyentes.add(fn);
