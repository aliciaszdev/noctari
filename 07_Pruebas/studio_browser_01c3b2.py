"""Functional Studio scenarios in Chrome, using the catalogue and a disposable private copy."""
import json
import sys
from pathlib import Path
from urllib.parse import quote

import studio_browser_01c3b1a as chrome


ROOT = chrome.ROOT
BACKUP = ROOT/"05_Datos/Backups/01c3b2/studio.sqlite"
OUTPUT = ROOT/"05_Datos/Informes/Privados/01c3b2/navegador"


def flows(browser, url, output):
    results = []

    def wait_text(text, selector="main"):
        browser.wait(f"document.querySelector({json.dumps(selector)})?.innerText.includes({json.dumps(text)})")

    def capture(name):
        browser.capture(output/f"{name}.png")

    def route(ref, tab=None):
        suffix = "#ficha?ref="+quote(ref,safe="")+(f"&tab={tab}" if tab else "")
        chrome.route(browser,suffix)

    def tab(title, key):
        browser.click(title,".reading-tabs")
        browser.wait(f"document.querySelector('[data-tab={key}][aria-selected=true]')!=null")
        assert browser.evaluate("document.querySelectorAll('main [role=tabpanel]').length===1")

    def size(width, height):
        browser.command("Emulation.setDeviceMetricsOverride",width=width,height=height,deviceScaleFactor=1,mobile=False)

    size(1366,900)
    browser.command("Page.navigate",url=url)
    wait_text("Compendium Studio","main h1")
    capture("01-panel")
    chrome.route(browser,"#fichas?category=class")
    wait_text("Explorador")
    capture("02-clases")
    browser.field("Buscar","Ranger")
    browser.click("ExploradorRanger")
    wait_text("Explorador","main h1")
    results.append("1. Explorador accesible desde el catálogo mediante su alias inglés.")
    wait_text("Dado de golpe",".reading-pane")
    assert browser.evaluate("document.querySelectorAll('.reading-tabs [role=tab]').length===13")
    assert not browser.evaluate("performance.getEntriesByType('resource').some(r=>r.name.includes('sheet-links'))")
    capture("03-explorador")
    results.append("2. Resumen con datos principales y trece secciones.")
    tab("Progresión","progression")
    browser.wait("document.querySelector('[aria-label=\"Progresión por nivel\"] tbody')?.rows.length===20")
    capture("04-progresion")
    results.append("3. Progresión de veinte niveles con sus fuentes.")
    browser.wait("document.querySelector('.reading-pane tbody a[href*=\"class_feature\"]')!=null")
    browser.evaluate("document.querySelector('.reading-pane tbody a[href*=\"class_feature\"]').click()")
    wait_text("Abrir ficha completa",".reading-detail")
    wait_text("Explorador","main h1")
    browser.click("Cerrar detalle")
    results.append("4. Rasgo abierto desde la progresión sin salir de la clase.")
    tab("Rasgos","traits")
    wait_text("Rasgos de clase",".reading-pane")
    capture("05-rasgos")
    tab("Subclases","subclasses")
    wait_text("Cazador",".reading-pane")
    capture("06-subclases")
    results.append("5. Subclases de Explorador con enlaces de detalle.")
    tab("Conjuros","spells")
    wait_text("Lista de clase",".reading-pane tbody")
    before=browser.evaluate("document.querySelector('.reading-pane tbody').rows.length")
    browser.field("Grado de conjuro","1")
    after=browser.evaluate("document.querySelector('.reading-pane tbody').rows.length")
    assert 0<after<before
    capture("07-conjuros")
    results.append("6. Acceso a conjuros filtrado por grado.")
    browser.evaluate("history.back()")
    browser.wait("location.hash.endsWith('tab=subclasses') && document.querySelector('[data-tab=subclasses][aria-selected=true]')!=null")
    browser.command("Page.reload")
    wait_text("Cazador",".reading-pane")
    results.append("7. Atrás y recarga conservan la sección enlazada.")
    tab("Progresión","progression")
    browser.click("Editar sección")
    browser.wait("document.querySelector('#edit-tab-progression[aria-selected=true]')!=null")
    browser.click("Información general",".sheet-tabs")
    browser.field("Nombre en español","Explorador de prueba sin guardar")
    browser.click("Progresión",".sheet-tabs")
    browser.click("Información general",".sheet-tabs")
    browser.wait("document.querySelector('[name=name_es]').value==='Explorador de prueba sin guardar'")
    browser.click("Progresión",".sheet-tabs")
    capture("15-editor")
    browser.click("Volver a la ficha")
    browser.click("Confirmar","#confirm")
    wait_text("Explorador","main h1")
    browser.wait("location.hash.endsWith('tab=progression')")
    results.append("8. Edición contextual, valores entre pestañas y cancelación al salir.")
    route("canonical:class:monk","progression")
    wait_text("Monje","main h1")
    wait_text("Puntos de ki",".reading-pane")
    results.append("9. Segunda clase independiente, Monje, con sus recursos propios.")
    route("canonical:race:dwarf","traits")
    wait_text("Enano","main h1")
    wait_text("Rasgos raciales",".reading-pane")
    capture("08-raza")
    results.append("10. Rasgos raciales de Enano en su sección.")
    route("canonical:creature:owlbear","actions")
    wait_text("Acciones",".reading-pane h2")
    assert browser.evaluate("document.querySelector('.reading-pane').innerText.length>70")
    capture("09-criatura")
    results.append("11. Acciones de una criatura en su ficha.")
    route("canonical:weapon:halberd")
    wait_text("1d10 cortante",".reading-pane")
    capture("10-arma")
    tab("Variantes y reglas opcionales","variants")
    browser.click("Alabarda +2")
    wait_text("Bonificador al ataque")
    capture("11-comparacion")
    results.append("12. Variante de arma con comparación efectiva de modificadores.")
    chrome.route(browser,"#fichas?category=feat")
    wait_text("Propuesta documental","main tbody")
    capture("12-dotes")
    browser.evaluate("document.querySelector('main tbody .row-link[href*=\"candidate\"]').click()")
    wait_text("Propuesta documental",".reading-pane")
    results.append("13. Dote documental accesible desde su categoría.")
    chrome.route(browser,"#fichas?category=background")
    wait_text("Propuesta documental","main tbody")
    capture("13-trasfondos")
    browser.evaluate("document.querySelector('main tbody .row-link[href*=\"candidate\"]').click()")
    wait_text("Propuesta documental",".reading-pane")
    results.append("14. Trasfondo pendiente accesible desde el catálogo.")
    tab("Competencias","competences")
    wait_text("Habilidades",".reading-pane")
    results.append("15. Ficha parcialmente reconciliada con campos de su categoría.")
    tab("Fuentes","sources")
    browser.click("Cotejar ficha")
    browser.click("Mostrar u ocultar PDF")
    browser.wait("document.querySelector('.pdf-sheet img')?.naturalWidth>200")
    capture("14-revision")
    results.append("16. Cotejo de la fuente y el ejemplar local desde la ficha.")
    route("canonical:class:ranger")
    for width,height in [(1920,1080),(390,844)]:
        size(width,height)
        browser.wait(f"innerWidth==={width}")
        assert browser.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        wait_text("Explorador","main h1")
    capture("16-movil")
    results.append("17. Vistas de 1366, 1920 y 390 píxeles sin desbordamiento de página.")
    browser.evaluate("""(() => {
        const current=document.querySelector('[data-tab=summary]');
        current.focus();
        current.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
    })()""")
    browser.wait("document.activeElement.dataset.tab==='progression' && document.querySelector('main [role=tabpanel] table')!=null")
    assert browser.evaluate("document.querySelectorAll('main [role=tabpanel]').length===1")
    results.append("18. Flechas de teclado, panel único y consultas de relaciones bajo demanda.")
    return results


if __name__=="__main__":
    chrome.main(["--backup",str(BACKUP),"--output",str(OUTPUT),*sys.argv[1:]],flow=flows,
                report_name="NAVEGADOR_01C3B2.json")
