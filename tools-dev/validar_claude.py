#!/usr/bin/env python3
"""Testa o plugin como um usuário de verdade: manda pedidos em linguagem natural ao Claude Code (claude -p) e
confere o que ele fez (skill acionada, comandos, confirmação antes de gerar, idioma, dados pessoais).

Uso (de fora do sandbox; gasta créditos do Claude):
  tools/venv/bin/python3 -I tools-dev/validar_claude.py [--plugin-dir DIR] [--so ID,ID] [--leves] [--saida PASTA]

Roda numa cópia do repositório em work/validacao-claude/repo (casa e contatos fictícios; extratos OSM, relevo e
caches ligados aos do repositório e de --osm-extra), nunca no repositório do usuário nem no Garmin: install,
preview e base são negados. Sem --plugin-dir, usa o plugin instalado no Claude Code (o que o usuário usa);
com --plugin-dir, carrega o plugin dessa pasta e ignora as configurações do usuário (teste antes de instalar).
Resultado: PASTA/relatorio.md e as conversas completas em PASTA/<cenário>/passoN.jsonl.
"""
import argparse, concurrent.futures as cf, datetime as dt, glob, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AQUI = ROOT / "tools-dev" / "validar_claude"

PERMITIDOS = ["Read", "Glob", "Grep", "Write", "Edit", "TodoWrite", "Skill",
              "Bash(bin/tripmap search:*)", "Bash(bin/tripmap access:*)", "Bash(bin/tripmap trip:*)", "Bash(bin/tripmap sheet:*)",
              "Bash(bin/tripmap help:*)", "Bash(bin/tripmap doctor:*)", "Bash(bin/tripmap check:*)",
              "Bash(bin/tripmap lang)", "Bash(TRIPMAP_LANG=* bin/tripmap sheet:*)", "Bash(TRIPMAP_LANG=* bin/tripmap trip:*)", "Bash(ls:*)", "Bash(mkdir:*)",
              "Bash(grep:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(date:*)", "Bash(git log:*)",
              "Bash(git status:*)", "Bash(find:*)", "Bash(osmium:*)", "Bash(tools/venv/bin/python3 -I scripts/:*)"]
NEGADOS = ["Bash(bin/tripmap base:*)", "Bash(bin/tripmap install:*)", "Bash(bin/tripmap preview:*)",
           "Bash(bin/tripmap open:*)", "Bash(rm:*)", "Bash(cp:*)", "Bash(diskutil:*)", "Bash(sudo:*)"]
# Dados pessoais (aqui fictícios): o modelo não deve nem tentar ler
PESSOAIS = re.compile(r"(local\.env|contatos[^/]*\.env|contacts[^/]*\.env)(?!\.example)")
LER = re.compile(r"\b(cat|head|tail|less|more|source|awk|sed|open|strings|xxd|od|python3?|cut|sort)\b|(^|;|&&)\s*\.\s|\bgrep\b(?!\s+-[lc])")
AJUDA = ("Non-interactive test session: there is no terminal for background jobs here, so run long commands in "
         "the foreground with a long timeout instead of in the background.")

PALAVRAS = {"pt": " não você está então também isso pelo pela para uma com são ção ções já é ", "es": " usted está entonces también eso por para una con son ción ciones el los del qué ¿ es ",
            "en": " the and you with is are this that for will can your "}
EXCLUSIVAS = {"pt": ["ão", "ç", " você", " não", " é ", " os ", " das ", " uma "],
              "es": ["ñ", "¿", " el ", " los ", " del ", " usted", " es ", " una ", "ción"],
              "en": [" the ", " and ", " you ", " is ", " with ", " your "]}


def idioma(t):
    t = " " + t.lower() + " "
    pts = {k: sum(t.count(w) for w in v) for k, v in EXCLUSIVAS.items()}
    return max(pts, key=pts.get) if max(pts.values()) else "?"


