#!/usr/bin/env python3
"""User-facing messages in the user's language (locales/<lang>.yaml); no gettext, which macOS does not ship.

Language: TRIPMAP_LANG (pt-BR, es, en; also pt, es_AR, en_US...), else the system language, else English.
On macOS the system language is the first of AppleLanguages (System Settings > General > Language & Region),
which holds in every context (Terminal, apps, agents); LANG only fills in when that cannot be read.
On Linux: LC_ALL, LC_MESSAGES, LANG.

Python:  from i18n import t, tn;  t("sheet.title"), tn("sheet.water_points", 3, n=3)
Shell:   scripts/i18n.py KEY [name=value ...]     scripts/i18n.py --lang   (resolved language)
         scripts/i18n.py --lang-local XX          (language of a country package, e.g. pe -> es)
A missing key falls back to English, then to the key itself: a message is never lost.
"""
import json, os, platform, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "locales"
IDIOMAS = ("en", "pt-BR", "es")
PADRAO = "en"
_cache, _lingua = {}, None


def normalizar(v):
    """'pt_BR.UTF-8', 'pt-PT', 'Portuguese' -> 'pt-BR'; 'es_CL' -> 'es'; anything else -> 'en' (or None if empty)."""
    v = (v or "").strip().split(".")[0].split("@")[0].replace("_", "-").lower()
    if not v or v in ("c", "posix"):
        return None
    if v.startswith("pt") or v.startswith("portug"):
        return "pt-BR"
    if v.startswith("es") or v.startswith("span"):
        return "es"
    return "en"


def lingua_sistema():
    if platform.system() == "Darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 timeout=5).stdout
            primeira = next((l.strip(' ",()') for l in out.splitlines() if l.strip(' ",()')), "")
            if normalizar(primeira):
                return normalizar(primeira)
        except (OSError, subprocess.SubprocessError):
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if normalizar(os.environ.get(var)):
            return normalizar(os.environ[var])
    return None


def lingua():
    global _lingua
    if _lingua is None:
        _lingua = normalizar(os.environ.get("TRIPMAP_LANG")) or lingua_sistema() or PADRAO
    return _lingua


def definir(lang):
    """Force a language (tests, or the local-language copy of the emergency block)."""
    global _lingua
    _lingua = normalizar(lang) or PADRAO


def _achatar(d, pre=""):
    out = {}
    for k, v in d.items():
        chave = f"{pre}{k}"
        if isinstance(v, dict) and not set(v) <= {"one", "other"}:
            out.update(_achatar(v, chave + "."))
        else:
            out[chave] = v
    return out


def ler_simples(texto):
    """The subset of YAML the catalogs use (nested keys, one-line scalars, plain or quoted), without pyyaml.
    tests/teste_idiomas.py checks that it reads every catalog exactly like pyyaml."""
    raiz = {}
    pilha = [(-1, raiz)]
    for linha in texto.splitlines():
        if not linha.strip() or linha.lstrip().startswith("#"):
            continue
        recuo = len(linha) - len(linha.lstrip())
        chave, _, valor = linha.strip().partition(":")
        chave, valor = chave.strip("\"'"), valor.strip()
        while pilha[-1][0] >= recuo:
            pilha.pop()
        if not valor:
            pilha[-1][1][chave] = {}
            pilha.append((recuo, pilha[-1][1][chave]))
        elif valor.startswith('"'):
            pilha[-1][1][chave] = json.JSONDecoder(strict=False).raw_decode(valor)[0]
        elif valor.startswith("'"):
            pilha[-1][1][chave] = valor[1:valor.rindex("'")].replace("''", "'")
        else:
            pilha[-1][1][chave] = valor.split(" #")[0].rstrip()
    return raiz


def catalogo(lang):
    if lang not in _cache:
        arq = LOCALES / f"{lang}.yaml"
        texto = arq.read_text(encoding="utf-8") if arq.exists() else ""
        try:
            import yaml
            d = yaml.safe_load(texto) or {}
        except ImportError:   # antes do setup (tripmap setup, tripmap doctor) ainda não há pyyaml
            d = ler_simples(texto)
        _cache[lang] = _achatar(d)
    return _cache[lang]


def _bruto(chave, lang):
    for l in (lang, PADRAO):
        v = catalogo(l).get(chave)
        if v is not None:
            return v
    return chave


def t(chave, lang=None, **kw):
    v = _bruto(chave, lang or lingua())
    if isinstance(v, dict):
        v = v.get("other", "")
    return str(v).format(**kw) if kw else str(v)


def tn(chave, n, lang=None, **kw):
    """Plural: the entry has 'one' and 'other'."""
    v = _bruto(chave, lang or lingua())
    if isinstance(v, dict):
        v = v.get("one" if n == 1 else "other", v.get("other", ""))
    return str(v).format(n=n, **kw)


def todas(chave):
    """The text of a key in every language (to read files written in another language, e.g. an old GPX)."""
    return [str(catalogo(l).get(chave)) for l in IDIOMAS if catalogo(l).get(chave) is not None]


def decimal(v, casas=1, lang=None):
    """Number with the language's decimal mark (comma in pt-BR and es)."""
    s = f"{v:.{casas}f}"
    return s.replace(".", ",") if (lang or lingua()) in ("pt-BR", "es") else s


def lingua_local(pacote):
    """Language of a country package (regions/<xx>/region.yaml 'idioma'), or None (no package, or not declared)."""
    if not pacote or pacote == "nenhum":
        return None
    arq = ROOT / "regions" / pacote / "region.yaml"
    if not arq.exists():
        return None
    import yaml
    return normalizar((yaml.safe_load(arq.read_text(encoding="utf-8")) or {}).get("idioma"))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--lang":
        print(lingua())
    elif a[0] == "--lang-local":
        print(lingua_local(a[1] if len(a) > 1 else "") or "")
    else:
        kw = dict(x.split("=", 1) for x in a[1:] if "=" in x)
        print(t(a[0], **kw))
