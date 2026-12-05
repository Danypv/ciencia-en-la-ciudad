// Buscador de «La ciencia en la ciudad».
// Usa el índice estático de Pagefind (carpeta pagefind/), que el navegador descarga por partes.
// Todo el texto que viene de los portales se escapa antes de mostrarse.

import { buscarAvanzada, contar, prepararFacetas } from "./booleana.js";
import { ESTILOS, IDIOMAS, aCSL, bibtex, coins, copiar, cslJSON, referencias, ris } from "./citas.js";
import { analizar, describir, esAvanzada } from "./consulta.js";
import * as seleccion from "./seleccion.js";

const POR_PAGINA = 20;
const MAX_EXPORTAR = 2000;
const CLAVE_PREFERENCIAS = "ciencia-en-la-ciudad:preferencias:v1";

const $ = (id) => document.getElementById(id);
// Campos de la dirección de la página ↔ selectores del formulario.
const CAMPOS = [["institucion", "f-institucion"], ["revista", "f-revista"], ["area", "f-area"],
  ["subarea", "f-subarea"], ["procedencia", "f-procedencia"], ["indexacion", "f-indexacion"], ["desde", "f-desde"], ["hasta", "f-hasta"]];
// Valores del filtro «Indexación», en el orden en que se ofrecen (los escribe cosechador/indexacion.py).
const ORDEN_INDEXACION = ["Scopus (hoy)", "Scopus cuando se publicó", "Scopus Q1", "Scopus Q2", "Scopus Q3",
  "Scopus Q4", "Publindex (hoy)", "Publindex A1", "Publindex A2", "Publindex B", "Publindex C",
  "Publindex Reconocida", "Sin Publindex ni Scopus"];
// Orden con el que abre la página (el que viene marcado en index.html). No se escribe en la dirección.
const ORDEN_POR_DEFECTO = "recientes";
const estado = { busqueda: null, mostrados: 0, consulta: "", filtros: {}, orden: ORDEN_POR_DEFECTO, turno: 0 };
const registros = new Map(); // id → registro CSL-JSON de cada resultado mostrado
let pagefind;
let resumen = {};
// Promesa de datos/facetas.json: año, institución, revista, área, indexación y fecha de cada registro.
// Con ella la página filtra, ordena y cuenta sin pedírselo a Pagefind, que con el índice completo
// tarda segundos en contar cada búsqueda. Si falta (índices antiguos), se usa Pagefind como antes.
let facetas;
let subareasPresentes = {}; // subárea → registros, para no ofrecer subáreas sin artículos
// Valor del filtro de cobertura para los registros con datos de OpenAlex (construir_indice.COBERTURA_SI).
const COBERTURA_SI = "Con datos de OpenAlex";

// ------------------------------------------------------------------ utilidades

function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// El extracto de Pagefind marca las coincidencias con <mark>: se escapa todo y se devuelven solo esas marcas.
function extractoSeguro(html) {
  return escapar(html).replace(/&lt;(\/?)mark&gt;/g, "<$1mark>");
}

function enlaceSeguro(url) {
  return /^https?:\/\//i.test(url || "") ? url : "";
}

function autoresCortos(texto, max = 6) {
  const lista = (texto || "").split("; ").filter(Boolean);
  return lista.length <= max ? lista.join("; ") : `${lista.slice(0, max).join("; ")} y ${lista.length - max} más`;
}

const numero = (n) => new Intl.NumberFormat("es-CO").format(n);
const hoy = () => new Date().toISOString().slice(0, 10);

function descargar(nombre, contenido, tipo) {
  const blob = new Blob([contenido], { type: tipo });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: nombre });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function preferencias() {
  const porDefecto = { estilo: "apa-es", idioma: "es-ES", vista: "es" };
  try {
    return { ...porDefecto, ...JSON.parse(localStorage.getItem(CLAVE_PREFERENCIAS)) };
  } catch {
    return porDefecto;
  }
}

function guardarPreferencias(cambios) {
  try {
    localStorage.setItem(CLAVE_PREFERENCIAS, JSON.stringify({ ...preferencias(), ...cambios }));
  } catch { /* sin almacenamiento: se usa la opción por defecto */ }
}

function opcionesSelector(lista, elegido) {
  return lista.map((o) => `<option value="${o.id}"${o.id === elegido ? " selected" : ""}>${escapar(o.nombre)}</option>`).join("");
}

// ------------------------------------------------------------------ arranque

