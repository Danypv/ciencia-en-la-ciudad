// Página de método: llena las cifras, la cita del buscador, la lista de revistas y la versión
// a partir de los archivos que escribe construir_indice (datos/resumen.json y datos/revistas.json).

const $ = (id) => document.getElementById(id);
const numero = (n) => new Intl.NumberFormat("es-CO").format(n);
const porcentaje = (parte, total) => (total ? `${Math.round((parte / total) * 100)} %` : "—");

async function leer(ruta) {
  const r = await fetch(ruta);
  if (!r.ok) throw new Error(ruta);
  return r.json();
}

function citaDelBuscador(resumen) {
  const anio = (resumen.actualizado || "").slice(0, 4);
  const autor = resumen.responsable ? `${resumen.responsable.replace(/\.$/, "")}. ` : "";
  const consulta = new Date().toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });
  return `${autor}(${anio}). ${resumen.nombre}: publicaciones de las revistas académicas de Medellín y sus alrededores ` +
    `[Base de datos]. Consultado el ${consulta}. ${resumen.sitio}`;
}

function llenarResumen(resumen) {
  $("cifras").textContent =
    `${numero(resumen.publicaciones)} publicaciones de ${numero(resumen.revistas)} revistas ` +
    `de ${numero(resumen.instituciones)} instituciones · actualizado el ${resumen.actualizado}`;
  if (resumen.sitio) $("cita-buscador").textContent = citaDelBuscador(resumen);
  if (resumen.contacto) {
    const enlace = Object.assign(document.createElement("a"), {
      href: `mailto:${resumen.contacto}`, textContent: resumen.contacto,
    });
    $("contacto").replaceChildren("a ", enlace);
  }
  $("v-version").textContent = resumen.version || "—";
  $("v-actualizado").textContent = resumen.actualizado || "—";
  $("v-responsable").textContent = resumen.responsable || "—";
  $("v-openalex").textContent = resumen.en_openalex
    ? `${numero(resumen.en_openalex)} de ${numero(resumen.con_doi)} artículos con DOI ` +
      `(${porcentaje(resumen.en_openalex, resumen.publicaciones)} del total), consulta del ${resumen.openalex_consultado}`
    : "Todavía no se han consultado.";
}

function llenarRevistas(revistas, resumen) {
  const instituciones = new Set(revistas.map((r) => r.institucion));
  const conDoi = revistas.reduce((s, r) => s + (r.con_doi || 0), 0);
  const total = revistas.reduce((s, r) => s + r.registros, 0);
  $("revistas-resumen").textContent =
    `${numero(revistas.length)} revistas de ${numero(instituciones.size)} instituciones, con ${numero(total)} artículos. ` +
    `El ${porcentaje(conDoi, total)} tiene DOI.` +
    (resumen?.indexacion?.publindex
      ? ` ${numero(resumen.revistas_en_publindex)} están en Publindex (${resumen.indexacion.publindex.replace(/^.*?:\s*/, "")})` +
        ` y ${numero(resumen.revistas_en_scopus)} en Scopus (SJR ${resumen.indexacion.scopus_edicion}).`
      : "");

  const ordenadas = [...revistas].sort((a, b) =>
    a.institucion.localeCompare(b.institucion, "es") || a.revista.localeCompare(b.revista, "es"));
  const filas = ordenadas.map((r) => {
    const tr = document.createElement("tr");
    const anios = r.desde ? (r.desde === r.hasta ? String(r.desde) : `${r.desde}–${r.hasta}`) : "—";
    for (const [valor, clase] of [[r.revista], [r.institucion], [r.municipio], [anios],
      [numero(r.registros), "n"], [porcentaje(r.con_doi || 0, r.registros), "n"],
      [r.publindex || "—"], [r.scopus ? `${r.scopus === "sí" ? "Sí" : r.scopus} (${r.scopus_cobertura})` : "—"]]) {
      const td = document.createElement("td");
      td.textContent = valor;
      if (clase) td.className = clase;
      tr.append(td);
    }
    return tr;
  });
  $("tabla-revistas").tBodies[0].replaceChildren(...filas);
  $("tabla-revistas").hidden = false;
}

/** Las listas de indexación con que se construyó el índice, en la sección «Revistas en Publindex y en Scopus». */
function llenarIndexacion(resumen) {
  const ix = resumen.indexacion || {};
  if (ix.publindex) {
    $("fuente-publindex").textContent =
      `El listado de revistas indexadas y reconocidas de la ${ix.publindex.replace(/^.*?:\s*/, "")}, que publica Minciencias`;
  }
  if (ix.scopus) $("fuente-scopus").textContent = ix.scopus;
}

async function iniciar() {
  try {
    const resumen = await leer("datos/resumen.json");
    llenarResumen(resumen);
    llenarRevistas(await leer("datos/revistas.json"), resumen);
    llenarIndexacion(resumen);
  } catch {
    // Sin índice construido la página se lee igual; solo faltan las cifras.
  }
}

iniciar();
