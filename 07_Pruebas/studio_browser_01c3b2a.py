"""Functional review of the six Block A screens using the local catalogue."""
import json
import sys
from urllib.parse import quote

import studio_browser_01c3b1a as chrome


BACKUP = chrome.ROOT/"05_Datos/Backups/01c3b2a/studio.sqlite"
OUTPUT = chrome.ROOT/"05_Datos/Informes/Privados/01c3b2a/navegador"


def flows(browser,url,output,restart_studio):
    results = []

    def wait_text(value,selector="main"):
        browser.wait(f"document.querySelector({json.dumps(selector)})?.innerText.includes({json.dumps(value)})")

    def open_sheet(identifier,tab=None):
        chrome.route(browser,"#ficha?ref="+quote("canonical:"+identifier,safe="")+(f"&tab={tab}" if tab else ""))

    def capture(name):
        browser.evaluate("window.scrollTo(0,0)")
        browser.capture(output/f"{name}.png")

    browser.command("Emulation.setDeviceMetricsOverride",width=1440,height=980,deviceScaleFactor=1,mobile=False)
    browser.command("Page.navigate",url=url)
    wait_text("Compendium Studio","main h1")
    chrome.route(browser,"#fichas?category=creature")
    wait_text("Criaturas","main h1")
    wait_text("Tamaño","main thead")
    browser.field("Desafío","1")
    browser.wait("location.hash.includes('challenge=1') && document.querySelectorAll('main tbody tr').length>0")
    browser.field("Buscar","Águila gigante")
    browser.wait("""location.hash.includes('q=') && document.querySelector('.panel[aria-busy=false] tbody')?.rows.length===2 &&
        [...document.querySelectorAll('main tbody .row-link')].every(row=>row.innerText.includes('Águila Gigante'))""")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('Á Guila')")
    assert browser.evaluate("[...document.querySelectorAll('main tbody tr')].every(row=>row.cells[2].innerText==='Grande')")
    capture("01-catalogo-criaturas")
    results.append("Catálogo paginado de criaturas con búsqueda y filtro de desafío.")

    open_sheet("creature:phb-a-guila-gigante")
    wait_text("Águila Gigante","main h1")
    wait_text("10 pies",".movement-facts")
    wait_text("80 pies",".movement-facts")
    browser.wait("document.querySelectorAll('.ability-facts dt').length===6")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('Bestia Grande')")
    capture("02-ficha-criatura")
    browser.click("Acciones",".reading-tabs")
    wait_text("Garras",".reading-pane")
    browser.click("Fuentes",".reading-tabs")
    wait_text("Procedencia por campo",".reading-pane")
    browser.click("Cotejar ficha")
    browser.click("Mostrar u ocultar PDF")
    browser.wait("document.querySelector('.pdf-sheet img')?.naturalWidth>200")
    results.append("Ficha del PHB con los seis atributos, dos movimientos, acciones y página local.")

    open_sheet("creature:giant-eagle")
    browser.click("Editar")
    browser.click("Movimiento y sentidos",".sheet-tabs")
    browser.wait("document.querySelector('#edit-panel-movement input').value==='10'")
    capture("03-editor-directo")
    browser.field("Distancia","15","#edit-panel-movement fieldset:first-of-type")
    browser.click("Guardar cambios")
    browser.wait("!location.hash.includes('mode=') && location.hash.includes('creature%3Agiant-eagle')")
    wait_text("15 pies",".movement-facts")
    wait_text("80 pies",".movement-facts")
    previous_page = browser.evaluate("performance.timeOrigin")
    browser.command("Page.reload")
    browser.wait(f"performance.timeOrigin!=={previous_page}")
    wait_text("15 pies",".movement-facts")
    assert not browser.evaluate("location.hash.includes('draft')")
    same_sheet = browser.evaluate("location.hash")
    restarted_url = restart_studio()
    browser.command("Page.navigate",url=restarted_url+same_sheet)
    browser.wait("location.href==="+json.dumps(restarted_url+same_sheet))
    wait_text("15 pies",".movement-facts")
    assert browser.evaluate("location.hash")==same_sheet
    browser.click("Historial",".reading-tabs")
    wait_text("Versión 1",".reading-pane")
    browser.click("Restaurar","main tbody tr:last-child")
    browser.click("Confirmar","#confirm")
    wait_text("Versión 2",".reading-pane")
    browser.click("Resumen",".reading-tabs")
    wait_text("10 pies",".movement-facts")
    results.append("Edición, guardado en la misma ficha, recarga, reinicio de Studio y restauración en historial.")

    open_sheet("class:fighter","progression")
    wait_text("Guerrero","main h1")
    browser.wait("document.querySelector('[aria-label=\"Progresión por nivel\"] tbody')?.rows.length===20")
    capture("04-ficha-clase")
    browser.click("Subclases",".reading-tabs")
    browser.click("Caballero Rúnico")
    browser.click("Abrir ficha completa",".reading-detail")
    wait_text("Caballero Rúnico","main h1")
    wait_text("Guerrero",".page-head .lead")
    browser.click("Recursos",".reading-tabs")
    wait_text("Runa de las Tormentas",".reading-pane")
    capture("05-ficha-subclase")
    browser.click("Runa de las Tormentas",".reading-pane")
    wait_text("Requiere nivel 7",".reading-detail")
    capture("07-detalle-runa")
    browser.click("Cerrar detalle")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('class:fighter')")
    results.append("Guerrero, progresión de veinte niveles, acceso a subclase y opciones de runas del manual.")

    open_sheet("weapon:halberd","variants")
    wait_text("Alabarda +3",".reading-pane")
    browser.wait("!document.querySelector('.reading-pane').innerText.includes('Consultando relaciones')")
    capture("06-arma-y-variantes")
    browser.click("Alabarda +2")
    wait_text("Comparación con la entidad base")
    wait_text("Bonificador al ataque")
    capture("08-comparacion-variante")
    browser.click("Abrir entidad base")
    wait_text("Alabarda","main h1")
    results.append("Arma, configuraciones compatibles y comparación de modificadores con la base.")

    browser.command("Emulation.setDeviceMetricsOverride",width=390,height=844,deviceScaleFactor=1,mobile=False)
    open_sheet("creature:giant-eagle")
    wait_text("Características",".reading-pane")
    assert browser.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    results.append("Ficha a 390 píxeles sin desbordamiento de la página.")
    return results


if __name__=="__main__":
    chrome.main(["--backup",str(BACKUP),"--output",str(OUTPUT),*sys.argv[1:]],flow=flows,
                report_name="NAVEGADOR_01C3B2A_A.json",allow_restart=True)