async function iniciar() {
  try {
    resumen = await (await fetch("datos/resumen.json")).json();
    $("cifras").textContent =
      `${numero(resumen.publicaciones)} publicaciones de ${numero(resumen.revistas)} revistas ` +
      `de ${numero(resumen.instituciones)} instituciones · actualizado el ${resumen.actualizado}`;
    mostrarComoCitar();
  } catch {
    $("cifras").textContent = "";
  }

  const tabla = cargarFacetas(); // se descarga mientras arranca Pagefind
  pagefind = await import("./pagefind/pagefind.js");
  await pagefind.options({ excerptLength: 40 });
  // Ojo: no llamar a pagefind.filters() si hay facetas. Una vez cargados sus filtros, Pagefind cuenta
  // todos los valores en cada búsqueda y la vuelve de 10 a 20 veces más lenta.
  const filas = await tabla;
  const filtros = filas ? contar(filas.values()) : await pagefind.filters();
  llenarSelector($("f-institucion"), Object.keys(filtros.institucion || {}).sort((a, b) => a.localeCompare(b, "es")));
  llenarSelector($("f-revista"), Object.keys(filtros.revista || {}).sort((a, b) => a.localeCompare(b, "es")));
  // Filtros que dependen de OpenAlex: solo aparecen si el índice se construyó con esos datos.
  for (const [campo, id] of [["area", "f-area"], ["procedencia", "f-procedencia"]]) {
    const valores = Object.keys(filtros[campo] || {});
    if (!valores.length) continue;
    llenarSelector($(id), valores.sort((a, b) => a.localeCompare(b, "es")));
    $(id).closest("label").hidden = false;
  }
  if (filtros.cobertura?.[COBERTURA_SI]) $("orden").append(new Option("Más citadas (según OpenAlex)", "citas"));
  subareasPresentes = filtros.subarea || {};
  // Indexación: solo si el índice se construyó con las listas de Publindex y SCImago.
  const indexacion = ORDEN_INDEXACION.filter((v) => filtros.indexacion?.[v]);
  if (indexacion.length) {
    llenarSelector($("f-indexacion"), indexacion);
    $("f-indexacion").closest("label").hidden = false;
  }
  const anios = Object.keys(filtros.anio || {}).sort();
  llenarSelector($("f-desde"), anios);
  llenarSelector($("f-hasta"), [...anios].reverse());

  // La búsqueda queda en la dirección de la página, para poder compartirla o repetirla.
  const params = new URLSearchParams(location.search);
  $("q").value = params.get("q") || "";
  for (const [campo, id] of [...CAMPOS, ["orden", "orden"]]) {
    if (params.get(campo)) $(id).value = params.get(campo);
  }
  actualizarSubareas(params.get("subarea") || "");
  // Al cambiar el área, la subárea ofrece solo las de esa área (antes de buscar: ver el bucle de abajo).
  $("f-area").addEventListener("change", () => actualizarSubareas());

  $("vista").value = preferencias().vista;
  $("vista").addEventListener("change", () => {
    guardarPreferencias({ vista: $("vista").value });
    if (estado.busqueda) volverAPintar();
  });

  $("formulario").addEventListener("submit", (e) => { e.preventDefault(); buscar(); });
  $("q").addEventListener("input", () => buscar(true));
  for (const id of [...CAMPOS.map(([, id]) => id), "orden"]) {
    $(id).addEventListener("change", () => buscar());
  }
  $("mas").addEventListener("click", mostrarMas);
  document.querySelectorAll("[data-exportar]").forEach((b) =>
    b.addEventListener("click", () => exportarResultados(b.dataset.exportar)));
  $("resultados").addEventListener("click", accionEnResultado);
  $("resultados").addEventListener("change", cambioEnResultado);
  iniciarSeleccion();

  if ($("q").value || params.toString()) buscar();
}

function llenarSelector(select, valores) {
  for (const v of valores) select.append(new Option(v, v));
}

/**
 * La subárea depende del área: al elegir «Artes y humanidades» aparecen Filosofía, Teología,
 * Historia… (config/subareas.toml, en el orden de resumen.json). Sin área con subáreas, se oculta.
 */
function actualizarSubareas(elegida = $("f-subarea").value) {
  const select = $("f-subarea");
  const lista = ((resumen.subareas || {})[$("f-area").value] || []).filter((s) => subareasPresentes[s]);
  select.replaceChildren(new Option("Todas", ""));
  llenarSelector(select, lista);
  select.value = lista.includes(elegida) ? elegida : "";
  select.closest("label").hidden = !lista.length;
}

function mostrarComoCitar() {
  if (!resumen.sitio) return;
  const anio = (resumen.actualizado || "").slice(0, 4);
  const autor = resumen.responsable ? `${resumen.responsable.replace(/\.$/, "")}. ` : "";
  $("cita-buscador").textContent =
    `${autor}(${anio}). ${resumen.nombre}: publicaciones de las revistas académicas de Medellín y sus alrededores ` +
    `[Base de datos]. Consultado el ${new Date().toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" })}. ${resumen.sitio}`;
  $("como-citar").hidden = false;
}

// ------------------------------------------------------------------ búsqueda

function leerFiltros() {
  const filtros = {};
  if ($("f-institucion").value) filtros.institucion = $("f-institucion").value;
  if ($("f-revista").value) filtros.revista = $("f-revista").value;
  if ($("f-area").value) filtros.area = $("f-area").value;
  if ($("f-area").value && $("f-subarea").value) filtros.subarea = $("f-subarea").value;
  if ($("f-procedencia").value) filtros.procedencia = $("f-procedencia").value;
  if ($("f-indexacion").value) filtros.indexacion = $("f-indexacion").value;
  const desde = $("f-desde").value, hasta = $("f-hasta").value;
  if (desde || hasta) {
    const todos = [...$("f-desde").options].map((o) => o.value).filter(Boolean);
    filtros.anio = { any: todos.filter((a) => (!desde || a >= desde) && (!hasta || a <= hasta)) };
  }
  return filtros;
}

