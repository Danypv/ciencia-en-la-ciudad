// Prueba de la búsqueda avanzada contra un índice real de Pagefind (el de la demo con datos ficticios).
//
//   node pruebas/busqueda_avanzada.mjs http://127.0.0.1:PUERTO/
//
// La lanza pruebas/test_busqueda_avanzada.py, que construye la demo y la sirve. Sale con código 1
// si algo falla.

import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { buscarAvanzada, haySeguidas, prepararFacetas } from "../sitio/booleana.js";
import { analizar } from "../sitio/consulta.js";

const base = process.argv[2];
if (!base) throw new Error("Falta la dirección de la demo");

// Node no importa módulos por http: se baja pagefind.js a una carpeta temporal.
const carpeta = mkdtempSync(join(tmpdir(), "pagefind-"));
writeFileSync(join(carpeta, "pagefind.mjs"), await (await fetch(`${base}pagefind/pagefind.js`)).text());
const pagefind = await import(pathToFileURL(join(carpeta, "pagefind.mjs")).href);
await pagefind.options({ basePath: `${base}pagefind/` });
await pagefind.init();
const facetas = prepararFacetas(await (await fetch(`${base}datos/facetas.json`)).json());

async function titulos(consulta, opciones = {}) {
  const b = await buscarAvanzada(pagefind, analizar(consulta), { facetas, ...opciones });
  const datos = await Promise.all(b.results.map((r) => r.data()));
  return { b, titulos: datos.map((d) => d.meta.title.replace("[Prueba] ", "")), datos };
}

const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);
const empiezan = (lista) => lista.map((t) => t.split(" ").slice(0, 3).join(" ")).sort();

caso("frase: palabras seguidas", async () => {
  assert.deepEqual(empiezan((await titulos('"calidad del aire"')).titulos),
    ["Calidad del aire", "Material particulado PM2.5"]);
  // «calidad» y «salud» están en el mismo título, pero no seguidas
  assert.deepEqual((await titulos('"calidad salud"')).titulos, []);
  assert.equal((await titulos("calidad salud")).titulos.length, 1);
});

caso("O, NO y el signo menos", async () => {
  assert.deepEqual(empiezan((await titulos("movilidad O ruido")).titulos),
    ["Contaminación acústica en", "Movilidad cotidiana y"]);
  assert.deepEqual(empiezan((await titulos("calidad NO aire")).titulos), ["Calidad del agua"]);
  assert.deepEqual(empiezan((await titulos("calidad -aire")).titulos), ["Calidad del agua"]);
});

caso("paréntesis y truncamiento", async () => {
  assert.deepEqual(empiezan((await titulos("(huertas O bibliotecas) Y urbanas")).titulos), ["Huertas urbanas y"]);
  assert.deepEqual(empiezan((await titulos("bibliotec*")).titulos), ["Bibliotecas públicas como"]);
});

caso("en inglés", async () => {
  assert.deepEqual(empiezan((await titulos('"air quality"')).titulos), ["Calidad del aire"]);
  assert.deepEqual(empiezan((await titulos('"water quality" OR "heat islands"')).titulos),
    ["Calidad del agua", "Islas de calor"]);
});

caso("solo negación: todo el índice menos lo excluido", async () => {
  const todos = (await pagefind.search(null)).results.length;
  const conCalidad = (await pagefind.search("calidad")).results.length;
  assert.equal((await titulos("NO calidad")).titulos.length, todos - conCalidad);
});

caso("respeta los filtros del formulario", async () => {
  const { titulos: t } = await titulos("NO calidad", { filtros: { anio: { any: ["2019"] } } });
  assert.deepEqual(empiezan(t), ["Bibliotecas públicas como"]);
});

caso("orden por fecha con las facetas", async () => {
  const { datos } = await titulos("urbanas O calidad O salud", { orden: "recientes" });
  const fechas = datos.map((d) => d.meta.fecha);
  assert.ok(fechas.length > 3);
  assert.deepEqual(fechas, [...fechas].sort().reverse());
  const antiguas = (await titulos("urbanas O calidad O salud", { orden: "antiguas" })).datos.map((d) => d.meta.fecha);
  assert.deepEqual(antiguas, [...antiguas].sort());
});

