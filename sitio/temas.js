import {buscarAvanzada,contar,prepararFacetas} from "./booleana.js";
import {analizar,esAvanzada} from "./consulta.js";
const $=id=>document.getElementById(id),fmt=new Intl.NumberFormat("es-CO");
function el(tag,t){const e=document.createElement(tag);if(t!==undefined)e.textContent=t;return e}
let turno=0;
try{
 const r=await fetch("datos/facetas.json");if(!r.ok)throw Error();
 const tabla=prepararFacetas(await r.json());if(!tabla)throw Error();
 const pf=await import("./pagefind/pagefind.js");
 const f=contar(tabla.values()),anios=Object.keys(f.anio||{}).sort();
 for(const n of Object.keys(f.institucion||{}).sort((a,b)=>a.localeCompare(b,"es")))for(const id of ["a","b"])$(id).append(new Option(n,n));
 for(const a of anios)for(const id of ["desde","hasta"])$(id).append(new Option(a,a));
 $("form").hidden=false;$("estado").textContent="Selecciona un tema y dos instituciones.";
 $("form").addEventListener("submit",async e=>{
  e.preventDefault();const t=++turno,q=$("q").value.trim(),desde=$("desde").value,hasta=$("hasta").value,nombres=[$("a").value,$("b").value];
  $("resultados").replaceChildren();
  if(!q||nombres[0]===nombres[1]||(desde&&hasta&&desde>hasta)){$("estado").textContent="Introduce un tema, dos instituciones distintas y un periodo válido.";return}
  $("estado").textContent="Consultando el índice…";
  try{
   const arbol=esAvanzada(q)?analizar(q):{tipo:"palabras",texto:q};
   const resultados=[];
   for(const nombre of nombres){
    const seleccion={institucion:nombre};
    if(desde||hasta)seleccion.anio={any:anios.filter(a=>(!desde||a>=desde)&&(!hasta||a<=hasta))};
    const b=await buscarAvanzada(pf,arbol,{seleccion,orden:"recientes",facetas:tabla});
    if(!b)throw Error();resultados.push(b);
   }
   if(t!==turno)return;
   const panel=el("div");panel.className="obs-comparacion";
   resultados.forEach((b,i)=>{
    const card=el("article");card.className="obs-perfil";card.append(el("h3",nombres[i]),el("p",fmt.format(b.results.length)+" publicaciones coincidentes"));
    const p=new URLSearchParams({q,institucion:nombres[i]});if(desde)p.set("desde",desde);if(hasta)p.set("hasta",hasta);
    const a=el("a","Consultar documentos");a.href="./?"+p;card.append(a);panel.append(card);
   });$("resultados").append(panel);
   const series=resultados.map(b=>b.filters?.anio||{}),ys=[...new Set(series.flatMap(s=>Object.keys(s)))].filter(a=>/^\d{4}$/.test(a)).sort();
   const max=Math.max(1,...series.flatMap(s=>Object.values(s)));
   $("resultados").append(el("h2","Coincidencias por año"));
   for(const y of ys){const fila=el("div");fila.className="obs-comparacion-fila";fila.append(el("strong",y));series.forEach((s,i)=>{const n=s[y]||0,c=el("div"),p=el("span"),bar=el("span");p.className="obs-pista";bar.className="obs-barra";bar.style.width=(100*n/max)+"%";p.append(bar);c.append(el("span",nombres[i]),p,el("span",fmt.format(n)));fila.append(c)});$("resultados").append(fila)}
   $("estado").textContent="Consulta realizada: "+q;
  }catch(err){if(t===turno)$("estado").textContent="No fue posible completar la consulta."}
 });
}catch(e){$("estado").textContent="El índice no está disponible."}