async function buscar(conPausa = false) {
  const consulta = $("q").value.trim();
  const filtros = leerFiltros();
  const orden = $("orden").value;
  const opciones = { filters: filtros };
  // Por fecha de publicación (año, mes y día); los registros sin fecha quedan al final en ambos sentidos.
  if (orden === "recientes") opciones.sort = { reciente: "desc" };
  if (orden === "antiguas") opciones.sort = { antigua: "asc" };
  if (orden === "citas") opciones.sort = { citas: "desc" };

  guardarEnDireccion(consulta, orden);

  if (!consulta && !Object.keys(filtros).length) {
    $("panorama").hidden = true;
    $("resultados").replaceChildren();
    $("mas").hidden = true;
    return;
  }

  // Cada búsqueda lleva un turno: si mientras espera empieza otra, su resultado ya no se muestra.
  const turno = ++estado.turno;
  const tabla = await cargarFacetas();
  let busqueda;
  if (tabla || esAvanzada(consulta)) {
    // Pagefind solo busca las palabras; filtros, orden y conteos salen de las facetas (booleana.js).
    // Con operadores, comillas o paréntesis se combinan varias búsquedas.
    if (conPausa) await new Promise((listo) => setTimeout(listo, 300));
    if (turno !== estado.turno) return;
    const avanzada = esAvanzada(consulta);
    const arbol = avanzada ? analizar(consulta) : consulta ? { tipo: "palabras", texto: consulta } : { tipo: "todo" };
    busqueda = await buscarAvanzada(pagefind, arbol, tabla
      ? { seleccion: filtros, orden, facetas: tabla }
      : { filtros, orden, facetas: tabla });
    busqueda.avanzada = avanzada;
    if (avanzada) busqueda.interpretacion = describir(arbol);
  } else {
    const termino = consulta || null; // sin texto, se listan todos los registros de los filtros elegidos
    busqueda = conPausa
      ? await pagefind.debouncedSearch(termino, opciones, 300)
      : await pagefind.search(termino, opciones);
  }
  if (busqueda === null || turno !== estado.turno) return; // la superó una búsqueda más reciente

  Object.assign(estado, { busqueda, mostrados: 0, consulta, filtros, orden, fechaConsulta: new Date().toISOString(), direccionConsulta: location.href });
  $("resultados").replaceChildren();
  mostrarPanorama(busqueda);
  await mostrarMas();
}

function cargarFacetas() {
  facetas ??= fetch("datos/facetas.json")
    .then((r) => (r.ok ? r.json() : null))
    .then(prepararFacetas)
    .catch(() => null);
  return facetas;
}

async function volverAPintar() {
  const cuantos = estado.mostrados;
  estado.mostrados = 0;
  $("resultados").replaceChildren();
  while (estado.mostrados < cuantos && estado.mostrados < estado.busqueda.results.length) await mostrarMas();
}

function guardarEnDireccion(consulta, orden) {
  const p = new URLSearchParams();
  if (consulta) p.set("q", consulta);
  for (const [campo, id] of CAMPOS) {
    if ($(id).value) p.set(campo, $(id).value);
  }
  if (orden !== ORDEN_POR_DEFECTO) p.set("orden", orden);
  history.replaceState(null, "", p.toString() ? `?${p}` : location.pathname);
  estado.direccionConsulta = location.href;
}

function mostrarPanorama(busqueda) {
  const total = busqueda.results.length;
  $("panorama").hidden = false;
  $("total").textContent = total === 1 ? "1 publicación" : `${numero(total)} publicaciones`;
  $("interpretacion").hidden = !busqueda.avanzada;
  if (busqueda.avanzada) $("interpretacion").textContent = `Búsqueda avanzada: ${busqueda.interpretacion}`;

  // Publicaciones por año, con los conteos del propio índice para esta búsqueda.
  // Los años sin publicaciones dentro del rango se muestran en cero, para no juntar años lejanos.
  const conteos = Object.fromEntries(Object.entries(busqueda.filters?.anio || {}).filter(([, n]) => n > 0));
  const anios = Object.keys(conteos).map(Number).sort((a, b) => a - b);
  const porAnio = [];
  for (let a = anios[0]; anios.length && a <= anios.at(-1); a++) porAnio.push([String(a), conteos[a] || 0]);
  const maximo = Math.max(1, ...porAnio.map(([, n]) => n));
  const barras = $("por-anio");
  barras.replaceChildren(...porAnio.map(([anio, n]) => {
    const b = document.createElement("div");
    b.className = n ? "barra" : "barra cero";
    b.style.height = `${(n / maximo) * 100}%`;
    b.title = `${anio}: ${n}`;
    b.setAttribute("aria-label", `${anio}: ${n} publicaciones`);
    return b;
  }));
  if (barras.nextElementSibling?.classList.contains("barras-ejes")) barras.nextElementSibling.remove();
  if (porAnio.length) {
    const e = document.createElement("div");
    e.className = "barras-ejes";
    e.innerHTML = `<span>${escapar(porAnio[0][0])}</span><span>${escapar(porAnio.at(-1)[0])}</span>`;
    barras.after(e);
  }

  listaConteo($("por-institucion"), busqueda.filters?.institucion);

  // Área (de OpenAlex o, sin OpenAlex, de la revista), subárea y procedencia de los autores (OpenAlex).
  const conDatos = busqueda.filters?.cobertura?.[COBERTURA_SI] || 0;
  const sumar = (conteos) => Object.values(conteos || {}).reduce((s, n) => s + n, 0);
  const conArea = sumar(busqueda.filters?.area);
  const conSubarea = sumar(busqueda.filters?.subarea);
  const deTotal = (n) => `${numero(n)} de ${numero(total)} ${total === 1 ? "resultado" : "resultados"}`;
  $("graficas-openalex").hidden = !conArea && !conDatos;
  $("figura-area").hidden = !conArea;
  $("figura-subarea").hidden = !conSubarea;
  $("figura-procedencia").hidden = !conDatos;
  $("nota-area").textContent = `(${deTotal(conArea)}; según OpenAlex y, sin DOI, según la revista)`;
  $("nota-subarea").textContent = `(${Object.keys(resumen.subareas || {}).join(", ")}: ${deTotal(conSubarea)})`;
  listaConteo($("por-area"), busqueda.filters?.area, 8);
  listaConteo($("por-subarea"), busqueda.filters?.subarea);
  listaConteo($("por-procedencia"), busqueda.filters?.procedencia);

  // Indexación de las revistas de los resultados, en orden fijo (no por cantidad).
  const ix = busqueda.filters?.indexacion || {};
  const hayIndexacion = Object.values(ix).some((n) => n > 0);
  $("graficas-indexacion").hidden = !hayIndexacion;
  if (hayIndexacion) {
    const filas = (pares) => pares.filter(([v]) => ix[v] > 0).map(([v, texto, clase]) =>
      `<li${clase ? ` class="${clase}"` : ""}><span>${texto}</span><span class="n">${numero(ix[v])}</span></li>`).join("");
    $("por-scopus").innerHTML = filas([["Scopus (hoy)", "Hoy"], ...["Q1", "Q2", "Q3", "Q4"].map((q) => [`Scopus ${q}`, q, "sub"]),
      ["Scopus cuando se publicó", "Ya estaba cuando salió el artículo"]]) || "<li><span>Ninguna</span></li>";
    $("por-publindex").innerHTML = filas([["Publindex (hoy)", "Hoy"],
      ...["A1", "A2", "B", "C", "Reconocida"].map((c) => [`Publindex ${c}`, c, "sub"])]) || "<li><span>Ninguna</span></li>";
    const sin = ix["Sin Publindex ni Scopus"] || 0;
    $("sin-indexacion").textContent = sin ? `${numero(sin)} de ${numero(total)} en revistas que no están en ninguna de las dos.` : "";
    const fuentes = resumen.indexacion || {};
    $("nota-scopus").textContent = fuentes.scopus_edicion ? `(SJR ${fuentes.scopus_edicion})` : "";
    $("nota-publindex").textContent = fuentes.publindex ? `(${fuentes.publindex.replace(/^.*?:\s*/, "")})` : "";
  }
}

