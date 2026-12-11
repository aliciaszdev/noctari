import json
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname


def actual(report, code, default):
    return next((row["actual"] for row in report["checks"] if row["id"]==code and row["actual"] is not None),default)


def make_queue(report,folder):
    if report["phase"]=="01C3A":
        rows = actual(report,"MASS-005",{}).get("rows",[])
        quality = {p["id"]:p for p in actual(report,"CLOSE-004",{}).get("profiles",[])}
        queue = [{**row,"kind":row["severity"],
                  "dependencies":quality.get(row["candidate_id"],{}).get("dependencies",[])}
                 for row in rows]
        critical = [row for row in queue if row["severity"]=="critical"]
        for row in queue:
            row["render_status"] = "disponible mediante página y coordenadas locales"
            if row["code"]=="ability_modifier_inconsistent" and row["source_id"]=="mpmm" and row["physical"]==104:
                row["alternatives"] = ["conservar la lectura impresa", "decisión editorial documentada del propietario"]
        if critical:
            render(critical,actual(report,"DOC-011",[]),folder)
        return queue
    queue = []
    initial = {r["candidate_id"]:r for r in actual(report,"B-CMP-003",{}).get("rows",[]) if r["persists"]}
    for row in actual(report,"SEM-002",{}).get("rows",[]):
        precise = initial.get(row["candidate_id"],{})
        queue.append({"kind":"critical","source_id":row["source_id"],"physical":row["physical"],
                      "name":row["name"],"field":row["field"],"bbox":precise.get("bbox",row["bbox"]),
                      "observed":row["value"],"alternatives":["cotejar errata editorial o conservar lectura impresa"]})
        if report.get("closure") and row["code"]=="ability_modifier_inconsistent":
            queue[-1].update(printed=row["printed"],decision="Conservar el bloqueo o aprobar una resolución documentada "
                              "contra una fuente autorizada. Identificar cuál de los dos valores se corrige.")
    for table in actual(report,"TAB-001",[]):
        for cell in table["needs_review"]:
            if cell["status"]=="reconstructed":
                continue
            queue.append({"kind":"cell","source_id":table["source_id"],"physical":cell["physical"],
                          "name":table["name"],"field":f"fila {cell['row_no']} columna {cell['column_no']}",
                          "bbox":cell["bbox"],"observed":cell["value"],
                          "alternatives":["vacío documentado","glifo no leído","valor desplazado"]})
    for result in actual(report,"B-CMP-006",{}).get("rows",[]):
        if result["classification"]!="continuation_or_header_requires_crosscheck":
            continue
        cell = result["before"]
        queue.append({"kind":"historical_cell","source_id":cell["source_id"],"physical":cell["physical"],
                      "name":cell["name"],"field":f"fila histórica {cell['row_no']} columna {cell['column_no']}",
                      "bbox":cell["bbox"],"observed":cell["raw"],"alternatives":["cabecera","continuación de celda","glifo ausente"]})
    for page in actual(report,"DOC-002",[]):
        if page.get("visual_status"):
            continue
        queue.append({"kind":"page_classification","source_id":page["source_id"],"physical":page["physical"],
                      "name":"Ilustración o escaneo","observed":page["classification"],"bbox":None,
                      "alternatives":["ilustración sin texto reglamentario","página escaneada con texto"]})
    for row in report["checks"]:
        data = row["actual"]
        if row["status"]!="FAIL" or "-REG-" not in row["id"] or not isinstance(data,dict) or "after" not in data:
            continue
        fields = [f for f in data["after"]["fields"] if not f["passed"]]
        queue.append({"kind":"regression","source_id":data["source_id"],"physical":data["physical"],
                      "name":data["name"],"field":[f["field"] for f in fields] or ["presencia o categoría"],
                      "bbox":data.get("manual_bbox") or data["after"]["bbox"],"observed":[f["actual"] for f in fields],
                      "alternatives":[f["expected"] for f in fields],"id":row["id"]})
    if queue:
        render(queue,actual(report,"DOC-011",[]),folder)
    return queue


def render(queue, sources, folder):
    try:
        import pymupdf
    except ImportError:
        for row in queue:
            row["render_status"] = "PyMuPDF no está instalado"
        return
    paths = {book["source_id"]:Path(url2pathname(urlparse(book["uri"]).path)) for book in sources if book.get("uri")}
    crops = folder/"recortes"
    crops.mkdir(exist_ok=True)
    with ExitStack() as stack:
        documents = {}
        for index,row in enumerate(queue,1):
            source = row["source_id"]
            if source not in paths:
                row["render_status"] = "ejemplar local sin huella comprobada"
                continue
            if source not in documents:
                documents[source] = stack.enter_context(pymupdf.open(paths[source]))
            page = documents[source][row["physical"]-1]
            bounds = row["bbox"]
            if isinstance(bounds,str):
                bounds = json.loads(bounds)
            if not bounds and row["kind"]=="regression":
                hits = page.search_for(row["name"].upper()) or page.search_for(row["name"])
                if len(hits)==1:
                    bounds = tuple(hits[0])
            if bounds:
                clip = (pymupdf.Rect(bounds)+(-8,-9,30,34)) & page.rect
                scale = min(3,800/max(clip.width,clip.height,1))
            elif row["kind"]=="page_classification":
                clip = page.rect
                scale = 185/max(clip.width,clip.height)
            else:
                row["render_status"] = "rótulo sin coordenadas unívocas"
                continue
            file = crops/f"{index:03}-{source}-{row['physical']}.png"
            page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),clip=clip,alpha=False).save(file)
            row["crop"] = file.relative_to(folder).as_posix()
            row["crop_bbox"] = list(clip)
            row["render_status"] = "local"
