"""Read-only inventory inputs. Snapshots identify evidence, never catalogue entities."""
import csv
import hashlib
import io
import json
import os
import posixpath
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .model import Invalid, compact, now
from .reconcile_fields import name_key


MAX_XML_BYTES = 16 * 1024 * 1024
SNAPSHOT_SCHEMA = 1
NORMALIZED_NAMES = ("name_es","name_en","parent_es","parent_en","manual","classification","external_id","edition")


def _xml(archive, part):
    info = archive.getinfo(part)
    if info.file_size > MAX_XML_BYTES:
        raise Invalid("Una parte XML del inventario supera el límite de lectura.")
    content = archive.read(info)
    if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
        raise Invalid("El inventario XLSX contiene declaraciones XML externas.")
    return ET.fromstring(content)


def _rich_text(element):
    return "".join(node.text or "" for node in element.findall("{*}t") + element.findall("{*}r/{*}t"))


def _column(address):
    letters = re.fullmatch(r"([A-Z]+)[1-9][0-9]*",address or "")
    if not letters:
        raise Invalid("El inventario XLSX contiene una coordenada de celda inválida.")
    column = 0
    for letter in letters[1]:
        column = column*26+ord(letter)-ord("A")+1
    if column>16384:
        raise Invalid("El inventario XLSX contiene una columna fuera de rango.")
    return column-1


def _cell(cell, strings):
    kind = cell.get("t","n")
    value = cell.findtext("{*}v")
    if kind=="inlineStr":
        value = _rich_text(cell.find("{*}is"))
    elif value is not None:
        if kind=="s":
            index = int(value)
            if not 0<=index<len(strings):
                raise Invalid("El inventario XLSX contiene un índice de texto inválido.")
            value = strings[index]
        elif kind=="b":
            value = value=="1"
        elif kind=="n":
            value = int(value) if re.fullmatch(r"-?\d+",value) else float(value)
    formula = cell.find("{*}f")
    return value,formula.text if formula is not None and formula.text is not None else "" if formula is not None else None


