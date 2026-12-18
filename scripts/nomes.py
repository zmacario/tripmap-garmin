"""Nomes vindos de bases oficiais: tudo em maiúsculas vira "Nome Próprio", com partículas em minúsculas."""
import re

PREPOSICOES = {"de", "del", "y", "e", "da", "do", "das", "dos", "en", "al"}
ARTIGOS = {"el", "la", "las", "los"}   # minúsculo só depois de preposição: "de la Comuna", mas "El Chaltén"
SIGLAS = {"SAPU", "SAR", "SUR", "SAMU", "CESFAM", "CECOSF", "CAPS", "UPA", "APS", "CIC", "CRS", "CDT", "UBS", "PS",
          "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "SRL", "SA"}


def nome_proprio(s):
    s = " ".join((s or "").split())
    if not s:
        return s
    maius = sum(c.isupper() for c in s) > 0.7 * sum(c.isalpha() for c in s)
    out = []
    for i, p in enumerate(s.split(" ")):
        nu = re.sub(r"[^\w]", "", p)
        if maius and nu.upper() in SIGLAS:
            out.append(p.upper())
        elif i and (p.lower() in PREPOSICOES or (p.lower() in ARTIGOS and out[-1] in ("de", "en", "a"))):
            out.append(p.lower())
        elif maius:
            out.append("-".join(x[:1].upper() + x[1:].lower() for x in p.split("-")))
        else:
            out.append(p)
    r = " ".join(out)
    return re.sub(r"\(([a-z])", lambda m: "(" + m.group(1).upper(), r)
