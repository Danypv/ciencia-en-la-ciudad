// Pruebas de las citas y exportaciones (sitio/citas.js) con el motor citeproc-js.
// Se ejecutan con:  node --test   (desde la carpeta del proyecto)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { aCSL, autores, bibtex, coins, cslJSON, ESTILOS, ris } from "../sitio/citas.js";

const require = createRequire(import.meta.url);
const CSL = require("../sitio/vendor/citeproc/citeproc.js");
const carpetaCSL = new URL("../sitio/vendor/csl/", import.meta.url);
const leer = (nombre) => readFileSync(new URL(nombre, carpetaCSL), "utf8");

// Datos inventados, con la forma que tienen los metadatos del índice.
const META = {
  title: "Calidad del aire y salud respiratoria", titulo_cita: "Calidad del aire y salud respiratoria",
  autores: "Ficticia Restrepo, Ana María; Inventado Gómez, Luis; Centro de Estudios de Prueba",
  revista: "Revista de Prueba", anio: "2024", fecha: "2024-05-30", volumen: "42", numero: "2",
  paginas: "15-30", issn: "1234-5679", doi: "10.99999/prueba.42", enlace: "https://revistas.prueba.co/a/42",
  idioma: "es", resumen: "Un resumen con 50 % & {llaves}.", palabras: "aire; salud", institucion: "Universidad de Prueba",
};
const ITEM = aCSL(META, "r1");

function referencia(estilo, idioma, items = [ITEM]) {
  const porId = Object.fromEntries(items.map((i) => [i.id, i]));
  const motor = new CSL.Engine({
    retrieveLocale: (l) => leer(`locales-${l === "es-ES" ? "es-ES" : "en-US"}.xml`),
    retrieveItem: (id) => porId[id],
  }, leer(`${estilo}.csl`), idioma, true);
  motor.updateItems(items.map((i) => i.id));
  motor.setOutputFormat("text");
  return motor.makeBibliography()[1].map((t) => t.trim());
}

test("los autores se separan en apellido y nombre; las entidades quedan enteras", () => {
  assert.deepEqual(autores("Pérez Valencia, Ana; Centro de Prueba"),
    [{ family: "Pérez Valencia", given: "Ana" }, { literal: "Centro de Prueba" }]);
});

test("el registro CSL-JSON lleva todo lo necesario para citar", () => {
  assert.equal(ITEM.type, "article-journal");
  assert.deepEqual(ITEM.issued, { "date-parts": [[2024, 5, 30]] });
  assert.equal(ITEM.volume, "42");
  assert.equal(ITEM.issue, "2");
  assert.equal(ITEM.page, "15-30");
  assert.equal(ITEM.DOI, "10.99999/prueba.42");
  assert.ok(!("x-institucion" in JSON.parse(cslJSON([ITEM]))[0]), "el campo interno no se exporta");
});

test("APA 7 en español", () => {
  const [r] = referencia("apa", "es-ES");
  assert.match(r, /^Ficticia Restrepo, A\. M\., Inventado Gómez, L\., & Centro de Estudios de Prueba\. \(2024\)\./);
  assert.match(r, /Revista de Prueba, 42\(2\), 15-30\. https:\/\/doi\.org\/10\.99999\/prueba\.42$/);
});

test("APA en español: «y» sin coma antes del último autor", () => {
  const tres = aCSL({ ...META, autores: "Ficticia Restrepo, Ana María; Inventado Gómez, Luis; Prueba Vélez, Carla" }, "r4");
  assert.match(referencia("apa-es", "es-ES", [tres])[0],
    /^Ficticia Restrepo, A\. M\., Inventado Gómez, L\. y Prueba Vélez, C\. \(2024\)\./);
  const dos = aCSL({ ...META, autores: "Ficticia Restrepo, Ana María; Inventado Gómez, Luis" }, "r3");
  assert.match(referencia("apa-es", "es-ES", [dos])[0], /^Ficticia Restrepo, A\. M\. y Inventado Gómez, L\. \(2024\)/);
  assert.ok(!referencia("apa-es", "es-ES")[0].includes("&"));
});

test("todos los estilos producen una referencia con DOI", () => {
  for (const { id } of ESTILOS) {
    for (const idioma of ["es-ES", "en-US"]) {
      const [r] = referencia(id, idioma);
      assert.match(r, /10\.99999\/prueba\.42/, `${id} ${idioma}`);
      assert.match(r, /2024/, `${id} ${idioma}`);
    }
  }
});

test("APA ordena la bibliografía por autor; Vancouver por orden de aparición", () => {
  const otro = aCSL({ ...META, autores: "Alfa, Beatriz", titulo_cita: "Otro" }, "r2");
  assert.match(referencia("apa", "es-ES", [ITEM, otro])[0], /^Alfa/);
  assert.match(referencia("vancouver-nlm", "es-ES", [ITEM, otro])[0], /^1\. Ficticia Restrepo/);
});

test("BibTeX: clave legible, páginas con doble guion y caracteres especiales escapados", () => {
  const b = bibtex([ITEM, ITEM]);
  assert.match(b, /@article\{ficticia2024calidad,/);
  assert.match(b, /@article\{ficticia2024calidadb,/);
  assert.match(b, /pages = \{15--30\}/);
  assert.match(b, /author = \{Ficticia Restrepo, Ana María and Inventado Gómez, Luis and \{Centro de Estudios de Prueba\}\}/);
  assert.match(b, /abstract = \{Un resumen con 50 \\% \\& \\\{llaves\\\}\.\}/);
});

test("RIS con página inicial y final, revista en T2 y cierre ER", () => {
  const r = ris([ITEM]);
  for (const linea of ["TY  - JOUR", "T2  - Revista de Prueba", "SP  - 15", "EP  - 30", "VL  - 42", "IS  - 2",
    "DA  - 2024/05/30/", "DO  - 10.99999/prueba.42", "AU  - Ficticia Restrepo, Ana María", "ER  - "]) {
    assert.ok(r.includes(linea), linea);
  }
});

test("COinS para el conector de Zotero", () => {
  const c = coins(ITEM);
  assert.match(c, /^<span class="Z3988" title="ctx_ver=Z39\.88-2004/);
  assert.match(c, /rft_id=info%3Adoi%2F10\.99999%2Fprueba\.42/);
  assert.ok(!c.includes('" onload'), "el título va escapado");
});

test("los datos de OpenAlex van al registro interno pero no al CSL-JSON descargado", () => {
  const item = aCSL({ ...META, area: "Ciencias ambientales", citas: "12", retractado: "sí",
    openalex: "https://openalex.org/W9000000001" }, "r2");
  assert.equal(item["x-area"], "Ciencias ambientales");
  assert.equal(item["x-citas"], "12");
  const exportado = JSON.parse(cslJSON([item]))[0];
  assert.deepEqual(Object.keys(exportado).filter((k) => k.startsWith("x-")), []);
  assert.equal(exportado.DOI, "10.99999/prueba.42");
});
