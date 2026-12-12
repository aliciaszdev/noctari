"""Verify the C1 local report and the unchanged Studio in an isolated browser."""
import json
import sys

import studio_browser_01c3b1a as chrome


REPORT = chrome.ROOT/"05_Datos/Informes/Privados/01c3b2a/c1"
BACKUP = chrome.ROOT/"05_Datos/Backups/01c3b2a-c1/studio.sqlite"


def flows(browser, url, output):
    browser.command("Emulation.setDeviceMetricsOverride",width=1440,height=980,deviceScaleFactor=1,mobile=False)
    browser.command("Network.enable")
    browser.command("Network.setBlockedURLs",urls=["https://*"])
    browser.command("Page.navigate",url=(REPORT/"COBERTURA_C1.html").as_uri())
    browser.wait("document.querySelector('#count')?.textContent==='836 filas'")
    browser.evaluate("category.value='spell';category.dispatchEvent(new Event('input'))")
    browser.wait("document.querySelector('#count')?.textContent==='523 filas'")
    data = json.loads((REPORT/"COBERTURA_C1.json").read_text(encoding="utf-8"))
    count = data["by_category"]["spell"]["absent"]
    browser.evaluate("document.getElementById('status').value='absent';document.getElementById('status').dispatchEvent(new Event('input'))")
    browser.wait(f"document.querySelector('#count').textContent==='{count} filas'")
    browser.capture(output/"01-c1-ausencias.png")
    browser.command("Page.navigate",url=url)
    browser.wait("document.querySelector('main h1')?.textContent==='Compendium Studio'")
    chrome.route(browser,"#ficha?ref=canonical%3Asubclass%3Atce-caballero-runico&tab=progression")
    browser.wait("document.querySelector('main h1')?.textContent==='Caballero Rúnico' && document.querySelector('.reading-pane')?.innerText.includes('Nivel')")
    browser.capture(output/"02-c1-regresion-runas.png")
    for ref,spanish,english in (("replicante","Replicante","Changeling"),("cambiante","Cambiante","Shifter")):
        chrome.route(browser,"#ficha?ref=canonical%3Arace%3Ampmm-"+ref)
        browser.wait(f"document.querySelector('main h1')?.textContent==={json.dumps(spanish)}")
        browser.click("EN","header")
        browser.wait(f"document.querySelector('main h1')?.textContent==={json.dumps(english)}")
        assert not browser.evaluate("performance.getEntriesByType('resource').some(r=>!r.name.startsWith(location.origin))")
        browser.click("ES","header")
    return ["Informe C1 abierto desde disco y filtro de 523 conjuros con sus ausencias.",
            "Caballero Rúnico conserva su progresión local.",
            "Cambiante y Replicante conservan sus nombres bilingües con HTTPS bloqueado."]


if __name__=="__main__":
    chrome.main(["--backup",str(BACKUP),"--output",str(REPORT/"navegador"),*sys.argv[1:]],flow=flows,
                report_name="NAVEGADOR_C1.json")
