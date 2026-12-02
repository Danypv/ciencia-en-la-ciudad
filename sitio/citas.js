// Citas y referencias de «La ciencia en la ciudad».
//
// · Las referencias con estilo (APA, Vancouver, Chicago, IEEE, MLA) las arma citeproc-js,
//   el motor que usan Zotero y Mendeley, con los estilos oficiales del proyecto CSL
//   (carpeta vendor/). Se carga solo cuando alguien pide una cita, porque pesa cerca de 1 MB.
// · BibTeX, RIS, CSL-JSON y COinS (para el conector de Zotero) se escriben aquí, sin dependencias.
//
// Todo parte de un registro en CSL-JSON, el formato común de los gestores bibliográficos.

export const ESTILOS = [
  { id: "apa-es", nombre: "APA 7.ª, adaptación al español («y»)" },
  { id: "apa", nombre: "APA 7.ª, versión oficial («&»)" },
  { id: "vancouver-nlm", nombre: "Vancouver (NLM, Citing Medicine)" },
  { id: "chicago-author-date", nombre: "Chicago 18.ª edición (autor-fecha)" },
  { id: "ieee", nombre: "IEEE" },
  { id: "modern-language-association", nombre: "MLA 9.ª edición" },
];

export const IDIOMAS = [
  { id: "es-ES", nombre: "Español" },
  { id: "en-US", nombre: "Inglés" },
];

const VENDOR = new URL("vendor/", import.meta.url);

// ------------------------------------------------------------------ registro CSL-JSON

/** «Apellido, Nombre; Apellido, Nombre» → [{family, given}, …]. Sin coma: nombre de entidad. */
export function autores(texto) {
  return (texto || "").split("; ").map((n) => n.trim()).filter(Boolean).map((n) => {
    const coma = n.indexOf(",");
    return coma > 0
      ? { family: n.slice(0, coma).trim(), given: n.slice(coma + 1).trim() }
      : { literal: n };
  });
}

function fechaCSL(fecha, anio) {
  const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/.exec(fecha || "");
  const partes = m ? [m[1], m[2], m[3]].filter(Boolean).map(Number) : anio ? [Number(anio)] : [];
  return partes.length ? { "date-parts": [partes] } : undefined;
}

/** Convierte los metadatos de un resultado (meta de Pagefind) en un registro CSL-JSON. */
export function aCSL(m, id) {
  const item = {
    id,
    type: "article-journal",
    title: m.titulo_cita || m.title,
    "container-title": m.revista,
    author: autores(m.autores),
    issued: fechaCSL(m.fecha, m.anio),
    volume: m.volumen,
    issue: m.numero,
    page: m.paginas,
    ISSN: (m.issn || "").split("; ")[0],
    DOI: m.doi,
    URL: m.enlace,
    language: m.idioma,
    abstract: m.resumen,
    keyword: m.palabras ? m.palabras.split("; ").join(", ") : undefined,
    // Datos propios del buscador (van al CSV; se quitan del CSL-JSON que se descarga).
    "x-institucion": m.institucion,
    "x-area": m.area,
    "x-subarea": m.subarea,
    "x-area-origen": m.area ? (m.area_origen === "revista" ? "revista" : "OpenAlex") : "",
    "x-citas": m.citas,
    "x-retractado": m.retractado,
    "x-openalex": m.openalex,
    "x-publindex": m.publindex,
    "x-scopus": m.scopus,
    "x-scopus-cobertura": m.scopus_cobertura,
    "x-scopus-al-publicarse": m.scopus_al_publicarse,
  };
  return Object.fromEntries(Object.entries(item).filter(
    ([, v]) => v !== undefined && v !== "" && !(Array.isArray(v) && v.length === 0)));
}

const anio = (it) => it.issued?.["date-parts"]?.[0]?.[0] ?? "";
const paginas = (it) => (it.page || "").split("-");
const nombre = (a) => (a.literal ? a.literal : `${a.family}, ${a.given}`);

// ------------------------------------------------------------------ BibTeX

