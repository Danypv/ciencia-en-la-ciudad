from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    servidor=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="sitio"))
    Thread(target=servidor.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{servidor.server_port}/"
    Path("capturas-navegacion").mkdir(exist_ok=True)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            for ancho,alto in [(390,844),(1440,900)]:
                page=browser.new_page(viewport={"width":ancho,"height":alto})
                errores=[]
                page.on("pageerror",lambda e:errores.append(str(e)))
                page.goto(base)
                page.locator(".rutas-academicas a").first.wait_for()
                assert page.locator(".rutas-academicas a").count()==4
                for consulta in ['educación AND ética','"artificial intelligence" OR "inteligencia artificial"']:
                    page.locator("#q").fill(consulta)
                    page.locator("#formulario button[type=submit]").click()
                    page.locator("#panorama").wait_for(state="visible",timeout=90000)
                    page.locator("#resultados li").first.wait_for(timeout=90000)
                    assert page.locator("#total").inner_text().strip()
                for titulo in ["Afina tu búsqueda","Analizar los resultados","Exportar resultados y registrar la búsqueda"]:
                    panel=page.locator("summary").filter(has_text=titulo)
                    panel.click()
                    assert panel.evaluate("e=>e.parentElement.open")
                    panel.click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                page.screenshot(path=f"capturas-navegacion/busqueda-{ancho}.png",full_page=True)
                if Path("sitio/datos/conexiones/manifest.json").exists():
                    from urllib.parse import urlsplit, parse_qs
                    enlace=page.locator("#resultados a[data-conexion]:visible").first
                    enlace.wait_for(timeout=90000)
                    consulta_original=parse_qs(urlsplit(page.url).query)
                    enlace.click()
                    page.locator("#explorador").wait_for(timeout=90000)
                    assert 1<=page.locator("#resultados li").count()<=15
                    url_red=page.url
                    page.locator("#red svg a").first.click()
                    page.locator("#seleccion-nodo").wait_for(state="visible")
                    assert page.url==url_red
                    assert page.locator("#seleccion-nodo h3").inner_text().strip()
                    assert page.locator("#seleccion-nodo a").first.get_attribute("href").startswith("?id=")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                    page.screenshot(path=f"capturas-navegacion/conexiones-{ancho}.png",full_page=True)
                    page.locator("#volver-busqueda").click()
                    page.locator("#resultados li").first.wait_for(timeout=90000)
                    assert parse_qs(urlsplit(page.url).query)==consulta_original
                incidencias=[]
                for ruta in ["observatorio.html","campos.html","comparar.html","temas.html","metodo.html"]:
                    page.goto(base+ruta)
                    page.locator(".rutas-academicas a").first.wait_for()
                    assert page.locator(".rutas-academicas a").count()==4
                    page.screenshot(path=f"capturas-navegacion/{ruta}-{ancho}.png",full_page=True)
                    diagnostico=page.evaluate("""() => ({ancho:innerWidth,documento:document.documentElement.scrollWidth,elementos:[...document.querySelectorAll('body *')].map(e=>({tag:e.tagName,id:e.id,clase:String(e.className),rect:e.getBoundingClientRect().toJSON(),texto:e.textContent.slice(0,80)})).filter(e=>e.rect.width>0&&(e.rect.right>innerWidth+1||e.rect.left< -1)).slice(0,30)})""")
                    if diagnostico["documento"]>ancho+1:
                        print(ruta,diagnostico,flush=True)
                        incidencias.append(ruta)
                assert not incidencias,incidencias
                assert not errores,errores
                page.close()
            browser.close()
    finally:
        servidor.shutdown()
if __name__=="__main__":
    main()
