// Lectura de consultas con operadores booleanos.
//
//   palabras seguidas          deben aparecer todas (Y implícito)
//   "frase exacta"             esas palabras, seguidas
//   A O B · A OR B             cualquiera de las dos
//   A Y B · A AND B            las dos (igual que escribirlas seguidas)
//   NO A · NOT A · -A          sin A
//   ( … )                      agrupar
//   educa*                     palabras que empiezan así
//
// Los operadores solo cuentan en MAYÚSCULAS: «y», «o» y «no» en minúsculas son palabras corrientes,
// para no cambiar el sentido de búsquedas como «violencia no letal».
// La lectura es tolerante: un paréntesis o unas comillas sin cerrar se cierran solos y un operador
// suelto al principio o al final se ignora.
//
// Módulo sin dependencias del navegador: lo usan buscador.js y las pruebas en Node.

const OPERADORES = { AND: "y", Y: "y", "&&": "y", OR: "o", O: "o", "||": "o", NOT: "no", NO: "no" };
const COMILLAS = /[“”«»„‟″]/g;
const PALABRA = /[\p{L}\p{N}]+/gu;

/** Palabras de un texto tal como las separa el índice: letras y números, sin signos. */
export function palabrasDe(texto) {
  return String(texto ?? "").match(PALABRA) || [];
}

function fichas(texto) {
  const t = String(texto ?? "").replace(COMILLAS, '"');
  const salida = [];
  let i = 0;
  const alInicioDePalabra = () => i === 0 || /[\s(]/.test(t[i - 1]);
  while (i < t.length) {
    const c = t[i];
    if (/\s/.test(c)) { i++; continue; }
    if (c === '"') {
      const fin = t.indexOf('"', i + 1);
      const frase = t.slice(i + 1, fin === -1 ? t.length : fin);
      if (palabrasDe(frase).length) salida.push({ tipo: "frase", texto: frase.trim() });
      i = fin === -1 ? t.length : fin + 1;
      continue;
    }
    if (c === "(" || c === ")") { salida.push({ tipo: c }); i++; continue; }
    if (c === "-" && alInicioDePalabra() && i + 1 < t.length && !/\s/.test(t[i + 1])) {
      salida.push({ tipo: "op", op: "no" });
      i++;
      continue;
    }
    let j = i;
    while (j < t.length && !/[\s()"]/.test(t[j])) j++;
    const crudo = t.slice(i, j);
    i = j;
    if (Object.hasOwn(OPERADORES, crudo)) { salida.push({ tipo: "op", op: OPERADORES[crudo] }); continue; }
    if (crudo === "|") { salida.push({ tipo: "op", op: "o" }); continue; }
    if (!palabrasDe(crudo).length) continue; // signos sueltos
    salida.push({ tipo: "palabra", texto: crudo, prefijo: crudo.endsWith("*") });
  }
  return salida;
}

/** ¿La consulta usa algo más que palabras sueltas? Si no, basta la búsqueda corriente del índice. */
export function esAvanzada(texto) {
  return fichas(texto).some((f) => f.tipo !== "palabra" || f.prefijo);
}

/**
 * Árbol de la consulta, o null si no queda nada que buscar. Nodos:
 *   { tipo: "palabras", texto }   una o más palabras que deben aparecer todas
 *   { tipo: "frase", texto }      palabras seguidas
 *   { tipo: "y" | "o", hijos }    conjunción o disyunción
 *   { tipo: "no", hijo }          negación
 */
export function analizar(texto) {
  const lista = fichas(texto);
  let pos = 0;
  const ver = () => lista[pos];
  const esOp = (f, op) => f && f.tipo === "op" && f.op === op;

  function disyuncion() {
    const hijos = [];
    do {
      while (esOp(ver(), "o")) pos++; // «O» repetido o al principio
      const h = conjuncion();
      if (h) hijos.push(h);
    } while (esOp(ver(), "o") && ++pos);
    return reducir("o", hijos);
  }

  function conjuncion() {
    const hijos = [];
    for (let f = ver(); f && f.tipo !== ")" && !esOp(f, "o"); f = ver()) {
      if (esOp(f, "y")) { pos++; continue; }
      const h = negacion();
      if (h) hijos.push(h);
    }
    return reducir("y", juntarPalabras(hijos));
  }

  function negacion() {
    if (esOp(ver(), "no")) {
      pos++;
      const h = negacion();
      return h ? (h.tipo === "no" ? h.hijo : { tipo: "no", hijo: h }) : null;
    }
    return primario();
  }

  function primario() {
    const f = ver();
    if (!f || f.tipo === ")" || f.tipo === "op") return null; // un operador fuera de lugar
    pos++;
    if (f.tipo === "(") {
      const e = disyuncion();
      if (ver()?.tipo === ")") pos++;
      return e;
    }
    if (f.tipo === "frase") return { tipo: "frase", texto: f.texto };
    return { tipo: "palabras", texto: f.texto.replace(/\*+$/, ""), prefijo: f.prefijo };
  }

  const partes = [];
  while (pos < lista.length) {
    const antes = pos;
    const e = disyuncion();
    if (e) partes.push(e);
    if (ver()?.tipo === ")") pos++; // paréntesis de cierre sobrante
    if (pos === antes) pos++;
  }
  return reducir("y", partes);
}

// Palabras seguidas sin operador forman una sola búsqueda, que el índice ordena mejor por cercanía.
// Las que terminan en * van solas: el índice solo completa la última palabra de una búsqueda.
function juntarPalabras(hijos) {
  const salida = [];
  for (const h of hijos) {
    const previo = salida.at(-1);
    if (h.tipo === "palabras" && !h.prefijo && previo?.tipo === "palabras" && !previo.prefijo) {
      salida[salida.length - 1] = { tipo: "palabras", texto: `${previo.texto} ${h.texto}`, prefijo: false };
    } else {
      salida.push(h);
    }
  }
  return salida;
}

function reducir(tipo, hijos) {
  const planos = hijos.flatMap((h) => (h.tipo === tipo ? h.hijos : [h]));
  if (!planos.length) return null;
  return planos.length === 1 ? planos[0] : { tipo, hijos: planos };
}

/** La consulta tal como se entendió, en palabras, para mostrarla y para el registro de la búsqueda. */
export function describir(nodo, dentro = false) {
  if (!nodo) return "";
  if (nodo.tipo === "palabras") return nodo.texto + (nodo.prefijo ? "*" : "");
  if (nodo.tipo === "frase") return `"${nodo.texto}"`;
  if (nodo.tipo === "no") return `NO ${describir(nodo.hijo, true)}`;
  const texto = nodo.hijos.map((h) => describir(h, true)).join(nodo.tipo === "y" ? " Y " : " O ");
  return dentro ? `(${texto})` : texto;
}
