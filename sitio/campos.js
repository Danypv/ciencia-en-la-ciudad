const $=id=>document.getElementById(id), fmt=new Intl.NumberFormat("es-CO");
function el(tag,t){const e=document.createElement(tag);if(t!==undefined)e.textContent=t;return e}
function link(area,subarea,t){const a=el("a",t),p=new URLSearchParams({area});if(subarea)p.set("subarea",subarea);a.href="./?"+p;return a}
try{
 const r=await fetch("datos/observatorio.json");if(!r.ok)throw Error();const d=await r.json(),c=d.campos;if(!c)throw Error();
 for(const [id,v] of [["total",c.total],["clasificadas",c.clasificadas],["sin-area",c.sin_area]])$(id).textContent=fmt.format(v);
 for(const [area,g] of Object.entries(c.areas)){
  const card=el("article");card.className="obs-perfil";card.append(el("h3",area),el("p",fmt.format(g.total)+" publicaciones"),link(area,"","Consultar publicaciones"));
  const det=el("details");det.append(el("summary","Subáreas y procedencia de la clasificación"));
  const ul=el("ul");for(const [s,n] of Object.entries(g.subareas)){const li=el("li");if(s==="Sin subárea identificada")li.textContent=s+" · "+fmt.format(n);else li.append(link(area,s,s+" · "+fmt.format(n)));ul.append(li)}det.append(ul);
  for(const [o,n] of Object.entries(g.origen))det.append(el("p",o+" · "+fmt.format(n)));
  card.append(det);$("areas").append(card);
 }
 $("version").textContent="Versión documental: "+(d.version_documental?.version_sha256||"No identificada");$("estado").textContent="Clasificación del corpus indexado";$("panel").hidden=false;
}catch(e){$("estado").textContent="Los indicadores todavía no están disponibles."}