function listaConteo(lista, conteos, maximo = 10) {
  const filas = Object.entries(conteos || {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]).slice(0, maximo);
  lista.innerHTML = filas.map(([i, n]) => `<li><span>${escapar(i)}</span><span class="n">${numero(n)}</span></li>`).join("");
}

async function mostrarMas() {
  const { busqueda } = estado;
  const lote = busqueda.results.slice(estado.mostrados, estado.mostrados + POR_PAGINA);
  const datos = await Promise.all(lote.map((r) => r.data()));
  $("resultados").insertAdjacentHTML("beforeend", datos.map(tarjeta).join(""));
  activarConexiones($("resultados"));
  estado.mostrados += lote.length;
  $("mas").hidden = estado.mostrados >= busqueda.results.length;
}

/** «Revista · Vol. 42, núm. 2 · pp. 15-30 · Institución · 2024» */
function lineaDeOrigen(m) {
  const fasciculo = [m.volumen && `Vol. ${m.volumen}`, m.numero && `núm. ${m.numero}`].filter(Boolean).join(", ");
  const pags = m.paginas ? (/^[eE]/.test(m.paginas) ? m.paginas : `pp. ${m.paginas}`) : "";
  return [m.revista, fasciculo, pags, m.institucion, m.anio].filter(Boolean).map(escapar).join(" · ");
}

