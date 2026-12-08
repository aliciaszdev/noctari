"""Reconstrucción prudente de texto documental y análisis de menciones."""
import re
import unicodedata


_DIGIT = r"[0-9lIOo]"
_DICE = re.compile(rf"(?<![\w])({_DIGIT}{{1,3}})\s*[dD]\s*({_DIGIT}{{1,3}})(?![\w])")
_DC = re.compile(rf"(?<![\w])(CD\s+)({_DIGIT}{{1,2}})(?![\w])",re.I)
_FREQUENCY = re.compile(r"\b([0-9lI])\s*[fFjJ/]\s*d[ií]a\b",re.I)
_DICE_SIDES = {4,6,8,10,12,20,100}
_DIGITS = str.maketrans("LlIiOo","111100")
_DAMAGE = r"ácido|contundente|cortante|frío|fuego|fuerza|necrótico|perforante|psíquico|radiante|relámpago|trueno|veneno"
_DAMAGE_RE = re.compile(rf"\bdaño(?:s)?\s+(?:de\s+(?:tipo\s+)?)?({_DAMAGE})\b",re.I)
_GUARDS = {
    "immunity":r"\binmun(?:e|es|idad|idades)\b",
    "resistance":r"\bresistencia(?:s)?\b",
    "vulnerability":r"\bvulnerabil(?:idad|idades)\b",
    "prevention":r"\b(?:evita|previene|reduce\s+a\s+cero|reduce\s+a\s+0)\b",
    "modification":r"\b(?:reduce|aumenta|cambia|sustituye|modifica|adicional)\b",
    "received":r"\b(?:sufres|recibes|recibido|sufrido)\b",
    "dealt":r"\b(?:inflige|causa|infliges|sufrirá[n]?|sufre[n]?|recibe[n]?|impacto)\b",
}


def _changes(regex,text,transform,kind,reason):
    changes = []

    def replace(match):
        fixed = transform(match)
        if fixed!=match[0]:
            changes.append({"original":match[0],"value":fixed,"rule":kind,"reason":reason,
                            "confidence":"inferred","review":"pending"})
        return fixed

    return regex.sub(replace,text),changes


def normalize_operands(raw):
    """Corrige solo glifos compatibles con operandos dentro de una gramática explícita."""
    def dice(m):
        count,sides = (int(value.translate(_DIGITS)) for value in (m[1],m[2]))
        if sides not in _DICE_SIDES or count<1 or (not any(c.isdigit() for c in m[0]) and count!=1):
            return m[0]
        # A number already observed stays as printed, including any spacing.
        return f"{count}d{sides}" if any(c in "lIOo" for c in m[1]+m[2]) else m[0]

    def dc(m):
        number = int(m[2].translate(_DIGITS))
        return m[1]+str(number) if 5<=number<=35 and not m[2].isdigit() else m[0]

    def frequency(m):
        return m[1].translate(_DIGITS)+"/día" if "/" not in m[0] or not m[1].isdigit() else m[0]

    value,records = _changes(_DICE,raw,dice,"dice_glyph","Glifo en una tirada con cantidad positiva y dado habitual.")
    value,extra = _changes(_DC,value,dc,"dc_glyph","Glifo tras el marcador documental CD.")
    records.extend(extra)
    value,extra = _changes(_FREQUENCY,value,frequency,"frequency_glyph","Glifo en una frecuencia diaria explícita.")
    records.extend(extra)
    return value,records


def distance_mentions(text):
    """Cantidad y unidad impresas, con equivalencia métrica del reglamento cuando es exacta."""
    pattern = r"(?<![\w/])(\d+(?:[,.]\d+)?)\s*(pies|pie|ft|metros?|millas?|casillas?|m)\b"
    result = []
    for m in re.finditer(pattern,text,re.I):
        original = m[2].lower()
        unit = ("feet" if original in ("pie","pies","ft") else "meters" if original in ("m","metro","metros")
                else "squares" if original.startswith("casilla") else "miles")
        amount = float(m[1].replace(",","."))
        row = {"amount":int(amount) if amount.is_integer() else amount,"unit":unit,"original":m[0]}
        if unit=="feet" and amount%5==0 or unit=="meters" and amount%1.5==0 or unit=="squares" and amount.is_integer():
            row["grid_squares"] = int(amount/5 if unit=="feet" else amount/1.5 if unit=="meters" else amount)
            row["equivalence"] = "2014_grid"
        result.append(row)
    return result


def semantic_mentions(text):
    """Etiquetas documentales. Una mención sin verbo suficiente queda sin clasificar."""
    output = []
    for clause in re.split(r"(?<=[.!?;])\s+|\n+",text):
        for match in _DAMAGE_RE.finditer(clause):
            before = clause[:match.start()]
            nearby = re.split(r",|\bpero\b|\baunque\b",before)[-1][-100:]
            # Immunity can be introduced right after the noun phrase.
            following = clause[match.end():match.end()+42]
            role = next((role for role,pattern in _GUARDS.items()
                         if re.search(pattern,nearby,re.I)),None)
            if role is None and re.search(r"\b(?:es|son|se vuelven)\s+inmun",following,re.I):
                role = "immunity"
            output.append({"role":role or "mention","damage_type":match[1].lower(),"text":clause})
        for role,pattern in (
            ("healing",r"\brecuper\w*.{0,26}\bpuntos de golpe\b(?! temporales)"),
            ("temporary_hp",r"\bpuntos de golpe temporales\b"),
            ("teleport",r"\bteletransport\w+\b"),("movement",r"\b(?:desplaz|empuj|arrastra)\w+\b"),
            ("summoning",r"\b(?:invocas|convocas|conjuras)\b"),("transformation",r"\btransforma\w*\b"),
            ("condition_change",r"\b(?:queda|permanece|deja de estar)\s+(?:apresad|envenenad|cegad|aturdid|hechizad|inconscient)\w*"),
        ):
            if re.search(pattern,clause,re.I):
                output.append({"role":role,"text":clause})
    return output


def clean_title(raw):
    # Small capitals are represented by mixed font sizes and OCR often inserts punctuation.
    # Keep short lexical fragments until the original document can resolve them.
    value = unicodedata.normalize("NFC",raw)
    value = re.sub(r"(?<=[A-ZÁÉÍÓÚÜÑ])[,](?=[A-ZÁÉÍÓÚÜÑ])","",value)
    return " ".join(value.split())
