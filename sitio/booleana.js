// Búsqueda avanzada sobre el índice de Pagefind.
//
// Pagefind no tiene operadores booleanos: busca registros que contengan todas las palabras. Aquí se
// busca cada parte de la consulta por separado (con los mismos filtros) y se combinan los conjuntos:
// intersección para Y, unión para O, resta para NO. Una frase entre comillas se busca como palabras
// y se conservan solo los registros donde esas palabras aparecen seguidas (Pagefind dice en qué
// posiciones del texto encontró cada coincidencia).
//
// El orden y los conteos del panorama salen de datos/facetas.json, que el constructor del índice
// escribe junto a él: para cada registro del índice, su año, institución, área, procedencia de
// los autores, indexación de la revista y las claves de orden por fecha y por citas.
//
// Módulo sin dependencias del navegador: lo usan buscador.js y las pruebas en Node.

import { palabrasDe } from "./consulta.js";

/** ¿Hay en `posiciones` una racha de `n` posiciones consecutivas? */
export function haySeguidas(posiciones, n) {
  if (n <= 1) return posiciones.length > 0;
  const orden = [...new Set(posiciones)].sort((a, b) => a - b);
  let racha = 1;
  for (let i = 1; i < orden.length; i++) {
    racha = orden[i] === orden[i - 1] + 1 ? racha + 1 : 1;
    if (racha >= n) return true;
  }
  return false;
}

/** Convierte facetas.json (columnas) en un mapa id → fila, con los nombres en lugar de índices. */
export function prepararFacetas(crudo) {
  // Las facetas de índices anteriores a la 0.8.1 no traen la revista: sin ella no se puede filtrar
  // aquí y la página vuelve a pedirle los filtros a Pagefind (más lento, pero correcto).
  if (!crudo?.ids || !crudo.revista) return null;
  const v = crudo.valores || {};
  const filas = new Map();
  crudo.ids.forEach((id, i) => {
    const procedencia = (crudo.procedencia?.[i] || []).map((k) => v.procedencia[k]);
    const indexacion = (crudo.indexacion?.[i] || []).map((k) => v.indexacion[k]);
    filas.set(id, {
      fecha: crudo.fecha?.[i] ?? 0,
      citas: crudo.citas?.[i] ?? -1,
      anio: crudo.anio?.[i] >= 0 ? v.anio[crudo.anio[i]] : "",
      institucion: crudo.institucion?.[i] >= 0 ? v.institucion[crudo.institucion[i]] : "",
      revista: crudo.revista?.[i] >= 0 ? v.revista[crudo.revista[i]] : "",
      area: crudo.area?.[i] >= 0 ? v.area[crudo.area[i]] : "",
      subarea: crudo.subarea?.[i] >= 0 ? v.subarea[crudo.subarea[i]] : "",
      procedencia,
      indexacion,
      cobertura: crudo.cobertura?.[i] >= 0 ? v.cobertura[crudo.cobertura[i]] : "",
    });
  });
  return filas;
}

/**
 * ¿Una fila de facetas cumple los filtros elegidos? Los filtros tienen la forma de los de Pagefind:
 * { campo: "valor" } o { campo: { any: ["v1", "v2"] } }. En los campos con varios valores
 * (procedencia, indexación) basta con que uno coincida.
 */
export function cumple(fila, filtros) {
  if (!fila) return false;
  for (const [campo, elegido] of Object.entries(filtros || {})) {
    const tiene = Array.isArray(fila[campo]) ? fila[campo] : [fila[campo]];
    const buscados = Array.isArray(elegido?.any) ? elegido.any : [elegido];
    if (!buscados.some((v) => tiene.includes(v))) return false;
  }
  return true;
}

/**
 * Ejecuta una consulta ya analizada (ver consulta.js) y devuelve algo con la forma de una búsqueda
 * de Pagefind: { results, filters }, más `avanzada: true`.
 *   pagefind  el módulo de Pagefind ya iniciado
 *   arbol     el árbol de analizar(), o { tipo: "todo" } para todos los registros
 *   filtros   filtros que se le pasan a Pagefind (solo cuando no hay facetas)
 *   seleccion filtros que se aplican aquí con las facetas, sin pasar por Pagefind (mucho más rápido)
 *   orden     "relevancia" | "recientes" | "antiguas" | "citas"
 *   facetas   el resultado de prepararFacetas(); sin él, el orden es el de Pagefind por fecha y no hay conteos
 */