function tarjeta(r) {
  const m = r.meta || {};
  const id = r.url;
  const item = aCSL(m, id);
  registros.set(id, item);
  const url = enlaceSeguro(m.enlace);
  // Vista en inglés: título y resumen en inglés cuando la revista los publicó; si no, los principales.
  const enIngles = $("vista").value === "en";
  const tituloEn = enIngles && m.titulo_en;
  const titulo = `<span${tituloEn ? ' lang="en"' : ""}>${escapar(tituloEn || m.title || "(sin título)")}</span>`;
  const resumenEn = enIngles && m.resumen_en;
  const resumenPrincipal = resumenEn
    ? `<p lang="en">${escapar(m.resumen_en)}</p>`
    : m.resumen ? `<p>${escapar(m.resumen)}</p>` : "<p><em>La revista no publicó un resumen en sus metadatos.</em></p>";
  const otroResumen = resumenEn ? m.resumen : (m.resumen_en || "");
  const otroIdioma = resumenEn ? "Resumen principal" : "Abstract (English)";
  const doi = m.doi ? `<a class="doi" href="https://doi.org/${encodeURI(m.doi)}" target="_blank" rel="noopener">doi:${escapar(m.doi)}</a>` : "";
  const marcado = seleccion.tiene(id) ? " checked" : "";
  const retractado = m.retractado
    ? `<p class="aviso-retractado" role="note"><strong>Artículo retractado.</strong> Así lo registra OpenAlex, con datos de
       Retraction Watch. Revisa la nota de retractación en la revista antes de citarlo.</p>` : "";
  return `<li class="resultado${m.retractado ? " retractado" : ""}" data-id="${escapar(id)}">
    ${retractado}
    <p class="origen">${lineaDeOrigen(m)}</p>
    <h2>${url ? `<a href="${escapar(url)}" target="_blank" rel="noopener">${titulo}</a>` : titulo}</h2>
    ${m.autores ? `<p class="autores">${escapar(autoresCortos(m.autores))}</p>` : ""}
    ${etiquetasIndexacion(m)}
    <p class="extracto">${extractoSeguro(r.excerpt)}</p>
    <div class="acciones">
      <button type="button" data-accion="citar" aria-expanded="false">Citar</button>
      <button type="button" data-accion="resumen" aria-expanded="false">Resumen y datos</button>
      <label class="marcar"><input type="checkbox" data-accion="seleccionar"${marcado}> En mi selección</label>
      ${doi}
      ${/^[a-f0-9]{64}$/.test(m.conexion_id || "") ? `<a data-conexion="${m.conexion_id}" href="conectado.html?id=${m.conexion_id}&amp;volver=${encodeURIComponent(location.search)}" hidden><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true" focusable="false"><path d="M7 7l10 5M7 17l10-5M7 7v10"/><circle cx="5" cy="6" r="3"/><circle cx="5" cy="18" r="3"/><circle cx="19" cy="12" r="3"/></svg>Explorar conexiones</a>` : ""}
    </div>
    <div class="panel panel-cita" hidden></div>
    <div class="panel panel-resumen" hidden>
      ${resumenPrincipal}
      ${otroResumen ? `<details class="otro-idioma"><summary>${otroIdioma}</summary><p${resumenEn ? "" : ' lang="en"'}>${escapar(otroResumen)}</p></details>` : ""}
      <dl>
        ${tituloEn ? `<dt>Título principal</dt><dd>${escapar(m.title)}</dd>` : ""}
        ${!tituloEn && m.titulo_en ? `<dt>Title</dt><dd lang="en">${escapar(m.titulo_en)}</dd>` : ""}
        ${m.palabras ? `<dt>Palabras clave</dt><dd>${escapar(m.palabras)}</dd>` : ""}
        ${m.idioma ? `<dt>Idioma</dt><dd>${escapar(m.idioma)}</dd>` : ""}
        ${m.issn ? `<dt>ISSN</dt><dd>${escapar(m.issn)}</dd>` : ""}
        ${m.licencia ? `<dt>Licencia</dt><dd>${/^https?:/.test(m.licencia) ? `<a href="${escapar(m.licencia)}" target="_blank" rel="noopener">${escapar(m.licencia)}</a>` : escapar(m.licencia)}</dd>` : ""}
        ${url ? `<dt>En la revista</dt><dd><a href="${escapar(url)}" target="_blank" rel="noopener">${escapar(url)}</a></dd>` : ""}
        ${datosArea(m)}
        ${datosIndexacion(m)}
        ${datosOpenAlex(m)}
      </dl>
    </div>
    ${coins(item)}
  </li>`;
}

/**
 * Etiquetas de indexación de la revista bajo el título. Describen la revista en la fecha de cada
 * lista; para Scopus, además, si el artículo salió en un año en que la revista ya estaba allí.
 */
function etiquetasIndexacion(m) {
  const etiquetas = [];
  if (m.scopus) {
    const cuartil = m.scopus === "sí" ? "" : ` ${m.scopus}`;
    if (m.scopus_al_publicarse === "no") {
      etiquetas.push(`<span class="ix ix-antes" title="${escapar(`La revista está hoy en Scopus (${m.scopus_fuente}), ` +
        `pero no lo estaba en ${m.anio}, cuando se publicó este artículo. Años en Scopus: ${m.scopus_cobertura}.`)}">` +
        `Scopus ${Number(m.anio) < Number(m.scopus_desde) ? `desde ${escapar(m.scopus_desde)}` : escapar(m.scopus_cobertura)}</span>`);
    } else {
      const cuando = m.scopus_al_publicarse === "sí"
        ? `La revista ya estaba en Scopus cuando se publicó este artículo (${m.anio}).`
        : `La lista aún no cubre el año de este artículo.`;
      etiquetas.push(`<span class="ix ix-scopus" title="${escapar(`${cuando} Cuartil: el mejor de la revista en ` +
        `${m.scopus_fuente}. Años en Scopus: ${m.scopus_cobertura}.`)}">Scopus${escapar(cuartil)} · SJR ${escapar(m.scopus_edicion)}</span>`);
    }
  }
  if (m.publindex) {
    etiquetas.push(`<span class="ix ix-publindex" title="${escapar(`Categoría de la revista en ${m.publindex_fuente}. ` +
      `Es la clasificación vigente; puede no ser la que tenía cuando se publicó este artículo.`)}">` +
      `Publindex ${escapar(m.publindex)} · ${escapar(m.publindex_anio)}</span>`);
  }
  return etiquetas.length
    ? `<p class="indexacion"><span class="visualmente-oculto">Indexación de la revista: </span>${etiquetas.join(" ")}</p>` : "";
}

/** Filas del panel «Resumen y datos» sobre la indexación de la revista. */
function datosIndexacion(m) {
  let filas = "";
  if (m.publindex) {
    filas += `<dt>Publindex</dt><dd>Categoría ${escapar(m.publindex)} (${escapar(m.publindex_fuente)}). ` +
      `Es la clasificación vigente de la revista, no necesariamente la que tenía cuando se publicó el artículo.</dd>`;
  }
  if (m.scopus) {
    const cuartil = m.scopus === "sí" ? "En Scopus" : `${escapar(m.scopus)}, el mejor cuartil de la revista`;
    const cuando = { sí: `Cuando se publicó este artículo (${escapar(m.anio)}) la revista ya estaba en Scopus.`,
      no: `Cuando se publicó este artículo (${escapar(m.anio)}) la revista todavía no estaba en Scopus.` }[m.scopus_al_publicarse]
      || "La lista aún no cubre el año de este artículo.";
    filas += `<dt>Scopus</dt><dd>${cuartil} en ${escapar(m.scopus_fuente)}. Años en Scopus: ${escapar(m.scopus_cobertura)}. ${cuando}</dd>`;
  }
  return filas;
}

