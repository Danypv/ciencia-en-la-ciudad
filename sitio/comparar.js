const $=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat("es-CO");
function el(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e}
function enlace(nombre,anio){const p=new URLSearchParams({institucion:nombre});if(anio){p.set("desde",anio);p.set("hasta",anio)}return "./?"+p}
function pintar(data){
 const nombres=[...new Set([$ ("a").value,$("b").value].filter(Boolean))];
 $("perfiles").replaceChildren();$("series").replaceChildren();
 for(const nombre of nombres){
  const i=data.instituciones_editoras[nombre];const card=el("article");card.className="obs-perfil";
  card.append(el("h3",nombre),el("p",fmt.format(i.publicaciones)+" publicaciones · "+fmt.format(i.revistas)+" revistas"),el("p",fmt.format(i.por_anio["sin dato"]||0)+" sin año identificado"));
  const a=el("a","Consultar publicaciones");a.href=enlace(nombre);card.append(a);$("perfiles").append(card);
 }
 if(!nombres.length)return;
 const perfiles=nombres.map(n=>data.instituciones_editoras[n].por_anio);
 const anios=[...new Set(perfiles.flatMap(p=>Object.keys(p)))].filter(a=>/^\d{4}$/.test(a)).sort();
 const max=Math.max(1,...perfiles.flatMap(p=>anios.map(a=>p[a]||0)));
 for(const anio of anios){
  const fila=el("div");fila.className="obs-comparacion-fila";fila.append(el("strong",anio));
  perfiles.forEach((p,j)=>{
   const n=p[anio];const celda=el("div");celda.append(el("span",nombres[j]));
   if(n===undefined){celda.append(el("span","Sin registros recuperados"))}
   else {const a=el("a",fmt.format(n));a.href=enlace(nombres[j],anio);a.setAttribute("aria-label",nombres[j]+", "+anio+", "+n+" publicaciones");const pista=el("span");pista.className="obs-pista";const barra=el("span");barra.className="obs-barra";barra.style.width=(100*n/max)+"%";pista.append(barra);celda.append(pista,a)}
   fila.append(celda);
  });$("series").append(fila);
 }
}
try{const r=await fetch("datos/observatorio.json");if(!r.ok)throw Error();const data=await r.json();
 for(const nombre of Object.keys(data.instituciones_editoras).sort((a,b)=>a.localeCompare(b,"es")))for(const id of ["a","b"])$(id).append(new Option(nombre,nombre));
 for(const id of ["a","b"])$(id).addEventListener("change",()=>pintar(data));
 $("version").textContent="Versión documental: "+(data.version_documental?.version_sha256||"No identificada");$("estado").textContent="Selecciona hasta dos instituciones";$("panel").hidden=false;
}catch(e){$("estado").textContent="Los indicadores todavía no están disponibles."}
