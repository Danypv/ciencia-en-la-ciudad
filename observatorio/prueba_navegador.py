"""Prueba de humo de la demostración con Chromium."""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright

def main():
    servidor=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="demo"))
    Thread(target=servidor.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{servidor.server_port}/"
    salida=Path("capturas")
    salida.mkdir(exist_ok=True)
    try:
        with sync_playwright() as p:
            navegador=p.chromium.launch()
            for nombre,ancho,alto in (("escritorio",1440,900),("movil",390,844)):
                pagina=navegador.new_page(viewport={"width":ancho,"height":alto})
                errores=[]
                pagina.on("pageerror",lambda error: errores.append(str(error)))
                pagina.goto(base)
                pagina.locator("main li a").first.click()
                pagina.locator("#explorador").wait_for(state="visible")
                assert 1<=pagina.locator("#resultados li").count()<=15
                assert pagina.locator("#red svg").count()==1
                pagina.screenshot(path=str(salida/(nombre+"-red.png")),full_page=True)
                for vista in ("cronologia","lista"):
                    pagina.locator(f'[data-vista="{vista}"]').click()
                    assert pagina.locator(f'[data-vista="{vista}"]').get_attribute("aria-pressed")=="true"
                    assert pagina.locator("#resultados li").count()>0
                    assert pagina.locator("#red svg").count()==0
                    pagina.screenshot(path=str(salida/(nombre+"-"+vista+".png")),full_page=True)
                assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pagina.locator("#resultados li a").first.click()
                pagina.wait_for_function("!document.getElementById('estado').textContent.startsWith('Cargando')")
                assert "No se pudieron cargar" not in pagina.locator("#estado").inner_text()
                assert not errores, errores
                pagina.close()
            navegador.close()
    finally:
        servidor.shutdown()
if __name__=="__main__": main()