/** Fila del área y la subárea, con su origen: OpenAlex o, para artículos sin DOI, la revista. */
function datosArea(m) {
  if (!m.area) return "";
  const subarea = m.subarea ? ` › ${escapar(m.subarea)}` : "";
  const origen = m.area_origen === "revista"
    ? "según la revista: el artículo no tiene datos de OpenAlex"
    : `según OpenAlex${m.tema ? `, tema: <span lang="en">${escapar(m.tema)}</span>` : ""}`;
  return `<dt>Área</dt><dd>${escapar(m.area)}${subarea} <span class="fuente-dato">(${origen})</span></dd>`;
}

/** Filas del panel «Resumen y datos» que vienen de OpenAlex. */
function datosOpenAlex(m) {
  if (!m.openalex) return "";
  const orcid = (m.orcid || "").split("; ").filter(Boolean).map((par) => {
    const [nombreAutor, codigo] = par.split("|");
    return /^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/.test(codigo || "")
      ? `${escapar(nombreAutor)} <a href="https://orcid.org/${codigo}" target="_blank" rel="noopener">${codigo}</a>`
      : "";
  }).filter(Boolean);
  const fecha = m.openalex_fecha ? ` (consulta del ${escapar(m.openalex_fecha)})` : "";
  const enlaceOA = enlaceSeguro(m.openalex);
  return `
        ${m.procedencia ? `<dt>Autores de</dt><dd>${escapar(m.procedencia.split("; ").join(", "))}</dd>` : ""}
        ${orcid.length ? `<dt>ORCID</dt><dd>${orcid.join("<br>")}</dd>` : ""}
        <dt>Citas</dt><dd>${numero(Number(m.citas) || 0)} según OpenAlex${fecha}</dd>
        ${enlaceOA ? `<dt>En OpenAlex</dt><dd><a href="${escapar(enlaceOA)}" target="_blank" rel="noopener">${escapar(enlaceOA)}</a></dd>` : ""}`;
}

// ------------------------------------------------------------------ citar un resultado

async function accionEnResultado(e) {
  const boton = e.target.closest("button[data-accion], button[data-cita]");
  if (!boton) return;
  const tarjetaEl = boton.closest(".resultado");
  const item = registros.get(tarjetaEl.dataset.id);

  if (boton.dataset.accion) {
    const panel = tarjetaEl.querySelector(boton.dataset.accion === "citar" ? ".panel-cita" : ".panel-resumen");
    const abrir = panel.hidden;
    panel.hidden = !abrir;
    boton.setAttribute("aria-expanded", String(abrir));
    if (abrir && boton.dataset.accion === "citar") await pintarCita(panel, item);
    return;
  }

  const nombreBase = `referencia-${item.DOI ? item.DOI.replace(/[^\w.-]+/g, "_") : hoy()}`;
  if (boton.dataset.cita === "copiar") {
    const panel = tarjetaEl.querySelector(".panel-cita");
    const ok = await copiar(panel.querySelector(".cita-texto").innerHTML, panel.dataset.texto || "");
    panel.querySelector(".cita-aviso").textContent = ok ? "Copiada." : "No se pudo copiar: selecciona el texto y cópialo.";
  }
  if (boton.dataset.cita === "bib") descargar(`${nombreBase}.bib`, bibtex([item]), "application/x-bibtex;charset=utf-8");
  if (boton.dataset.cita === "ris") descargar(`${nombreBase}.ris`, ris([item]), "application/x-research-info-systems;charset=utf-8");
  if (boton.dataset.cita === "json") descargar(`${nombreBase}.json`, cslJSON([item]), "application/json");
}

async function pintarCita(panel, item) {
  const pref = preferencias();
  panel.innerHTML = `
    <div class="cita-controles">
      <label>Estilo <select data-cita-opcion="estilo">${opcionesSelector(ESTILOS, pref.estilo)}</select></label>
      <label>Idioma <select data-cita-opcion="idioma">${opcionesSelector(IDIOMAS, pref.idioma)}</select></label>
    </div>
    <div class="cita-texto" aria-live="polite">Preparando la referencia…</div>
    <div class="cita-botones">
      <button type="button" data-cita="copiar">Copiar</button>
      <span>Descargar para tu gestor:</span>
      <button type="button" data-cita="ris">RIS</button>
      <button type="button" data-cita="bib">BibTeX</button>
      <button type="button" data-cita="json">CSL-JSON</button>
      <span class="cita-aviso" aria-live="polite"></span>
    </div>`;
  await actualizarCita(panel, item);
}

async function actualizarCita(panel, item) {
  const estilo = panel.querySelector('[data-cita-opcion="estilo"]').value;
  const idioma = panel.querySelector('[data-cita-opcion="idioma"]').value;
  const destino = panel.querySelector(".cita-texto");
  try {
    const { html, texto } = await referencias([item], estilo, idioma);
    destino.innerHTML = html[0];
    panel.dataset.texto = texto[0];
  } catch (error) {
    destino.textContent = `No se pudo preparar la referencia (${error.message}).`;
  }
}

async function cambioEnResultado(e) {
  const tarjetaEl = e.target.closest(".resultado");
  if (!tarjetaEl) return;
  const item = registros.get(tarjetaEl.dataset.id);
  if (e.target.dataset.citaOpcion) {
    guardarPreferencias({ [e.target.dataset.citaOpcion]: e.target.value });
    await actualizarCita(tarjetaEl.querySelector(".panel-cita"), item);
  }
  if (e.target.dataset.accion === "seleccionar") {
    const quedo = seleccion.alternar(item);
    e.target.checked = quedo;
  }
}

