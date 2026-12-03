const $=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat("es-CO");
function pintar(data){
 const nombre=$("institucion").value;
 const perfil=nombre?data.instituciones_editoras[nombre]:null;
 const serie={};
 if(perfil) Object.assign(serie,perfil.por_anio);
 else for(const i of Object.values(data.instituciones_editoras)) for(const [a,n] of Object.entries(i.por_anio)) serie[a]=(serie[a]||0)+n;
 const filas=Object.entries(serie).filter(([a])=>/^\d{4}$/.test(a)).sort((a,b)=>Number(a[0])-Number(b[0]));
 $("total").textContent=fmt.format(perfil?perfil.publicaciones:data.total);
 $("periodo").textContent=filas.length?filas[0][0]+"–"+filas.at(-1)[0]:"Sin dato";
 $("sin-anio").textContent=fmt.format(serie["sin dato"]||0);
 $("serie").replaceChildren(); $("tabla").replaceChildren();
 const max=Math.max(1,...filas.map(([,n])=>n));
 for(const [a,n] of filas){
  const p=new URLSearchParams({desde:a,hasta:a});if(nombre)p.set("institucion",nombre);
  const link=document.createElement("a");link.className="obs-fila";link.href="./?"+p;
  link.setAttribute("aria-label",a+": "+n+" publicaciones, consultar");
  const year=document.createElement("span");year.textContent=a;
  const pista=document.createElement("span");pista.className="obs-pista";
  const barra=document.createElement("span");barra.className="obs-barra";barra.style.width=(100*n/max)+"%";pista.append(barra);
  const num=document.createElement("span");num.textContent=fmt.format(n);link.append(year,pista,num);$("serie").append(link);
  const tr=document.createElement("tr");for(const v of [a,fmt.format(n)]){const td=document.createElement("td");td.textContent=v;tr.append(td)}$("tabla").append(tr);
 }
}
try{
 const r=await fetch("datos/observatorio.json");if(!r.ok)throw Error("Datos no disponibles");
 const data=await r.json();for(const nombre of Object.keys(data.instituciones_editoras).sort((a,b)=>a.localeCompare(b,"es"))) $("institucion").append(new Option(nombre,nombre));
 $("institucion").addEventListener("change",()=>pintar(data));pintar(data);
 $("version").textContent="Versión documental: "+(data.version_documental?.version_sha256||"No identificada");
 $("estado").textContent="Datos del corpus indexado";$("panel").hidden=false;
}catch(e){$("estado").textContent="Los indicadores todavía no están disponibles. Puedes continuar en el buscador."}
