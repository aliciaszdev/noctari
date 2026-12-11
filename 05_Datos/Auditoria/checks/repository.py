import re
import subprocess

from core.model import ROOT, Check, Outcome, expect
from checks.integrity import FAST


PROTECTED = re.compile(
    r"(^|/)(?:04_recursos|secrets|\.aws)(?:/|$)|^05_datos/(?:backups|informes/privados|"
    r"auditoria/(?:reports|baselines/privados)|fuentes_externas/(?:originales|normalizadas)|"
    r"homebrew|campanas)/|^01_documentacion/prompts/fase_|"
    r"(^|/)(?:\.env(?:\.|$)|id_(?:rsa|ed25519)|credentials(?:\.|$))|"
    r"\.(?:pdf|sqlite\w*|db(?:-[^/]+)?|jsonl|pem|key|pfx|p12|kdbx|credentials|zip)(?:$|[-.])|"
    r"^05_datos/informes/(?:[^/]+\.(?:json|csv)|resultados_locales\.md|comparativa_01b\.md)$|"
    r"(^|/)(?:AUDIT_REVIEW_[^/]+\.md|audit\.(?:json|html|md))$", re.I,
)

CREDENTIAL = re.compile(
    rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|"
    rb"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|"
    rb"(?:AKIA|ASIA)[A-Z0-9]{16}|sk-(?:proj-)?[A-Za-z0-9_\-]{32,}|"
    rb"https?://[^/\s:'\"]+:[^/\s@'\"]+@|"
    rb"\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[:=]\s*['\"][^'\"]{12,}['\"]",
    re.I,
)

IGNORE_PROBES = (
    "04_Recursos/01_Manuales/prueba.pdf", "05_Datos/Compendio/noctari_compendium.sqlite",
    "05_Datos/Backups/antes-noctari-auditor.sqlite", "05_Datos/Auditoria/reports/run/audit.json",
    "05_Datos/Auditoria/reports/run/AUDIT_REVIEW_01C2A.md",
    "05_Datos/Informes/phase01c2a_reference.json", "05_Datos/Informes/Privados/extraccion.txt",
    ".env", "secrets/prueba.txt",
)


def git(*args, timeout=15):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=timeout, check=False)


def output(*args):
    process = git(*args)
    if process.returncode:
        raise ValueError(f"Git no pudo ejecutar {args[0]} (estado {process.returncode}).")
    return process.stdout.decode("utf-8", errors="replace").strip()


def private_path(path):
    return (path != "05_Datos/Informes/pending_manuals.csv" and
            not path.endswith(("/.gitkeep", "/.env.example")) and bool(PROTECTED.search(path)))


def tracked_names(*args):
    return [path for path in output(*args).split("\0") if path]


def repository():
    origin = output("remote", "get-url", "origin")
    return {"branch": output("rev-parse", "--abbrev-ref", "HEAD"), "commit": output("rev-parse", "HEAD"),
            "origin": origin if "@" not in origin else "[URL con información de usuario]",
            "worktree": output("status", "--porcelain=v1", "--untracked-files=normal").splitlines()}


def remote(ctx):
    if ctx.args.offline:
        return Outcome("SKIPPED", None, "Consulta remota desactivada mediante --offline.")
    if ctx.git["origin"] != ctx.policy["repository"]:
        return Outcome("SKIPPED", None, "Solo se consulta el repositorio oficial.")
    try:
        replies = output("ls-remote", "--heads", "origin")
    except (ValueError, subprocess.TimeoutExpired) as error:
        return Outcome("SKIPPED", None, f"El remoto vivo no se pudo verificar. {error}")
    branches = {ref.removeprefix("refs/heads/"): sha for sha, ref in map(str.split, replies.splitlines())}
    live = branches.get(ctx.git["branch"])
    watched = dict(ctx.policy["branches"])
    if ctx.git["branch"] in ("fase/01c2b","fase/01c3a","fase/01c3b1"):
        watched["auditoria/noctari"] = ctx.policy["01c2b"]["auditor_parent"]
    if ctx.git["branch"] in ("fase/01c3a","fase/01c3b1"):
        watched["fase/01c2b"] = ctx.policy["01c3a"]["parent_commit"]
    if ctx.git["branch"]=="fase/01c3b1":
        watched["fase/01c3a"] = ctx.policy["01c3b1"]["parent_commit"]
    previous = {ref: branches.get(ref) for ref in watched}
    historical = {ref: bool(previous[ref]) and previous[ref].startswith(sha)
                  for ref, sha in watched.items()}
    actual = {"local": ctx.git["commit"], "remote": live, "historical": previous}
    ok = live == ctx.git["commit"] and all(historical.values())
    return Outcome("PASS" if ok else "FAIL", actual,
                   "" if ok else "Hay discrepancias con la rama auditada o las ramas históricas congeladas.")