export async function buscarAvanzada(pagefind, arbol, { filtros = {}, seleccion = {}, orden = "relevancia", facetas = null } = {}) {
  const memoria = new Map();
  const buscar = async (texto) => {
    if (!memoria.has(texto)) {
      memoria.set(texto, pagefind.search(texto, { filters: filtros }).then((b) =>
        new Map((b?.results || []).map((r) => [r.id, { r, puntaje: r.score || 0 }]))));
    }
    return memoria.get(texto);
  };
  const universo = () => buscar(null);

  async function evaluar(nodo) {
    if (nodo.tipo === "todo") return universo();
    if (nodo.tipo === "palabras") return buscar(nodo.texto);
    if (nodo.tipo === "frase") {
      const n = palabrasDe(nodo.texto).length;
      const candidatos = await buscar(nodo.texto);
      return new Map([...candidatos].filter(([, x]) => haySeguidas(x.r.words || [], n)));
    }
    if (nodo.tipo === "no") return restar(await universo(), await evaluar(nodo.hijo));
    if (nodo.tipo === "o") {
      const partes = await Promise.all(nodo.hijos.map(evaluar));
      const union = new Map();
      for (const parte of partes) {
        for (const [id, x] of parte) {
          const previo = union.get(id);
          union.set(id, previo ? { r: previo.r, puntaje: previo.puntaje + x.puntaje } : x);
        }
      }
      return union;
    }
    // «y»: se intersecan las partes positivas y se restan las negadas (sin recorrer todo el índice).
    const positivas = nodo.hijos.filter((h) => h.tipo !== "no");
    const negadas = nodo.hijos.filter((h) => h.tipo === "no").map((h) => h.hijo);
    const conjuntos = await Promise.all(positivas.map(evaluar));
    let base = conjuntos.length ? conjuntos.sort((a, b) => a.size - b.size)[0] : await universo();
    const resto = conjuntos.slice(1);
    base = new Map([...base].filter(([id]) => resto.every((c) => c.has(id))).map(([id, x]) =>
      [id, { r: x.r, puntaje: x.puntaje + resto.reduce((s, c) => s + c.get(id).puntaje, 0) }]));
    for (const negada of await Promise.all(negadas.map(evaluar))) base = restar(base, negada);
    return base;
  }

  const hallados = arbol ? await evaluar(arbol) : new Map();
  let lista = [...hallados.entries()];
  if (facetas && Object.keys(seleccion).length) lista = lista.filter(([id]) => cumple(facetas.get(id), seleccion));

  if (facetas) {
    const fila = (id) => facetas.get(id) || { fecha: 0, citas: -1 };
    const porFecha = (a, b) => fila(b[0]).fecha - fila(a[0]).fecha;
    if (orden === "recientes") lista.sort((a, b) => sinDato(fila(a[0]).fecha, fila(b[0]).fecha) || porFecha(a, b));
    else if (orden === "antiguas") lista.sort((a, b) => sinDato(fila(a[0]).fecha, fila(b[0]).fecha) || -porFecha(a, b));
    else if (orden === "citas") lista.sort((a, b) => fila(b[0]).citas - fila(a[0]).citas || porFecha(a, b));
    else lista.sort((a, b) => b[1].puntaje - a[1].puntaje || porFecha(a, b));
  } else if (orden !== "relevancia") {
    // Sin facetas: el orden de Pagefind sobre todo el índice da la posición de cada registro.
    const clave = { recientes: { reciente: "desc" }, antiguas: { antigua: "asc" }, citas: { citas: "desc" } }[orden];
    const ordenado = await pagefind.search(null, { filters: filtros, sort: clave });
    const puesto = new Map((ordenado?.results || []).map((r, i) => [r.id, i]));
    lista.sort((a, b) => (puesto.get(a[0]) ?? Infinity) - (puesto.get(b[0]) ?? Infinity));
  } else {
    lista.sort((a, b) => b[1].puntaje - a[1].puntaje);
  }

  return {
    avanzada: true,
    results: lista.map(([, x]) => x.r),
    filters: facetas ? contar(lista.map(([id]) => facetas.get(id)).filter(Boolean)) : {},
  };
}

// Los registros sin fecha van al final en cualquier sentido.
function sinDato(a, b) {
  return (a ? 0 : 1) - (b ? 0 : 1);
}

function restar(a, b) {
  return new Map([...a].filter(([id]) => !b.has(id)));
}

/** Conteos con la misma forma que los de Pagefind, para dibujar el panorama igual. */
export function contar(filas) {
  const conteos = { anio: {}, institucion: {}, revista: {}, area: {}, subarea: {}, procedencia: {}, cobertura: {}, indexacion: {} };
  const sumar = (campo, valor) => { if (valor) conteos[campo][valor] = (conteos[campo][valor] || 0) + 1; };
  for (const f of filas) {
    sumar("anio", f.anio);
    sumar("institucion", f.institucion);
    sumar("revista", f.revista);
    sumar("area", f.area);
    sumar("subarea", f.subarea);
    sumar("cobertura", f.cobertura);
    for (const p of f.procedencia || []) sumar("procedencia", p);
    for (const x of f.indexacion || []) sumar("indexacion", x);
  }
  return conteos;
}
