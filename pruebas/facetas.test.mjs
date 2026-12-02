// Pruebas del filtrado y los conteos con facetas en el navegador (sitio/booleana.js).
// Se ejecutan con: node --test

import assert from "node:assert/strict";
import { test } from "node:test";

import { contar, cumple, prepararFacetas } from "../sitio/booleana.js";

const crudo = {
  ids: ["a", "b", "c"],
  fecha: [20240105, 20190301, 0],
  citas: [3, -1, 10],
  anio: [0, 1, -1],
  institucion: [0, 1, 0],
  revista: [0, 1, 2],
  area: [-1, 0, 1],
  subarea: [-1, -1, 0],
  procedencia: [[0, 1], [], [1]],
  indexacion: [[0, 1], [2], []],
  cobertura: [0, 1, 0],
  valores: {
    anio: ["2024", "2019"], institucion: ["Universidad A", "Universidad B"], revista: ["Uno", "Dos", "Tres"],
    area: ["Ciencias sociales", "Artes y humanidades"], subarea: ["Filosofía"], procedencia: ["Medellín", "Otro país"],
    indexacion: ["Scopus (hoy)", "Scopus Q3", "Publindex (hoy)"], cobertura: ["Con datos", "Sin datos"],
  },
};
const facetas = prepararFacetas(crudo);

test("las facetas traen la revista y el resto de campos por id", () => {
  assert.deepEqual(facetas.get("b"), {
    fecha: 20190301, citas: -1, anio: "2019", institucion: "Universidad B", revista: "Dos", area: "Ciencias sociales",
    subarea: "", procedencia: [], indexacion: ["Publindex (hoy)"], cobertura: "Sin datos",
  });
  assert.equal(facetas.get("c").anio, "");
});

test("cumple: un valor, varios valores posibles y campos con varios valores", () => {
  const a = facetas.get("a");
  assert.ok(cumple(a, {}));
  assert.ok(cumple(a, { institucion: "Universidad A" }));
  assert.ok(!cumple(a, { institucion: "Universidad B" }));
  assert.ok(cumple(a, { anio: { any: ["2023", "2024"] } }));
  assert.ok(!cumple(facetas.get("c"), { anio: { any: ["2023", "2024"] } })); // sin año no pasa un filtro de años
  assert.ok(cumple(a, { indexacion: "Scopus Q3", procedencia: "Otro país" }));
  assert.ok(!cumple(a, { indexacion: "Publindex (hoy)" }));
  assert.ok(!cumple(undefined, {}));
  // Área y subárea juntas: Artes y humanidades › Filosofía
  assert.ok(cumple(facetas.get("c"), { area: "Artes y humanidades", subarea: "Filosofía" }));
  assert.ok(!cumple(facetas.get("b"), { area: "Artes y humanidades", subarea: "Filosofía" }));
});

test("contar: los mismos conteos que daría Pagefind, también por revista", () => {
  const c = contar(facetas.values());
  assert.deepEqual(c.revista, { Uno: 1, Dos: 1, Tres: 1 });
  assert.deepEqual(c.subarea, { Filosofía: 1 });
  assert.deepEqual(c.area, { "Ciencias sociales": 1, "Artes y humanidades": 1 });
  assert.deepEqual(c.institucion, { "Universidad A": 2, "Universidad B": 1 });
  assert.deepEqual(c.indexacion, { "Scopus (hoy)": 1, "Scopus Q3": 1, "Publindex (hoy)": 1 });
  assert.deepEqual(c.anio, { 2024: 1, 2019: 1 });
});