def scan_changes(ctx):
    phase_b = ctx.git["branch"]=="fase/01c2b"
    phase_mass = ctx.git["branch"]=="fase/01c3a"
    studio = ctx.git["branch"]=="fase/01c3b1"
    base = (ctx.policy["01c3b1"]["parent_commit"] if studio else ctx.policy["01c3a"]["parent_commit"]
            if phase_mass else ctx.policy["01c2b"]["auditor_parent"]
            if phase_b else ctx.policy["branches"]["fase/01c2a"])
    ancestor = git("merge-base", "--is-ancestor", base, "HEAD").returncode == 0
    names = tracked_names("ls-files", "-z")
    history = tracked_names("log", "--format=", "--name-only", "-z", "--diff-filter=AM", "HEAD")
    protected = sorted({path for path in names + history if private_path(path)})
    committed = tracked_names("diff", "--name-only", "-z", "--diff-filter=ACMRT", f"{base}...HEAD") if ancestor else []
    staged = tracked_names("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT")
    paths = sorted(set(committed + staged))
    added_outside = [path for path in paths if not (
        path.startswith("05_Datos/Auditoria/") or path in (
            ".gitignore", "README.md", "CHANGELOG.md", "01_Documentacion/ESTADO.md", "07_Pruebas/test_auditor.py") or
        (phase_b or phase_mass) and (path.startswith(("05_Datos/Importadores/","05_Datos/Validaciones/",
                    "01_Documentacion/Auditorias/")) or path=="07_Pruebas/test_phase01c2a.py") or
        phase_mass and path=="AGENTS.md" or studio and (
            path.startswith(("06_Aplicacion/","03_Diseno/","01_Documentacion/Auditorias/","01_Documentacion/Arquitectura/"))
            or path in ("AGENTS.md","07_Pruebas/test_studio.py")))]
    suspicious = []
    for path in names:
        expression = f":{path}" if path in staged else f"HEAD:{path}"
        blob = git("show", expression)
        if blob.returncode and path not in staged:  # Entrada nueva presente en el índice.
            blob = git("show", f":{path}")
        if blob.returncode:
            suspicious.append({"path": path, "reason": "no se pudo leer el blob"})
        elif blob.stdout.startswith((b"%PDF-", b"SQLite format 3\x00")) or CREDENTIAL.search(blob.stdout):
            suspicious.append({"path": path, "reason": "firma de contenido protegido o patrón de credencial"})
    actual = {"protected_paths": protected, "suspicious_blobs": suspicious, "base_is_ancestor": ancestor,
              "introduced_or_staged": paths, "outside_auditor": added_outside}
    bad = bool(protected or suspicious or ((phase_b or phase_mass or studio or ctx.git["branch"]=="auditoria/noctari")
                                           and (not ancestor or added_outside)))
    return Outcome("FAIL" if bad else "PASS", actual,
                   "Revisar las rutas señaladas antes de publicar." if bad else "")


def checks(ctx):
    yield Check("GIT-001", "Origen, rama y commit local", "Git", "critical", ctx.policy["repository"],
                "git remote, rev-parse y status", lambda: Outcome(
                    "PASS" if ctx.git["origin"] == ctx.policy["repository"] else "FAIL", ctx.git,
                    "" if ctx.git["origin"] == ctx.policy["repository"] else "El remoto difiere del oficial."), FAST)
    yield Check("GIT-002", "Coincidencia con GitHub y conservación de ramas", "Git", "high",
                "HEAD local y remoto iguales, ramas históricas en sus commits", "git ls-remote --heads origin",
                lambda: remote(ctx))
    yield Check("GIT-003", "Árbol de trabajo limpio", "Git", "medium", [], "git status --porcelain",
                lambda: Outcome("WARNING", ctx.git["worktree"], "Hay cambios locales.")
                if ctx.git["worktree"] else expect([], []), FAST)
    yield Check("GIT-004", "Cambios, archivos protegidos y posibles secretos", "Git", "critical",
                "Rutas y blobs permitidos", "Índice, árbol e historial de nombres Git", lambda: scan_changes(ctx))
    yield Check("GIT-005", "Reglas de exclusión para datos y resultados locales", "Git", "critical",
                [], "git check-ignore", lambda: expect(
                    [path for path in IGNORE_PROBES if git("check-ignore", "--no-index", "-q", "--", path).returncode], []))
