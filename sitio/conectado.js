const $=id=>document.getElementById(id);
const base=new URL("./datos/conexiones/",location.href);
const cache=new Map();
async function json(path){
  if(!cache.has(path)) cache.set(path,fetch(new URL(path,base)).then(r=>{if(!r.ok)throw Error("Datos no disponibles");return r.json();}).catch(e=>{cache.delete(path);throw e;}));
  return cache.get(path);
}
const valido=id=>/^[a-f0-9]{64}$/.test(id||"");
let manifest,origen,relaciones=[],vista="red",turno=0;
async function fragmento(tipo,id){
  const prefijo=id.slice(0,2);
  if(!manifest["fragmentos_"+tipo].includes(prefijo))return {};
  const f=await json(tipo+"/"+prefijo+".json");
  if(JSON.stringify(f.version_documental)!==JSON.stringify(manifest.version_documental))throw Error("Versiones incompatibles");
  return f.datos;
}
async function ficha(id){return (await fragmento("catalogo",id))[id];}
const retorno=new URLSearchParams(location.search).get("volver")||"";
const consultaRetorno=retorno.startsWith("?")?new URLSearchParams(retorno):new URLSearchParams();
const rutaRetorno="./"+(consultaRetorno.size?"?"+consultaRetorno.toString():"");
if($("volver-busqueda"))$("volver-busqueda").href=rutaRetorno;
function rutaNodo(id){const p=new URLSearchParams({id});if(consultaRetorno.size)p.set("volver","?"+consultaRetorno.toString());return "?"+p.toString();}
function enlace(id){const a=document.createElement("a");a.href=rutaNodo(id);return a;}
function titulo(f){return f.titulo||"Sin título";}
function seleccionar(r){
  const panel=$("seleccion-nodo");panel.replaceChildren();
  const h=document.createElement("h3");h.textContent=titulo(r.f);
  const p=document.createElement("p");p.textContent=[r.f.anio||"Sin año",r.f.revista,r.f.institucion].filter(Boolean).join(" · ");
  const evidencia=document.createElement("p");evidencia.textContent="Términos compartidos: "+r.terminos.join(", ");
  const a=enlace(r.id);a.textContent="Explorar desde esta publicación";
  panel.append(h,p,evidencia,a);
  if(/^https?:\/\//i.test(r.f.url||"")){const externo=document.createElement("a");externo.href=r.f.url;externo.target="_blank";externo.rel="noopener noreferrer";externo.textContent="Consultar publicación original";panel.append(externo);}
  panel.hidden=false;
}
function render(){
  $("seleccion-nodo").hidden=true;
  $("red").replaceChildren();$("resultados").replaceChildren();
  const orden=[...relaciones];
  if(vista==="cronologia")orden.sort((a,b)=>(a.f.anio||9999)-(b.f.anio||9999));
  if(vista==="red"&&orden.length){
    const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");
    svg.setAttribute("viewBox","0 0 360 280");svg.setAttribute("role","img");svg.setAttribute("aria-label","Red de publicaciones relacionadas; selecciona un nodo para consultar su ficha; enlaces accesibles en la lista inferior");
    function nodo(tag,attrs,txt){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(txt)e.textContent=txt;return e;}
    orden.forEach((r,i)=>{const a=2*Math.PI*i/orden.length-Math.PI/2,x=180+140*Math.cos(a),y=140+108*Math.sin(a);svg.append(nodo("line",{x1:180,y1:140,x2:x,y2:y,stroke:"#b5a16d"}));const link=nodo("a",{href:rutaNodo(r.id),"aria-label":titulo(r.f)});link.append(nodo("circle",{cx:x,cy:y,r:14,fill:"#ffb600"}),nodo("text",{x,y:y+4,"text-anchor":"middle","font-size":11,fill:"#171717"},String(i+1)));link.addEventListener("click",e=>{if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;e.preventDefault();seleccionar(r);});svg.append(link);});
    svg.append(nodo("circle",{cx:180,cy:140,r:27,fill:"#171717"}),nodo("text",{x:180,y:144,"text-anchor":"middle","font-size":11,fill:"#fff"},"Origen"));$("red").append(svg);
  }
  for(const r of orden){const li=document.createElement("li"),a=enlace(r.id);a.textContent=titulo(r.f);const p=document.createElement("p");p.textContent=[r.f.anio||"Sin año",r.f.revista,r.f.institucion].filter(Boolean).join(" · ");const evidencia=document.createElement("p");evidencia.textContent="Términos compartidos: "+r.terminos.join(", ");li.append(a,p,evidencia);if(/^https?:\/\//i.test(r.f.url||"")){const externo=document.createElement("a");externo.href=r.f.url;externo.textContent="Consultar publicación";externo.target="_blank";externo.rel="noopener noreferrer";li.append(externo);} $("resultados").append(li);}
}
async function cargar(){
 const actual=++turno,id=new URLSearchParams(location.search).get("id");
 $("explorador").hidden=true;$("estado").textContent="Cargando conexiones…";
 if(!valido(id)){$("estado").textContent="Selecciona una publicación desde el buscador.";return;}
 try{
 manifest=await json("manifest.json");
 origen=await ficha(id);
 const red=(await fragmento("redes",id))[id]||[];
 const datos=await Promise.all(red.slice(0,15).map(async ([id,similitud,terminos])=>({id,similitud,terminos,f:await ficha(id)})));
 if(actual!==turno)return;
 if(datos.some(r=>!r.f))throw Error("Catálogo incompleto");
 relaciones=datos;
 if(!origen){$("estado").textContent=manifest.completo?"No hay conexiones disponibles para esta publicación.":"Esta publicación aún no está disponible en la muestra experimental.";return;}
 $("origen").textContent=titulo(origen);$("detalle").textContent=[origen.anio||"Sin año",origen.revista,origen.institucion].filter(Boolean).join(" · ");
 $("estado").textContent=relaciones.length?relaciones.length+" publicaciones relacionadas":manifest.completo?"No hay conexiones que superen el umbral.":"No hay conexiones disponibles en esta muestra experimental.";
 $("explorador").hidden=false;render();
 }catch(e){if(actual===turno)$("estado").textContent="No se pudieron cargar las conexiones. Intenta de nuevo más tarde.";}
}
document.querySelectorAll("[data-vista]").forEach(b=>b.addEventListener("click",()=>{vista=b.dataset.vista;document.querySelectorAll("[data-vista]").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));render();}));
cargar();
