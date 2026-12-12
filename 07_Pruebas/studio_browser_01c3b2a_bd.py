"""Use real Chrome and a disposable copy of the owner's Studio database."""
import json
import sys
from urllib.parse import quote

import studio_browser_01c3b1a as chrome


BACKUP = chrome.ROOT/"05_Datos/Backups/01c3b2a-bd/studio.sqlite"
OUTPUT = chrome.ROOT/"05_Datos/Informes/Privados/01c3b2a/bd/navegador"
DROW = "canonical:creature:mpmm-inquisidor-drow"
MISSILE = "canonical:spell:magic-missile"
FIGHTER = "canonical:class:fighter"


def flows(browser, url, output, restart_studio):
    results = []

    def wait_text(text, selector="main"):
        browser.wait(f"document.querySelector({json.dumps(selector)})?.innerText.includes({json.dumps(text)})")

    def open_sheet(reference, tab="summary"):
        chrome.route(browser,"#ficha?ref="+quote(reference,safe="")+"&tab="+tab)
        browser.wait("Boolean(document.querySelector('.reading-workbench'))")

    def switch(lang):
        browser.evaluate(f"document.querySelector('[data-language={lang}]').click()")
        browser.wait(f"document.documentElement.lang==='{lang}'")

    def capture(name):
        browser.capture(output/f"{name}.png")

    browser.command("Emulation.setDeviceMetricsOverride",width=1440,height=980,deviceScaleFactor=1,mobile=False)
    browser.command("Page.navigate",url=url)
    wait_text("Compendium Studio","main h1")
    open_sheet(DROW,"history")
    wait_text("Propuestas anteriores")
    browser.click("Comparar para recuperar")
    wait_text("Conflicto","main table")
    assert browser.evaluate("document.querySelector('main').innerText.includes('Propuestas anteriores')")
    open_sheet(DROW,"statistics")
    wait_text("Fuerza")
    browser.click("Editar")
    browser.click("Información general",".sheet-tabs")
    browser.field("Nombre en español","Inquisidor de prueba")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('Guardar borrador')")
    current = browser.evaluate("location.hash")
    browser.evaluate("window.scrollTo(0,0)")
    switch("en")
    wait_text("Save changes")
    assert browser.evaluate("location.hash")==current
    assert browser.evaluate("document.querySelector('[name=name_es]').value==='Inquisidor de prueba'")
    assert browser.evaluate("document.querySelector('.sheet-tabs [aria-selected=true]').dataset.tab==='general'")
    wait_text("Unsaved changes")
    capture("01-drow-dirty-en")
    browser.click("Save changes")
    browser.wait("!location.hash.includes('mode=') && document.querySelector('main h1')?.innerText==='Inquisidor de prueba'")
    capture("02-drow-saved-en")
    assert browser.evaluate("document.querySelector('main').innerText.includes('Strength')")
    switch("es")
    browser.click("Fuentes",".reading-tabs")
    wait_text("Fuentes documentadas")
    capture("03-drow-fuentes-es")
    browser.click("Historial",".reading-tabs")
    wait_text("Versión 1")
    browser.command("Page.reload")
    wait_text("Inquisidor de prueba","main h1")
    reloaded = restart_studio()
    browser.command("Page.navigate",url=reloaded+"#ficha?ref="+quote(DROW,safe="")+"&tab=history")
    wait_text("Inquisidor de prueba","main h1")
    wait_text("Versión 1")
    results.append("Inquisidor drow: propuesta histórica con conflictos, guardado efectivo, cambio de idioma sin perder el formulario, recarga y reinicio.")

    open_sheet(MISSILE)
    wait_text("Proyectil Mágico","main h1")
    capture("04-misil-es")
    route = browser.evaluate("location.hash")
    switch("en")
    wait_text("Magic Missile","main h1")
    wait_text("Description")
    assert browser.evaluate("location.hash")==route
    capture("05-misil-en")
    browser.command("Page.reload")
    wait_text("Magic Missile","main h1")
    browser.wait("document.documentElement.lang==='en'")
    browser.click("Translations",".reading-tabs")
    browser.wait("document.querySelectorAll('.translation-columns > section').length===2")
    capture("06-misil-traducciones")
    switch("es")
    open_sheet(FIGHTER)
    wait_text("Guerrero","main h1")
    capture("07-guerrero-es")
    switch("en")
    wait_text("Fighter","main h1")
    capture("08-guerrero-en")
    switch("es")
    results.append("Conjuro y clase: las mismas fichas en ambos idiomas, texto documentado y comparación bilingüe.")

    browser.evaluate("location.hash='#traducciones'")
    chrome.until(lambda:browser.evaluate("location.hash==='#traducciones' && document.querySelector('main').getAttribute('aria-busy')==='false'"),
                 "Primera consulta al centro de traducciones",timeout=60)
    wait_text("Cobertura")
    browser.field("Entidad","Magic Missile")
    browser.click("Buscar")
    target = f"document.querySelector('button[data-reference=\"{MISSILE}\"]')"
    browser.wait(f"!document.querySelector('main [aria-busy=true]') && Boolean({target})")
    browser.evaluate(target+".click()")
    browser.field("Descripción","Working version for the browser test.","main form .translation-columns [lang=en]")
    capture("09-centro-edicion")
    browser.click("Guardar cambios")
    wait_text("Cambios guardados.","#toast")
    open_sheet(MISSILE)
    switch("en")
    wait_text("Working version for the browser test.")
    switch("es")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('Working version for the browser test.')")
    results.append("Centro de traducciones: búsqueda, edición, guardado y lectura en el idioma seleccionado.")

    feature = browser.evaluate("""fetch('/api/studio/catalog?view=working&category=feat&status=pending&limit=100')
        .then(response=>response.json()).then(data=>data.rows.find(row=>row.type==='candidate'&&row.state==='proposal')?.id)""")
    revision = browser.evaluate("ui.revision")
    assert feature and revision
    reference = "candidate:"+revision+"/"+feature
    open_sheet(reference)
    browser.click("Editar")
    browser.field("Nombre en español","Dote documental de prueba")
    browser.click("Guardar cambios")
    wait_text("Dote documental de prueba","main h1")
    assert browser.evaluate("location.hash.includes('candidate%3A')")
    chrome.route(browser,"#fichas?category=feat&q=Dote+documental+de+prueba")
    wait_text("Dote documental de prueba","main tbody")
    results.append("Candidato documental: edición sobre la referencia reconocida y actualización del catálogo.")

    open_sheet("canonical:weapon:halberd","variants")
    browser.click("Crear variante")
    browser.field("Nombre en español","Alabarda personal B y D")
    browser.click("Guardar cambios")
    wait_text("Alabarda personal B y D","main h1")
    variant = browser.evaluate("new URLSearchParams(location.hash.split('?')[1]).get('ref')")
    open_sheet("canonical:weapon:halberd","properties")
    browser.click("Editar")
    browser.click("Precio y peso",".sheet-tabs")
    browser.field("Cantidad","8","#edit-panel-economy fieldset:nth-of-type(2)")
    browser.click("Guardar cambios")
    browser.click("Confirmar","#confirm")
    wait_text("8 libras")
    open_sheet(variant,"properties")
    wait_text("8 libras")
    results.append("Variante personal: el campo de peso heredado sigue el cambio de la base.")

    browser.command("Emulation.setDeviceMetricsOverride",width=390,height=844,deviceScaleFactor=1,mobile=False)
    open_sheet(MISSILE)
    switch("en")
    assert browser.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    capture("10-movil-en")
    results.append("Inglés a 390 píxeles sin desbordamiento de la página.")
    return results


if __name__=="__main__":
    chrome.main(["--backup",str(BACKUP),"--output",str(OUTPUT),*sys.argv[1:]],flow=flows,
                report_name="NAVEGADOR_01C3B2A_BD.json",allow_restart=True)
