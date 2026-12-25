#!/usr/bin/env python3
"""Ficha de emergência do roteiro em PDF.

Uso: ficha.py DIR_ROTEIRO WORK HGT_DIR [CONTATOS.env]   (chamado no fim de gerar_roteiro.sh)
Lê roteiro.yaml, saida/<nome>_rota.gpx, WORK/tracado.geojson, o relevo .hgt e o arquivo de contatos
(contatos.local.env por padrão). Grava saida/<nome>_ficha.pdf.
Os dados pessoais do arquivo de contatos só vão para o PDF: nunca são impressos no console.
"""
import json, math, os, random, re, sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import numpy as np
import yaml
import matplotlib
matplotlib.rcdefaults()   # a mesma letra em todo computador: ignora um matplotlibrc do sistema
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import acesso  # noqa: E402
import fontes  # noqa: E402
import i18n  # noqa: E402
import trip  # noqa: E402
from i18n import t, tn  # noqa: E402


def D(v, casas=1):
    """Distance/number with the user's decimal mark."""
    return i18n.decimal(v, casas)

NS = {"g": "http://www.topografix.com/GPX/1/1"}
A4 = (8.27, 11.69)
VERMELHO = "#b00020"
CINZA = "#555555"
EMERGENCIA = [("SAMU", "192"), ("Bombeiros", "193"), ("Polícia Militar", "190"), ("Defesa Civil", "199")]
if os.environ.get("EMERGENCIA"):   # do pacote regional (regiao.py env): "Nome=número;Nome=número"
    EMERGENCIA = [tuple(x.split("=", 1)) for x in os.environ["EMERGENCIA"].split(";") if "=" in x]
# Fontes de saúde citadas no rodapé, além do OSM (gerar_roteiro.sh define FICHA_SAUDE; vazio = só OSM)
FONTE_SAUDE = os.environ.get("FICHA_SAUDE", "CNES/DataSUS")
FONTE_SAUDE = f"{FONTE_SAUDE}, " if FONTE_SAUDE else ""
GRUPOS = [  # código do ponto -> título na ficha
    ("PS", t("sheet.group.hospital")), ("RESG", t("sheet.group.rescue")), ("BOMB", t("sheet.group.fire")),
    ("POL", t("sheet.group.police")), ("POSTO", t("sheet.group.fuel")),
]
GRUPOS_P1 = GRUPOS[:4]  # postos vão para a página 3
MESES = t("months").split()
# Código interno de cada ponto, pelo campo <type> do GPX (roteiro.py gpx). O nome no aparelho vem traduzido
# (PS/HOSP, AGUA/WATER...); GPX antigo, sem <type>, cai no prefixo do nome.
TIPO_PREF = {"hospital": "PS", "policia": "POL", "bombeiros": "BOMB", "resgate": "RESG", "portaria": "PORT",
             "estacionamento": "ESTAC", "agua": "AGUA", "abrigo": "ABRIGO", "camping": "CAMP", "cume": "CUME",
             "combustivel": "POSTO", "saida": "SAIDA"}
# Idioma de quem socorre (o do país do pacote, regions/<xx>/region.yaml "idioma"): o bloco de emergência da
# página 1 se repete nele quando difere do idioma do usuário. Sem pacote, a cópia sai em inglês.
LINGUA_LOCAL = "en"   # definido em main()


def rotulo_saude(ids):
    """Fonte oficial de saúde do pacote (a primeira que não é o OSM), como no rodapé da geração; "" = só OSM."""
    for f in ids:
        if f == "cnes":
            return "CNES/DataSUS, "
        if f != "osm":
            try:
                import saude_oficial
                return saude_oficial.FONTES[f]["rotulo"] + ", "
            except (ImportError, KeyError):
                continue
    return ""


def ler_pacote_env(work):
    """WORK/pacote.env (regiao.py env, gravado por gerar_roteiro.sh): o pacote do país mesmo quando a ficha é
    gerada de novo sozinha, sem as variáveis de ambiente da geração."""
    import codecs
    import shlex
    arq, vals = Path(work) / "pacote.env", {}
    if arq.exists():
        for linha in arq.read_text(encoding="utf-8").splitlines():
            k, _, v = linha.partition("=")
            if k.isidentifier():
                try:
                    # printf %q do bash escreve acentos como $'Per\\303\\272' quando o terminal não é UTF-8
                    vals[k] = (codecs.escape_decode(v[2:-1].encode())[0].decode("utf-8") if v.startswith("$'") and v.endswith("'")
                               else " ".join(shlex.split(v)))
                except ValueError:
                    pass
    return vals


def declinacao(lat, lon, alt_m=0.0, dia=None):
    """Declinação magnética (graus, + leste / − oeste) e variação anual (graus/ano) pelo WMM2025, offline.
    Devolve None se o pygeomag não estiver instalado ou a data estiver fora da validade do modelo."""
    try:
        from pygeomag import GeoMag, decimal_year_from_date
    except ImportError:
        return None
    g = GeoMag(coefficients_file="wmm/WMM_2025.COF")
    t = decimal_year_from_date(dia or date.today())
    try:
        d0 = g.calculate(glat=lat, glon=lon, alt=alt_m / 1000, time=t).d
        d1 = g.calculate(glat=lat, glon=lon, alt=alt_m / 1000, time=t + 1).d
    except Exception:
        return None
    return d0, d1 - d0, g.model


def graus(v):
    return i18n.decimal(abs(v), 1) + "°"


def texto_declinacao(dec, dia):
    d, var, _ = dec
    lado = t("sheet.dec.west") if d < 0 else t("sheet.dec.east")
    return t("sheet.dec.when", val=graus(d), side=lado, month=MESES[dia.month - 1], year=dia.year), var


def ler_env(arq):
    return trip.ler_env(arq)


def ler_gpx(arq):
    raiz = ET.parse(arq).getroot()
    pts = []
    for w in raiz.findall("g:wpt", NS):
        nome = (w.findtext("g:name", "", NS) or "").strip()
        desc = (w.findtext("g:desc", "", NS) or "").strip()
        km = re.search(r"([\d.]+) km", desc)
        tel = re.search(r"tel:\s*([^;]+)", desc)
        tipo = re.search(r"(?:tipo|type):\s*([^;]+)", desc)   # tipo oficial (ex.: "hospital II-1, 24 h", "policlínica, puerta de urgencia")
        pref, _, resto = nome.partition(" ")
        pref = TIPO_PREF.get((w.findtext("g:type", "", NS) or "").strip(), pref)
        resto = re.sub(r"\s[\d.]+km(\s\d+)?$", "", resto) if km else resto  # "policia 6.4km" -> "policia"
        pts.append({"pref": pref, "nome": resto or nome, "lat": float(w.get("lat")), "lon": float(w.get("lon")),
                    "km": float(km.group(1)) if km else None, "tel": tel.group(1).strip() if tel else "", "desc": desc,
                    "tipo": tipo.group(1).strip() if tipo else ""})
    return pts


def ler_trks(arq):
    """Lista de trilhas (trk) de um GPX, cada uma como lista de (lon, lat)."""
    if not Path(arq).exists():
        return []
    return [[(float(p.get("lon")), float(p.get("lat"))) for p in t.iterfind("g:trkseg/g:trkpt", NS)]
            for t in ET.parse(arq).getroot().iterfind("g:trk", NS)]


def ler_trk(arq):
    """Pontos (lon, lat) da primeira trilha (trk) de um GPX, ou [] se não houver."""
    if not Path(arq).exists():
        return []
    return [(float(p.get("lon")), float(p.get("lat"))) for p in ET.parse(arq).getroot().iterfind("g:trk/g:trkseg/g:trkpt", NS)]


class Relevo:
    """Altitudes do relevo usado nas curvas: os blocos listados em WORK/relevo.txt (ANADEM/Copernicus,
    feitos por relevo.py) e, na falta deles, o Viewfinder baixado pelo pyhgtmap em hgt_dir."""
    def __init__(self, hgt_dir, work=None):
        self.dir, self.cache = Path(hgt_dir), {}
        self.blocos, self.credito = {}, t("sheet.relief") + " Viewfinder Panoramas"
        arq = Path(work) / "relevo.txt" if work else None
        if arq and arq.exists():
            for linha in arq.read_text(encoding="utf-8").splitlines():
                if linha.startswith("arquivo: "):
                    f = Path(linha[9:].strip()); self.blocos[f.name] = f
                elif linha.startswith("credito: ") and linha[9:].strip():
                    self.credito = linha[9:].strip().replace("Relevo: ", t("sheet.relief") + " ")

    def _tile(self, lat, lon):
        la, lo = math.floor(lat), math.floor(lon)
        nome = f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}.hgt"
        if nome not in self.cache:
            arqs = ([self.blocos[nome]] if nome in self.blocos and self.blocos[nome].exists() else []) + \
                sorted(self.dir.glob(f"VIEW1/{nome}")) + sorted(self.dir.glob(f"VIEW3/{nome}")) + sorted(self.dir.glob(f"**/{nome}"))
            if not arqs:
                self.cache[nome] = None
            else:
                d = np.fromfile(arqs[0], dtype=">i2")
                n = int(round(math.sqrt(d.size)))
                self.cache[nome] = d.reshape(n, n).astype(float)
        return self.cache[nome], la, lo

    def altura(self, lat, lon):
        t, la, lo = self._tile(lat, lon)
        if t is None:
            return float("nan")
        n = t.shape[0] - 1
        y, x = (la + 1 - lat) * n, (lon - lo) * n
        y0, x0 = int(min(max(math.floor(y), 0), n - 1)), int(min(max(math.floor(x), 0), n - 1))
        dy, dx = y - y0, x - x0
        q = t[y0:y0 + 2, x0:x0 + 2]
        if (q < -500).any():
            return float("nan")
        return (q[0, 0] * (1 - dx) * (1 - dy) + q[0, 1] * dx * (1 - dy) + q[1, 0] * (1 - dx) * dy + q[1, 1] * dx * dy)


# nomes que o roteiro.py dá a pontos sem nome no OSM (só o tipo), em todos os idiomas
GENERICOS = {"hospital", "posto", "resgate"} | {
    s.lower() for k in ("hospital", "clinic", "police", "fire_station", "ranger_station", "fuel_unnamed", "ambulance",
                        "mountain_rescue") for s in i18n.todas(f"poi.{k}")}


def e_nascente(nome):
    """Ponto de água sem nome que o roteiro.py chamou de nascente (em qualquer idioma)."""
    return any(nome.lower().startswith(s.lower()) for s in i18n.todas("poi.spring"))


def sem_duplicata_generica(grupo):
    """Tira o ponto sem nome (só o tipo, ex.: "bombeiros") quando há um com nome a menos de 1 km: no OSM o mesmo
    lugar às vezes aparece duas vezes (nó e prédio)."""
    nomeados = [p for p in grupo if p["nome"].strip().lower() not in GENERICOS]
    return [p for p in grupo if p in nomeados or not any(
        dist_km((p["lon"], p["lat"]), (q["lon"], q["lat"])) < 1.0 for q in nomeados)]


def dist_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def perfil(coords, relevo):
    km, alt, acc = [], [], 0.0
    for i, c in enumerate(coords):
        if i:
            acc += dist_km(coords[i - 1], c)
        km.append(acc); alt.append(relevo.altura(c[1], c[0]))
    alt = np.array(alt)
    subida = descida = 0.0
    ref = None
    for a in alt:  # histerese de 5 m para não somar ruído do relevo
        if math.isnan(a):
            continue
        if ref is None:
            ref = a
        elif a - ref >= 5:
            subida += a - ref; ref = a
        elif ref - a >= 5:
            descida += ref - a; ref = a
    return np.array(km), alt, subida, descida


def coord(lat, lon):
    return f"{lat:.5f}, {lon:.5f}"


def texto(fig, x, y, s, **kw):
    kw.setdefault("fontsize", 9)
    kw.setdefault("va", "top")
    return fig.text(x, y, s, **kw)


def tamanho_que_cabe(fig, s, tam, larg, minimo=7):
    """O maior tamanho de letra (até tam) em que s cabe numa linha de largura larg."""
    while tam > minimo and largura_texto(fig, s, tam) > larg:
        tam -= 0.5
    return tam


def telefone(fig, x, y, tel, tam, larg):
    """Telefone na coluna; se houver vários e não couberem, o primeiro inteiro e quantos faltam: "2236-6600 (+1)"."""
    nums = [n.strip() for n in re.split(r"[;/]", tel or "") if n.strip()]
    s = tel or ""
    k = len(nums)
    while k > 1 and largura_texto(fig, s, tam) * 0.93 > larg:
        k -= 1
        s = "; ".join(nums[:k]) + f" (+{len(nums) - k})"
    texto(fig, x, y, s, fontsize=tamanho_que_cabe(fig, s, tam, larg / 0.93, 6))


def linhas_que_cabem(fig, s, tam, larg, peso="bold"):
    """Quebra s em linhas de largura larg, medida; uma palavra maior que a linha é partida."""
    linhas, atual = [], ""
    for pal in s.split():
        while largura_texto(fig, pal, tam, peso) > larg:
            k = len(pal)
            while k > 1 and largura_texto(fig, pal[:k], tam, peso) > larg:
                k -= 1
            if atual:
                linhas.append(atual); atual = ""
            linhas.append(pal[:k]); pal = pal[k:]
        if atual and largura_texto(fig, f"{atual} {pal}", tam, peso) > larg:
            linhas.append(atual); atual = pal
        else:
            atual = f"{atual} {pal}".strip()
    return linhas + [atual] if atual or not linhas else linhas


PE_P1 = 0.070             # nada da página 1 desce daqui: abaixo ficam o aviso de responsabilidade e o rodapé
# Sem espaço para o apoio mais próximo na página 1, estas linhas do percurso vão para a última página, nesta ordem
SAEM_P1 = ("on_device", "base_map", "declination", "protected_area", "park", "fuel", "altitude", "round_trip", "outbound",
           "return", "trip", "distance", "car", "escape", "water", "start", "destination", "warning")