def read_xlsx(contents):
    with zipfile.ZipFile(io.BytesIO(contents)) as archive:
        names = set(archive.namelist())
        book = _xml(archive,"xl/workbook.xml")
        relations = {row.get("Id"):row.get("Target") for row in _xml(archive,"xl/_rels/workbook.xml.rels")
                     if row.get("TargetMode")!="External" and row.get("Type","").endswith("/worksheet")}
        strings = [_rich_text(node) for node in _xml(archive,"xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
        sheets = {}
        for sheet in book.findall("{*}sheets/{*}sheet"):
            relation = next((value for key,value in sheet.attrib.items() if key.endswith("}id")),None)
            target = relations.get(relation)
            if not target:
                # Charts and external links are never treated as tabular input.
                continue
            part = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/"+target)
            if not part.startswith("xl/"):
                raise Invalid("La hoja del inventario apunta fuera del libro.")
            root = _xml(archive,part)
            rows = []
            for record in root.findall("{*}sheetData/{*}row"):
                cells = {}
                formulas = {}
                for cell in record.findall("{*}c"):
                    address = cell.get("r")
                    column = _column(address)
                    value,formula = _cell(cell,strings)
                    if value is not None:
                        cells[column] = value
                    if formula is not None:
                        formulas[column] = formula
                if cells or formulas:
                    rows.append((int(record.attrib["r"]),cells,formulas))
            sheets[sheet.attrib["name"]] = {"state":sheet.get("state","visible"),"rows":rows}
        active = sorted(name for name in names if any(piece in name.casefold()
                         for piece in ("vbaproject","externallink","activex","embeddings/","connections.xml")))
    return sheets,active


def read_csv(contents, delimiter):
    reader = csv.reader(io.StringIO(contents.decode("utf-8-sig"),newline=""),delimiter=delimiter,strict=True)
    rows = []
    while True:
        line = reader.line_num+1
        columns = next(reader,None)
        if columns is None:
            break
        values = {index:value for index,value in enumerate(columns) if value.strip()}
        if values:
            rows.append((line,values,{}))
    return {"CSV":{"state":"visible","rows":rows}},[]


def inspect(path, spec):
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if path.suffix.casefold()==".xlsx":
        sheets,active = read_xlsx(data)
    elif path.suffix.casefold()==".csv":
        sheets,active = read_csv(data,spec.get("delimiter",","))
    else:
        raise Invalid("El inventario debe estar en formato XLSX o CSV UTF-8.")
    facts,entries,auxiliary = {},[],[]
    for sheet_name,sheet in sheets.items():
        selection = spec["sheets"].get(sheet_name,{})
        rows = sheet["rows"]
        header_number = selection.get("header",1)
        header = next((values for line,values,_ in rows if line==header_number),{})
        column_names = {str(value).strip():index for index,value in header.items() if value is not None}
        mapping = {}
        for key,title in selection.get("columns",{}).items():
            if title not in column_names or list(header.values()).count(title)>1:
                raise Invalid(f"La columna {title} es ambigua o falta en {path.name}, hoja {sheet_name}.")
            mapping[key] = column_names[title]
        facts[sheet_name] = {"state":sheet["state"],"header_row":header_number,
                             "nonempty_rows":len(rows),"headers":list(header.values()),
                             "formulas":sum(len(cached) for _,_,cached in rows),
                             "mapped_rows":0}
        for line,values,formulas in rows:
            if line<=header_number:
                continue
            original = {str(header.get(index,f"#{index+1}")):value for index,value in sorted(values.items())}
            row = {"file":path.name,"sheet":sheet_name,"row":line,"original":original,
                   "formula_columns":[str(header.get(index,f"#{index+1}")) for index in formulas]}
            normalized = {key:values.get(index) for key,index in mapping.items()}
            if selection.get("category") and any(normalized.get(key) for key in ("name_es","name_en")):
                identifiers = {mapping[key] for key in ("name_es","name_en") if key in mapping}
                if identifiers & formulas.keys():
                    row["pending_formula_identity"] = True
                normal_keys = {key:name_key(normalized[key]) for key in NORMALIZED_NAMES if normalized.get(key)}
                row.update(category=selection["category"],values=normalized,keys=normal_keys,
                           role=selection.get("role","expected"))
                entries.append(row)
                facts[sheet_name]["mapped_rows"] += 1
            else:
                auxiliary.append(row)
    missing = spec["sheets"].keys()-sheets.keys()
    if missing:
        raise Invalid(f"Faltan hojas configuradas en {path.name}: {', '.join(sorted(missing))}.")
    version = hashlib.sha256(compact([SNAPSHOT_SCHEMA,digest,spec]).encode()).hexdigest()
    return {"schema":SNAPSHOT_SCHEMA,"file":path.name,"sha256":digest,"bytes":len(data),"version":version,
            "declared_ruleset":spec.get("ruleset"),
            "sheets":facts,"active_parts":active,
            "entries":entries,"auxiliary":auxiliary}


def snapshot(path, spec, register):
    report = inspect(path,spec)
    target = register/(report["version"]+".json")
    def saved_date():
        previous = json.loads(target.read_text(encoding="utf-8"))
        if previous.get("version")==report["version"] and previous.get("sha256")==report["sha256"]:
            return previous["observed_utc"]
        raise Invalid("La copia histórica del inventario no coincide con su huella.")
    if target.is_file():
        return {**report,"observed_utc":saved_date()}
    register.mkdir(parents=True,exist_ok=True)
    report["observed_utc"] = now()
    # Publish only a complete file and let concurrent callers reuse the first snapshot.
    with tempfile.NamedTemporaryFile(mode="w",dir=register,encoding="utf-8",delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(report,file,ensure_ascii=False,indent=2,allow_nan=False)
            file.write("\n")
        except Exception:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.link(temporary,target)
    except FileExistsError:
        report["observed_utc"] = saved_date()
    finally:
        temporary.unlink(missing_ok=True)
    return report
