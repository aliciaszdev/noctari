"""Vocabulario y validaciones compartidos por los servicios de Studio."""
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "05_Datos"
REPORTS = DATA / "Auditoria/reports"
WORK = DATA / "Informes/Privados/01c3b1"
BASELINE = DATA / "Backups/antes-fase-01c3b1.sqlite"
DATABASE = DATA / "Compendio/noctari_compendium.sqlite"
REVISION = "5ba97ce8758d2d9265837ae96ab48184caadac8f686919e3b8ab2130f54102b1"
REFERENCE_COMMIT = "3a0aa2538d074e1a32ccff2d0fc0457758aa1308"
BOOKS = {"phb":"Manual del Jugador","dmg":"Guía del Dungeon Master","mm":"Manual de Monstruos",
         "xge":"Guía de Xanathar","tce":"El caldero de Tasha","mpmm":"Monstruos del Multiverso"}
ISSUE_ACTIONS = {
    "correct":"Confirmar lectura", "extraction_error":"Registrar error de extracción",
    "erratum":"Registrar errata documental", "propose":"Proponer corrección", "accept":"Confirmar propuesta",
    "pending":"Mantener pendiente", "reject":"Rechazar propuesta", "block":"Mantener bloqueado",
    "reopen":"Reabrir revisión",
}
IDENTITY_ACTIONS = {
    "equivalent":"Identidad equivalente","new":"Nueva identidad","variant":"Variante",
    "revision":"Revisión","component":"Componente","reference":"Referencia documental",
    "rejected":"Rechazada","pending":"Pendiente",
}
FIELDS = {
    "spell":[("level","Nivel","integer"),("school","Escuela","text"),("casting_time","Lanzamiento","text"),
             ("range","Alcance","text"),("components","Componentes","text"),("duration","Duración","text"),
             ("ritual","Ritual","boolean"),("concentration","Concentración","boolean"),
             ("paragraphs","Descripción","lines"),("higher_levels","A niveles superiores","lines")],
    "creature":[("size_and_type","Tamaño y tipo","text"),("armor_class","Clase de armadura","integer"),
                ("hit_points","Puntos de golpe","integer"),("speed_text","Velocidad","text"),
                ("challenge_rating","Desafío","number"),("paragraphs","Descripción","lines"),
                ("actions","Acciones","objects"),("reactions","Reacciones","objects"),
                ("legendary_actions","Acciones legendarias","objects")],
    "class":[("hit_dice","Dado de golpe","text"),("armor_proficiency","Armaduras","text"),
             ("weapon_proficiency","Armas","text"),("saving_throws","Salvaciones","text"),
             ("skills","Habilidades","lines"),("paragraphs","Descripción","lines")],
    "subclass":[("level","Nivel de acceso","integer"),("paragraphs","Descripción","lines"),
                ("benefits","Rasgos","lines")],
    "magic_item":[("rarity","Rareza","text"),("attunement","Sintonización","text"),
                  ("charges","Cargas","integer"),("paragraphs","Descripción","lines")],
    "equipment":[("price","Precio","price"),("weight","Peso","weight"),("damage","Daño","text"),
                 ("armor_class","Clase de armadura","integer"),("properties","Propiedades","text"),
                 ("paragraphs","Descripción","lines")],
    "table":[("column_keys","Columnas","lines"),("rows","Filas","grid"),("documentary_owner","Propietario","text")],
}
for key in ("armor","weapon","shield","tool"):
    FIELDS[key] = FIELDS["equipment"]
for ability,label in zip(("strength","dexterity","constitution","intelligence","wisdom","charisma"),
                         ("Fuerza","Destreza","Constitución","Inteligencia","Sabiduría","Carisma")):
    FIELDS["creature"].insert(5,(f"abilities.{ability}",label,"ability"))
ACCESS = {
    "learn":"Disponible para aprender","prepare":"Disponible para preparar","known":"Conocido","prepared":"Preparado",
    "always_prepared":"Siempre preparado","granted":"Concedido por rasgo","optional":"Acceso opcional",
    "expanded":"Lista ampliada","item":"Lanzamiento mediante objeto","no_slots":"Sin gastar espacios","limited":"Usos limitados",
    "resource":"Recurso independiente",
}
LINKS = {
    "subclass":("Clase y subclase",("class",),("subclass",)),
    "spell_access":("Acceso a conjuro",("class","subclass","class_feature","racial_trait","race","subrace",
                                       "feat","magic_item","equipment","rule_section","rule"),("spell",)),
    "racial_trait":("Raza y rasgo",("race","subrace","lineage"),("racial_trait","class_feature","rule_section")),
    "prerequisite":("Dote y prerrequisito",("feat",),()),
    "summon":("Conjuro e invocación",("spell",),("creature","summon")),
    "attunement":("Requisito de sintonización",("magic_item",),()),
    "resource":("Rasgo y recurso",("class_feature","racial_trait","feat","magic_item"),("resource","rule_section")),
    "class_level":("Rasgo y nivel",("class_feature","racial_trait","feat"),("progression","class","subclass")),
    "progression":("Clase y progresión",("class","subclass"),("progression","table")),
    "action":("Criatura y acción",("creature","summon"),("action","class_feature","rule_section")),
    "lair":("Criatura y guarida",("creature",),("lair","rule_section")),
    "base_item":("Objeto mágico y objeto base",("magic_item",),("equipment","weapon","armor","shield","tool")),
    "optional":("Contenido afectado por regla opcional",("rule","rule_section"),()),
    "equipment":("Equipo de criatura",("creature","npc"),("equipment","weapon","armor","shield","magic_item")),
    "proficiency":("Concede competencia",("class","subclass","race","subrace","background","feat","class_feature",
                                         "racial_trait","rule"),("proficiency","equipment_category","ability","skill")),
    "equipment_category":("Categoría de equipamiento",("weapon","armor","shield","equipment","tool","vehicle"),
                          ("equipment_category",)),
}


class Invalid(ValueError):
    """Petición inválida o no aplicable."""


class Missing(Invalid):
    """Registro inexistente."""


class Conflict(Invalid):
    """Estado desactualizado o con dependencias."""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def folded(value):
    return "".join(char for char in unicodedata.normalize("NFKD",str(value or "").casefold())
                   if not unicodedata.combining(char))


def compact(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def required(value, label, maximum=4000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:
        raise Invalid(f"Indica {label} (hasta {maximum} caracteres).")
    return value.strip()


def literal_like(value):
    return "%" + folded(value).replace("\\","\\\\").replace("%","\\%").replace("_","\\_") + "%"


def number(value, lower, upper, label):
    if not isinstance(value,(int,float,str)) or isinstance(value,bool):
        raise Invalid(f"{label} debe ser un número entero entre {lower} y {upper}.")
    if isinstance(value,str) and not re.fullmatch(r"[+-]?\d+",value):
        raise Invalid(f"{label} debe ser un número entero entre {lower} y {upper}.")
    result = int(value)
    if not lower<=result<=upper or isinstance(value,float) and result!=value:
        raise Invalid(f"{label} debe ser un número entero entre {lower} y {upper}.")
    return result