// ------------------------------------------------------------------ mi selección

function iniciarSeleccion() {
  const pref = preferencias();
  $("sel-estilo").innerHTML = opcionesSelector(ESTILOS, pref.estilo);
  $("sel-idioma").innerHTML = opcionesSelector(IDIOMAS, pref.idioma);
  const contar = (lista) => {
    $("n-seleccion").textContent = numero(lista.length);
    $("barra-seleccion").hidden = lista.length === 0;
  };
  seleccion.alCambiar((lista) => {
    contar(lista);
    if ($("dialogo-seleccion").open) pintarBibliografia();
  });
  contar(seleccion.leer());

  $("abrir-seleccion").addEventListener("click", () => {
    $("dialogo-seleccion").showModal();
    pintarBibliografia();
  });
  for (const id of ["sel-estilo", "sel-idioma"]) {
    $(id).addEventListener("change", () => {
      guardarPreferencias({ estilo: $("sel-estilo").value, idioma: $("sel-idioma").value });
      pintarBibliografia();
    });
  }
  $("copiar-bibliografia").addEventListener("click", async () => {
    const { html, texto } = await bibliografiaActual();
    const ok = await copiar(`<ol>${html.map((h) => `<li>${h}</li>`).join("")}</ol>`, texto.join("\n"));
    $("aviso-seleccion").textContent = ok ? "Bibliografía copiada." : "No se pudo copiar.";
  });
  document.querySelectorAll("[data-seleccion]").forEach((b) => b.addEventListener("click", () => {
    const items = seleccion.leer();
    exportar(b.dataset.seleccion, items, `mi-seleccion-${hoy()}`);
  }));
  $("vaciar-seleccion").addEventListener("click", () => {
    if (confirm("¿Quitar todas las referencias de tu selección?")) {
      seleccion.vaciar();
      document.querySelectorAll('input[data-accion="seleccionar"]').forEach((c) => { c.checked = false; });
    }
  });
  $("bibliografia").addEventListener("click", (e) => {
    const boton = e.target.closest("button[data-quitar]");
    if (!boton) return;
    seleccion.quitar(boton.dataset.quitar);
    const casilla = document.querySelector(`.resultado[data-id="${CSS.escape(boton.dataset.quitar)}"] input[data-accion="seleccionar"]`);
    if (casilla) casilla.checked = false;
  });
}

async function bibliografiaActual() {
  const items = seleccion.leer();
  if (!items.length) return { ids: [], html: [], texto: [] };
  return referencias(items, $("sel-estilo").value, $("sel-idioma").value);
}

async function pintarBibliografia() {
  const lista = $("bibliografia");
  lista.innerHTML = "<li>Preparando…</li>";
  try {
    const { ids, html } = await bibliografiaActual();
    lista.innerHTML = ids.length
      ? ids.map((id, i) => `<li><div class="entrada">${html[i]}</div>
          <button type="button" class="discreto" data-quitar="${escapar(id)}" aria-label="Quitar de la selección">Quitar</button></li>`).join("")
      : "<li>Todavía no has marcado referencias.</li>";
  } catch (error) {
    lista.innerHTML = `<li>No se pudo preparar la bibliografía (${escapar(error.message)}).</li>`;
  }
}

// ------------------------------------------------------------------ exportar

async function registrosDeLaBusqueda() {
  const resultados = estado.busqueda.results.slice(0, MAX_EXPORTAR);
  const salida = [];
  for (let i = 0; i < resultados.length; i += 25) {
    const datos = await Promise.all(resultados.slice(i, i + 25).map((r) => r.data()));
    salida.push(...datos.map((d) => aCSL(d.meta || {}, d.url)));
    $("progreso").textContent = `Preparando ${numero(salida.length)} de ${numero(resultados.length)}…`;
  }
  $("progreso").textContent = estado.busqueda.results.length > MAX_EXPORTAR
    ? `Se exportaron las primeras ${numero(MAX_EXPORTAR)}. Afina la búsqueda para exportar el resto.`
    : "";
  return salida;
}

function descripcionBusqueda() {
  const f = estado.filtros;
  const partes = [];
  if (f.institucion) partes.push(`institución = ${f.institucion}`);
  if (f.revista) partes.push(`revista = ${f.revista}`);
  if (f.area) partes.push(`área = ${f.area}`);
  if (f.subarea) partes.push(`subárea = ${f.subarea}`);
  if (f.procedencia) partes.push(`autores de (OpenAlex) = ${f.procedencia}`);
  if (f.indexacion) partes.push(`indexación de la revista = ${f.indexacion}`);
  if ($("f-desde").value || $("f-hasta").value) partes.push(`años ${$("f-desde").value || "…"}–${$("f-hasta").value || "…"}`);
  return partes.join("; ") || "ninguno";
}