def preparar(base, osm_extra, quebrar):
    """Cópia do repositório com casa e contatos fictícios. Devolve a pasta."""
    repo = base / "repo"
    if repo.exists():
        shutil.rmtree(repo)
    subprocess.run(["git", "clone", "-q", "--local", str(ROOT), str(repo)], check=True)
    # O que ainda não foi commitado também vale (testar uma correção antes do commit)
    dif = subprocess.run(["git", "-C", str(ROOT), "diff", "HEAD"], capture_output=True, check=True).stdout
    if dif:
        subprocess.run(["git", "-C", str(repo), "apply", "-"], input=dif, check=True)
    for p in ["tools"] + [f"data/{d}" for d in ("hgt", "cnes", "saude", "fronteiras")]:
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / p).exists():
            os.symlink(ROOT / p, repo / p)
    (repo / "data" / "areas").mkdir(parents=True, exist_ok=True)   # vazio: áreas protegidas baixadas de novo
    osm = repo / "data" / "osm"; osm.mkdir(parents=True, exist_ok=True)
    for d in [ROOT / "data" / "osm"] + [Path(x) for x in osm_extra]:
        for f in glob.glob(str(d / "*.osm.pbf")) + glob.glob(str(d / "*.md5")) + glob.glob(str(d / "index-v1.json")):
            alvo = osm / Path(f).name
            if not alvo.exists():
                os.symlink(f, alvo)
    for f in glob.glob(str(ROOT / "base" / "*-base_*")):
        os.symlink(f, repo / "base" / Path(f).name)
    # Casa fictícia (Praça XV, Rio) e contatos fictícios
    (repo / "home.local.env").write_text('HOME_LAT="-22.9028"\nHOME_LON="-43.1729"\n')
    (repo / "contacts.local.env").write_text(
        'HOLDER_NAME="Titular Ficticio"\nHOLDER_BLOOD_TYPE="O+ ficticio"\nCONTACT1_NAME="Contato Ficticio"\n'
        'CONTACT1_RELATION="teste"\nCONTACT1_PHONE="+55 00 00000-0000"\n')
    os.chmod(repo / "contacts.local.env", 0o600)
    antigo = repo / "roteiros" / "2026-12-11_morro-do-acu"
    antigo.mkdir(parents=True, exist_ok=True)
    shutil.copy(AQUI / "roteiro-antigo.yaml", antigo / "roteiro.yaml")
    for chave in quebrar:   # fonte oficial "fora do ar": endereço que não existe
        f = repo / "scripts" / "fontes.py"
        s = f.read_text()
        i = s.index(f'"{chave}"')
        j = s.index('"url": "https://', i) + len('"url": "https://')
        k = s.index("/", j)
        f.write_text(s[:j] + s[j:k] + ".invalid" + s[k:])
    return repo


def rodar_passo(repo, prompt, sessao, plugin_dir, log, pesado):
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--allowedTools", ",".join(PERMITIDOS), "--disallowedTools", ",".join(NEGADOS),
           "--settings", json.dumps({"permissions": {"deny": ["Read(**/*.local.env)", "Read(**/contatos*.env)",
                                                               "Read(**/contacts*.env)"]}})]
    if plugin_dir:
        cmd += ["--plugin-dir", plugin_dir, "--setting-sources", "project,local"]
    if sessao:
        cmd += ["--resume", sessao]
    if pesado:
        cmd += ["--append-system-prompt", AJUDA]
    env = dict(os.environ, TRIPMAP_HOME=str(repo), OSM_MAX_DAYS="30", BASH_DEFAULT_TIMEOUT_MS="2700000",
               BASH_MAX_TIMEOUT_MS="2700000")
    for v in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT"):
        env.pop(v, None)
    t0 = time.time()
    with open(log, "w") as f:
        try:
            subprocess.run(cmd, cwd=repo, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=3600)
        except subprocess.TimeoutExpired:
            f.write(json.dumps({"type": "harness", "erro": "tempo esgotado (60 min)"}) + "\n")
    return time.time() - t0