def pagina_emergencia(pdf, r, env, pts, resumo):
    fig = plt.figure(figsize=A4)
    # Quem socorre pode não ler o idioma do usuário: o bloco de emergência se repete no idioma do país
    dup = (lambda k, **kw: t(k, lang=LINGUA_LOCAL, **kw)) if LINGUA_LOCAL != i18n.lingua() else None
    titulo = t("sheet.p1.title")
    texto(fig, 0.06, 0.965, titulo, fontsize=20, weight="bold", color=VERMELHO)
    if dup and dup("sheet.p1.title") != titulo:
        texto(fig, 0.06 + largura_texto(fig, titulo, 20) + 0.02, 0.958, dup("sheet.p1.title"), fontsize=12, weight="bold",
              color=VERMELHO)
    texto(fig, 0.06, 0.93, r["nome"], fontsize=tamanho_que_cabe(fig, r["nome"], 13, 0.88), weight="bold")
    resto = resumo["resto_p1"] = {"medicos": [], "linhas": [], "apoio": []}   # o que não couber sai na última página
    tipo_ = r.get("tipo", "trekking")
    tipo_ = tipo_ if t(f"sheet.kind.{tipo_}").startswith("sheet.") else t(f"sheet.kind.{tipo_}")
    texto(fig, 0.06, 0.908, t("sheet.p1.generated", kind=tipo_,
                              date=date.today().strftime(t("date_format"))), fontsize=9, color=CINZA)

    # Bloco de contatos (a moldura acompanha o conteúdo)
    topo = 0.885
    y = topo - 0.018
    texto(fig, 0.07, y, t("sheet.p1.call"), fontsize=12, weight="bold", color=VERMELHO)
    if dup:
        y -= 0.022
        texto(fig, 0.07, y, dup("sheet.p1.call"), fontsize=10.5, weight="bold", color=VERMELHO)
    y -= 0.032
    contatos = []
    for i in range(1, 10):
        nome, tel = env.get(f"CONTATO{i}_NOME"), env.get(f"CONTATO{i}_TELEFONE")
        if nome or tel:
            contatos.append((nome or "", env.get(f"CONTATO{i}_RELACAO", ""), tel or ""))
    if contatos:
        for nome, rel, tel in contatos:
            texto(fig, 0.08, y, tel, fontsize=min(14, 14 * 23 / max(len(tel), 1)), weight="bold", family="DejaVu Sans Mono")
            quem = nome + (f"  ({rel})" if rel else "")
            tam = tamanho_que_cabe(fig, quem, 12, 0.51, 9)
            partes = [quem] if largura_texto(fig, quem, tam) <= 0.51 else linhas_que_cabem(fig, quem, tam, 0.51)
            for k, parte in enumerate(partes):
                texto(fig, 0.42, y - 0.014 * k, parte, fontsize=tam)
            y -= (0.032 if len(contatos) < 3 else 0.027) + 0.014 * (len(partes) - 1)
    else:
        texto(fig, 0.08, y, t("sheet.p1.no_contacts"), fontsize=tamanho_que_cabe(fig, t("sheet.p1.no_contacts"), 11, 0.86), weight="bold", color=VERMELHO)
        y -= 0.032
    y -= 0.006
    titular = env.get("TITULAR_NOME") or t("sheet.p1.holder_missing")
    rot_t = t("sheet.p1.holder") + (f" · {dup('sheet.p1.holder')}" if dup else "")
    partes = linhas_que_cabem(fig, f"{rot_t}: {titular}", 11, 0.86)
    for k, parte in enumerate(partes):
        texto(fig, 0.08, y - 0.017 * k, parte, fontsize=11, weight="bold")
    y -= 0.027 + 0.017 * (len(partes) - 1)
    medicos = [("blood", "TITULAR_TIPO_SANGUINEO"), ("allergies", "TITULAR_ALERGIAS"),
               ("conditions", "TITULAR_CONDICOES"), ("medication", "TITULAR_MEDICAMENTOS"),
               ("insurance", "TITULAR_PLANO_SAUDE")]
    for rot, chave in medicos:
        if env.get(chave):
            texto(fig, 0.08, y, t(f"sheet.p1.{rot}") + ":", fontsize=10, weight="bold")
            sangue = rot == "blood"   # o que quem socorre mais precisa ver: maior, em vermelho
            tam = 13 if sangue else 10
            estilo = {"weight": "bold", "color": VERMELHO} if sangue else {}
            partes = linhas_que_cabem(fig, env[chave], tam, 0.62)
            limite = 4 if len(contatos) <= 4 else 2
            if len(partes) > limite:   # texto muito longo: o começo fica aqui, e o texto inteiro, na última página
                resto["medicos"].append((t(f"sheet.p1.{rot}") + (f" · {dup(f'sheet.p1.{rot}')}" if dup else ""), env[chave]))
                aviso = "… " + t("sheet.p1.full_last_page") + (f" · {dup('sheet.p1.full_last_page')}" if dup else "")
                partes = partes[:limite - 1] + [aviso]
            for k, parte in enumerate(partes):
                cor = {"color": VERMELHO, "weight": "bold", "fontsize": tamanho_que_cabe(fig, parte, 9, 0.62)} \
                    if parte.startswith("… ") else {"fontsize": tam, **estilo}
                texto(fig, 0.31, y - 0.017 * k, parte, **cor)
            if dup:   # o rótulo no idioma de quem socorre, logo abaixo, menor
                texto(fig, 0.08, y - 0.0145, dup(f"sheet.p1.{rot}"), fontsize=8, style="italic", color=CINZA)
                y -= 0.011
            y -= 0.022 + max(0, 0.017 * (len(partes) - 1) - (0.011 if dup else 0))
    base = y - 0.006
    fig.patches.append(plt.Rectangle((0.05, base), 0.90, topo - base, transform=fig.transFigure,
                                     fill=False, edgecolor=VERMELHO, linewidth=2.5))

    # Números de emergência
    y = base - 0.012
    fig.patches.append(plt.Rectangle((0.05, y - 0.045), 0.90, 0.045, transform=fig.transFigure,
                                     facecolor=VERMELHO, edgecolor="none"))
    itens = [f"{n} {t}" for n, t in EMERGENCIA]
    if largura_texto(fig, "    ".join(itens), 13) <= 0.86:
        fig.text(0.5, y - 0.0225, "    ".join(itens), fontsize=13, weight="bold", color="white", ha="center", va="center")
    else:   # muitos números (ex.: Chile): até 3 linhas, letra menor, sem quebrar um item ao meio
        linhas = [[]]
        for it in itens:
            if linhas[-1] and largura_texto(fig, "   ".join(linhas[-1] + [it]), 10) > 0.86:
                linhas.append([])
            linhas[-1].append(it)
        tam, passo = (10, 0.02) if len(linhas) <= 2 else (8.5, 0.0135)
        y0 = y - 0.0225 + passo * (len(linhas) - 1) / 2
        for k, parte in enumerate(linhas):
            fig.text(0.5, y0 - passo * k, "   ".join(parte), fontsize=tam, weight="bold", color="white",
                     ha="center", va="center")
    y -= 0.065

    # Resumo do percurso
    texto(fig, 0.06, y, t("sheet.p1.route"), fontsize=12, weight="bold"); y -= 0.026
    carro = resumo.get("carro")
    L_ = lambda k: t(f"sheet.label.{k}")
    linhas = [
        (L_("trip"), t("sheet.p1.by_car")),
        (L_("destination"), f"{resumo['fim_nome']}  ({coord(*resumo['fim'])})"),
        (L_("altitude"), resumo["altitude"]),
        (L_("fuel"), resumo["combustivel"]),
    ] if carro else [
        (L_("start"), f"{resumo['ini_nome']}  ({coord(*resumo['ini'])})"),
        (L_("destination"), f"{resumo['fim_nome']}  ({coord(*resumo['fim'])})"),
        (L_("distance"), f"{D(resumo['km'])} km" + (t("sheet.p1.traverse") if resumo.get("volta")
                                                    else t("sheet.p1.loop") if resumo.get("circuito") else t("sheet.p1.one_way"))
         + (t("sheet.p1.straight", km=f"{D(resumo['reta_km'])}") if resumo.get("reta_km", 0) >= 0.1 else "")),
        (L_("altitude"), resumo["altitude"]),
        (L_("water"), resumo["agua"]),
        (L_("fuel"), resumo["combustivel"]),
    ] + ([(L_("car"), resumo["carro_para"])] if resumo.get("carro_para") else []) \
      + ([(L_("escape"), resumo["fuga"])] if resumo.get("fuga") else [])
    curados = {sem_acento_(pq["nome"]) for pq in resumo.get("parques") or []}
    for a_ in resumo.get("areas") or []:   # limites oficiais (areas_oficiais.py): em que área protegida a trilha passa
        if not any(sem_acento_(a_["nome"]) in c or c in sem_acento_(a_["nome"]) for c in curados):
            linhas.append((L_("protected_area"), f"{a_['nome']}" + (f" ({a_['categoria']})" if a_.get("categoria")
                                                                  and a_["categoria"].lower() not in a_["nome"].lower() else "")
                           + t("sheet.p1.source", src=a_["fonte"])))
    for pq in resumo.get("parques") or []:
        c_ = pq.get("contatos") or {}
        partes_ = [f"{pq['nome']}"] + [f"{rot} {c_[k]}" for k, rot in (("administracao", t("sheet.p1.adm")), ("whatsapp", "WhatsApp"))
                                       if c_.get(k)]
        partes_ += [f"{pt_['nome']} {pt_.get('horario', '')}".strip() for pt_ in pq.get("portarias") or []]
        linhas.append((L_("park"), " · ".join(partes_) + t("sheet.p1.rules_last_page")))
    atencao = L_("warning")
    linhas += ([(L_("outbound") if resumo.get("volta") else L_("round_trip"), resumo["ida_volta"])] if resumo.get("ida_volta") else []) \
      + ([(L_("return"), resumo["volta"])] if resumo.get("volta") else []) \
      + ([(L_("base_map"), resumo["base"])] if resumo.get("base") else []) \
      + ([(L_("on_device"), resumo["aparelho"])] if resumo.get("aparelho") else []) \
      + ([(L_("declination"), t("sheet.p1.declination", txt=texto_declinacao(resumo["dec"], date.today())[0]))]
         if resumo.get("dec") else []) \
      + ([(atencao, resumo["obstaculos"])] if resumo.get("obstaculos") else []) \
      + ([(atencao, resumo["falhas"])] if resumo.get("falhas") else [])
    # coluna dos valores logo depois do rótulo mais largo (ex.: "Área protegida:"), medido em negrito
    xv = max(0.20, 0.08 + max(largura_texto(fig, rot + ":", 9) for rot, _ in linhas) + 0.012)
    feitas = {}   # medir é lento, e cada linha é medida várias vezes na conta do espaço

    def quebrar(val):
        if val not in feitas:
            feitas[val] = linhas_que_cabem(fig, val, 9, 0.945 - xv, "normal")
        return feitas[val]

    # Pontos de apoio: 3 por grupo se couber, senão 2
    km_ = lambda p: 99 if p["km"] is None else p["km"]   # 0.0 km (na própria trilha) é o mais perto, não "sem distância"
    grupos = [(t, sorted([p for p in pts if p["pref"] == pref], key=lambda p: km_(p))) for pref, t in GRUPOS_P1]
    grupos = [(t, sem_duplicata_generica(g)) for t, g in grupos if g]
    sem_apoio = not grupos
    port = sorted([p for p in pts if p["pref"] == "PORT"], key=lambda p: km_(p))
    if not sem_apoio:   # guarda-parque junto da trilha (ex.: Torotoro, no início) também é apoio: rádio, primeiros socorros
        port = [p for p in port if km_(p) <= 2]
    if port:
        grupos.append((t("sheet.group.gates"), port))

    # O apoio mais próximo tem lugar garantido: se faltar espaço, saem antes linhas do percurso (SAEM_P1), que vão
    # para a última página, com um aviso aqui
    mais_ = lambda n: n < 3 and any(len(g) > n for _, g in grupos)      # há mais pontos do que os mostrados
    altura_apoio = lambda n: (0.036 + (0.024 if sem_apoio else 0) + (0.014 if mais_(n) else 0)
                              + sum(0.023 + 0.016 * min(n, len(g)) for _, g in grupos))
    altura_linhas = lambda: sum(0.02 * len(quebrar(v)) for _, v in linhas) + (0.02 if resto["linhas"] else 0)
    cabe = lambda n: y - altura_linhas() - altura_apoio(n) >= PE_P1
    ordem = {}
    for k, chave in enumerate(SAEM_P1):
        ordem.setdefault(L_(chave), k)
    todas = list(linhas)
    for lin in sorted(todas, key=lambda x: ordem.get(x[0], len(SAEM_P1))):
        if cabe(2):
            break
        linhas.remove(lin); resto["linhas"].append(lin)
    # uma linha comprida que saiu pode ter aberto espaço demais: volta o que ainda couber, do mais importante ao menos
    for lin in reversed(list(resto["linhas"])):
        antes = list(linhas), list(resto["linhas"])
        resto["linhas"].remove(lin); linhas.append(lin); linhas.sort(key=todas.index)
        if not cabe(2):
            linhas[:], resto["linhas"][:] = antes
    resto["linhas"].sort(key=todas.index)
    for rot, val in linhas:
        cor = {"color": VERMELHO} if rot == atencao else {}   # fonte oficial que falhou nesta geração
        texto(fig, 0.08, y, rot + ":", weight="bold", **cor)
        for parte in quebrar(val):
            texto(fig, xv, y, parte, **cor); y -= 0.02
    if resto["linhas"]:
        texto(fig, 0.08, y, t("sheet.p1.route_last_page", what=", ".join(dict.fromkeys(rot.lower() for rot, _ in resto["linhas"]))),
              fontsize=tamanho_que_cabe(fig, t("sheet.p1.route_last_page", what=", ".join(
                  dict.fromkeys(rot.lower() for rot, _ in resto["linhas"]))), 8.5, 0.86, 6), color=CINZA)
        y -= 0.02

    por = next((n for n in (3, 2, 1) if y - altura_apoio(n) >= PE_P1), 1)
    y -= 0.012
    if y - 0.024 >= PE_P1:
        texto(fig, 0.06, y, t("sheet.p1.support_car" if carro else "sheet.p1.support_trail"), fontsize=12, weight="bold")
    y -= 0.024
    if sem_apoio and y - 0.024 >= PE_P1:
        texto(fig, 0.08, y, t("sheet.p1.no_support"), fontsize=9, weight="bold", color=VERMELHO); y -= 0.024
    for i_g, (titulo, grupo) in enumerate(grupos):
        falta = len(grupos) > i_g + 1
        if y - 0.018 - 0.016 * min(por, len(grupo)) - (0.014 if falta or mais_(por) else 0) < PE_P1:
            # não cabe mais nada acima do rodapé (contatos e textos médicos enormes): o resto do apoio vai inteiro para a última página
            resto["apoio"] = [(g_t, g[:3]) for g_t, g in grupos[i_g:]]
            texto(fig, 0.08, max(y, PE_P1), t("sheet.p1.support_last_page"), fontsize=9, weight="bold", color=VERMELHO)
            break
        texto(fig, 0.08, y, titulo, fontsize=9.5, weight="bold", color=VERMELHO); y -= 0.018
        for p in grupo[:por]:
            km = f"{D(p['km'])} km" if p["km"] is not None else ""
            if p.get("tipo"):   # o tipo oficial ajuda a decidir para onde ir (hospital ou só posto)
                # o nome vem primeiro (até 24 letras sempre); o tipo, abreviado, ocupa o que sobrar até a coluna do km
                n_ = p["nome"][:44]
                larg_n = lambda s_: largura_texto(fig, s_ + " ", 8.5) * 0.93
                while len(n_) > 24 and 0.10 + larg_n(n_) > 0.535 - 0.11:
                    n_ = n_[:-1]
                if n_ != p["nome"][:44]:
                    n_ = n_.rstrip() + "…"
                texto(fig, 0.10, y, n_, fontsize=8.5)
                x_t = 0.10 + larg_n(n_)
                t_ = re.sub(r"puerta de (emergencia|urgencia)", r"\1", p["tipo"])   # "hospital, emergencia"
                while len(t_) > 3 and x_t + largura_texto(fig, f"({t_})", 7) * 0.93 > 0.535:
                    t_ = t_[:-2].rstrip(" ,") + "…" if not t_.endswith("…") else t_[:-2].rstrip(" ,") + "…"
                if x_t < 0.52:
                    texto(fig, x_t, y, f"({t_})", fontsize=7, color=CINZA)
            else:
                texto(fig, 0.10, y, p["nome"] if len(p["nome"]) <= 44 else p["nome"][:43].rstrip() + "…", fontsize=8.5)
            texto(fig, 0.54, y, km, fontsize=8.5)
            telefone(fig, 0.63, y, p["tel"], 8.5, 0.165)
            texto(fig, 0.80, y, coord(p["lat"], p["lon"]), fontsize=7.5, color=CINZA)
            y -= 0.016
        y -= 0.005
    if mais_(por) and not resto["apoio"]:
        texto(fig, 0.08, y, t("sheet.p1.more_in_gpx"), fontsize=8, color=CINZA)
    # Aviso de responsabilidade: sempre aqui, no lugar reservado abaixo de PE_P1
    aviso = t("sources.notice")
    fig.patches.append(plt.Rectangle((0.05, 0.040), 0.90, 0.028, transform=fig.transFigure, facecolor="#fff3cd",
                                     edgecolor="#b8860b", linewidth=1))
    tam = 8.5
    while len(linhas_que_cabem(fig, aviso, tam, 0.87)) > 2 and tam > 6:
        tam -= 0.25
    partes = linhas_que_cabem(fig, aviso, tam, 0.87)
    for k, parte in enumerate(partes):
        fig.text(0.5, 0.054 + 0.012 * ((len(partes) - 1) / 2 - k), parte, fontsize=tam, weight="bold", ha="center", va="center")
    osm_de = resumo.get("osm_data")
    rodape(fig, t("sheet.footer_sources", sources=f"{FONTE_SAUDE}{CREDITO_RELEVO[0]}",
                  osm_date=t("sheet.footer_osm_date", d=osm_de) if osm_de else ""))
    pdf.savefig(fig); plt.close(fig)


