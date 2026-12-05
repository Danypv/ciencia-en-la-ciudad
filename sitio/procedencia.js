const $=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat("es-CO");
const regiones=new Intl.DisplayNames(["es"],{type:"region"});
function pais(c){try{return regiones.of(c)||c}catch{return c}}
function tabla(id,filas){
 const destino=$(id);destino.replaceChildren();
 if(!filas.length){destino.textContent="No hay datos identificados.";return}
 const t=document.createElement("table"), b=document.createElement("tbody");
 const h=document.createElement("thead"), tr=document.createElement("tr");
 for(const x of ["Afiliación observada","Publicaciones"]){const th=document.createElement("th");th.scope="col";th.textContent=x;tr.append(th)}h.append(tr);t.append(h);
 for(const [nombre,n] of filas.sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0],"es"))){const r=document.createElement("tr");for(const x of [nombre,fmt.format(n)]){const td=document.createElement("td");td.textContent=x;td.style.overflowWrap="anywhere";r.append(td)}b.append(r)}t.append(b);destino.append(t);
}
function pintar(d){
 const p=d.editoras[$("editora").value]||d.global;
 $("total").textContent=fmt.format(p.total_corpus);
 $("cobertura").textContent=fmt.format(p.con_afiliacion_identificada)+" ("+(p.cobertura_porcentaje??0)+" %)";
 $("faltantes").textContent=fmt.format(p.sin_afiliacion_identificada);
 $("nota").textContent=fmt.format(p.con_pais_identificado)+" publicaciones con país identificado; "+fmt.format(p.colaboracion_internacional_observada)+" con afiliaciones en más de un país. Recuentos no excluyentes.";
 tabla("paises",Object.entries(p.paises).map(([c,n])=>[pais(c),n]));
 tabla("instituciones",p.instituciones.map(i=>[i.nombre||i.id,i.publicaciones]));
 const nombres=new Map(p.instituciones.map(i=>[i.id,i.nombre||i.id]));
 tabla("pares",p.coapariciones.map(i=>[(nombres.get(i.a)||i.a)+" · "+(nombres.get(i.b)||i.b),i.publicaciones]));
}
try{const r=await fetch("datos/procedencia.json");if(!r.ok)throw Error();const d=await r.json();for(const n of Object.keys(d.editoras))$("editora").append(new Option(n,n));$("editora").addEventListener("change",()=>pintar(d));pintar(d);$("version").textContent="Versión documental: "+d.version_documental.version_sha256;$("panel").hidden=false;$("estado").textContent="Afiliaciones observadas en el corpus."}catch{$("estado").textContent="Datos de procedencia no disponibles. Puedes continuar en el observatorio."}
