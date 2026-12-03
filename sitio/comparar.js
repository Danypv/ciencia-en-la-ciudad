const $=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat("es-CO");
function el(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e}
function enlace(nombre,anio,tema=false){const p=new URLSearchParams({institucion:nombre});for(const k of ["area","subarea","desde","hasta"])if($(k).value)p.set(k,$(k).value);if(anio){p.set("desde",anio);p.set("hasta",anio)}if(tema&&$("tema").value.trim())p.set("q",$("tema").value.trim());return "./?"+p}
function serie(data,nombre){
 const area=$("area").value,sub=$("subarea").value,desde=$("desde").value,hasta=$("hasta").value;
 const result={};
 const fuentes=area?Object.entries(data.campos?.por_institucion?.[nombre]?.[area]||{}).filter(([s])=>!sub||s===sub).map(([,v])=>v):[data.instituciones_editoras[nombre].por_anio];
 for(const f of fuentes)for(const [a,n] of Object.entries(f)){if((desde||hasta)&&!/^\d{4}$/.test(a))continue;if(desde&&a<desde||hasta&&a>hasta)continue;result[a]=(result[a]||0)+n}
 return result;
}
function subareas(data){const s=$("subarea");s.replaceChildren(new Option("Todas",""));for(const n of Object.keys(data.campos?.areas?.[$("area").value]?.subareas||{}).sort())if(n!=="Sin subárea identificada")s.append(new Option(n,n));}
function pintar(data){
 const nombres=[...new Set([$ ("a").value,$("b").value].filter(Boolean))];
 $("perfiles").replaceChildren();$("series").replaceChildren();
 for(const nombre of nombres){
  const i=data.instituciones_editoras[nombre], filtrada=serie(data,nombre);const card=el("article");card.className="obs-perfil";
  card.append(el("h3",nombre),el("p",fmt.format(Object.values(filtrada).reduce((a,b)=>a+b,0))+" publicaciones en la selección"),el("p",fmt.format(filtrada["sin dato"]||0)+" sin año identificado"));
  const a=el("a","Consultar publicaciones");a.href=enlace(nombre);const t=el("a","Consultar tema libre");t.href=enlace(nombre,null,true);card.append(a,el("br"),t);$("perfiles").append(card);
 }
 if(!nombres.length)return;
 const perfiles=nombres.map(n=>serie(data,n));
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
 for(const n of Object.keys(data.campos?.areas||{}).sort())$("area").append(new Option(n,n));
 const anios=[...new Set(Object.values(data.instituciones_editoras).flatMap(i=>Object.keys(i.por_anio)))].filter(a=>/^\d{4}$/.test(a)).sort();
 for(const id of ["desde","hasta"])for(const a of anios)$(id).append(new Option(a,a));
 $("area").addEventListener("change",()=>{subareas(data);pintar(data)});
 for(const id of ["a","b","subarea","desde","hasta"])$(id).addEventListener("change",()=>pintar(data));
 $("tema").addEventListener("input",()=>pintar(data));
 $("version").textContent="Versión documental: "+(data.version_documental?.version_sha256||"No identificada");$("estado").textContent="Selecciona hasta dos instituciones";$("panel").hidden=false;
}catch(e){$("estado").textContent="Los indicadores todavía no están disponibles."}
