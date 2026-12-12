"""Verify unified reading, editing, provenance and variants in an isolated Chrome session."""
from pathlib import Path
import sys

import studio_browser_01c3b1a as chrome


BACKUP = Path("05_Datos/Backups/01c3b1b/studio.sqlite")
OUT = Path("05_Datos/Informes/Privados/01c3b1b/navegador")


def test_flows(browser,url,output):
    covered = []
    browser.command("Emulation.setDeviceMetricsOverride",width=1440,height=960,deviceScaleFactor=1,mobile=False)
    browser.command("Page.navigate",url=url)
    browser.wait("document.querySelector('main h1')?.textContent==='Compendium Studio'")
    browser.click("Personajes","#nav")
    browser.click("Clases","#nav")
    browser.wait("document.querySelector('main h1')?.textContent==='Clases'")
    browser.field("Buscar","Bárbaro")
    browser.click("BárbaroBarbarian")
    browser.wait("document.querySelector('main h1')?.textContent==='Bárbaro' && document.querySelector('main').innerText.includes('d12')")
    assert not browser.evaluate("/falsefalse|nullnull/.test(document.querySelector('main').innerText)")
    browser.capture(output/"01-barbaro.png")
    browser.click("Progresión",".reading-tabs")
    browser.wait("document.querySelector('[aria-label=\"Progresión por nivel\"] tbody')?.rows.length===20")
    browser.evaluate("document.querySelector('[aria-label=\"Progresión por nivel\"]').scrollIntoView({block:'start'})")
    browser.capture(output/"02-progresion.png")
    browser.click("Subclases",".reading-tabs")
    browser.wait("[...document.querySelectorAll('main h2')].some(title=>title.textContent==='Subclases')")
    browser.click("Rasgos",".reading-tabs")
    browser.wait("document.querySelector('main a[href*=\"class_feature%3Arage\"]')!=null")
    browser.evaluate("document.querySelector('main a[href*=\"class_feature%3Arage\"]').click()")
    browser.click("Abrir ficha completa",".reading-detail")
    browser.wait("document.querySelector('main h1')?.textContent && document.querySelector('main h1').textContent!=='Bárbaro'")
    covered.append("Clase desde el menú → ficha unificada → veinte niveles → rasgo → subclases")

    chrome.route(browser,"#fichas?category=race")
    browser.field("Buscar","Cambiante")
    browser.click("CambianteShifter")
    browser.wait("document.querySelector('main h1')?.textContent==='Cambiante' && document.querySelector('main').innerText.includes('humanoide')")
    browser.capture(output/"03-cambiante.png")
    chrome.route(browser,"#fichas?category=race")
    browser.field("Buscar","Changeling")
    browser.click("ReplicanteChangeling")
    browser.click("Rasgos",".reading-tabs")
    browser.wait("document.querySelector('main h1')?.textContent==='Replicante' && document.querySelector('main').innerText.includes('Cambiaformas')")
    browser.capture(output/"04-replicante.png")
    covered.append("Cambiante/Shifter y Replicante/Changeling → perfiles documentales separados y atributos de su publicación")

    chrome.route(browser,"#fichas?category=weapon")
    for query in ("Alabarda","ALABARDA","Halberd"):
        browser.field("Buscar",query)
        browser.wait("document.querySelectorAll('main table tbody tr').length===1 && document.querySelector('main tbody').innerText.includes('Alabarda')")
    browser.click("AlabardaHalberd")
    browser.wait("document.querySelector('main h1')?.textContent==='Alabarda' && document.querySelector('main').innerText.includes('1d10 cortante')")
    browser.click("Propiedades",".reading-tabs")
    browser.wait("[...document.querySelectorAll('main h2')].some(title=>title.textContent==='Propiedades del arma')")
    for section in ("Propiedades del arma","Categorías de equipo"):
        count = browser.evaluate(
            "(() => {const section=[...document.querySelectorAll('main section')].find(x=>x.querySelector(':scope > h2')?.textContent==="
            +repr(section)+");const names=[...(section?.querySelectorAll('li > .relationship-label a')||[])].map(a=>a.textContent);"
            "return names.length===new Set(names).size && names.length>0;})()")
        assert count,section
    browser.click("Variantes y reglas opcionales",".reading-tabs")
    browser.click("Alabarda +2")
    browser.wait("document.querySelector('main h1')?.textContent==='Alabarda +2' && document.querySelector('main').innerText.includes('Bonificador al ataque')")
    browser.capture(output/"05-variante.png")
    browser.click("Abrir entidad base")
    browser.wait("document.querySelector('main h1')?.textContent==='Alabarda'")
    chrome.route(browser,"#fichas?category=weapon")
    browser.field("Buscar","Alabarda +2")
    browser.click("Alabarda +2")
    browser.wait("document.querySelector('main h1')?.textContent==='Alabarda +2'")
    chrome.route(browser,"#fichas?category=weapon")
    browser.field("Buscar","Daga")
    browser.click("DagaDagger")
    browser.wait("document.querySelector('main').innerText.includes('1d4 perforante')")
    covered.append("Alias de Alabarda → relaciones consolidadas → variante +2 → búsqueda directa → segunda arma")

    chrome.route(browser,"#fichas?category=armor")
    browser.field("Buscar","Coraza +3")
    browser.click("Coraza +3")
    browser.wait("document.querySelector('main h1')?.textContent==='Coraza +3' && "
                 "document.querySelector('main').innerText.includes('Precio de la variante sin cotejar')")
    browser.capture(output/"06-coraza-variante.png")
    browser.click("Abrir entidad base")
    browser.wait("document.querySelector('main h1')?.textContent==='Coraza'")
    chrome.route(browser,"#fichas?category=shield")
    browser.field("Buscar","Escudo +2")
    browser.click("Escudo +2")
    browser.wait("document.querySelector('main h1')?.textContent==='Escudo +2' && "
                 "document.querySelector('main').innerText.includes('Bonificador mágico de CA')")
    browser.capture(output/"07-escudo-variante.png")
    covered.append("Configuraciones independientes de armadura y escudo → modificadores y precio con procedencia")

    chrome.route(browser,"#ficha?ref=canonical%3Asubclass%3Afiend")
    browser.click("Progresión",".reading-tabs")
    browser.wait("document.querySelector('main').innerText.includes('Según el nivel del personaje')")
    browser.capture(output/"08-competencia-heredada.png")
    covered.append("Progresión de subclase → competencia heredada sin puntuación inventada")

    chrome.route(browser,"#ficha?ref=canonical%3Aclass%3Aartificer")
    browser.click("Recursos",".reading-tabs")
    browser.wait("document.querySelector('main h1')?.textContent==='Artífice' && document.querySelector('main').innerText.includes('Objetos imbuidos')")
    browser.click("Editar")
    browser.field("Nombre en español","Artífice de prueba")
    browser.click("Guardar borrador")
    browser.wait("location.hash.includes('draft%3A') && document.querySelector('main h1')?.textContent==='Artífice de prueba'")
    browser.click("Editar")
    browser.field("Nombre en español","Artífice de prueba revisado")
    browser.click("Guardar borrador")
    browser.wait("document.querySelector('main h1')?.textContent==='Artífice de prueba revisado'")
    browser.click("Historial",".reading-tabs")
    browser.click("Historial de versiones")
    browser.click("Comparar","main table tbody tr:last-child")
    browser.click("Restaurar esta versión","main table tbody tr:last-child")
    browser.click("Confirmar","#confirm")
    browser.wait("document.querySelector('main h1')?.textContent==='Artífice de prueba'")
    covered.append("Artífice → edición privada del perfil unificado → historial → restauración")

    chrome.route(browser,"#fichas?category=weapon")
    browser.click("Nueva arma")
    browser.field("Nombre en español","Arma personal de verificación")
    browser.click("Guardar borrador")
    browser.wait("location.hash.includes('draft%3A') && document.querySelector('main h1')?.textContent==='Arma personal de verificación'")
    covered.append("Creación directa de homebrew desde una categoría")
    return covered


if __name__=="__main__":
    chrome.main(["--backup",str(BACKUP),"--output",str(OUT),*sys.argv[1:]],flow=test_flows,
                report_name="NAVEGADOR_01C3B1B.json")