function registroDeBusqueda() {
  return [
    `${resumen.nombre || "La ciencia en la ciudad"} — registro de búsqueda`,
    `Base de datos: ${resumen.nombre || "La ciencia en la ciudad"}${resumen.version ? `, versión ${resumen.version}` : ""}${resumen.sitio ? ` (${resumen.sitio})` : ""}`,
    `Cobertura: ${resumen.publicaciones ?? "?"} publicaciones de ${resumen.revistas ?? "?"} revistas; índice actualizado el ${resumen.actualizado ?? "?"}`,
    `Fecha y hora de la búsqueda (UTC): ${estado.fechaConsulta || "no registrada"}`,
    `Fecha de exportación (UTC): ${new Date().toISOString()}`,
    `Versión documental: ${resumen.version_documental?.version_sha256 || "no disponible"}`,
    `Huella del índice: ${resumen.version_documental?.indice_sha256 || "no disponible"}`,
    `Huella de facetas: ${resumen.version_documental?.facetas_sha256 || "no disponible"}`,
    `Búsqueda: ${estado.consulta ? `"${estado.consulta}"` : "(sin texto, solo filtros)"}`,
    ...(estado.busqueda.avanzada ? [`Interpretada como: ${estado.busqueda.interpretacion} (operadores de búsqueda avanzada)`] : []),
    `Campos: título, resumen y palabras clave (en todos los idiomas publicados), autores, revista e institución`,
    `Filtros: ${descripcionBusqueda()}`,
    `Orden: ${estado.orden}`,
    `Filtros efectivos (JSON): ${JSON.stringify(estado.filtros)}`,
    `Resultados: ${estado.busqueda.results.length}`,
    ...(resumen.indexacion?.publindex || resumen.indexacion?.scopus
      ? [`Indexación de las revistas: ${[resumen.indexacion.publindex, resumen.indexacion.scopus].filter(Boolean).join("; ")}`] : []),
    ...(resumen.en_openalex ? [`Datos de OpenAlex: ${resumen.en_openalex} de ${resumen.publicaciones} publicaciones del índice (consulta hasta ${resumen.openalex_consultado || "?"})`] : []),
    `Dirección para repetirla: ${estado.direccionConsulta || location.href}`,
    "La dirección repite la consulta sobre el índice disponible; no recupera una versión histórica.",
    `Límite de exportación bibliográfica: ${MAX_EXPORTAR} registros por operación.`,
    "",
  ].join("\r\n");
}

function csv(items) {
  const columnas = ["titulo", "autores", "anio", "revista", "volumen", "numero", "paginas", "issn", "doi",
    "enlace", "idioma", "palabras_clave", "resumen", "institucion", "area", "subarea", "area_segun", "citas_openalex",
    "retractado", "openalex", "publindex_hoy", "scopus_hoy", "scopus_anios", "scopus_al_publicarse"];
  const celda = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const filas = items.map((it) => [it.title, (it.author || []).map((a) => a.literal || `${a.family}, ${a.given}`).join("; "),
    it.issued?.["date-parts"]?.[0]?.[0], it["container-title"], it.volume, it.issue, it.page, it.ISSN, it.DOI,
    it.URL, it.language, it.keyword, it.abstract, it["x-institucion"], it["x-area"], it["x-subarea"],
    it["x-area-origen"], it["x-citas"],
    it["x-retractado"], it["x-openalex"], it["x-publindex"], it["x-scopus"], it["x-scopus-cobertura"],
    it["x-scopus-al-publicarse"]].map(celda).join(","));
  return "﻿" + [columnas.join(","), ...filas].join("\r\n"); // la marca inicial ayuda a Excel con las tildes
}

function exportar(formato, items, nombre) {
  if (formato === "ris") descargar(`${nombre}.ris`, ris(items), "application/x-research-info-systems;charset=utf-8");
  if (formato === "bib") descargar(`${nombre}.bib`, bibtex(items), "application/x-bibtex;charset=utf-8");
  if (formato === "json") descargar(`${nombre}.json`, cslJSON(items), "application/json");
  if (formato === "csv") descargar(`${nombre}.csv`, csv(items), "text/csv;charset=utf-8");
}

async function exportarResultados(formato) {
  if (!estado.busqueda) return;
  if (formato === "registro") {
    descargar(`busqueda-${hoy()}.txt`, registroDeBusqueda(), "text/plain;charset=utf-8");
    return;
  }
  exportar(formato, await registrosDeLaBusqueda(), `ciencia-en-la-ciudad-${hoy()}`);
}

iniciar();

const cacheConexiones = new Map();
function datosConexiones(ruta) {
  if (!cacheConexiones.has(ruta)) cacheConexiones.set(ruta, fetch("./datos/conexiones/"+ruta).then(r=>{if(!r.ok)throw Error("No disponible");return r.json();}).catch(()=>null));
  return cacheConexiones.get(ruta);
}
async function activarConexiones(contenedor) {
  const enlaces=[...contenedor.querySelectorAll("a[data-conexion][hidden]")];
  if(!enlaces.length)return;
  const m=await datosConexiones("manifest.json");
  if(!m || !m.completo || !Array.isArray(m.fragmentos_redes))return;
  const resumen=await fetch("./datos/resumen.json").then(r=>r.ok?r.json():null).catch(()=>null);
  if(!resumen || !resumen.version_documental || !resumen.version_documental.version_sha256 || m.version_documental!==resumen.version_documental.version_sha256)return;
  await Promise.all(enlaces.map(async a=>{
    const id=a.dataset.conexion,p=id.slice(0,2);
    if(!m.fragmentos_redes.includes(p))return;
    const f=await datosConexiones((m.disponibilidad?"disponibilidad/":"redes/")+p+".json");
    const existe=m.disponibilidad?Array.isArray(f?.ids)&&f.ids.includes(id):Array.isArray(f?.datos?.[id])&&f.datos[id].length>0;
    if(f && f.version_documental===m.version_documental && existe && a.isConnected)a.hidden=false;
  }));
}