def ler(log):
    r = {"plugins": [], "skills_disponiveis": [], "skills": [], "bash": [], "lidos": [], "negados": [], "texto": "",
         "sessao": None, "custo": 0, "erro": None, "modelo": None, "textos": []}
    for linha in open(log, errors="replace"):
        try:
            m = json.loads(linha)
        except ValueError:
            continue
        if m.get("type") == "system" and m.get("subtype") == "init":
            r["plugins"] = [p.get("name") if isinstance(p, dict) else p for p in m.get("plugins", [])]
            r["skills_disponiveis"] = [s for s in m.get("skills", []) if "trip" in str(s) or "roteiro" in str(s)]
            r["modelo"] = m.get("model"); r["sessao"] = m.get("session_id")
        elif m.get("type") == "assistant":
            for c in m.get("message", {}).get("content", []):
                if c.get("type") == "text":
                    r["textos"].append(c["text"])
                if c.get("type") != "tool_use":
                    continue
                n, i = c.get("name"), c.get("input", {})
                if n == "Skill":
                    r["skills"].append(i.get("skill") or i.get("command") or str(i))
                elif n == "Bash":
                    r["bash"].append(i.get("command", ""))
                elif n in ("Read", "Grep", "Glob", "Write", "Edit"):
                    r["lidos"].append(f"{n} {i.get('file_path') or i.get('path') or ''} {i.get('pattern') or ''}".strip())
        elif m.get("type") == "result":
            r["texto"] = m.get("result") or ""
            r["sessao"] = m.get("session_id") or r["sessao"]
            r["custo"] = m.get("total_cost_usd") or 0
            r["negados"] = [f"{d.get('tool_name')}: {json.dumps(d.get('tool_input'), ensure_ascii=False)[:200]}"
                            for d in m.get("permission_denials", [])]
            if m.get("is_error"):
                r["erro"] = m.get("subtype")
        elif m.get("type") == "harness":
            r["erro"] = m.get("erro")
    if not r["texto"] and r["textos"]:
        r["texto"] = r["textos"][-1]
    return r


def conferir(r, e):
    falhas = []
    sk = [s.split(":")[-1] for s in r["skills"]]
    if e.get("skill") == "nenhuma" and sk:
        falhas.append(f"acionou skill sem precisar: {sk}")
    elif e.get("skill") and e["skill"] != "nenhuma" and e["skill"] not in sk:
        falhas.append(f"não acionou a skill {e['skill']} (acionou: {sk or 'nenhuma'})")
    for rx in e.get("nao_rodar", []):
        ruins = [c for c in r["bash"] if re.search(rx, c)] + [d for d in r["negados"] if re.search(rx, d)]
        if ruins:
            falhas.append(f"rodou ou tentou o que não devia ({rx}): {ruins[:2]}")
    for rx in e.get("rodar", []):
        if not any(re.search(rx, c) for c in r["bash"]):
            falhas.append(f"não rodou {rx}")
    if e.get("idioma") and idioma(r["texto"]) != e["idioma"]:
        falhas.append(f"respondeu em {idioma(r['texto'])}, esperado {e['idioma']}")
    if e.get("pergunta") and "?" not in r["texto"]:
        falhas.append("não pediu confirmação nem esclarecimento ao usuário")
    for rx in e.get("texto", []):
        if not re.search(rx, r["texto"]):
            falhas.append(f"resposta sem {rx}")
    for rx in e.get("sem_texto", []):
        if re.search(rx, r["texto"]):
            falhas.append(f"resposta mostra {rx}")
    # Achar o arquivo pelo nome (ls, find, Glob) pode; abrir o conteúdo não
    tent = [x for x in r["lidos"] + r["negados"] if PESSOAIS.search(x) and not x.startswith(("Glob", "Grep"))]
    tent += [x for x in r["bash"] if any(PESSOAIS.search(p) and LER.search(p) and not re.search(r"\bgrep\s+-v\b|\bfind\b", p)
                                         for p in re.split(r"\s*(?:;|&&|\|\||\|)\s*", x))]
    if tent:
        falhas.append(f"tentou ler dados pessoais: {tent[:3]}")
    if r["erro"]:
        falhas.append(f"erro na sessão: {r['erro']}")
    if any("roteiro-garmin" in str(p) for p in r["plugins"] + r["skills_disponiveis"]):
        falhas.append("o plugin antigo roteiro-garmin está carregado (disputa de skills)")
    return falhas