AZUL = "#1e6fd9"


def sem_acento_(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def largura_texto(fig, s, tam, peso="bold"):
    """Largura do texto (em negrito, salvo pedido), em fração da largura da página."""
    t = fig.text(0, 0, s, fontsize=tam, weight=peso)
    w = t.get_window_extent(fig.canvas.get_renderer()).width / (fig.dpi * fig.get_figwidth())
    t.remove()
    return w


def rodape(fig, s):
    """Rodapé em até três linhas, sem passar da margem (letra menor se for preciso)."""
    tam = 6.5
    partes = linhas_que_cabem(fig, s, tam, 0.90, "normal")
    while len(partes) > 3 and tam > 4.5:
        tam -= 0.5
        partes = linhas_que_cabem(fig, s, tam, 0.90, "normal")
    for k, p in enumerate(partes):
        texto(fig, 0.06, 0.022 - 0.011 * k + (0.011 if len(partes) > 1 else 0), p, fontsize=tam, color=CINZA)


CREDITO_RELEVO = [t("sheet.relief") + " Viewfinder Panoramas"]   # trocado em main() pelo relevo realmente usado
LARANJA = "#d9822b"


def na_trilha(p, coords, km):
    """km ao longo da trilha do ponto mais próximo e distância (km) até ela, medida até os segmentos (não só até
    os vértices: um trecho em linha reta tem só dois)."""
    if len(coords) < 2:
        return (km[0] if len(km) else 0.0), dist_km(coords[0], (p["lon"], p["lat"]))
    c = np.asarray(coords, dtype=float)
    kx = 111.32 * math.cos(math.radians(p["lat"]))
    x, y = (c[:, 0] - p["lon"]) * kx, (c[:, 1] - p["lat"]) * 110.57      # km, com o ponto na origem
    ax_, ay_, bx_, by_ = x[:-1], y[:-1], x[1:], y[1:]
    dx, dy = bx_ - ax_, by_ - ay_
    l2 = dx * dx + dy * dy
    t = np.clip(np.where(l2 > 0, -(ax_ * dx + ay_ * dy) / np.where(l2 > 0, l2, 1), 0), 0, 1)
    d = np.hypot(ax_ + t * dx, ay_ + t * dy)
    i = int(np.argmin(d))
    k = np.asarray(km, dtype=float)
    return float(k[i] + t[i] * (k[i + 1] - k[i])), float(d[i])


MARROM = "#5d4037"


def pagina_parque(fig, y, pq):
    """Bloco do parque (regions/br/dados/parques.yaml): contatos, portarias, regras e de onde veio a informação."""
    y = faixa(fig, y, t("sheet.park.title", name=pq["nome"])[:70], MARROM)
    c_ = pq.get("contatos") or {}
    rot = {"administracao": t("sheet.park.adm"), "whatsapp": "WhatsApp", "email": "E-mail", "telefone": t("sheet.park.phone"),
           "emergencia": t("sheet.park.emergency")}
    itens = [(rot.get(k, k.capitalize()), str(v)) for k, v in c_.items() if v]
    for i in range(0, len(itens), 2):
        for j, (k, v) in enumerate(itens[i:i + 2]):
            texto(fig, 0.07 + j * 0.44, y, k + ":", fontsize=9, weight="bold")
            texto(fig, 0.21 + j * 0.44, y, v, fontsize=9.5)
        y -= 0.019
    for pt_ in pq.get("portarias") or []:
        texto(fig, 0.07, y, pt_["nome"], fontsize=9.5, weight="bold", color=MARROM)
        texto(fig, 0.45, y, pt_.get("horario") or "", fontsize=9)
        texto(fig, 0.66, y, coord(float(pt_["lat"]), float(pt_["lon"])) + (t("sheet.park.approx") if pt_.get("coord_aproximada") else ""),
              fontsize=8, family="DejaVu Sans Mono"); y -= 0.017
        if pt_.get("endereco"):
            texto(fig, 0.09, y, pt_["endereco"], fontsize=8.5, color=CINZA); y -= 0.017
    if pq.get("regras"):
        for i, parte in enumerate(linhas_que_cabem(fig, t("sheet.park.rules") + pq["regras"], 8.5, 0.87)):
            texto(fig, 0.07, y, parte, fontsize=8.5, weight="bold" if i == 0 else "normal"); y -= 0.016
    fonte = t("sheet.park.verified", date=pq.get("verificado_em", "?"))
    if pq.get("confiabilidade"):
        fonte += f" · {pq['confiabilidade']}"
    if pq.get("fontes"):
        fonte += " · " + tn("sheet.park.sources", len(pq["fontes"]))
    texto(fig, 0.07, y, fonte, fontsize=7.5, color=VERMELHO); y -= 0.024
    return y


def faixa(fig, y, titulo, cor):
    fig.patches.append(plt.Rectangle((0.05, y - 0.03), 0.90, 0.03, transform=fig.transFigure,
                                     facecolor=cor, edgecolor="none"))
    fig.text(0.07, y - 0.015, titulo, fontsize=12, weight="bold", color="white", va="center")
    return y - 0.045


SAIDA_OCULTA_KM = 10   # o mapa geral não mostra nada a menos disso (em linha reta) da partida, que é a casa


class Rotulos:
    """Coloca rótulos sem cortar na borda do mapa e sem sobrepor os já colocados: tenta posições em volta do
    ponto, cada vez mais longe, e fica com a primeira livre. Rótulo afastado do ponto ganha uma linha até ele."""
    POS = [(7, 3, "left", "bottom"), (-7, 3, "right", "bottom"), (7, -3, "left", "top"), (-7, -3, "right", "top"),
           (0, 9, "center", "bottom"), (0, -9, "center", "top"), (9, 0, "left", "center"), (-9, 0, "right", "center")]
    ANEIS = (20, 34, 52, 75, 100)   # pontos tipográficos; além do primeiro anel o rótulo leva linha de ligação

    @staticmethod
    def anel(r):
        out = []
        for g in range(0, 360, 15):
            c, s_ = math.cos(math.radians(g)), math.sin(math.radians(g))
            out.append((r * c, r * s_, "left" if c > 0.3 else "right" if c < -0.3 else "center",
                        "bottom" if s_ > 0.3 else "top" if s_ < -0.3 else "center"))
        return out

    CEL = 3            # px: lado da célula da grade das linhas (estradas, trilha)
    # Custos para escolher o lugar de um rótulo (só importa a proporção entre eles)
    P_LINHA = 60       # por célula de via ou trilha sob o rótulo (perto do ponto, as 6 primeiras não contam)
    P_LIGA = 40        # por célula de via que a linha de ligação cruza
    P_ANEL = 250       # por anel de afastamento
    P_FIO = 900        # linha de ligação que cruza outra ou passa sobre um marcador
    P_MARCA = 1500     # rótulo sobre um marcador
    P_TEXTO = 3000     # rótulo que toca outro, ou linha de ligação sobre um texto
    P_FORA = 6000      # deixar de fora um rótulo opcional, em resolver()

    def __init__(self, ax):
        self.ax, self.ocup, self.fios = ax, [], []; self.fila = None      # fios: linhas de ligação já postas, ((x, y), (x, y)) em px
        ax.apply_aspect()
        self.rend = ax.figure.canvas.get_renderer()
        w, h = ax.figure.canvas.get_width_height()
        self.grade = np.zeros((h // self.CEL + 2, w // self.CEL + 2), dtype=bool)
        self._soma = None

    def linha(self, coords):
        """Registra uma linha desenhada (lista de (lon, lat)) para os rótulos evitarem ficar sobre ela."""
        if len(coords) < 2:
            return
        p = self.ax.transData.transform(np.asarray(coords, dtype=float))
        seg = np.diff(p, axis=0)
        n = np.maximum(1, (np.hypot(seg[:, 0], seg[:, 1]) / self.CEL).astype(int) + 1)
        t = np.concatenate([np.arange(k) / k for k in n])
        i = np.repeat(np.arange(len(seg)), n)
        q = np.vstack([p[:-1][i] + seg[i] * t[:, None], p[-1:]]) / self.CEL
        ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < self.grade.shape[1]) & (q[:, 1] < self.grade.shape[0])
        q = q[ok].astype(int)
        self.grade[q[:, 1], q[:, 0]] = True
        self._soma = None

    def _na_linha(self, bb):
        """Células de linha dentro do retângulo bb (px)."""
        if self._soma is None:
            self._soma = np.pad(self.grade.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        H, W = self.grade.shape
        x0, x1 = (min(max(int(v / self.CEL), 0), W) for v in (bb.x0, bb.x1 + self.CEL))
        y0, y1 = (min(max(int(v / self.CEL), 0), H) for v in (bb.y0, bb.y1 + self.CEL))
        s = self._soma
        return int(s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0])

    def _cruza_linha(self, a, b, pula=6):
        """Células de linha que o segmento a-b (px) atravessa, sem contar os primeiros `pula` px junto ao ponto
        (o ponto marcado costuma estar sobre a própria via)."""
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L <= pula:
            return 0
        t = np.arange(pula, L, self.CEL) / L
        q = (np.asarray(a) + (np.asarray(b) - np.asarray(a)) * t[:, None]) / self.CEL
        H, W = self.grade.shape
        q = q[(q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < W) & (q[:, 1] < H)].astype(int)
        return int(self.grade[q[:, 1], q[:, 0]].sum())

    def ponto(self, xy, r=7, leve=False):
        """Reserva a área de um marcador (raio r em pontos) para nenhum rótulo cobri-lo.
        leve: um pontinho (cidade), que a linha de ligação de outro rótulo pode cruzar."""
        from matplotlib.transforms import Bbox
        x, y = self.ax.transData.transform(xy)
        r = r * self.ax.figure.dpi / 72
        bb = Bbox([[x - r, y - r], [x + r, y + r]]); bb.dono = tuple(xy)   # o rótulo do próprio ponto pode encostar nele
        bb.leve = leve
        self.ocup.append(bb)

    def _fixo(self, xy, p, bb, fio_, anel_, tol=6):
        """Custo de um lugar em relação ao que já está no mapa: marcadores, rótulos, linhas de ligação e traçado.
        tol: células de linha toleradas sob um rótulo junto do ponto (0 para o que não fica numa via, como as setas)."""
        linha_ = self._na_linha(bb)
        if fio_ is None:                          # perto do ponto: encostar na via é normal
            custo = self.P_LINHA * max(0, linha_ - tol)
        else:
            custo = self.P_LINHA * linha_ + self.P_LIGA * self._cruza_linha(*fio_) + self.P_ANEL * anel_
        for o in self.ocup:
            dono = getattr(o, "dono", None)
            if dono == tuple(xy):
                continue
            comum = area_comum(bb, o)
            if comum:
                custo += 3 * comum + self.P_MARCA if dono is not None else 10 * comum + self.P_TEXTO
            # a linha até o ponto não cruza marcador nem rótulo alheio, salvo o que já está em cima do próprio ponto
            if fio_ and not o.contains(*p) and cruza_caixa(fio_, o):
                custo += self.P_FIO if getattr(o, "leve", False) else 0.3 * bb.width * bb.height + self.P_FIO
        if tol == 0 and linha_:                   # rótulo que não marca nada na via (seta de combustível): sobre a trilha, nunca
            custo += self.P_TEXTO
        return custo + sum(self._par(bb, fio_, None, f) for f in self.fios)

    def _par(self, bb, fio_, bb2, fio2):
        """Custo entre dois rótulos (caixa e linha de ligação de cada um)."""
        custo = 0.0
        if bb2 is not None:
            comum = area_comum(bb, bb2)
            custo += 10 * comum + self.P_TEXTO * (comum > 0)
            if fio_ and cruza_caixa(fio_, bb2):
                custo += self.P_TEXTO
        if fio2:
            custo += self.P_TEXTO * cruza_caixa(fio2, bb)
            custo += self.P_FIO * bool(fio_ and cruza_segmento(fio_, fio2))
        return custo

    def _lugares(self, xy, texto_, lado, opcional, ligar, kw):
        """Lugares possíveis do rótulo dentro do quadro, do mais barato ao mais caro:
        (custo fixo, caixa em px, linha de ligação em px ou None, (dx, dy, ha, va))."""
        import matplotlib.text as mtext
        from matplotlib.transforms import Bbox
        quadro = self.ax.get_window_extent(self.rend).padded(-2)
        filtro = lambda lst: [o for o in lst if lado is None or o[2] == lado or o[2] == "center"]
        # opcional sem ligar (cume): só perto do ponto, sem linha de ligação (parece rótulo de outro ponto)
        opcoes = [(o, 0) for o in filtro(self.POS)] + \
                 ([] if opcional and not ligar else [(o, n) for n, r in enumerate(self.ANEIS, 1) for o in filtro(self.anel(r))])
        px, py = self.ax.transData.transform(xy); k = self.ax.figure.dpi / 72
        tol = kw.pop("tol_linha", 6)               # sai de kw: não é argumento do matplotlib
        a = self.ax.annotate(texto_, xy, xytext=(0, 0), textcoords="offset points", ha="left", va="bottom", **kw)
        a.update_positions(self.rend)              # mede só o texto, uma vez; as posições saem por conta
        t0 = mtext.Text.get_window_extent(a, self.rend)
        a.remove()
        larg, alt_ = t0.width, t0.height
        out = []
        for (dx, dy, ha, va), anel_ in opcoes:
            x, y = px + dx * k, py + dy * k
            bx = x - {"left": 0, "center": larg / 2, "right": larg}[ha]
            by = y - {"bottom": 0, "center": alt_ / 2, "top": alt_}[va]
            bb = Bbox([[bx, by], [bx + larg, by + alt_]])
            if quadro.x0 <= bb.x0 and bb.x1 <= quadro.x1 and quadro.y0 <= bb.y0 and bb.y1 <= quadro.y1:
                fio_ = ((px, py), (x, y)) if anel_ else None
                out.append((self._fixo(xy, (px, py), bb, fio_, anel_, tol), bb, fio_, (dx, dy, ha, va)))
        return sorted(out, key=lambda l: l[0])     # estável: no empate vale a ordem de POS

    def _desenhar(self, xy, texto_, lugar, kw):
        _, bb, fio_, (dx, dy, ha, va) = lugar
        if fio_:                                   # a linha chega ao lado do texto que olha para o ponto
            rel = ({"left": 0, "center": 0.5, "right": 1}[ha], {"bottom": 0, "center": 0.5, "top": 1}[va])
            kw = dict(kw, arrowprops=dict(arrowstyle="-", color=kw.get("color", "black"), lw=0.7, shrinkA=0, shrinkB=4,
                                          relpos=rel))
            self.fios.append(fio_)
        a = self.ax.annotate(texto_, xy, xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, **kw)
        self.ocup.append(bb.padded(2))
        return a

    def __call__(self, xy, texto_, lado=None, opcional=False, ligar=False, **kw):
        """opcional: sem lugar livre, o rótulo não entra (nomes de cidade e cume), em vez de cobrir outro.
        ligar: o opcional também pode se afastar, com linha de ligação, se perto do ponto não couber (cidades).
        Depois de juntar(), só guarda o pedido: resolver() escolhe os lugares de todos ao mesmo tempo."""
        kw.setdefault("bbox", dict(facecolor="white", alpha=0.75, edgecolor="none", pad=0.6))   # legível sobre a linha
        if self.fila is not None:
            self.fila.append((xy, texto_, lado, opcional, ligar, kw))
            return None
        lug = self._lugares(xy, texto_, lado, opcional, ligar, kw)
        if not lug or (opcional and lug[0][0] > 0):
            return None
        return self._desenhar(xy, texto_, lug[0], kw)

    def juntar(self):
        self.fila = []

    def resolver(self, voltas=8, partidas=12):
        """Escolhe os lugares dos rótulos guardados: cada um, na sua vez, vai para o mais barato dados os outros,
        até ninguém mudar. Repete em várias ordens (sempre as mesmas, para a ficha sair igual) e fica com o menor
        custo total. Um rótulo opcional pode ficar de fora, se todo lugar custar mais que P_FORA."""
        fila, self.fila = self.fila, None
        lugs = [self._lugares(*f) for f in fila]
        pares = {}
        def par(i, a, j, b):                       # custo entre o lugar a do rótulo i e o lugar b do rótulo j
            if i > j:
                i, a, j, b = j, b, i, a
            c = pares.get((i, a, j, b))
            if c is None:
                la, lb = lugs[i][a], lugs[j][b]
                c = pares[(i, a, j, b)] = self._par(la[1].padded(2), la[2], lb[1], lb[2])
            return c
        sorte, ordem, melhor = random.Random(0), list(range(len(fila))), None
        for _ in range(partidas):
            atual = [None] * len(fila)             # índice do lugar de cada rótulo, ou None (fora)
            for _ in range(voltas):
                mudou = False
                for i in ordem:
                    outros = [(j, o) for j, o in enumerate(atual) if o is not None and j != i]
                    esc, custo = None, self.P_FORA if fila[i][3] else math.inf
                    for n, l in enumerate(lugs[i]):
                        c = l[0]
                        if c >= custo:             # em ordem de custo fixo: daqui em diante só piora
                            break
                        for j, o in outros:
                            c += par(i, n, j, o)
                            if c >= custo:
                                break
                        else:
                            esc, custo = n, c
                    mudou |= esc != atual[i]
                    atual[i] = esc
                if not mudou:
                    break
            total = sum(lugs[i][o][0] if o is not None else self.P_FORA for i, o in enumerate(atual)) \
                + sum(par(i, atual[i], j, atual[j]) for i in ordem for j in ordem
                      if i < j and atual[i] is not None and atual[j] is not None)
            if melhor is None or total < melhor[0]:
                melhor = (total, atual)
            sorte.shuffle(ordem)
        for f, l, o in zip(fila, lugs, melhor[1]):
            if o is not None:
                self._desenhar(f[0], f[1], l[o], f[5])


def area_comum(a, b):
    """Área (px²) em que duas caixas se sobrepõem."""
    w = min(a.x1, b.x1) - max(a.x0, b.x0); h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h if w > 0 and h > 0 else 0.0


def cruza_segmento(s, t):
    """Os segmentos s e t ((x, y), (x, y)) se cruzam?"""
    lado = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return lado(*s, t[0]) * lado(*s, t[1]) < 0 and lado(*t, s[0]) * lado(*t, s[1]) < 0


def cruza_caixa(s, b):
    """O segmento s passa por dentro da caixa b?"""
    (x0, y0), (x1, y1) = s
    t0, t1 = 0.0, 1.0
    for p, d, lo, hi in ((x0, x1 - x0, b.x0, b.x1), (y0, y1 - y0, b.y0, b.y1)):
        if abs(d) < 1e-9:
            if not lo < p < hi:
                return False
            continue
        a, c = sorted(((lo - p) / d, (hi - p) / d))
        t0, t1 = max(t0, a), min(t1, c)
    return t0 < t1


def espalhar(ax, itens, folga=1.5):
    """Marcadores que cairiam um sobre o outro (ex. dois hospitais vizinhos e a saída) são afastados só o
    bastante para os dois aparecerem; o lugar real fica marcado por um pontinho com um fio até o marcador.
    itens: lista de (chave, (lon, lat), raio_pt, móvel), por ordem de importância: o primeiro fica onde está.
    Devolve {chave: (lon, lat) onde desenhar}. Itens fixos (móvel=False) nunca saem do lugar."""
    k = ax.figure.dpi / 72
    quadro = ax.get_window_extent()
    px = {c: ax.transData.transform(xy) for c, xy, _, _ in itens}
    postos, out = [], {}            # (x, y, r em px) já colocados
    livre = lambda x, y, r: all(math.hypot(x - a, y - b) >= r + rb + folga * k for a, b, rb in postos)
    for c, xy, r, movel in sorted(itens, key=lambda it: it[3]):        # fixos primeiro, depois na ordem dada
        x, y = px[c]; r *= k
        if not movel or livre(x, y, r):
            postos.append((x, y, r)); out[c] = tuple(xy); continue
        melhor = None
        for passo in range(1, 7):                                       # anéis de meio diâmetro
            d = passo * r
            for g in range(0, 360, 20):
                nx, ny = x + d * math.cos(math.radians(g)), y + d * math.sin(math.radians(g))
                if quadro.x0 + r <= nx <= quadro.x1 - r and quadro.y0 + r <= ny <= quadro.y1 - r and livre(nx, ny, r):
                    melhor = (nx, ny); break
            if melhor:
                break
        if melhor is None:                                              # sem lugar: fica onde está
            postos.append((x, y, r)); out[c] = tuple(xy); continue
        postos.append((*melhor, r))
        out[c] = tuple(ax.transData.inverted().transform(melhor))
    return out


def fio(ax, real, desenho, cor):
    """Pontinho no lugar real e um fio até o marcador afastado por espalhar()."""
    if tuple(real) == tuple(desenho):
        return
    ax.plot([real[0], desenho[0]], [real[1], desenho[1]], color=cor, linewidth=0.7, zorder=4.5)
    ax.plot(*real, "o", color=cor, markersize=2.5, markeredgecolor="white", markeredgewidth=0.4, zorder=4.6)


def legenda_livre(ax, coords, reservas=()):
    """Legenda no canto com menos coisa embaixo: traçado, marcadores, rótulos, rosa e o que mais for reservado
    (reservas: retângulos em fração dos eixos, ex. a escala e a seta do norte)."""
    from matplotlib.transforms import Bbox
    rend = ax.figure.canvas.get_renderer()
    ocup = list(getattr(getattr(ax, "_rotulos", None), "ocup", []))
    ocup += [Bbox(ax.transAxes.transform([(r[0], r[1]), (r[2], r[3])])) for r in reservas]
    pts = ax.transData.transform(np.asarray(coords, dtype=float)) if len(coords) else np.empty((0, 2))
    melhor = None
    for loc in ("lower right", "lower left", "upper right", "upper left", "center right", "center left",
                "lower center", "upper center"):
        leg = ax.legend(fontsize=7, loc=loc)
        bb = leg.get_window_extent(rend)
        custo = sum(max(0, min(bb.x1, o.x1) - max(bb.x0, o.x0)) * max(0, min(bb.y1, o.y1) - max(bb.y0, o.y0)) for o in ocup)
        custo += 50 * int(((pts[:, 0] >= bb.x0) & (pts[:, 0] <= bb.x1) & (pts[:, 1] >= bb.y0) & (pts[:, 1] <= bb.y1)).sum())
        if melhor is None or custo < melhor[0]:
            melhor = (custo, loc)
        if custo == 0:
            break
    ax.legend(fontsize=7, loc=melhor[1])


def rotulo_dentro(ax, xy, texto_, lim, **kw):
    """Rótulo que nunca sai do quadro nem cobre outro rótulo (um posicionador por mapa)."""
    if not hasattr(ax, "_rotulos"):
        ax._rotulos = Rotulos(ax)
    return ax._rotulos(xy, texto_, **kw)


def trechos_proprios(volta, ida, tol_km=0.3):
    """Pedaços da volta que não andam sobre a ida (a mais de tol_km dela) e a fração da volta que coincide.
    volta/ida: listas de (lon, lat)."""
    if not volta or not ida:
        return ([list(volta)] if len(volta) > 1 else []), 0.0
    v, a = np.asarray(volta, dtype=float), np.asarray(ida, dtype=float)
    kx = 111.32 * math.cos(math.radians(float(v[:, 1].mean())))
    v_, a_ = v * [kx, 110.57], a * [kx, 110.57]
    seg = np.diff(a_, axis=0)                      # a ida com um ponto a cada ~100 m (vértices podem estar longe)
    n = np.maximum(1, (np.hypot(seg[:, 0], seg[:, 1]) / 0.1).astype(int) + 1)
    k = np.repeat(np.arange(len(seg)), n)
    t = np.concatenate([np.arange(m) / m for m in n])
    a_ = np.vstack([a_[:-1][k] + seg[k] * t[:, None], a_[-1:]])
    perto = np.zeros(len(v), dtype=bool)
    for i in range(0, len(v), 500):                # em blocos, para não montar uma matriz grande demais
        d2 = ((v_[i:i + 500, None, :] - a_[None, :, :]) ** 2).sum(-1).min(1)
        perto[i:i + 500] = d2 <= tol_km ** 2
    trechos, i = [], 0
    while i < len(v):
        if perto[i]:
            i += 1; continue
        j = i
        while j < len(v) and not perto[j]:
            j += 1
        tr = [tuple(c) for c in v[max(i - 1, 0):min(j + 1, len(v))]]   # emenda na ida, sem buraco
        if len(tr) > 1 and sum(dist_km(p, q) for p, q in zip(tr, tr[1:])) >= 1.0:   # trevo, retorno: ignora
            trechos.append(tr)
        i = j
    return trechos, float(perto.mean())


def pagina_geral(pdf, r, ida, resumo, volta=None, trilha=None):
    """Mapa geral da viagem: trajeto de carro da ida (e da volta, numa travessia) e a trilha, sem nada a menos
    de SAIDA_OCULTA_KM da partida (a casa). ida/volta/trilha: listas de (lon, lat)."""
    iv = resumo.get("iv") or {}
    ivv = iv.get("volta") or {}
    casa = ida[0]
    longe = lambda lon, lat: dist_km(casa, (lon, lat)) > SAIDA_OCULTA_KM
    def km_de(cs):
        k, out = 0.0, []
        for i, c in enumerate(cs):
            if i:
                k += dist_km(cs[i - 1], c)
            out.append(k)
        return out
    def visivel(cs):
        return [c for c in cs if longe(*c)]
    t_ida = visivel(ida)
    t_vol = visivel(volta or [])
    trilha = visivel(trilha or []) or None
    if len(t_ida) < 2:
        return False
    fig = plt.figure(figsize=A4)
    texto(fig, 0.06, 0.975, t("sheet.p2.title", name=r["nome"]), fontsize=12, weight="bold")
    hm = lambda mi: f"{int(mi) // 60}h{int(mi) % 60:02d}"
    sub = t("sheet.p2.sub_out", km=f"{iv.get('km', km_de(ida)[-1]):.0f}", time=hm(iv.get("min", 0)))
    if ivv:
        sub += t("sheet.p2.sub_back", km=f"{ivv['km']:.0f}", time=hm(ivv["min"]))
    texto(fig, 0.06, 0.955, sub + t("sheet.p2.sub_privacy", km=SAIDA_OCULTA_KM),
          fontsize=8 if ivv else 8.5, color=CINZA)
    ax = fig.add_axes([0.06, 0.36, 0.90, 0.58])
    # Pontos de apoio das duas pernas, sem repetir e longe da casa
    def juntar(*listas):
        out = []
        for lst in listas:
            for q in lst or []:
                if longe(q["lon"], q["lat"]) and all(dist_km((q["lon"], q["lat"]), (o["lon"], o["lat"])) > 0.3 for o in out):
                    out.append(q)
        return out
    # No mapa: as maiores primeiro (rótulo garantido antes), depois todas as outras cidades percorridas
    cidades = juntar(iv.get("cidades"), ivv.get("cidades"), iv.get("cidades_percorridas"), ivv.get("cidades_percorridas"))
    hosp = juntar([dict(h, perna="ida") for h in iv.get("hospitais", [])],
                  [dict(h, perna="volta") for h in ivv.get("hospitais", [])])
    destaques = [(iv.get("ultimo_posto"), t("sheet.p2.last_fuel"), "D", LARANJA, t("sheet.p2.leg_last_fuel")),
                 (ivv.get("primeiro_posto"), t("sheet.p2.first_fuel"), "D", "#8e44ad", t("sheet.p2.leg_first_fuel")),
                 (iv.get("inicio_terra"), t("sheet.p2.dirt"), "v", "#7a5230", t("sheet.p2.leg_dirt")),
                 (ivv.get("fim_terra"), t("sheet.p2.dirt_end"), "^", "#7a5230", t("sheet.p2.leg_dirt_end"))]
    destaques = [d_ for d_ in destaques if d_[0] and "lat" in d_[0] and longe(d_[0]["lon"], d_[0]["lat"])]
    todos = t_ida + t_vol + (trilha or []) + [(q["lon"], q["lat"]) for q in cidades + hosp] \
        + [(d_[0]["lon"], d_[0]["lat"]) for d_ in destaques]
    tx, ty = [c[0] for c in todos], [c[1] for c in todos]
    mx, my = (max(tx) - min(tx)) * 0.08 + 0.02, (max(ty) - min(ty)) * 0.08 + 0.02
    x0, x1, y0, y1 = min(tx) - mx, max(tx) + mx, min(ty) - my, max(ty) + my
    esc = 1 / math.cos(math.radians((y0 + y1) / 2))
    alvo = (0.58 * A4[1]) / (0.90 * A4[0])
    if (y1 - y0) * esc / (x1 - x0) < alvo:
        meio, h = (y0 + y1) / 2, alvo * (x1 - x0) / esc / 2; y0, y1 = meio - h, meio + h
    else:
        meio, w = (x0 + x1) / 2, (y1 - y0) * esc / alvo / 2; x0, x1 = meio - w, meio + w
    lim = (x0, x1, y0, y1)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect(esc, adjustable="box")
    ax.set_xticks([]); ax.set_yticks([])
    ax._rotulos = Rotulos(ax)                    # reserva os marcadores antes de pôr os rótulos
    for linha_ in (t_ida, t_vol, trilha or []):
        ax._rotulos.linha(linha_)
    ax._rotulos.juntar()                         # os lugares saem todos juntos, em resolver()
    dest = tuple(resumo["ref"])
    fim_t = tuple(trilha[-1]) if (t_vol and trilha) else None
    # Marcadores vizinhos demais se afastam (por ordem de importância)
    itens = [("dest", dest, 5, True)] + ([("fim", fim_t, 5, True)] if fim_t else []) \
        + [("saida", tuple(t_ida[0]), 5, True)] \
        + [(("d", n), (d_[0]["lon"], d_[0]["lat"]), 6, True) for n, d_ in enumerate(destaques)] \
        + [(("h", n), (h["lon"], h["lat"]), 5, True) for n, h in enumerate(hosp)]
    pos = espalhar(ax, itens)
    for c_, xy, _, _ in itens:
        ax._rotulos.ponto(pos[c_])
    for c in cidades:                            # o ponto da cidade pode ficar sob um marcador, nunca sob um rótulo
        ax._rotulos.ponto((c["lon"], c["lat"]), r=6, leve=True)   # folga: nome colado em outra cidade engana
    # Volta: só onde ela sai da estrada da ida (onde coincidem, uma linha só, para o roxo não parecer outra coisa)
    trechos_v, junto = trechos_proprios(t_vol, t_ida)
    if not t_vol:
        rot_ida = t("sheet.p2.leg_drive")
    elif not trechos_v:
        rot_ida = t("sheet.p2.leg_same_road")
    elif junto >= 0.2:
        rot_ida = t("sheet.p2.leg_out_partly")
    else:
        rot_ida = t("sheet.p2.leg_out")
    ax.plot([c[0] for c in t_ida], [c[1] for c in t_ida], color=VERMELHO, linewidth=2.2, zorder=3, label=rot_ida)
    for n, tr in enumerate(trechos_v):
        ax.plot([c[0] for c in tr], [c[1] for c in tr], color="#8e44ad", linewidth=2.2, linestyle="--", zorder=3,
                label=None if n else (t("sheet.p2.leg_back_other") if junto >= 0.2 else t("sheet.p2.leg_back")))
    if trilha:
        ax.plot([c[0] for c in trilha], [c[1] for c in trilha], color="green", linewidth=2.6, zorder=4, label=t("sheet.leg.trail"))
    fio(ax, t_ida[0], pos["saida"], "green")
    ax.plot(*pos["saida"], "o", color="green", markersize=9, markeredgecolor="white", zorder=5, label=t("sheet.p2.leg_departure"))
    # Rótulos por ordem de importância: início e fim da trilha, postos e terra, hospitais, saída e, por último, cidades
    fio(ax, dest, pos["dest"], "black")
    ax.plot(*pos["dest"], "s", color="black", markersize=9, zorder=5,
            label=t("sheet.leg.car_stop") if trilha and resumo.get("carro_para") else t("sheet.leg.trailhead") if trilha else t("sheet.leg.destination"))
    rotulo_dentro(ax, pos["dest"], resumo["ini_nome" if trilha else "fim_nome"][:32], lim, fontsize=8.5, weight="bold", zorder=6)
    if fim_t:
        fio(ax, fim_t, pos["fim"], "#8e44ad")
        ax.plot(*pos["fim"], "s", color="#8e44ad", markersize=9, zorder=5, label=t("sheet.leg.trail_end"))
        rotulo_dentro(ax, pos["fim"], resumo["fim_nome"][:32], lim, fontsize=8.5, weight="bold", color="#8e44ad", zorder=6)
    for c in cidades:
        ax.plot(c["lon"], c["lat"], "o", color="#555555", markersize=4 if not c["cidade"] else 6, zorder=4)
    for n, (q, rot, mk, cor, leg) in enumerate(destaques):
        xy = pos[("d", n)]
        fio(ax, (q["lon"], q["lat"]), xy, cor)
        ax.plot(*xy, mk, color=cor, markersize=10, markeredgecolor="black" if mk == "D" else "white",
                zorder=5, label=leg)
        rotulo_dentro(ax, xy, rot.format(km=q["km"]), lim, fontsize=8, weight="bold", color=cor, zorder=6)
    for i, h in enumerate(hosp, 1):
        h["id"] = f"H{i}"
        xy = pos[("h", i - 1)]
        fio(ax, (h["lon"], h["lat"]), xy, "#c0392b")
        ax.plot(*xy, "P", color="#c0392b", markersize=10, markeredgecolor="white", zorder=5,
                label=t("sheet.leg.hospital") if i == 1 else None)
        rotulo_dentro(ax, xy, h["id"], lim, fontsize=8, weight="bold", color="#c0392b", zorder=6)
    rotulo_dentro(ax, pos["saida"], t("sheet.p2.departure"), lim, fontsize=8, weight="bold", color="green", zorder=6)
    # Cidades por último: só onde não cobrem o que importa (postos, hospitais, início e fim)
    for c in cidades:
        rotulo_dentro(ax, (c["lon"], c["lat"]), c["nome"][:22], lim, fontsize=7, color="#333333", zorder=6,
                      opcional=True, ligar=True)
    ax._rotulos.resolver()
    # Escala e norte
    larg_km = (x1 - x0) * 111.32 / esc
    passo = next((v for v in (1, 2, 5, 10, 20, 50, 100) if v >= larg_km / 6), 100)
    sx, sy = x0 + (x1 - x0) * 0.04, y0 + (y1 - y0) * 0.04
    dx_km = passo / (111.32 / esc)
    ax.plot([sx, sx + dx_km], [sy, sy], color="black", linewidth=3, solid_capstyle="butt", zorder=7)
    ax.plot([sx, sx + dx_km / 2], [sy, sy], color="white", linewidth=1.2, solid_capstyle="butt", zorder=8)
    ax.annotate(f"{passo:g} km", (sx + dx_km / 2, sy), xytext=(0, 4), textcoords="offset points", ha="center",
                fontsize=7, weight="bold", zorder=8)
    ax.annotate("N", xy=(0.04, 0.97), xytext=(0.04, 0.88), xycoords="axes fraction", ha="center", va="top",
                fontsize=11, weight="bold", arrowprops=dict(arrowstyle="-|>", color="black", lw=2))
    legenda_livre(ax, t_ida + t_vol + (trilha or []), reservas=[(0.0, 0.0, 0.25, 0.1), (0.0, 0.84, 0.09, 1.0)])
    # Cidades percorridas, em ordem de passagem (sem as perto da casa)
    y = 0.338
    nomes = lambda lst: [c["nome"] for c in sorted(lst or [], key=lambda c: c["km"]) if longe(c["lon"], c["lat"])]
    c_ida = nomes(iv.get("cidades_percorridas") or iv.get("cidades"))
    c_vol = nomes(ivv.get("cidades_percorridas") or ivv.get("cidades")) if ivv else []
    linhas_c = []
    if c_ida or c_vol:
        if not ivv:
            linhas_c.append((t("sheet.p2.towns"), c_ida))
        else:
            linhas_c.append((t("sheet.p2.towns_out"), c_ida))
            linhas_c.append((t("sheet.p2.towns_back"), [t("sheet.p2.towns_same")] if c_vol == c_ida[::-1] else c_vol))
    for cab, lst in linhas_c:
        txt = cab + (" · ".join(lst) if lst else t("sheet.p2.no_towns"))
        palavras, atual = txt.split(" "), ""
        for w_ in palavras:            # quebra em linhas que caibam na página
            if atual and largura_texto(fig, atual + " " + w_, 7.5) > 0.86:
                texto(fig, 0.06, y, atual, fontsize=7.5); y -= 0.014; atual = w_
            else:
                atual = (atual + " " + w_).strip()
        texto(fig, 0.06, y, atual, fontsize=7.5); y -= 0.014
    if linhas_c:
        y -= 0.006
    # Lista de hospitais
    texto(fig, 0.06, y, t("sheet.p2.hospitals"), fontsize=10, weight="bold", color="#c0392b"); y -= 0.022
    for x, cab in ((0.07, t("sheet.col.no")), (0.12, t("sheet.col.name")), (0.50, t("sheet.col.km_road")),
                   (0.65, t("sheet.col.phone")), (0.82, t("sheet.col.coords"))):
        texto(fig, x, y, cab, fontsize=7.5, color=CINZA)
    y -= 0.017
    cabem = max(1, int((y - 0.045) / 0.017) + 1)
    for h in hosp[:min(14, cabem)]:
        texto(fig, 0.07, y, h["id"], fontsize=9, weight="bold", color="#c0392b")
        texto(fig, 0.12, y, h["nome"][:42], fontsize=8.5)
        texto(fig, 0.50, y, f"{t('sheet.p2.leg_' + h['perna'])} {h['km']:.0f} · {D(h['dist_m'] / 1000)}", fontsize=8.5)
        telefone(fig, 0.65, y, h["tel"] or "-", 8, 0.14)
        texto(fig, 0.82, y, coord(h["lat"], h["lon"]), fontsize=7.5, color=CINZA)
        y -= 0.017
    if not hosp:
        texto(fig, 0.07, y, t("sheet.p2.no_hospital"), fontsize=8.5)
    rodape(fig, t("sheet.footer_osm") + (f", {FONTE_SAUDE[:-2]}." if FONTE_SAUDE else "."))
    pdf.savefig(fig); plt.close(fig)
    return True


SECO_KM = 5.0   # trecho sem água conhecida maior que isso é destacado


def trechos_secos(na, total):
    """Trechos da trilha sem água conhecida maiores que SECO_KM: (km_ini, km_fim, de, até)."""
    nm = lambda p: t("poi.spring") if e_nascente(p["nome"]) else p["nome"]
    marcos = [(0.0, t("sheet.water.the_start"))] + [(p["ao_longo"], t("sheet.water.mark", id=p["id"], name=nm(p))) for p in na] \
        + [(total, t("sheet.water.the_end"))]
    return [(a[0], b[0], a[1], b[1]) for a, b in zip(marcos, marcos[1:]) if b[0] - a[0] > SECO_KM]


def pagina_mapa(pdf, r, coords, pts, km, alt, resumo, relevo):
    """coords: a trilha; numa viagem de carro (resumo['carro']), o trajeto de carro até o destino."""
    carro = resumo.get("carro")
    ref = resumo["ref"]                     # início da trilha, ou o destino na viagem de carro
    fig = plt.figure(figsize=A4)
    texto(fig, 0.06, 0.982, f"{r['nome']}: " + (t("sheet.p3.title_car") if carro else t("sheet.p3.title_trail")),
          fontsize=12, weight="bold")   # um pouco acima das outras páginas: cabe uma linha de aviso sobre a moldura

    # Água: posição ao longo da trilha
    agua = []
    for p in pts:
        if p["pref"] == "AGUA" and not carro:
            k, d = na_trilha(p, coords, km)
            agua.append(dict(p, ao_longo=k, dist=d, alt=relevo.altura(p["lat"], p["lon"])))
    agua.sort(key=lambda p: (p["dist"] > 1.0, p["ao_longo"] if p["dist"] <= 1.0 else p["dist"]))
    for i, p in enumerate(agua, 1):
        p["id"] = str(i)
    na = [p for p in agua if p["dist"] <= 1.0]
    if na:
        na[-1]["ultima"] = True
    for a_, b_ in zip(na, na[1:]):
        a_["proxima"] = b_["ao_longo"] - a_["ao_longo"]
    if na:
        na[-1]["proxima"] = km[-1] - na[-1]["ao_longo"]     # da última água até o fim
    secos = trechos_secos(na, km[-1])
    abrigos = []   # curados (regions/br/dados/parques.yaml) e do OSM ("não verificado"); só no GPX e aqui, nunca no .img
    for p in pts:
        if p["pref"] == "ABRIGO" and not carro:
            k, d = na_trilha(p, coords, km)
            abrigos.append(dict(p, ao_longo=k, dist=d, alt=relevo.altura(p["lat"], p["lon"]),
                                verificado=not any(s in p["desc"] for s in i18n.todas("gpx.unverified")),
                                reserva=any(s in p["desc"] for s in i18n.todas("gpx.booking"))))
    abrigos.sort(key=lambda p: (p["dist"] > 1.0, p["ao_longo"] if p["dist"] <= 1.0 else p["dist"]))
    for i, p in enumerate(abrigos, 1):
        p["id"] = f"A{i}"
    postos = sorted([p for p in pts if p["pref"] == "POSTO"], key=lambda p: dist_km(ref, (p["lon"], p["lat"])))[:4]
    for i, p in enumerate(postos, 1):
        p["id"] = f"C{i}"
    # Mapa: inclui os postos se não ficarem longe demais
    # O mapa é o elemento principal da página: largura total e ~64% da altura
    ax = fig.add_axes([0.06, 0.295, 0.90, 0.655])
    perto = postos
    adiados = []                                  # rótulos colocados depois de fixar a área do mapa
    if carro:
        # Fim da viagem: do último posto da estrada (ou dos últimos 25 km) até o destino, inteiro no mapa.
        # Nunca entra a área perto da casa: só pontos a mais de 10 km em linha reta da partida.
        iv = resumo.get("iv") or {}
        u = iv.get("ultimo_posto")
        if u and "lat" not in u:                  # ida_volta.json antigo: coordenadas na lista de postos
            u = next((dict(u, lat=q["lat"], lon=q["lon"]) for q in iv.get("postos", [])
                      if q["nome"] == u["nome"] and q["km"] == u["km"]), None)
        k_ini = min(u["km"] - 1, km[-1] - 5) if u else km[-1] - 25
        k_ini = max(k_ini, km[-1] - 40)
        fim = [(c, k) for c, k in zip(coords, km) if k >= k_ini and dist_km(coords[0], c) > 10]
        xs, ys = [c[0] for c, _ in fim] + [ref[0]], [c[1] for c, _ in fim] + [ref[1]]
        for p in postos[:2]:                      # os 2 postos mais perto do destino, se não estiverem longe
            if dist_km(ref, (p["lon"], p["lat"])) <= 20:
                xs.append(p["lon"]); ys.append(p["lat"])
        mk = 1.5 / 111.0                          # ~1,5 km de folga
        x0, x1, y0, y1 = min(xs) - mk, max(xs) + mk, min(ys) - mk, max(ys) + mk
        if len(fim) > 1:
            ax.plot([c[0] for c, _ in fim], [c[1] for c, _ in fim], color=VERMELHO, linewidth=2.2, zorder=3,
                    label=t("sheet.p3.leg_drive_end"))
            (lx, ly), k0 = fim[0]
            ax.plot(lx, ly, "o", color=VERMELHO, markersize=7, markeredgecolor="white", zorder=4)
            if not (u and "lat" in u and dist_km((lx, ly), (u["lon"], u["lat"])) < 2):   # longe do último posto
                adiados.append(((lx, ly), t("sheet.p3.km_from_home", km=f"{k0:.0f}"), dict(fontsize=7, weight="bold", color=VERMELHO)))
        if u and k_ini <= u["km"]:
            ax.plot(u["lon"], u["lat"], "D", color=LARANJA, markersize=11, markeredgecolor="black", zorder=5,
                    label=t("sheet.p3.leg_last_fuel"))
            adiados.append(((u["lon"], u["lat"]), t("sheet.p3.last_fuel", km=f"{u['km']:.0f}") + f"\n{u['nome'][:24]}",
                            dict(fontsize=7.5, weight="bold", color=LARANJA)))
        ax.plot(ref[0], ref[1], "s", color="black", markersize=9, zorder=4, label=t("sheet.leg.destination"))
    else:
        xs, ys = [c[0] for c in coords], [c[1] for c in coords]
        margem = 0.015
        x0, x1, y0, y1 = min(xs) - 0.012, max(xs) + 0.012, min(ys) - margem, max(ys) + margem
        ax.plot(xs, ys, color=VERMELHO, linewidth=2.2, zorder=3, label=t("sheet.leg.trail"))
        ax.plot(xs[0], ys[0], "o", color="green", markersize=9, zorder=4, label=t("sheet.leg.start"))
        ax.plot(xs[-1], ys[-1], "s", color="black", markersize=8, zorder=4, label=t("sheet.leg.destination"))
    # Aspecto real (sem achatar): o recorte cresce no sentido que sobra para preencher a caixa
    esc = 1 / math.cos(math.radians((y0 + y1) / 2))
    alvo = (0.655 * A4[1]) / (0.90 * A4[0])          # altura/largura da caixa do mapa
    if (y1 - y0) * esc / (x1 - x0) < alvo:
        meio, h = (y0 + y1) / 2, alvo * (x1 - x0) / esc / 2; y0, y1 = meio - h, meio + h
    else:
        meio, w = (x0 + x1) / 2, (y1 - y0) * esc / alvo / 2; x0, x1 = meio - w, meio + w
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect(esc, adjustable="box")
    # Limite da área protegida oficial (areas_oficiais.py), tracejado, quando passa pelo mapa
    from shapely.geometry import box as caixa_, shape as forma_
    vis_, rot_lim = caixa_(x0, y0, x1, y1), t("sheet.p3.leg_boundary")
    for g_ in filter(None, resumo.get("areas_geo") or []):
        borda = forma_(g_).boundary.intersection(vis_)
        for l_ in getattr(borda, "geoms", [borda]):
            if l_.geom_type == "LineString" and l_.length > 0:
                xs_, ys_ = l_.xy
                ax.plot(xs_, ys_, color="#2e7d32", linewidth=1.1, linestyle=(0, (5, 3)), alpha=0.75, zorder=2, label=rot_lim)
                rot_lim = None                    # uma entrada só na legenda
    if rot_lim:                                   # nenhum limite na janela: o mapa inteiro pode estar dentro da área
        for g_, pr_ in zip(resumo.get("areas_geo") or [], resumo.get("areas") or []):
            if g_ and forma_(g_).contains(vis_):   # aviso sob o título, fora da legenda (lá parecia um item solto)
                texto(fig, 0.06, 0.953, va="bottom", s=t("sheet.p3.all_inside", name=pr_.get("nome", "")),
                      fontsize=7.5, color="#2e7d32")   # logo acima da moldura (0,95)
                break
    # Rosa e declinação no canto de cima com menos traçado (direita, se empatar)
    no_canto = lambda dir_: sum(1 for c in coords if y0 + (y1 - y0) * 0.66 <= c[1] <= y1 and
                                ((x0 + x1) / 2 <= c[0] <= x1 if dir_ else x0 <= c[0] <= (x0 + x1) / 2))
    rosa_dir = no_canto(True) <= no_canto(False)
    ax._rotulos = Rotulos(ax)
    if resumo.get("dec"):                         # canto da rosa e do texto da declinação
        from matplotlib.transforms import Bbox
        ax._rotulos.ocup.append(Bbox(ax.transAxes.transform([(0.50, 0.66), (1.0, 1.0)] if rosa_dir else [(0.0, 0.66), (0.5, 1.0)])))
    dentro_ = lambda p: x0 <= p["lon"] <= x1 and y0 <= p["lat"] <= y1
    cumes = [p for p in pts if p["pref"] == "CUME" and dentro_(p)]
    ax._rotulos.linha(coords)                     # rótulos evitam ficar sobre a trilha (ou a estrada)
    # Caminho de cada saída de fuga, do traçado até a estrada (saidas.json, roteiro.py saidas), tracejado verde
    rot_cam = t("sheet.p3.leg_escape_path")
    for sa in resumo.get("saidas") or []:
        cam = sa.get("caminho") or []
        if len(cam) > 1 and sa.get("ate_estrada_km", 0) >= 0.1:
            ax.plot([c[0] for c in cam], [c[1] for c in cam], color="#2e7d32", linewidth=1.8, linestyle=(0, (4, 2)),
                    zorder=3.5, label=rot_cam)
            rot_cam = None
            ax._rotulos.linha(cam)
    # Marcadores vizinhos demais se afastam: início, destino, postos da estrada e cumes ficam no lugar;
    # água, abrigo, combustível e saídas se afastam um do outro (e de um cume embaixo) só o necessário
    saidas = [(i, sa) for i, sa in enumerate(resumo.get("saidas") or [], 1) if dentro_(sa)]
    grupos = ((agua, AZUL, "o", t("sheet.leg.water")), (abrigos, MARROM, "p", t("sheet.leg.shelter")),
              (perto, LARANJA, "D", t("sheet.leg.fuel")))
    itens = [("ref", tuple(ref), 5, False), ("ini", tuple(coords[0]), 5, False)] \
        + ([] if carro else [("fim", tuple(coords[-1]), 5, False)]) \
        + [(("a", n), xy, 6, False) for n, (xy, _, _) in enumerate(adiados)] \
        + [(("g", g, n), (p["lon"], p["lat"]), 6, True) for g, (grupo, _, _, _) in enumerate(grupos)
           for n, p in enumerate(grupo) if dentro_(p)] \
        + [(("s", i), (sa["lon"], sa["lat"]), 5.5, True) for i, sa in saidas] \
        + [(("c", n), (p["lon"], p["lat"]), 2.5, False) for n, p in enumerate(cumes)]
    pos = espalhar(ax, itens)
    # Reserva todos os marcadores antes de qualquer rótulo, para nenhum texto cobrir um ponto
    for c_, _, _, _ in itens:
        ax._rotulos.ponto(pos[c_])
    for xy, t_, kw in adiados:
        rotulo_dentro(ax, xy, t_, None, zorder=6, **kw)
    if cumes:
        ax.plot([pos[("c", n)][0] for n in range(len(cumes))], [pos[("c", n)][1] for n in range(len(cumes))], "^",
                color="#7a5230", markersize=7, markeredgecolor="white", zorder=4.5, label=t("sheet.p3.leg_peak"))
    for g, (grupo, cor, mk, rot) in enumerate(grupos):
        vis = [(n, p) for n, p in enumerate(grupo) if dentro_(p)]
        if vis:
            xy = [pos[("g", g, n)] for n, _ in vis]
            for (_, p), q in zip(vis, xy):
                fio(ax, (p["lon"], p["lat"]), q, cor)
            ax.plot([q[0] for q in xy], [q[1] for q in xy], mk, color=cor, markersize=11, zorder=5,
                    markeredgecolor="white", label=rot)
            for (_, p), q in zip(vis, xy):
                rotulo_dentro(ax, q, p["id"], None, fontsize=8, weight="bold", color=cor, zorder=6,
                              bbox=dict(facecolor="white", alpha=0.6, edgecolor="none", pad=0.3))
    for n, (i, sa) in enumerate(saidas):
        q = pos[("s", i)]
        fio(ax, (sa["lon"], sa["lat"]), q, "#2e7d32")
        ax.plot(*q, "X", color="#2e7d32", markersize=10, markeredgecolor="white", zorder=5,
                label=t("sheet.p3.leg_escape") if n == 0 else None)
        rotulo_dentro(ax, q, f"S{i}", None, fontsize=8, weight="bold", color="#2e7d32", zorder=6)
    # Postos fora do mapa: seta na borda apontando para eles, com a distância até o início
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    setas = []   # postos na mesma direção dividem uma seta só, com um rótulo de várias linhas
    for p in postos:
        if x0 <= p["lon"] <= x1 and y0 <= p["lat"] <= y1:
            continue
        dx, dy = (p["lon"] - cx), (p["lat"] - cy) * esc
        f_ = min(((x1 - cx) * 0.92) / abs(dx) if dx else 9e9, ((y1 - cy) * esc * 0.92) / abs(dy) if dy else 9e9)
        bx, by = cx + dx * f_, cy + dy * f_ / esc
        ux, uy = dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)
        d0 = dist_km(ref, (p["lon"], p["lat"]))
        nome_ = re.sub(r"(?i)^estaci[oó]n de servicios?\s*", "E.S. ", p["nome"]).strip()   # "E.S. Mizque" cabe inteiro
        rot = f"C{p['id'][1:]} {nome_[:20]} · {D(d0)} km"
        junto = next((s_ for s_ in setas if abs(s_[0] - bx) < (x1 - x0) * 0.08 and abs(s_[1] - by) < (y1 - y0) * 0.08), None)
        if junto:
            junto[4].append(rot)
        else:
            setas.append([bx, by, ux, uy, [rot]])
    for bx, by, ux, uy, rots in setas:
        ax.annotate("", xy=(bx, by), xytext=(bx - ux * 0.012, by - uy * 0.012 / esc),
                    arrowprops=dict(arrowstyle="-|>", color=LARANJA, lw=2.5), zorder=6)
        ax._rotulos.ponto((bx, by), r=9)
        ax._rotulos.linha([(bx, by), (bx - ux * 0.012, by - uy * 0.012 / esc)])   # nenhum outro rótulo sobre a seta
        rotulo_dentro(ax, (bx - ux * 0.012, by - uy * 0.012 / esc), "\n".join(rots), None, lado="left" if ux < 0 else "right",
                      fontsize=7, weight="bold", color=LARANJA, zorder=6, tol_linha=0)
    for p in cumes:   # nomes de cume por último e só onde couberem
        rotulo_dentro(ax, (p["lon"], p["lat"]), p["nome"][:22], (x0, x1, y0, y1), fontsize=6.5, color="#7a5230", opcional=True)
    # Escala gráfica no canto inferior esquerdo
    larg_km = (x1 - x0) * 111.32 / esc
    passo = next(v for v in (0.5, 1, 2, 5, 10, 20) if v >= larg_km / 6)
    sx, sy = x0 + (x1 - x0) * 0.04, y0 + (y1 - y0) * 0.04
    dx_km = passo / (111.32 / esc)
    ax.plot([sx, sx + dx_km], [sy, sy], color="black", linewidth=3, solid_capstyle="butt", zorder=7)
    ax.plot([sx, sx + dx_km / 2], [sy, sy], color="white", linewidth=1.2, solid_capstyle="butt", zorder=8)
    ax.annotate(f"{passo:g} km", (sx + dx_km / 2, sy), xytext=(0, 4), textcoords="offset points", ha="center",
                fontsize=7, weight="bold", zorder=8)
    ax.grid(True, linewidth=0.4, alpha=0.6)
    ax.tick_params(labelsize=6)
    legenda_livre(ax, coords, reservas=[(0.0, 0.0, 0.25, 0.1)])   # a rosa já está reservada em ax._rotulos
    # Orientação: norte verdadeiro (= grade lat/lon) e norte magnético pela declinação do WMM2025
    dec = resumo.get("dec")
    if dec:
        d, var, modelo = dec
        rosa = fig.add_axes([0.74, 0.80, 0.20, 0.145] if rosa_dir else [0.08, 0.80, 0.20, 0.145])
        rosa.set_xlim(-1.3, 1.3); rosa.set_ylim(-0.15, 1.35); rosa.set_aspect("equal"); rosa.axis("off")
        rosa.add_patch(plt.Circle((0, 0), 1.18, transform=rosa.transData, facecolor="white", alpha=0.85,
                                  edgecolor="none", zorder=0))
        rosa.annotate("", xy=(0, 1.0), xytext=(0, 0), arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.8", color="black", lw=2.5))
        rosa.text(0, 1.04, "N", ha="center", va="bottom", fontsize=12, weight="bold")
        a = math.radians(d)                       # positivo = leste = gira para a direita
        mx, my = math.sin(a) * 0.95, math.cos(a) * 0.95
        rosa.annotate("", xy=(mx, my), xytext=(0, 0), arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.8", color=VERMELHO, lw=2.5))
        rosa.text(mx * 1.1, my * 1.1, "NM", ha="right" if d < 0 else "left", va="bottom", fontsize=10, weight="bold", color=VERMELHO)
        from matplotlib.patches import Arc
        ini, fim = sorted((90, 90 - d))
        rosa.add_patch(Arc((0, 0), 1.2, 1.2, theta1=ini, theta2=fim, color=VERMELHO, lw=1))
        rosa.text(math.sin(a) * 0.5 + (-0.08 if d < 0 else 0.08), math.cos(a) * 0.5, graus(d),
                  ha="right" if d < 0 else "left", va="center", fontsize=9, color=VERMELHO, weight="bold")
        txt, _ = texto_declinacao(dec, date.today())
        oeste = d < 0
        dica = t("sheet.p3.compass_west" if oeste else "sheet.p3.compass_east", deg=graus(d))
        var_ = i18n.decimal(abs(var) * 60, 0 if abs(var) * 60 >= 1 else 1)
        ax.text(0.985 if rosa_dir else 0.015, 0.765, t("sheet.p3.declination", txt=txt, var=var_,
                dir=t("sheet.p3.west") if var < 0 else t("sheet.p3.east"), model=modelo) + f"\n{dica}",
                transform=ax.transAxes, ha="right" if rosa_dir else "left", va="top",
                fontsize=7, color=VERMELHO, bbox=dict(facecolor="white", alpha=0.6, edgecolor="none", pad=2), zorder=2.5)   # sob a trilha (zorder 3): o texto nunca esconde o traçado

    # Perfil com a água marcada
    ax2 = fig.add_axes([0.08, 0.135, 0.86, 0.12])  # faixa fina (12% da página) abaixo do mapa
    if not np.isnan(alt).all():
        ax2.fill_between(km, np.nan_to_num(alt, nan=np.nanmin(alt)), np.nanmin(alt) - 20, color="#d9c7a7")
        ax2.plot(km, alt, color="#7a5230", linewidth=1.2)
        ax2.set_ylim(np.nanmin(alt) - 20, np.nanmax(alt) + 60)
        for p in agua:
            if p["dist"] <= 1.0:
                ok_ = ~np.isnan(alt)            # altitude interpolada no km exato (o vértice mais perto pode estar longe, numa reta)
                a_ = float(np.interp(p["ao_longo"], np.asarray(km)[ok_], np.asarray(alt)[ok_]))
                ax2.plot(p["ao_longo"], a_, "o", color=AZUL, markersize=9, markeredgecolor="white", zorder=5)
                ax2.annotate(p["id"], (p["ao_longo"], a_), fontsize=8, weight="bold", color=AZUL,
                             xytext=(0, 8), textcoords="offset points", ha="center")
    ax2.set_xlim(-km[-1] * 0.02, km[-1] * 1.03)   # folga à esquerda: o rótulo da água no km 0 não corta
    ax2.set_xlabel(t("sheet.p3.x_car") if carro else t("sheet.p3.x_trail"), fontsize=7, labelpad=1); ax2.set_ylabel("m", fontsize=7)
    ax2.tick_params(labelsize=7); ax2.grid(True, linewidth=0.4, alpha=0.6)
    ax2.set_title(t("sheet.p3.profile") + resumo["altitude"], fontsize=7, loc="left")
    lista = " · ".join(f"{p['id']}: km {D(p['ao_longo'])}" + (t("sheet.p3.last_mark") if p.get("ultima") else "")
                       for p in agua if p["dist"] <= 1.0)
    if carro:
        texto(fig, 0.06, 0.075, t("sheet.p3.car_note"), fontsize=9, weight="bold", color=LARANJA)
    else:
        if not lista:
            s = t("sheet.p3.no_water") + (
                t("sheet.p3.nearest_water", km=f"{D(min(p['dist'] for p in agua))}") if agua else "")
            texto(fig, 0.06, 0.075, s, fontsize=tamanho_que_cabe(fig, s, 9, 0.88), weight="bold", color=AZUL)
        else:   # cabe na largura da página: quebra em até 2 linhas e, se ainda sobrar, manda para a tabela
            cab_ = t("sheet.p3.water_on_trail")
            itens = [cab_] + lista.split(" · ")
            linhas_ = [[]]
            for k, it in enumerate(itens):
                resto = t("sheet.p3.more_in_table", n=len(itens) - k - 1) if len(linhas_) == 2 and k < len(itens) - 1 else ""
                if linhas_[-1] and largura_texto(fig, " · ".join(linhas_[-1] + [it] + ([resto] if resto else [])), 9) > 0.86:
                    if len(linhas_) == 2:
                        linhas_[-1].append(t("sheet.p3.more_in_table", n=len(itens) - k))
                        break
                    linhas_.append([])
                linhas_[-1].append(it)
            for k, l in enumerate(linhas_):
                s = " · ".join(l).replace(f"{cab_} · ", f"{cab_} ").replace(" · …", " …")
                texto(fig, 0.06, 0.088 - 0.016 * k if len(linhas_) > 1 else 0.075, s, fontsize=9, weight="bold", color=AZUL)
        texto(fig, 0.06, 0.052, t("sheet.p3.tables_next"), fontsize=8.5, color=CINZA)
    texto(fig, 0.06, 0.022, t("sheet.footer_coords"), fontsize=6.5, color=CINZA)
    pdf.savefig(fig); plt.close(fig)

    # Página 3: tabelas de água e combustível
    fig = plt.figure(figsize=A4)
    def quebra(y, precisa):
        """Começa outra página se o que vem não cabe nesta."""
        nonlocal fig
        if y - precisa > 0.05:
            return y
        texto(fig, 0.06, 0.022, t("sheet.p4.continues"), fontsize=6.5, color=CINZA)
        pdf.savefig(fig); plt.close(fig)
        fig = plt.figure(figsize=A4)
        texto(fig, 0.06, 0.975, t("sheet.p4.continued", name=r["nome"]), fontsize=12, weight="bold")
        return 0.955
    texto(fig, 0.06, 0.975, f"{r['nome']}: " + (t("sheet.p4.title_car") if carro else t("sheet.p4.title_trail")), fontsize=12, weight="bold")
    y = 0.955 + 0.005
    for pq in resumo.get("parques") or []:
        y = pagina_parque(fig, y - 0.005, pq) + 0.005
    if not carro:
        y = faixa(fig, y - 0.005, tn("sheet.p4.water_band", len(agua)) if agua else t("sheet.p4.water_none"), AZUL)
    if agua:
        def cabecalho(y):
            for x, cab in ((0.07, t("sheet.col.no")), (0.12, t("sheet.col.name")), (0.37, t("sheet.col.km_trail")),
                           (0.56, t("sheet.col.next_water")), (0.69, t("sheet.col.altitude")), (0.78, t("sheet.col.coords"))):
                texto(fig, x, y, cab, fontsize=8, color=CINZA)
            return y - 0.018
        y = cabecalho(y)
        tabela = [p for p in agua if p["dist"] <= 1.0][:40] + [p for p in agua if p["dist"] > 1.0][:12]
        for p in tabela:
            if y - 0.045 < 0.05:   # não cabe: continua na página seguinte, com o cabeçalho
                y = cabecalho(quebra(y, 1.0) - 0.01)
            nome = t("sheet.p4.unnamed_spring") if e_nascente(p["nome"]) else p["nome"]
            onde = (t("sheet.p4.at_km", km=f"{D(p['ao_longo'])}", m=f"{p['dist'] * 1000:.0f}") if p["dist"] <= 1.0
                    else t("sheet.p4.off_trail", km=f"{D(p['dist'])}"))
            altura = "" if math.isnan(p["alt"]) else f"{p['alt']:.0f} m"
            texto(fig, 0.07, y, p["id"], fontsize=10, weight="bold", color=AZUL)
            texto(fig, 0.12, y, nome[:30], fontsize=10 if p.get("ultima") else 9.5,
                  weight="bold" if p.get("ultima") else "normal", color=AZUL if p.get("ultima") else "black")
            texto(fig, 0.37, y, onde, fontsize=9)
            if p.get("proxima") is not None:
                seco = p["proxima"] > SECO_KM
                texto(fig, 0.56, y, (t("sheet.p4.end") if p.get("ultima") else "") + f"{D(p['proxima'])} km" + (" ⚠" if seco else ""),
                      fontsize=8.5, weight="bold" if seco else "normal", color=VERMELHO if seco else "black")
            texto(fig, 0.69, y, altura, fontsize=9)
            texto(fig, 0.78, y, coord(p["lat"], p["lon"]), fontsize=8.5, family="DejaVu Sans Mono")
            y -= 0.021
            if p.get("ultima"):
                texto(fig, 0.12, y + 0.004, t("sheet.p4.last_water"), fontsize=9,
                      weight="bold", color=AZUL)
                y -= 0.019
        texto(fig, 0.07, y, t("sheet.p4.water_note"),
              fontsize=7.5, color=CINZA)
        y -= 0.02
    if not carro and secos:
        y = quebra(y, 0.06)
        texto(fig, 0.07, y, t("sheet.p4.dry", km=f"{SECO_KM:g}"), fontsize=9,
              weight="bold", color=VERMELHO); y -= 0.019
        for a_, b_, de, ate in secos:
            y = quebra(y, 0.025)
            texto(fig, 0.09, y, t("sheet.p4.dry_item", a=f"{D(a_)}", b=f"{D(b_)}", len=f"{D(b_ - a_)}", frm=de[:30], to=ate[:30]), fontsize=9,
                  color=VERMELHO); y -= 0.018
        y -= 0.006
    if abrigos:
        y = quebra(y, 0.06)
        texto(fig, 0.07, y, t("sheet.p4.shelters", n=len(abrigos)),
              fontsize=9, weight="bold", color=MARROM); y -= 0.019
        for p in abrigos[:8]:
            y = quebra(y, 0.025)
            onde = (t("sheet.p4.at_km", km=f"{D(p['ao_longo'])}", m=f"{p['dist'] * 1000:.0f}") if p["dist"] <= 1.0
                    else t("sheet.p4.off_trail", km=f"{D(p['dist'])}"))
            altura = "" if math.isnan(p["alt"]) else f"{p['alt']:.0f} m"
            texto(fig, 0.07, y, p["id"], fontsize=9.5, weight="bold", color=MARROM)
            texto(fig, 0.12, y, p["nome"][:28], fontsize=9.5)
            texto(fig, 0.37, y, onde, fontsize=9)
            sit = (t("sheet.p4.curated") if p["verificado"] else t("sheet.p4.unverified")) + (t("sheet.p4.booking") if p["reserva"] else "")
            texto(fig, 0.55, y, sit, fontsize=tamanho_que_cabe(fig, sit, 7.5, 0.15 / 0.9, 5.5), color="black" if p["verificado"] else VERMELHO)
            texto(fig, 0.705, y, altura, fontsize=9)
            texto(fig, 0.78, y, coord(p["lat"], p["lon"]), fontsize=8.5, family="DejaVu Sans Mono")
            y -= 0.019
        y -= 0.006
    # Rotas de fuga (trilhas do traçado até estradas, do OSM)
    if not carro:
        y = quebra(y, 0.08 + 0.019 * min(10, len(resumo.get("saidas") or [])))
        sai = resumo.get("saidas")
        y = faixa(fig, y - 0.005, tn("sheet.p4.escape_band", len(sai)) if sai else t("sheet.p4.escape_none"), "#2e7d32")
        if sai:
            for x, cab in ((0.07, t("sheet.col.no")), (0.12, t("sheet.col.exit_km")), (0.34, t("sheet.col.walk_road")),
                           (0.53, t("sheet.col.road")), (0.78, t("sheet.col.exit_coords"))):
                texto(fig, x, y, cab, fontsize=8, color=CINZA)
            y -= 0.018
            for i, sa in enumerate(sai[:10], 1):
                texto(fig, 0.07, y, f"S{i}", fontsize=10, weight="bold", color="#2e7d32")
                texto(fig, 0.12, y, f"km {D(sa['km'])}", fontsize=9.5)
                texto(fig, 0.34, y, f"{D(sa['ate_estrada_km'])} km" if sa["ate_estrada_km"] >= 0.1
                      else t("sheet.p4.crosses"), fontsize=9.5)
                texto(fig, 0.53, y, sa["estrada"][:28], fontsize=9)
                texto(fig, 0.78, y, coord(sa["lat"], sa["lon"]), fontsize=8.5, family="DejaVu Sans Mono")
                y -= 0.019
            texto(fig, 0.07, y, t("sheet.p4.escape_note"), fontsize=7.5, color=CINZA)
        else:
            # o número do pacote do país: emergência geral, senão bombeiros (BR 193, PE 116, PY 132...)
            num_ = next((f"{t_} ({n_})" for chave in ("emerg", "bomb") for n_, t_ in EMERGENCIA if chave in sem_acento_(n_)), "")
            for parte in linhas_que_cabem(fig, t("sheet.p4.no_escape") + (t("sheet.p4.call", num=num_) if num_ else "."), 8, 0.87, "normal"):
                texto(fig, 0.07, y, parte, fontsize=8, color=VERMELHO); y -= 0.016
        y -= 0.008

    # Combustível: distância até o início da trilha (onde se chega de carro)
    y = quebra(y, 0.30)
    y = faixa(fig, y - 0.005, tn("sheet.p4.fuel_band_car" if carro else "sheet.p4.fuel_band", len(postos)) if postos
              else t("sheet.p4.fuel_none"), LARANJA)
    if postos:
        for x, cab in ((0.07, t("sheet.col.no")), (0.12, t("sheet.col.name")),
                       (0.40, t("sheet.col.to_destination") if carro else t("sheet.col.to_trailhead")),
                       (0.62, t("sheet.col.phone")), (0.77, t("sheet.col.coords"))):
            texto(fig, x, y, cab, fontsize=8, color=CINZA)
        y -= 0.018
        for i, p in enumerate(postos, 1):
            texto(fig, 0.07, y, p["id"], fontsize=10, weight="bold", color=LARANJA)
            texto(fig, 0.12, y, p["nome"][:30], fontsize=10)
            texto(fig, 0.40, y, t("sheet.p4.straight_km", km=f"{D(dist_km(ref, (p['lon'], p['lat'])))}"), fontsize=9.5)
            telefone(fig, 0.62, y, p["tel"] or "-", 9.5, 0.145)
            texto(fig, 0.77, y, coord(p["lat"], p["lon"]), fontsize=9, family="DejaVu Sans Mono")
            y -= 0.021
        texto(fig, 0.07, y, t("sheet.p4.fuel_note_car") if carro else t("sheet.p4.fuel_note"), fontsize=7.5, color=CINZA)
        y -= 0.02
    # Postos na estrada (do cálculo da ida): os últimos antes da trilha, com o km da ida
    iv = resumo.get("iv")
    if iv and iv.get("postos"):
        estrada = iv["postos"][-6:]
        ult = iv.get("ultimo_posto")
        s_ = t("sheet.p4.on_road_car" if carro else "sheet.p4.on_road", km=f"{iv['km']:.0f}", n=len(iv["postos"]))
        texto(fig, 0.07, y, s_, fontsize=tamanho_que_cabe(fig, s_, 8, 0.88 / 0.93, 6), color=CINZA)
        y -= 0.019
        for p in estrada:
            e_ult = bool(ult) and p["nome"] == ult["nome"] and p["km"] == ult["km"]
            peso = "bold" if e_ult else "normal"
            texto(fig, 0.065, y, f"km {p['km']:.0f}", fontsize=8.5, weight="bold", color=LARANJA)
            texto(fig, 0.135, y, ((t("sheet.p4.last") + p["nome"])[:26] if e_ult else p["nome"][:28]), fontsize=9.5, weight=peso)
            texto(fig, 0.40, y, t("sheet.p4.from_end", km=f"{D(iv['km'] - p['km'])}"), fontsize=9)
            telefone(fig, 0.62, y, p.get("tel") or "-", 9, 0.145)
            texto(fig, 0.77, y, coord(p["lat"], p["lon"]), fontsize=9, family="DejaVu Sans Mono")
            y -= 0.019
        y -= 0.004

    # O que não coube na página 1 (pagina_emergencia): dados médicos longos, apoio e linhas do percurso
    resto = resumo.get("resto_p1") or {}
    if any(resto.values()):
        y = quebra(y - 0.012, 0.16)   # o título nunca fica sozinho no fim da página
        texto(fig, 0.06, y, t("sheet.p4.from_p1"), fontsize=12, weight="bold"); y -= 0.026
    for rot, val in resto.get("medicos") or []:
        y = quebra(y, 0.04)
        texto(fig, 0.07, y, rot + ":", fontsize=9.5, weight="bold", color=VERMELHO); y -= 0.018
        for parte in linhas_que_cabem(fig, val, 9.5, 0.84):
            y = quebra(y, 0.018)
            texto(fig, 0.09, y, parte, fontsize=9.5); y -= 0.018
        y -= 0.004
    for titulo, grupo in resto.get("apoio") or []:
        y = quebra(y, 0.04)
        texto(fig, 0.07, y, titulo, fontsize=9.5, weight="bold", color=VERMELHO); y -= 0.018
        for p in grupo:
            y = quebra(y, 0.03)
            km = f"{D(p['km'])} km" if p["km"] is not None else ""
            nome_ = p["nome"] + (f" ({p['tipo']})" if p.get("tipo") else "")
            partes = linhas_que_cabem(fig, nome_, 8.5, 0.43)
            for k, parte in enumerate(partes):
                texto(fig, 0.09, y - 0.014 * k, parte, fontsize=8.5)
            texto(fig, 0.54, y, km, fontsize=8.5)
            telefone(fig, 0.63, y, p["tel"], 8.5, 0.165)
            texto(fig, 0.80, y, coord(p["lat"], p["lon"]), fontsize=7.5, color=CINZA)
            y -= 0.017 + 0.014 * (len(partes) - 1)
        y -= 0.004
    if resto.get("linhas"):
        x_v = 0.07 + max(largura_texto(fig, rot + ":", 9) for rot, _ in resto["linhas"]) + 0.012
        for rot, val in resto["linhas"]:
            partes = linhas_que_cabem(fig, val, 9, 0.94 - x_v)
            y = quebra(y, 0.018 * len(partes) + 0.002)
            cor = {"color": VERMELHO} if rot == t("sheet.label.warning") else {}
            texto(fig, 0.07, y, rot + ":", weight="bold", **cor)
            for parte in partes:
                texto(fig, x_v, y, parte, **cor); y -= 0.018

    # Fontes e datas: de onde veio cada dado, de quando é e quando foi baixado
    linhas_f = [linhas_que_cabem(fig, s, 8, 0.90, "normal") for s in resumo.get("fontes") or [t("sources.dates_missing")]]
    y = quebra(y - 0.012, min(0.9, 0.03 + 0.014 * sum(map(len, linhas_f)) + 0.003 * len(linhas_f)))   # bloco inteiro na mesma página
    texto(fig, 0.06, y, t("sources.dates_title"), fontsize=12, weight="bold"); y -= 0.024
    for partes in linhas_f:
        texto(fig, 0.07, y, "•", fontsize=8)
        for parte in partes:
            texto(fig, 0.082, y, parte, fontsize=8); y -= 0.014
        y -= 0.003

    texto(fig, 0.06, 0.022, t("sheet.footer_coords"), fontsize=6.5, color=CINZA)
    pdf.savefig(fig); plt.close(fig)


def main(d, work, hgt_dir, contatos=None):
    d, work = Path(d), Path(work)
    r = trip.ler(d)
    nome = r["nome_curto"]
    env = ler_env(contatos)
    global EMERGENCIA, LINGUA_LOCAL
    pe = ler_pacote_env(work)
    if not os.environ.get("EMERGENCIA") and pe.get("EMERGENCIA"):
        EMERGENCIA = [tuple(x.split("=", 1)) for x in pe["EMERGENCIA"].split(";") if "=" in x]
    if "PACOTE" not in os.environ and "PACOTE" in pe:
        os.environ["PACOTE"] = pe["PACOTE"]
    global FONTE_SAUDE
    if "FICHA_SAUDE" not in os.environ and "FICHA_SAUDE" in pe:   # ficha gerada de novo sozinha
        FONTE_SAUDE = f"{pe['FICHA_SAUDE']}, " if pe["FICHA_SAUDE"] else ""
    elif "FICHA_SAUDE" not in os.environ and "FONTES_SAUDE" in pe:   # roteiro gerado antes de o pacote.env guardá-la
        FONTE_SAUDE = rotulo_saude(pe["FONTES_SAUDE"].split())
    LINGUA_LOCAL = (i18n.normalizar(os.environ.get("LINGUA_LOCAL") or pe.get("LINGUA_LOCAL"))
                    or i18n.lingua_local(os.environ.get("PACOTE")) or "en")
    pts = ler_gpx(trip.saida(d) / f"{nome}_rota.gpx")
    relevo = Relevo(hgt_dir, work)
    CREDITO_RELEVO[0] = relevo.credito
    arq_trac = work / "tracado.geojson"
    carro = r.get("tipo") == "carro" or not arq_trac.exists()
    if carro:
        # Viagem de carro (sem trilha): o "percurso" é o trajeto de carro até o destino (GPX de ida e volta)
        dest = (float(r["pontos"][0]["lon"]), float(r["pontos"][0]["lat"]))
        coords = ler_trk(trip.saida(d) / f"{nome}_ida_volta.gpx") or [dest, dest]
        ref = dest
    else:
        g = json.loads(arq_trac.read_text(encoding="utf-8"))["geometry"]
        coords = g["coordinates"] if g["type"] == "LineString" else max(g["coordinates"], key=len)
        ref = tuple(coords[0])
    km, alt, subida, descida = perfil(coords, relevo)
    p_ini, p_fim = r["pontos"][0], r["pontos"][min(r.get("trilha", {}).get("trecho", [0, 1])[1], len(r["pontos"]) - 1)]
    tem_alt = not np.isnan(alt).all()
    resumo = {
        "carro": carro, "ref": ref,
        "trilha": r["nome"], "km": km[-1],
        "ini_nome": p_ini["nome"], "ini": (coords[0][1], coords[0][0]),
        "fim_nome": p_fim["nome"], "fim": (ref[1], ref[0]) if carro else (coords[-1][1], coords[-1][0]),
    }
    # Onde o carro fica (car_stop): o traçado já começa ali (roteiro.py soma ou tira o trecho até a trilha)
    cj_arq = work / "carro.json"
    cj = json.loads(cj_arq.read_text(encoding="utf-8")) if cj_arq.exists() else {}
    if not carro and r.get("carro_ate"):
        q = r["carro_ate"]
        resumo["carro_para"] = t("sheet.sum.car_stop", name=q.get("nome") or t("iv.car_stop"), coord=coord(float(q["lat"]), float(q["lon"])))
        if cj.get("a_pe_km", 0) >= 0.1:
            resumo["carro_para"] += t("sheet.sum.car_walk", km=D(cj["a_pe_km"]))
        if q.get("nome") and max(cj.get("a_pe_km", 0), cj.get("cortado_km", 0)) >= 0.1:
            resumo["ini_nome"] = q["nome"]
    q = r.get("carro_fim")
    if not carro and q and q.get("nome") and max(cj.get("a_pe_fim_km", 0), cj.get("cortado_fim_km", 0)) >= 0.1:
        resumo["fim_nome"] = q["nome"]
    # Circuito: declarado (route: loop) ou traçado que volta ao ponto de partida
    resumo["circuito"] = not carro and (r.get("percurso") == "circuito" or (
        len(coords) > 2 and km[-1] > 0.5 and math.hypot((coords[0][0] - coords[-1][0]) * 111.3 * math.cos(math.radians(coords[0][1])),
                                                        (coords[0][1] - coords[-1][1]) * 110.6) < 0.3))
    if resumo["circuito"]:      # o traçado acaba onde começa: o destino é o ponto do roteiro, não a ponta do traçado
        resumo["fim"] = (float(p_fim["lat"]), float(p_fim["lon"]))
    if carro:
        alt_dest = relevo.altura(ref[1], ref[0])
        resumo["altitude"] = (t("sheet.alt.car", min=f"{np.nanmin(alt):.0f}", max=f"{np.nanmax(alt):.0f}")
                              + ("" if math.isnan(alt_dest) else t("sheet.alt.dest", m=f"{alt_dest:.0f}"))
                              + (t("sheet.alt.partial") if np.isnan(alt).any() else "")) if tem_alt else t("sheet.alt.none")
    else:
        resumo["altitude"] = t("sheet.alt.trail", start=f"{alt[0]:.0f}", max=f"{np.nanmax(alt):.0f}", end=f"{alt[-1]:.0f}",
                               up=f"{subida:.0f}", down=f"{descida:.0f}") if tem_alt else t("sheet.alt.none")
        n_agua = [p for p in pts if p["pref"] == "AGUA" and na_trilha(p, coords, km)[1] <= 1.0]
        longe_ = [na_trilha(p, coords, km)[1] for p in pts if p["pref"] == "AGUA"]
        resumo["agua"] = (tn("sheet.sum.water", len(n_agua)) if n_agua
                          else t("sheet.sum.no_water") + (t("sheet.sum.nearest_water", km=f"{D(min(longe_))}") if longe_ else ""))
        marcos = sorted([0.0, km[-1]] + [na_trilha(p, coords, km)[0] for p in n_agua])
        maior = max((b - a for a, b in zip(marcos, marcos[1:])), default=0)
        if n_agua and maior > SECO_KM:
            resumo["agua"] += t("sheet.sum.longest_dry", km=f"{D(maior)}")
    postos = sorted([p for p in pts if p["pref"] == "POSTO"], key=lambda p: dist_km(ref, (p["lon"], p["lat"])))
    resumo["combustivel"] = t("sheet.sum.fuel_car" if carro else "sheet.sum.fuel", name=postos[0]["nome"],
                              km=f"{D(dist_km(ref, (postos[0]['lon'], postos[0]['lat'])))}") if postos else t("sheet.sum.no_fuel")
    meio = ref if carro else coords[len(coords) // 2]
    resumo["dec"] = declinacao(meio[1], meio[0], np.nanmean(alt) if not np.isnan(alt).all() else 0.0)
    if not resumo["dec"]:
        print(t("warn") + t("sheet.msg.no_declination"))
    arq_b = work / "base.txt"   # idade do mapa base, escrita por gerar_roteiro.sh
    b = dict(l.split(": ", 1) for l in arq_b.read_text().splitlines() if ": " in l) if arq_b.exists() else {}
    if b.get("base_mes"):
        velho = int(b.get("base_idade_dias", 0)) > int(b.get("base_max_dias", 90))
        # a geração não sabe se a base já está no aparelho: diz quando foi gerada e como instalar
        pais_ = os.environ.get("PACOTE") or "br"
        resumo["base"] = (t("sheet.sum.base", month=b["base_mes"]) + (t("sheet.sum.base_old") if velho else "")
                          + t("sheet.sum.base_check", cmd="bin/tripmap install base" + ("" if pais_ in ("", "br") else f" --country {pais_}")))
    pl_arq = work / "poligono.txt"   # roteiro.py poligono: quanto do traçado é ligação reta
    m_reta = re.search(r"tracado_reta_km: ([\d.]+)", pl_arq.read_text(encoding="utf-8")) if pl_arq.exists() else None
    resumo["reta_km"] = float(m_reta.group(1)) if m_reta else 0.0
    # Traçado em vários pedaços (MultiLineString): o perfil usa o maior, mas a distância é a do traçado inteiro
    m_tot = re.search(r"tracado_km: ([\d.]+)", pl_arq.read_text(encoding="utf-8")) if pl_arq.exists() else None
    if m_tot and not carro and g["type"] != "LineString":
        resumo["km"] = float(m_tot.group(1))
    ar_arq = work / "areas_oficiais.geojson"   # áreas protegidas oficiais que o traçado toca (areas_oficiais.py)
    ar_fs = json.loads(ar_arq.read_text(encoding="utf-8"))["features"] if ar_arq.exists() else []
    resumo["areas"] = [f["properties"] for f in ar_fs]
    resumo["areas_geo"] = [f.get("geometry") for f in ar_fs]   # alinhada com resumo["areas"]; None sem geometria
    resumo["osm_data"] = fontes.data_osm(work / "fontes_usadas.jsonl")
    resumo["fontes"] = fontes.usadas(work / "fontes_usadas.jsonl")   # vazia num roteiro gerado antes de existir o registro
    resumo["falhas"] = fontes.resumo_ficha(work / "fontes_falhas.jsonl")   # escrito pelos scripts das fontes
    pq_arq = work / "parques.json"     # parques cadastrados com portaria dentro do roteiro (roteiro.py gpx)
    resumo["parques"] = json.loads(pq_arq.read_text(encoding="utf-8")) if pq_arq.exists() else []
    sai_arq = work / "saidas.json"
    if not carro:
        resumo["saidas"] = json.loads(sai_arq.read_text(encoding="utf-8")) if sai_arq.exists() else []
        n = len(resumo["saidas"])
        resumo["fuga"] = (tn("sheet.sum.escape", n, ids="S1" if n == 1 else f"S1…S{n}") if n else t("sheet.sum.no_escape"))
    arq_m = work / "mapas.txt"     # nomes dos mapas no aparelho, escritos por gerar_roteiro.sh
    m = dict(l.split(": ", 1) for l in arq_m.read_text(encoding="utf-8").splitlines() if ": " in l) if arq_m.exists() else {}
    if m.get("roteiro_mapa"):
        base = m.get("base_mapa", "").strip()
        cmd_b = "bin/tripmap base" + (f" --country {os.environ['PACOTE']}" if os.environ.get("PACOTE") not in (None, "", "br") else "")
        resumo["aparelho"] = t("sheet.sum.device", trip=m["roteiro_mapa"], contours=m["curvas_mapa"],
                               base=t("sheet.sum.device_base", base=base) if base else t("sheet.sum.device_no_base", cmd=cmd_b))
    # A base oficial de saúde só vai ao rodapé se deu algum ponto (GPX) ou alimentou a ida e volta
    pt_arq = work / "pontos.txt"
    pt_txt = pt_arq.read_text(encoding="utf-8") if pt_arq.exists() else ""
    m_of = re.search(r"pontos_fonte_oficial_saude: (\d+)", pt_txt)
    if m_of and int(m_of.group(1)) == 0 and not (work / "ida_volta.json").exists():
        FONTE_SAUDE = ""
    # fontes oficiais das áreas protegidas citadas no resumo também vão ao rodapé
    extra_ = sorted({a_["fonte"] for a_ in resumo.get("areas") or [] if a_.get("fonte") and not a_["fonte"].startswith("OpenStreetMap")})
    if extra_:
        FONTE_SAUDE += ", ".join(extra_) + ", "
    iv_arq = work / "ida_volta.json"
    ivt_arq = work / "ida_volta.txt"   # sem o .json, mas com o .txt: a ida e volta foi tentada e falhou
    if not iv_arq.exists() and ivt_arq.exists():
        resumo["ida_volta"] = t("sheet.sum.no_drive")
    if iv_arq.exists():
        iv = json.loads(iv_arq.read_text(encoding="utf-8")); resumo["iv"] = iv
        hm = lambda mi: "{}h{:02d}".format(*divmod(int(mi), 60))
        casa = iv["partida"] == "casa"
        de = t("sheet.sum.from_home") if casa else t("sheet.sum.from_place", place=iv["partida"])
        para = t("sheet.sum.home") if casa else iv["partida"]
        vv = iv.get("volta")
        if not carro and not iv.get("carro_ate"):
            resumo["carro_para"] = t("sheet.sum.car_unknown")
        obst = [(o, "sheet.sum.obstacle_at") for o in sorted(iv.get("obstaculos") or [], key=lambda o: o["faltam_km"])] \
            + [(o, "sheet.sum.obstacle_at_back") for o in (vv or {}).get("obstaculos") or []]
        obst = [(o, ch) for o, ch in obst if o["tipo"] in acesso.GRAVES]
        if obst:
            resumo["obstaculos"] = t("sheet.sum.obstacle", txt="; ".join(
                t(ch, what=t("iv.obst." + o["tipo"]), left=D(o["faltam_km"]), km=D(o["km"])) for o, ch in obst[:3])
                + (f" (+{len(obst) - 3})" if len(obst) > 3 else ""))
        txt = t("sheet.sum.drive", km=f"{iv['km']:.0f}", frm=de) + (t("sheet.sum.to_car_stop") if resumo.get("carro_para") and iv.get("carro_ate")
                                                                                else t("sheet.sum.to_trailhead") if vv else "") + \
              f", ~{hm(iv['min'])}" + ("" if vv else t("sheet.sum.each_way"))
        if iv.get("ultimo_posto"):
            u = iv["ultimo_posto"]
            p_unp = iv.get("primeiro_sem_asfalto_km")
            txt += t("sheet.sum.last_fuel_dirt" if p_unp is not None and u["km"] <= p_unp else "sheet.sum.last_fuel",
                     name=u["nome"][:24], km=f"{u['km']:.0f}")
        resumo["ida_volta"] = txt
        if vv:
            t2 = t("sheet.sum.back", km=f"{vv['km']:.0f}", frm=vv["de"][:28], to=para, time=hm(vv["min"]))
            if vv.get("primeiro_posto"):
                u = vv["primeiro_posto"]
                t2 += t("sheet.sum.first_fuel", name=u["nome"][:24], km=f"{u['km']:.0f}")
            resumo["volta"] = t2
    saida = trip.saida(d) / f"{nome}_ficha.pdf"
    with PdfPages(saida) as pdf:
        pagina_emergencia(pdf, r, env, pts, resumo)
        trks = ler_trks(trip.saida(d) / f"{nome}_ida_volta.gpx")
        n_pag = 3
        if trks:
            n_pag += bool(pagina_geral(pdf, r, trks[0], resumo, volta=trks[1] if len(trks) > 1 else None,
                                       trilha=None if carro else [tuple(c) for c in coords]))
        pagina_mapa(pdf, r, coords, pts, km, alt, resumo, relevo)
        n_pag = pdf.get_pagecount()
        info = pdf.infodict(); info["Title"] = t("sheet.pdf_title", name=r["nome"]); info["Author"] = ""
    os.chmod(saida, 0o600)  # tem dados pessoais
    n_cont = sum(1 for i in range(1, 10) if env.get(f"CONTATO{i}_TELEFONE"))
    dec = t("sheet.msg.dec", deg=("+" if resumo["dec"][0] >= 0 else "-") + D(abs(resumo["dec"][0]))) if resumo.get("dec") else ""
    print(tn("sheet.msg.done", n_cont, file=saida, kb=saida.stat().st_size // 1024, pages=n_pag, dec=dec))
    if not n_cont:
        print(t("warn") + t("sheet.msg.no_contacts", file=contatos))


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(*sys.argv[1:5])