caso("orden por fecha sin facetas (índice anterior a la 0.6)", async () => {
  const b = await buscarAvanzada(pagefind, analizar("urbanas O calidad"), { orden: "recientes" });
  const fechas = (await Promise.all(b.results.map((r) => r.data()))).map((d) => d.meta.fecha);
  assert.deepEqual(fechas, [...fechas].sort().reverse());
});

caso("panorama: conteos de los resultados combinados", async () => {
  const { b, datos } = await titulos("movilidad O calidad");
  const total = Object.values(b.filters.anio).reduce((s, n) => s + n, 0);
  assert.equal(total, datos.length);
  for (const d of datos) assert.ok(b.filters.anio[d.meta.anio] >= 1);
  const porInstitucion = {};
  for (const d of datos) porInstitucion[d.meta.institucion] = (porInstitucion[d.meta.institucion] || 0) + 1;
  assert.deepEqual(b.filters.institucion, porInstitucion);
});

caso("indexación: filtro «Scopus cuando se publicó» y conteos", async () => {
  // Listas de juguete (pruebas/indexacion_simulada.py): Scopus en 2015 y de 2019 a 2025; Publindex B.
  const { b, datos } = await titulos("urbanas O calidad O salud", { filtros: { indexacion: "Scopus cuando se publicó" } });
  assert.ok(datos.length > 0);
  for (const d of datos) {
    assert.ok(Number(d.meta.anio) >= 2019, d.meta.anio);
    assert.equal(d.meta.scopus_al_publicarse, "sí");
  }
  assert.equal(b.filters.indexacion["Scopus cuando se publicó"], datos.length);
  assert.equal(b.filters.indexacion["Publindex B"], datos.length);
  const todos = await titulos("urbanas O calidad O salud");
  const anteriores = todos.datos.filter((d) => Number(d.meta.anio) < 2019).length;
  assert.ok(anteriores > 0);
  assert.equal(todos.b.filters.indexacion["Scopus (hoy)"], todos.datos.length);
  assert.equal(todos.b.filters.indexacion["Scopus cuando se publicó"], todos.datos.length - anteriores);
});

caso("filtros con facetas (sin Pagefind) = filtros de Pagefind", async () => {
  // La página filtra en el navegador con las facetas; debe dar lo mismo que pedírselo a Pagefind.
  const consulta = "urbanas O calidad O salud";
  for (const elegidos of [{ institucion: "Universidad de Prueba" }, { anio: { any: ["2019", "2020", "2021"] } },
    { indexacion: "Scopus cuando se publicó" }]) {
    const conPagefind = await titulos(consulta, { filtros: elegidos });
    const conFacetas = await titulos(consulta, { seleccion: elegidos });
    assert.deepEqual([...conFacetas.titulos].sort(), [...conPagefind.titulos].sort(), JSON.stringify(elegidos));
    assert.deepEqual(conFacetas.b.filters.anio, conPagefind.b.filters.anio);
  }
  // Sin palabras: todos los registros que cumplen los filtros, ordenados por fecha.
  const todos = await buscarAvanzada(pagefind, { tipo: "todo" }, { facetas, seleccion: { anio: { any: ["2019"] } }, orden: "recientes" });
  const pf = await pagefind.search(null, { filters: { anio: { any: ["2019"] } } });
  assert.equal(todos.results.length, pf.results.length);
  assert.ok(todos.results.length > 0);
});

caso("racha de posiciones", async () => {
  assert.equal(haySeguidas([3, 9, 4, 20], 2), true);
  assert.equal(haySeguidas([3, 5, 7], 2), false);
  assert.equal(haySeguidas([1, 2, 4, 5, 6], 3), true);
  assert.equal(haySeguidas([7], 1), true);
});

let fallas = 0;
for (const [nombre, fn] of casos) {
  try {
    await fn();
    console.log(`ok   ${nombre}`);
  } catch (error) {
    fallas++;
    console.log(`FALLA ${nombre}\n${error.message}`);
  }
}
console.log(`${casos.length - fallas} de ${casos.length} pruebas de búsqueda avanzada pasaron`);
process.exit(fallas ? 1 : 0);