const ESCAPES_BIBTEX = {
  "\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "&": "\\&", "%": "\\%",
  "$": "\\$", "#": "\\#", "_": "\\_", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}",
};
const escaparBibtex = (t) => String(t).replace(/[\\{}&%$#_~^]/g, (c) => ESCAPES_BIBTEX[c]);

function sinTildes(t) {
  return String(t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^A-Za-z0-9]/g, "");
}

function claveBibtex(it) {
  const primero = it.author?.[0];
  const apellido = sinTildes(primero ? (primero.family || primero.literal).split(" ")[0] : "anonimo");
  const palabra = (it.title || "").split(/\s+/).map(sinTildes).find((p) => p.length > 3) || "articulo";
  return `${apellido.toLowerCase()}${anio(it)}${palabra.toLowerCase()}`;
}

export function bibtex(items) {
  const usadas = new Map();
  return items.map((it) => {
    let clave = claveBibtex(it);
    const veces = usadas.get(clave) || 0;
    usadas.set(clave, veces + 1);
    if (veces) clave += String.fromCharCode(97 + veces); // juanperez2020agua, …b, …c
    const autoresBib = (it.author || [])
      .map((a) => (a.literal ? `{${escaparBibtex(a.literal)}}` : escaparBibtex(nombre(a)))).join(" and ");
    const campos = [
      ["author", autoresBib, false],
      ["title", it.title], ["journal", it["container-title"]], ["year", anio(it)],
      ["volume", it.volume], ["number", it.issue], ["pages", (it.page || "").replace("-", "--")],
      ["issn", it.ISSN], ["doi", it.DOI], ["url", it.URL], ["language", it.language],
      ["keywords", it.keyword], ["abstract", it.abstract],
    ].filter(([, v]) => v !== undefined && v !== "");
    const cuerpo = campos.map(([k, v, escapar = true]) => `  ${k} = {${escapar ? escaparBibtex(v) : v}}`).join(",\n");
    return `@article{${clave},\n${cuerpo}\n}`;
  }).join("\n\n") + "\n";
}

// ------------------------------------------------------------------ RIS

export function ris(items) {
  const linea = (etiqueta, valor) =>
    valor !== undefined && valor !== "" ? `${etiqueta}  - ${String(valor).replace(/\s+/g, " ").trim()}` : null;
  return items.map((it) => {
    const [inicio, fin] = paginas(it);
    const fecha = it.issued?.["date-parts"]?.[0] || [];
    return [
      "TY  - JOUR",
      linea("TI", it.title),
      ...(it.author || []).map((a) => linea("AU", nombre(a))),
      linea("PY", anio(it)),
      fecha.length > 1 ? linea("DA", `${fecha[0]}/${String(fecha[1]).padStart(2, "0")}/${fecha[2] ? String(fecha[2]).padStart(2, "0") : ""}/`) : null,
      linea("T2", it["container-title"]),
      linea("VL", it.volume),
      linea("IS", it.issue),
      linea("SP", inicio),
      linea("EP", fin),
      linea("SN", it.ISSN),
      linea("DO", it.DOI),
      linea("UR", it.URL),
      linea("LA", it.language),
      ...(it.keyword || "").split(", ").filter(Boolean).map((k) => linea("KW", k)),
      linea("AB", it.abstract),
      "ER  - ",
    ].filter(Boolean).join("\r\n");
  }).join("\r\n\r\n") + "\r\n";
}

// ------------------------------------------------------------------ CSL-JSON y COinS

export function cslJSON(items) {
  const limpio = (it) => Object.fromEntries(Object.entries(it).filter(([k]) => !k.startsWith("x-")));
  return JSON.stringify(items.map(limpio), null, 2) + "\n";
}

/** Marca invisible que el conector de Zotero reconoce para guardar el artículo desde la página. */
export function coins(it) {
  const pares = [
    ["ctx_ver", "Z39.88-2004"], ["rft_val_fmt", "info:ofi/fmt:kev:mtx:journal"], ["rft.genre", "article"],
    ["rft.atitle", it.title], ["rft.jtitle", it["container-title"]], ["rft.date", anio(it)],
    ["rft.volume", it.volume], ["rft.issue", it.issue], ["rft.spage", paginas(it)[0]], ["rft.epage", paginas(it)[1]],
    ["rft.issn", it.ISSN], ["rft.language", it.language],
    ...(it.author || []).map((a) => ["rft.au", nombre(a)]),
    ...(it.DOI ? [["rft_id", `info:doi/${it.DOI}`]] : []),
    ...(it.URL ? [["rft_id", it.URL]] : []),
  ].filter(([, v]) => v !== undefined && v !== "");
  const titulo = pares.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  return `<span class="Z3988" title="${titulo.replace(/&/g, "&amp;").replace(/"/g, "&quot;")}"></span>`;
}

// ------------------------------------------------------------------ referencias con estilo

let motorCSL = null;
const archivos = new Map();

function leerArchivo(ruta) {
  const clave = String(ruta);
  if (!archivos.has(clave)) {
    archivos.set(clave, fetch(clave).then((r) => {
      if (!r.ok) throw new Error(`No se pudo leer ${clave}`);
      return r.text();
    }));
  }
  return archivos.get(clave);
}

async function cargarCiteproc() {
  if (motorCSL) return motorCSL;
  // citeproc-js se distribuye como módulo CommonJS y termina con «module.exports = CSL».
  // Se le presta un «module» temporal para cargarlo tal cual, sin modificar el archivo.
  const habia = Object.prototype.hasOwnProperty.call(window, "module");
  const previo = window.module;
  window.module = { exports: {} };
  try {
    await new Promise((ok, mal) => {
      const s = document.createElement("script");
      s.src = new URL("citeproc/citeproc.js", VENDOR).href;
      s.onload = ok;
      s.onerror = () => mal(new Error("No se pudo cargar el motor de citas."));
      document.head.append(s);
    });
    motorCSL = window.module.exports;
  } finally {
    if (habia) window.module = previo;
    else delete window.module;
  }
  return motorCSL;
}

/** Referencias formateadas en un estilo, en el orden que manda el estilo (alfabético en APA,
 *  de aparición en Vancouver e IEEE): {ids: [..], html: [..], texto: [..]}. */
export async function referencias(items, estilo = "apa", idioma = "es-ES") {
  const CSL = await cargarCiteproc();
  const [xmlEstilo, ...xmlLocales] = await Promise.all([
    leerArchivo(new URL(`csl/${estilo}.csl`, VENDOR)),
    ...IDIOMAS.map((i) => leerArchivo(new URL(`csl/locales-${i.id}.xml`, VENDOR))),
  ]);
  const locales = Object.fromEntries(IDIOMAS.map((i, n) => [i.id, xmlLocales[n]]));
  const porId = Object.fromEntries(items.map((it) => [it.id, it]));
  const sistema = {
    retrieveLocale: (lang) => locales[lang] || locales["en-US"],
    retrieveItem: (id) => porId[id],
  };
  const motor = new CSL.Engine(sistema, xmlEstilo, idioma, true);
  motor.updateItems(items.map((it) => it.id));
  const [paramsHTML, html] = motor.makeBibliography();
  motor.setOutputFormat("text");
  const [, texto] = motor.makeBibliography();
  return {
    ids: paramsHTML.entry_ids.map((ids) => ids[0]),
    html: html.map(limpiarHTML),
    texto: texto.map((t) => t.trim()),
  };
}

// citeproc devuelve HTML con cursivas y versalitas. Se deja pasar solo eso, por si algún
// metadato trajera etiquetas: el resto se convierte en texto.
const ETIQUETAS_PERMITIDAS = new Set(["DIV", "SPAN", "I", "B", "EM", "STRONG", "SUP", "SUB", "A"]);

function limpiarHTML(html) {
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
  const recorrer = (nodo) => {
    for (const hijo of [...nodo.children]) {
      if (!ETIQUETAS_PERMITIDAS.has(hijo.tagName)) {
        hijo.replaceWith(doc.createTextNode(hijo.textContent));
        continue;
      }
      for (const { name, value } of [...hijo.attributes]) {
        const permitido = name === "class"
          || (name === "style" && /^[a-z\s:;\-]*$/i.test(value))
          || (name === "href" && hijo.tagName === "A" && /^https?:\/\//i.test(value));
        if (!permitido) hijo.removeAttribute(name);
      }
      if (hijo.tagName === "A") hijo.setAttribute("rel", "noopener");
      recorrer(hijo);
    }
  };
  const raiz = doc.body.firstElementChild;
  recorrer(raiz);
  return raiz.innerHTML;
}

/** Copia con formato (cursivas) cuando el navegador lo permite; si no, como texto. */
export async function copiar(html, texto) {
  try {
    if (window.ClipboardItem && navigator.clipboard?.write) {
      await navigator.clipboard.write([new ClipboardItem({
        "text/html": new Blob([html], { type: "text/html" }),
        "text/plain": new Blob([texto], { type: "text/plain" }),
      })]);
    } else {
      await navigator.clipboard.writeText(texto);
    }
    return true;
  } catch {
    return false;
  }
}