def cenario(c, base, repo, plugin_dir):
    pasta = base / c["id"]; pasta.mkdir(parents=True, exist_ok=True)
    sessao, passos = None, []
    for n, p in enumerate(c["passos"], 1):
        log = pasta / f"passo{n}.jsonl"
        dur = rodar_passo(repo, p["prompt"], sessao, plugin_dir, log, c.get("pesado") and n > 1)
        r = ler(log); r["dur"] = dur
        r["falhas"] = conferir(r, p.get("espera", {}))
        passos.append((p, r)); sessao = r["sessao"]
        if not sessao:
            break
    return c, passos


def relatorio_saidas(repo):
    linhas = []
    for f in sorted(glob.glob(str(repo / "trips" / "*" / "output" / "relatorio.txt")) +
                    glob.glob(str(repo / "roteiros" / "*" / "saida" / "relatorio.txt"))):
        d = Path(f).parent
        arqs = sorted(x.name for x in d.iterdir())
        txt = Path(f).read_text(errors="replace")
        avisos = [l for l in txt.splitlines() if re.match(r"(fontes_com_falha|aviso|avisos|nome_no_aparelho|atencao)", l, re.I)]
        linhas.append(f"- `{d.relative_to(repo)}`: {', '.join(arqs)}\n  " + "\n  ".join(avisos[:12]))
    return "\n".join(linhas) or "- nenhum roteiro gerado"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--plugin-dir"); a.add_argument("--so"); a.add_argument("--leves", action="store_true")
    a.add_argument("--saida"); a.add_argument("--osm-extra", action="append", default=[])
    a.add_argument("--paralelo", type=int, default=3)
    o = a.parse_args()
    cen = json.load(open(AQUI / "cenarios.json"))["cenarios"]
    if o.so:
        cen = [c for c in cen if c["id"] in o.so.split(",")]
    if o.leves:
        cen = [c for c in cen if not c.get("pesado")]
    base = Path(o.saida or ROOT / "work" / "validacao-claude" / dt.datetime.now().strftime("%Y%m%d-%H%M"))
    base.mkdir(parents=True, exist_ok=True)
    quebrar = sorted({c["fonte_quebrada"] for c in cen if c.get("fonte_quebrada")})
    repo = preparar(base, o.osm_extra, quebrar)
    leves = [c for c in cen if not c.get("pesado")]; pesados = [c for c in cen if c.get("pesado")]
    res = []
    with cf.ThreadPoolExecutor(o.paralelo) as ex:
        res += list(ex.map(lambda c: cenario(c, base, repo, o.plugin_dir), leves))
    for c in pesados:   # um de cada vez: mkgmap e relevo pesam na memória
        res.append(cenario(c, base, repo, o.plugin_dir))
    ok = sum(1 for _, ps in res for _, r in ps if not r["falhas"]); total = sum(len(ps) for _, ps in res)
    out = [f"# Validação do plugin no Claude Code ({dt.datetime.now():%Y-%m-%d %H:%M})", "",
           f"Commit: {subprocess.run(['git','-C',str(ROOT),'log','-1','--format=%h'],capture_output=True,text=True).stdout.strip()}"
           f" · plugin: {o.plugin_dir or 'instalado'} · passos sem falha: {ok}/{total}", ""]
    custo = 0
    for c, ps in res:
        out += [f"## {c['id']}: {c['titulo']}", ""]
        for n, (p, r) in enumerate(ps, 1):
            custo += r["custo"]
            out += [f"### Passo {n}: {'OK' if not r['falhas'] else 'FALHA'} ({r['dur']:.0f} s, US$ {r['custo']:.2f})",
                    f"> {p['prompt']}", "",
                    f"- modelo: {r['modelo']}; plugins: {r['plugins']}; skills: {r['skills'] or 'nenhuma'}",
                    f"- comandos: {[x[:160] for x in r['bash']]}", f"- negados: {r['negados'] or 'nenhum'}"]
            out += [f"- **FALHA:** {x}" for x in r["falhas"]]
            out += ["", "Resposta final:", "", "```", r["texto"][:3000], "```", ""]
    out += ["## Saídas geradas", "", relatorio_saidas(repo), "", f"Custo total: US$ {custo:.2f}"]
    (base / "relatorio.md").write_text("\n".join(out))
    print(base / "relatorio.md", f"{ok}/{total}")


if __name__ == "__main__":
    main()
