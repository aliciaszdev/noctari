"""Download only explicitly approved 2014 sources to the local original store."""
import json
import time
import urllib.request
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlparse

from common import DATA, ORIGINALS, decode, sha, write_json


def fetch(url, accept):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "Noctari/0.1"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def acquire(selected, refresh=False):
    config = decode(DATA / "Esquemas/acquisition.json")
    errors = []
    for source_id in selected or config:
        directory = ORIGINALS / source_id
        manifest_path = directory / "acquisition.json"
        manifest = decode(manifest_path) if manifest_path.exists() else {}
        for filename, url in config[source_id].items():
            path = directory / filename
            if path.exists() and not refresh and filename in manifest:
                if sha(path) != manifest[filename]["sha256"]:
                    errors.append([source_id, filename, "Hash local distinto del manifiesto"])
                continue
            try:
                data = fetch(url, "application/json" if filename.endswith(".json") else "*/*")
                if filename.endswith(".pdf") and not data.startswith(b"%PDF-"):
                    raise ValueError("La respuesta no es un PDF")
                if filename.endswith(".json"):
                    parsed = json.loads(data)
                    if not isinstance(parsed, (list, dict)):
                        raise ValueError("La respuesta JSON no es un catálogo")
                if path.exists() and data != path.read_bytes():
                    raise ValueError("El original cambió. Registre la nueva adquisición con otro archivo.")
                if not path.exists():
                    save(path, data)
                manifest[filename] = {"url": url, "sha256": sha(path),
                                      "acquired": datetime.now().astimezone().isoformat(timespec="seconds")}
                write_json(manifest_path, manifest)
            except (OSError, ValueError) as error:
                errors.append([source_id, filename, str(error)])
    return errors


def open5e(endpoints, document="srd-2014", *, directory=None):
    if document != "srd-2014":
        raise ValueError("Solo se admite el SRD de 2014")
    directory = directory or ORIGINALS / "open5e"
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "acquisition.json"
    manifest = decode(manifest_path) if manifest_path.exists() else {}
    errors = []
    for endpoint in endpoints:
        query = urlencode({"document__key__in": document, "limit": 100, "format": "json"})
        url = f"https://api.open5e.com/v2/{endpoint}/?{query}"
        next_url, visited, total, found = url, set(), None, 0
        try:
            while next_url:
                parsed = urlparse(next_url)
                parameters = parse_qs(parsed.query)
                if (parsed.scheme != "https" or parsed.netloc != "api.open5e.com"
                        or parsed.path != f"/v2/{endpoint}/"
                        or (parameters.get("document__key__in") or parameters.get("document__key")) != [document] or next_url in visited):
                    raise ValueError(f"Paginación fuera de la fuente autorizada: {next_url}")
                visited.add(next_url)
                filename = f"{endpoint}.{len(visited):03}.json"
                path = directory / filename
                if path.exists():
                    if filename not in manifest or sha(path) != manifest[filename]["sha256"]:
                        raise ValueError(f"Original previo sin verificar: {path.name}")
                    data = path.read_bytes()
                else:
                    data = fetch(next_url, "application/json")
                payload = json.loads(data)
                total = payload["count"] if total is None else total
                if payload["count"] != total or any(document_key(r) != document for r in payload["results"]):
                    raise ValueError("El documento o el recuento cambió durante la descarga")
                found += len(payload["results"])
                if not path.exists():
                    save(path, data)
                    manifest[filename] = {"url": next_url, "sha256": sha(path),
                                          "acquired": datetime.now().astimezone().isoformat(timespec="seconds")}
                    write_json(manifest_path, manifest)
                next_url = payload["next"]
            if found != total:
                raise ValueError(f"Recuento incompleto: {found} de {total}")
            write_json(directory / f"{endpoint}.complete.json", {"records": found, "pages": len(visited)})
        except (OSError, ValueError, KeyError, TypeError) as error:
            errors.append(["open5e", endpoint, str(error)])
    return errors


def document_key(record):
    value = record["document"]
    if isinstance(value, dict):
        return value.get("key")
    if isinstance(value, str):
        return value.rstrip("/").rsplit("/", 1)[-1]
    return None
