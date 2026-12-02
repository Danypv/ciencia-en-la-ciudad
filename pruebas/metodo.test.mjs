import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

test('la tabla se actualiza aunque se hayan retirado cita, contacto y versión', async () => {
  let filas = [];
  const tabla = {hidden: true, tBodies: [{replaceChildren: (...items) => {filas = items;}}]};
  const nodos = {'tabla-revistas': tabla, cifras: {}, 'revistas-resumen': {}};
  const resumen = {publicaciones: 1, revistas: 1, instituciones: 1, actualizado: '2026-12-02', sitio: 'https://somosdemas.com/lab/ciencia-en-la-ciudad/', contacto: 'cienciaenlaciudad@somosdemas.com'};
  const revistas = [{revista: 'Revista', institucion: 'Institución', registros: 1}];
  const contexto = {Intl, Date, Set, document: {
    getElementById: id => nodos[id] || null,
    createElement: () => ({append() {}}),
  }, fetch: async ruta => ({ok: true, json: async () => ruta.includes('resumen') ? resumen : revistas})};
  vm.runInNewContext(readFileSync(new URL('../sitio/metodo.js', import.meta.url), 'utf8'), contexto);
  await new Promise(resolve => setTimeout(resolve, 10));
  assert.equal(filas.length, 1);
  assert.equal(tabla.hidden, false);
  assert.match(nodos['revistas-resumen'].textContent, /1 revistas/);
});
