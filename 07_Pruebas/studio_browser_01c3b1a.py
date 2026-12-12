"""Exercise the real Studio UI in an isolated Chrome profile and SQLite copy."""
import argparse
import base64
import json
import os
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import closing, suppress
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT/"05_Datos/Backups/01c3b1a/studio.sqlite"
DEFAULT_OUTPUT = ROOT/"05_Datos/Informes/Privados/01c3b1a/navegador"
CHROME = Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Google/Chrome/Application/chrome.exe"
MARKER = "Arma de prueba Studio"


def until(action, description, timeout=15):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        if outcome := action():
            return outcome
        time.sleep(0.13)
    raise TimeoutError(description)


class Browser:
    def __init__(self, address):
        endpoint = urlsplit(address)
        self.net = socket.create_connection((endpoint.hostname,endpoint.port),timeout=15)
        self.reader = self.net.makefile("rb")
        key = base64.b64encode(os.urandom(16)).decode()
        self.net.sendall((f"GET {endpoint.path} HTTP/1.1\r\nHost: {endpoint.netloc}\r\nConnection: Upgrade\r\n"
                          f"Upgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n").encode())
        if b" 101 " not in self.reader.readline():
            raise RuntimeError("Chrome rechazó la sesión local de prueba.")
        while self.reader.readline() not in (b"",b"\r\n"):
            pass
        self.serial = 0

    def command(self, method, **params):
        self.serial += 1
        data = json.dumps({"method":method,"params":params,"id":self.serial}).encode()
        size = len(data)
        header = bytes([0x80+size]) if size<126 else b"\xfe"+struct.pack("!H",size)
        mask = os.urandom(4)
        self.net.sendall(b"\x81"+header+mask+bytes(value^mask[i%4] for i,value in enumerate(data)))
        chunks = []
        while True:
            frame = self.reader.read(2)
            if len(frame)!=2 or frame[0]&15==8:
                raise RuntimeError("Chrome cerró la prueba.")
            opcode, size = frame[0],frame[1]&127
            if size in (126,127):
                length_format = "!H" if size==126 else "!Q"
                size = struct.unpack(length_format,self.reader.read(struct.calcsize(length_format)))[0]
            chunks.append(self.reader.read(size))
            if opcode&128:
                response = json.loads(b"".join(chunks))
                chunks.clear()
                if response.get("id")==self.serial:
                    if "error" in response:
                        raise RuntimeError(response["error"])
                    return response.get("result")

    def evaluate(self, expression):
        result = self.command("Runtime.evaluate",expression=expression,returnByValue=True,awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def wait(self, expression):
        try:
            return until(lambda:self.evaluate(expression),expression)
        except TimeoutError as error:
            heading = self.evaluate("document.querySelector('main h1')?.textContent")
            failure = self.evaluate("document.querySelector('main [role=alert]')?.textContent")
            raise AssertionError((str(error),heading,failure)) from error

    def click(self, text, context="main"):
        query = ("[...document.querySelectorAll("+json.dumps(context+" :is(a,button,summary)")+")].find("
                 "element=>element.getClientRects().length&&element.textContent.trim()==="+json.dumps(text)+")")
        self.wait(query+"!=null")
        self.evaluate(query+".click()")

    def field(self, label, value, context="main"):
        target = ("[...document.querySelectorAll("+json.dumps(context+" label")+")]"
                  ".find(el=>el.getClientRects().length && el.firstChild?.textContent.trim()==="+json.dumps(label)+")")
        self.wait(target+"!=null")
        self.evaluate("((entry,value)=>{const field=entry.querySelector('input,select,textarea');"
                      "field.value=value;field.dispatchEvent(new Event('input',{bubbles:true}));"
                      "field.dispatchEvent(new Event('change',{bubbles:true}));})("
                      +target+","+json.dumps(value)+")")

    def capture(self, path):
        image = self.command("Page.captureScreenshot",format="png",fromSurface=True)
        path.write_bytes(base64.b64decode(image["data"]))

    def close(self):
        self.reader.close()
        self.net.close()


def route(browser, suffix):
    browser.evaluate("location.hash="+json.dumps(suffix))
    browser.wait("document.querySelector('main').getAttribute('aria-busy')==='false' && location.hash==="+json.dumps(suffix))


def test_flows(browser, url, output):
    covered = []
    browser.command("Emulation.setDeviceMetricsOverride",width=1440,height=960,deviceScaleFactor=1,mobile=False)
    browser.command("Page.navigate",url=url)
    browser.wait("document.querySelector('main h1')?.textContent==='Compendium Studio'")
    assert not browser.evaluate("document.querySelector('main').innerText.includes('NaN')")
    browser.capture(output/"01-panel.png")
    browser.click("Armas","#nav")
    browser.wait("document.querySelector('main h1')?.textContent==='Armas'")
    browser.field("Buscar","Alabarda")
    browser.click("Alabarda")
    browser.wait("document.querySelector('main h1')?.textContent==='Alabarda' && document.querySelector('main').innerText.includes('1d10 cortante')")
    browser.wait("document.querySelector('main').innerText.includes('6 libras')")
    browser.capture(output/"02-alabarda.png")
    browser.click("Editar")
    browser.click("Daño y efectos")
    browser.wait("document.querySelector('.formula-preview')?.textContent==='1d10 cortante'")
    browser.capture(output/"03-alabarda-editor.png")
    browser.click("Cancelar")
    covered.append("Armas → Alabarda → fórmula y peso cotejados → edición → cancelar")

    route(browser,"#fichas?category=weapon")
    browser.click("Nueva arma")
    browser.field("Nombre en español",MARKER)
    browser.field("Nombre en inglés","Studio Test Weapon")
    browser.field("Categoría de arma","custom")
    browser.field("Tipo de arma","melee")
    browser.click("Daño y efectos")
    browser.click("Añadir componente")
    browser.field("Tipo de daño","slashing",".repeat-list > .repeat-row:nth-child(1)")
    browser.field("Caras","10",".repeat-list > .repeat-row:nth-child(1)")
    browser.click("Añadir componente")
    context=".editor-tab:not([hidden]) > fieldset > .repeat-list > .repeat-row:nth-child(2)"
    browser.field("Tipo de daño","bludgeoning",context)
    browser.field("Cantidad","2",context)
    browser.field("Caras","5",context)
    browser.capture(output/"04-componentes.png")
    browser.click("Guardar cambios")
    browser.wait("location.hash.includes('draft%3A') && document.querySelector('main h1')?.textContent==="+json.dumps(MARKER))
    draft_hash = browser.evaluate("location.hash")
    browser.wait("document.querySelector('main').innerText.includes('1d10 cortante + 2d5 contundente')")
    browser.command("Page.reload")
    browser.wait("document.querySelector('main').innerText.includes('2d5 contundente')")
    browser.click("Duplicar")
    browser.click("Guardar cambios")
    browser.wait("location.hash!=="+json.dumps(draft_hash)+" && document.querySelector('main h1')?.textContent.endsWith('(copia)')")
    browser.click("Historial",".reading-tabs")
    browser.click("Archivar")
    browser.click("Confirmar","#confirm")
    browser.click("Restaurar")
    browser.click("Confirmar","#confirm")
    browser.wait("[...document.querySelectorAll('main a')].some(element=>element.textContent==='Editar')")
    covered.append("Homebrew → dos componentes → persistencia tras recargar → duplicación → archivo → restauración")

    route(browser,"#fichas?category=armor")
    browser.field("Buscar","Breastplate")
    browser.click("Coraza")
    browser.wait("document.querySelector('main h1')?.textContent==='Coraza' && document.querySelector('main').innerText.includes('CA base')")
    covered.append("Búsqueda bilingüe por Breastplate dentro de Armaduras")

    route(browser,"#fichas?category=spell")
    browser.click("Nuevo conjuro")
    browser.field("Nombre en español","Luz de prueba")
    browser.field("Nombre en inglés","Studio Test Light")
    browser.field("Nivel del conjuro","1")
    browser.field("Escuela de magia","evocation")
    browser.click("Traducciones")
    browser.field("Descripción","Texto local de prueba",'.editor-tab[aria-label="Traducciones"] fieldset:first-child')
    browser.field("Descripción","Local test text",'.editor-tab[aria-label="Traducciones"] fieldset:last-child')
    browser.click("Acceso y requisitos")
    browser.field("Busca la ficha","Mago")
    browser.click("Mago · Clases · Wizard")
    browser.field("Nivel de clase","3")
    browser.click("Vincular ficha")
    browser.field("Categoría relacionada","subclass")
    browser.field("Busca la ficha","Alma Divina")
    browser.click("Alma Divina · Subclases · Divine Soul")
    browser.field("Forma de acceso","always_prepared")
    browser.click("Vincular ficha")
    browser.click("Guardar cambios")
    browser.wait("location.hash.includes('draft%3A') && document.querySelector('main h1')?.textContent==='Luz de prueba'")
    browser.click("Editar")
    browser.click("Acceso y requisitos")
    browser.wait("document.querySelector('.editor-tab:not([hidden])').innerText.includes('Siempre preparado')")
    browser.capture(output/"07-acceso-conjuros.png")
    browser.click("Mago")
    browser.click("Conjuros",".reading-tabs")
    browser.wait("document.querySelector('main h1')?.textContent==='Mago' && "
                 "document.querySelector('main').innerText.includes('Luz de prueba')")
    covered.append("Conjuro bilingüe → requisitos de clase y subclase → relación visible desde ambos lados")

    route(browser,"#incidencias?severity=critical")
    browser.wait("[...document.querySelectorAll('main table a')].some(a=>a.textContent.includes('MIRMIDÓN ELEMENTAL DE AGUA'))")
    browser.click("MIRMIDÓN ELEMENTAL DE AGUA")
    browser.wait("document.querySelector('main').innerText.includes('Constitución 15 (+3)')")
    browser.click("Ver evidencia del campo","main .panel")
    browser.wait("document.querySelector('.pdf-sheet img')?.naturalWidth>200")
    browser.capture(output/"05-cotejo.png")
    context="main .review > .stack > section:first-child"
    browser.field("Acción de revisión","correct",context)
    browser.field("Justificación","Prueba desechable de navegador",context)
    browser.click("Guardar decisión",context)
    browser.wait("document.querySelector('main').innerText.includes('La lectura queda confirmada') && "
                 "document.querySelector('main form select[name=action]')?.value===''");
    browser.field("Acción de revisión","correct_ability",context)
    browser.field("Referencia de la evidencia","Ejemplar local, página física 194",context)
    browser.field("Justificación","Ejercicio local de aplicar la fórmula a la puntuación observada",context)
    browser.click("Guardar decisión",context)
    browser.wait("document.querySelector('main').innerText.includes('Corregida en la versión de trabajo')")
    browser.field("Acción de revisión","undo",context)
    browser.field("Justificación","Deshacer la decisión de prueba",context)
    browser.click("Guardar decisión",context)
    browser.wait("!document.querySelector('main').innerText.includes('Corregida en la versión de trabajo')")
    covered.append("Mirmidón → PDF → lectura confirmada → corrección local → deshacer")

    browser.command("Emulation.setDeviceMetricsOverride",width=390,height=844,deviceScaleFactor=1,mobile=True)
    route(browser,"#inicio")
    browser.wait("document.querySelector('main h1')?.textContent==='Compendium Studio'")
    browser.capture(output/"06-panel-movil.png")
    covered.append("Panel móvil en Chrome a 390 px")
    return covered


def main(argv=None, flow=test_flows, report_name="NAVEGADOR_01C3B1A.json", allow_restart=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome",type=Path,default=CHROME)
    parser.add_argument("--backup",type=Path,default=BACKUP)
    parser.add_argument("--output",type=Path,default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        temp = Path(directory)
        studio_db = temp/"studio.sqlite"
        with (closing(sqlite3.connect(args.backup.resolve().as_uri()+"?mode=ro",uri=True)) as source,
              closing(sqlite3.connect(studio_db)) as copy):
            source.backup(copy)
        flags = getattr(subprocess,"CREATE_NO_WINDOW",0)
        processes = []
        browser = None
        launches = 0

        def start_studio():
            nonlocal launches
            launches += 1
            trace = temp/f"studio-{launches}.log"
            with trace.open("w",encoding="utf-8") as log:
                process = subprocess.Popen([sys.executable,"-X","utf8","-u","06_Aplicacion/studio.py",
                    "--workspace",str(studio_db),"--no-browser","--port","0"],cwd=ROOT,
                    stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
            processes.append(process)

            def endpoint():
                for line in trace.read_text(encoding="utf-8").splitlines():
                    if "http://127.0.0.1:" in line:
                        return line[line.index("http://"):]
                if process.poll() is not None:
                    raise RuntimeError(trace.read_text(encoding="utf-8"))
                return None

            return process,until(endpoint,"Arranque de Studio")

        def restart_studio():
            nonlocal studio_process
            previous_pid = studio_process.pid
            if os.name=="nt":
                # The venv launcher and its Python child belong to the isolated test.
                subprocess.run(["taskkill.exe","/PID",str(studio_process.pid),"/T","/F"],
                               check=True,capture_output=True,creationflags=flags)
            else:
                studio_process.terminate()
            studio_process.wait(timeout=8)
            processes.remove(studio_process)
            studio_process,url = start_studio()
            if studio_process.pid==previous_pid:
                raise RuntimeError("Studio de prueba debe arrancar en otro proceso.")
            return url
        try:
            studio_process,url = start_studio()
            profile = temp/"chrome"
            processes.append(subprocess.Popen([str(args.chrome),"--headless","--disable-gpu",
                "--no-first-run","--remote-debugging-port=0","--user-data-dir="+str(profile),"about:blank"],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags))
            devtools = profile/"DevToolsActivePort"
            def debug_port():
                with suppress(OSError):
                    lines = devtools.read_text().splitlines()
                    if lines:
                        return lines[0]
                return None

            port = until(debug_port,"Arranque de Chrome")
            def chrome_tab():
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list",timeout=2) as response:
                        return next((entry for entry in json.load(response) if entry["type"]=="page"),None)
                except (OSError,ValueError):
                    return None
            tab = until(chrome_tab,"Conexión al Chrome de prueba")
            browser = Browser(tab["webSocketDebuggerUrl"])
            covered = flow(browser,url,args.output,restart_studio) if allow_restart else flow(browser,url,args.output)
            result = {"browser":browser.command("Browser.getVersion"),"scenarios":covered,
                      "workspace":"copia desechable del respaldo de Studio","status":"pass"}
            (args.output/report_name).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False))
        finally:
            if browser:
                browser.close()
            for process in reversed(processes):
                process.terminate()
                with suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=5)


if __name__=="__main__":
    main()
