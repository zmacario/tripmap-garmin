#!/usr/bin/env python3
"""Message catalogs (locales/*.yaml): every key exists in every language, with the same {fields} and plural
forms; every key the code uses exists; names that go to the device are ASCII; the language is chosen as promised.
Run: python3 -I tests/teste_idiomas.py"""
import os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import i18n  # noqa: E402

falhas = []
cats = {l: i18n.catalogo(l) for l in i18n.IDIOMAS}
for l, c in cats.items():
    if not c:
        falhas.append(f"locales/{l}.yaml vazio ou ausente")
base = cats[i18n.PADRAO]
# Leitor sem pyyaml (usado antes do setup): tem de dar o mesmo resultado
for l in i18n.IDIOMAS:
    simples = i18n._achatar(i18n.ler_simples((i18n.LOCALES / f"{l}.yaml").read_text(encoding="utf-8")))
    if {k: str(v) for k, v in simples.items()} != {k: str(v) for k, v in cats[l].items()}:
        dif = [k for k in set(simples) | set(cats[l]) if str(simples.get(k)) != str(cats[l].get(k))]
        falhas.append(f"{l}: leitura sem pyyaml difere em {sorted(dif)[:5]}")
campos = lambda v: sorted(set(re.findall(r"\{(\w+)", v if isinstance(v, str) else " ".join(map(str, v.values())))))
for l, c in cats.items():
    for k in sorted(set(base) - set(c)):
        falhas.append(f"{l}: falta a chave {k}")
    for k in sorted(set(c) - set(base)):
        falhas.append(f"{l}: chave {k} não existe em {i18n.PADRAO}")
    for k in set(base) & set(c):
        if isinstance(base[k], dict) != isinstance(c[k], dict):
            falhas.append(f"{l}: {k} plural em um idioma e não no outro")
        elif campos(base[k]) != campos(c[k]):
            falhas.append(f"{l}: {k} campos {campos(c[k])} != {campos(base[k])} ({i18n.PADRAO})")
        if (k.startswith("gpx.prefix.") or k.startswith("poi.")) and not str(c[k]).isascii():
            falhas.append(f"{l}: {k} vai para o aparelho e não é ASCII: {c[k]!r}")

# Chaves usadas no código (literais) e nos scripts de shell: todas precisam existir
usadas = set()
PADRAO_CHAVE = r"(?:warn|error|date_format|months|(?:poi|gpx|trip|iv|sources|sheet|sh|cli)\.[a-z0-9_.]+[a-z0-9])"
for arq in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "scripts").glob("*.sh")) + [ROOT / "bin" / "tripmap"]:
    if arq.name == "i18n.py":
        continue
    s = arq.read_text(encoding="utf-8")
    pat = r"\b(?:t|tn|T|i18n\.t)\(\s*\"(" + PADRAO_CHAVE + r")\"" if arq.suffix == ".py" else r"\bmsg\s+(" + PADRAO_CHAVE + r")\b"
    usadas |= {(arq.name, m) for m in re.findall(pat, s)}
for arq, k in sorted(usadas):
    if k not in base:
        falhas.append(f"{arq} usa a chave {k}, que não existe em locales/{i18n.PADRAO}.yaml")
if len(usadas) < 50:
    falhas.append(f"só {len(usadas)} chaves achadas no código: o padrão de busca do teste quebrou?")

# Escolha do idioma
casos = [({"TRIPMAP_LANG": "es_AR.UTF-8"}, "es"), ({"TRIPMAP_LANG": "pt"}, "pt-BR"), ({"TRIPMAP_LANG": "fr"}, "en")]
if i18n.platform.system() != "Darwin":   # no macOS vale o idioma do sistema (AppleLanguages), não o LANG
    casos += [({"LANG": "pt_BR.UTF-8"}, "pt-BR"), ({"LANG": "C.UTF-8", "LC_ALL": "es_CL.UTF-8"}, "es"), ({"LANG": "C"}, "en")]
guardado = {k: os.environ.get(k) for k in ("TRIPMAP_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
for env, esperado in casos:
    for k in guardado:
        os.environ.pop(k, None)
    os.environ.update(env)
    i18n._lingua = None
    obtido = i18n.lingua()
    if obtido != esperado:
        falhas.append(f"idioma com {env}: {obtido}, esperado {esperado}")
for k, v in guardado.items():
    os.environ.pop(k, None)
    if v is not None:
        os.environ[k] = v
for v, esperado in (("C", None), ("POSIX", None), ("C.UTF-8", None), ("Portuguese", "pt-BR"), ("es-419", "es"), ("de_DE", "en")):
    if i18n.normalizar(v) != esperado:
        falhas.append(f"normalizar({v!r}) = {i18n.normalizar(v)!r}, esperado {esperado!r}")
# Idioma local de cada pacote (quem socorre): declarado em todos os pacotes
for reg in sorted((ROOT / "regions").glob("*/region.yaml")):
    if not i18n.lingua_local(reg.parent.name):
        falhas.append(f"{reg.relative_to(ROOT)} sem 'idioma'")
# Plural e campos
i18n.definir("en")
assert i18n.tn("sheet.p4.water_band", 1) == "WATER ON THE TRAIL (1 point)", i18n.tn("sheet.p4.water_band", 1)
assert i18n.tn("sheet.p4.water_band", 3) == "WATER ON THE TRAIL (3 points)"
assert i18n.t("chave.que.nao.existe") == "chave.que.nao.existe"
i18n.definir("pt-BR")
assert i18n.decimal(1.25, 1) in ("1,2", "1,3")
assert i18n.t("sheet.p1.title") == "FICHA DE EMERGÊNCIA"

if falhas:
    print("FALHA (idiomas):\n  " + "\n  ".join(falhas))
    sys.exit(1)
print(f"idiomas ok: {', '.join(i18n.IDIOMAS)}; {len(base)} chaves; {len(usadas)} usadas no código")
