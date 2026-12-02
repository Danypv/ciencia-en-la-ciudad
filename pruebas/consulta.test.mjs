// Pruebas de la lectura de consultas booleanas (sitio/consulta.js).
// Se ejecutan con: node --test pruebas/

import assert from "node:assert/strict";
import { test } from "node:test";

import { analizar, describir, esAvanzada, palabrasDe } from "../sitio/consulta.js";

const leer = (q) => describir(analizar(q));

test("palabras sueltas: búsqueda corriente", () => {
  assert.equal(esAvanzada("calidad del aire"), false);
  assert.equal(esAvanzada("socio-económico"), false); // el guion dentro de una palabra no es «menos»
  assert.equal(esAvanzada("violencia no letal"), false); // «no» en minúsculas es una palabra
  assert.equal(esAvanzada("movilidad y transporte o metro"), false);
  assert.deepEqual(analizar("calidad del aire"), { tipo: "palabras", texto: "calidad del aire", prefijo: false });
});

test("operadores en español y en inglés", () => {
  assert.equal(esAvanzada("movilidad O transporte"), true);
  assert.equal(leer("movilidad O transporte"), "movilidad O transporte");
  assert.equal(leer("movilidad OR transporte"), "movilidad O transporte");
  // Y explícito o implícito es lo mismo: las palabras van juntas en una sola búsqueda.
  assert.equal(leer("salud Y pandemia"), "salud pandemia");
  assert.equal(leer("salud AND pandemia"), "salud pandemia");
  assert.equal(leer("salud NOT mental"), "salud Y NO mental");
  assert.equal(leer("salud NO mental"), "salud Y NO mental");
  assert.equal(leer("salud -mental"), "salud Y NO mental");
  assert.equal(leer("salud -\"salud mental\""), 'salud Y NO "salud mental"');
});

test("Y pesa más que O, y los paréntesis agrupan", () => {
  assert.equal(leer("calidad aire O ruido"), "calidad aire O ruido");
  assert.deepEqual(analizar("calidad aire O ruido"), {
    tipo: "o", hijos: [{ tipo: "palabras", texto: "calidad aire", prefijo: false },
      { tipo: "palabras", texto: "ruido", prefijo: false }],
  });
  assert.equal(leer("(movilidad O transporte) Y ladera NO Bogotá"), "(movilidad O transporte) Y ladera Y NO Bogotá");
  assert.equal(leer("((a O b) (c O d))"), "(a O b) Y (c O d)");
});

test("frases entre comillas, también tipográficas", () => {
  assert.deepEqual(analizar('"calidad del aire"'), { tipo: "frase", texto: "calidad del aire" });
  assert.equal(leer("“salud mental” O «bienestar psicológico»"), '"salud mental" O "bienestar psicológico"');
  assert.equal(leer('"comillas sin cerrar'), '"comillas sin cerrar"');
});

test("truncamiento con asterisco: la palabra va sola", () => {
  assert.equal(esAvanzada("educa*"), true);
  assert.deepEqual(analizar("educa* superior"), {
    tipo: "y", hijos: [{ tipo: "palabras", texto: "educa", prefijo: true },
      { tipo: "palabras", texto: "superior", prefijo: false }],
  });
  assert.equal(leer("educa* superior"), "educa* Y superior");
});

test("lectura tolerante de consultas mal formadas", () => {
  assert.equal(leer("O salud"), "salud");
  assert.equal(leer("salud O"), "salud");
  assert.equal(leer("salud NOT"), "salud");
  assert.equal(leer("(salud O pandemia"), "salud O pandemia");
  assert.equal(leer("salud) O pandemia"), "salud Y pandemia"); // el paréntesis sobrante parte la consulta
  assert.equal(leer("NO NO salud"), "salud");
  assert.equal(analizar("  "), null);
  assert.equal(analizar("( )"), null);
  assert.equal(analizar('""'), null);
  assert.equal(leer("NO mental"), "NO mental");
});

test("palabras como las separa el índice", () => {
  assert.deepEqual(palabrasDe("Calidad del aire, en 2024: ¡bien!"), ["Calidad", "del", "aire", "en", "2024", "bien"]);
  assert.deepEqual(palabrasDe("socio-económico"), ["socio", "económico"]);
});
