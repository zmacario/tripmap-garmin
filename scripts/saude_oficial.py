#!/usr/bin/env python3
"""Estabelecimentos de saúde de bases oficiais de outros países, no mesmo formato do fetch_cnes.py (.osm com POIs).

Fontes (escolhidas no pacote regional, fontes.saude):
  deis_cl:  Chile, "Base de Establecimientos de Salud" do DEIS/MINSAL em datos.gob.cl (CKAN, CC0). Tem telefone,
            serviço de urgência (UEH, SAPU, SAR, SUR) e situação (vigente ou fechado).
  refes_ar: Argentina, REFES georreferenciado do SISA/Ministerio de Salud (zip de URL fixa, refeito todo dia).
            Tem tipologia (com/sem internação, guarda permanente); não tem telefone nem situação.

Uso: saude_oficial.py FONTE SAIDA.osm --bbox MINLON MINLAT MAXLON MAXLAT [--saida-todos EMERG.osm]
  --saida-todos grava os hospitais e urgências do país inteiro, sem recorte (para a ida e volta).
Os arquivos baixados ficam em cache mensal (data/saude/<fonte>/AAAAMM/). Só usa coordenadas da própria base.
Imprime no fim: "rotulo: <texto da fonte para o rodapé da ficha>".
"""
import argparse, csv, io, json, os, re, sys, time, urllib.request, zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
from nomes import nome_proprio  # noqa: E402
import fontes  # noqa: E402

CACHE = Path(os.environ.get("SAUDE_CACHE", Path(__file__).resolve().parent.parent / "data" / "saude"))
UA = {"User-Agent": "tripmap-garmin/0.2"}
ID_INICIAL = 51_000_000_000   # acima dos IDs do OSM e dos do CNES

FONTES = {
    # endereços em scripts/fontes.py
    "deis_cl": {"rotulo": "DEIS/MINSAL (Chile)", "pais": (-56.5, -110.0, -17.0, -66.0), "ckan": fontes.url("deis_cl")},
    "refes_ar": {"rotulo": "REFES/SISA (Argentina)", "pais": (-55.5, -74.0, -21.0, -53.0), "url": fontes.url("refes_ar")},
}


def baixar(url, destino, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                dados = r.read()
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_suffix(destino.suffix + ".tmp"); tmp.write_bytes(dados); tmp.replace(destino)
            return destino
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  tentativa {i + 1} falhou ({e}); de novo em {2 ** i} s", file=sys.stderr)
            time.sleep(2 ** i)


def arquivo_do_mes(fonte):
    """Arquivo da fonte para este mês (baixa uma vez por mês; sem rede, usa o mais recente em cache)."""
    pasta = CACHE / fonte / date.today().strftime("%Y%m")
    existentes = sorted(pasta.glob("dados.*"))
    if existentes:
        return existentes[0], True
    cfg = FONTES[fonte]
    try:
        if "ckan" in cfg:
            with urllib.request.urlopen(urllib.request.Request(cfg["ckan"], headers=UA), timeout=60) as r:
                pkg = json.load(r)["result"]
            csvs = [x for x in pkg["resources"] if (x.get("format") or "").lower() == "csv" or x["url"].lower().endswith(".csv")]
            if not csvs:
                raise RuntimeError("o pacote do CKAN não tem recurso CSV")
            rec = max(csvs, key=lambda x: x.get("last_modified") or x.get("created") or "")
            return baixar(rec["url"], pasta / "dados.csv"), False
        return baixar(cfg["url"], pasta / "dados.zip"), False
    except Exception as e:  # noqa: BLE001
        antigos = sorted((CACHE / fonte).glob("*/dados.*"))
        if antigos:
            mes = antigos[-1].parent.name
            print(f"AVISO: {fonte} indisponível ({e}); usando o cache de {mes}", file=sys.stderr)
            fontes.registrar(fonte, e, f"cache de {mes[4:]}/{mes[:4]}")
            return antigos[-1], True
        fontes.registrar(fonte, e, "só OpenStreetMap")
        raise


def ler_tabela(arq):
    """Linhas (dict) de um CSV ou do primeiro CSV de um zip; separador e codificação detectados."""
    if arq.suffix == ".zip":
        with zipfile.ZipFile(arq) as z:
            nome = next(n for n in z.namelist() if n.lower().endswith((".csv", ".txt")))
            bruto = z.read(nome)
    else:
        bruto = arq.read_bytes()
    for cod in ("utf-8-sig", "latin-1"):
        try:
            texto = bruto.decode(cod); break
        except UnicodeDecodeError:
            continue
    amostra = texto[:5000]
    sep = max((";", ",", "\t", "|"), key=amostra.count)
    return list(csv.DictReader(io.StringIO(texto), delimiter=sep))


def num(v):
    try:
        return float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def campo(r, *nomes):
    """Valor do primeiro campo que existir (os nomes das colunas mudam de grafia entre versões)."""
    chaves = {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in r}
    for n in nomes:
        k = chaves.get(re.sub(r"[^a-z0-9]", "", n.lower()))
        if k is not None and str(r[k]).strip():
            return str(r[k]).strip()
    return ""


def tel_cl(n):
    """+56 2 2345 6789 (Santiago), +56 9 8765 4321 (celular), +56 61 229 1012 (demais regiões)."""
    if len(n) == 9 and n[0] in "29":
        return f"+56 {n[0]} {n[1:5]} {n[5:]}"
    if len(n) == 9:
        return f"+56 {n[:2]} {n[2:5]} {n[5:]}"
    return "+56 " + n


def deis_cl(r):
    """(tags, rótulo, é_emergência) de uma linha do DEIS, ou None se fechado ou sem uso para a trilha."""
    estado = campo(r, "EstadoFuncionamiento").lower()
    if estado and not estado.startswith("vigente"):
        return None
    if campo(r, "FechaCierre"):
        return None
    tipo = campo(r, "TipoEstablecimientoGlosa")
    urg = campo(r, "TieneServicioUrgencia").upper() == "SI"
    turg = campo(r, "TipoUrgencia")
    t = {"source": "DEIS/MINSAL"}
    if urg and ("UEH" in turg.upper() or "hospitalaria" in turg.lower()):
        t.update(amenity="hospital", emergency="yes"); rot = "Urgencia hospitalaria"
    elif urg:
        sigla = next((s for s in ("SAPU", "SAR", "SUR") if s in turg.upper()), "Urgencia")
        t.update(amenity="clinic", emergency="yes", healthcare="centre"); rot = sigla
    elif "hospital" in tipo.lower() or "clínica" in tipo.lower() or "clinica" in tipo.lower():
        t.update(amenity="hospital"); rot = "Hospital"
    elif any(x in tipo.lower() for x in ("posta", "cesfam", "consultorio", "centro de salud", "cecosf")):
        t.update(amenity="clinic"); rot = "Posta Rural" if "posta" in tipo.lower() else "Centro de Salud"
    else:
        return None   # laboratórios, odontologia, programas etc.
    tel = re.sub(r"\D", "", campo(r, "TelefonoMovil_TelefonoFijo", "Telefono", "TelefonoFijo"))
    if len(tel) >= 8:
        t["phone"] = tel_cl(tel[-9:])
    cod = campo(r, "EstablecimientoCodigo", "CodigoVigente", "Codigo")
    if cod:
        t["ref:DEIS"] = cod
    return t, rot, t.get("emergency") == "yes" or t["amenity"] == "hospital", campo(r, "EstablecimientoGlosa", "NombreOficial")


def refes_ar(r):
    sigla = campo(r, "TIPOLOGIA_SIGLA").upper()
    tipo = campo(r, "TIPOLOGIA_NOMBRE", "TIPOLOGIA")
    t = {"source": "REFES/SISA"}
    guarda = "guardia" in tipo.lower()
    if sigla.startswith("ESCI"):
        t.update(amenity="hospital"); rot = "con internación"
    elif guarda:
        t.update(amenity="clinic", healthcare="centre"); rot = "Guardia"
    elif sigla.startswith("ESSI"):
        t.update(amenity="clinic"); rot = "Centro de Salud"
    else:
        return None
    if guarda:
        t["emergency"] = "yes"
    cod = campo(r, "ESTABLECIMIENTO_ID", "CODIGO_REFES", "CODIGO")
    if cod:
        t["ref:REFES"] = cod
    return t, rot, t["amenity"] == "hospital" or guarda, campo(r, "ESTABLECIMIENTO_NOMBRE", "NOMBRE")


def coordenadas(r, pais):
    lat = num(campo(r, "Latitud", "LATITUD", "lat")); lon = num(campo(r, "Longitud", "LONGITUD", "lon"))
    if lat is None or lon is None:
        return None
    s, w, n, e = pais
    return (lat, lon) if s <= lat <= n and w <= lon <= e else None


def no_osm(f, nid, lat, lon, tags):
    f.write(f"<node id='{nid}' version='1' lat='{lat:.7f}' lon='{lon:.7f}'>")
    f.write("".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in tags.items()))
    f.write("</node>\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fonte", choices=sorted(FONTES))
    ap.add_argument("saida")
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("MINLON", "MINLAT", "MAXLON", "MAXLAT"))
    ap.add_argument("--saida-todos")
    a = ap.parse_args()
    arq, do_cache = arquivo_do_mes(a.fonte)
    linhas = ler_tabela(arq)
    conv = {"deis_cl": deis_cl, "refes_ar": refes_ar}[a.fonte]
    cab = f"<?xml version='1.0' encoding='UTF-8'?>\n<osm version='0.6' generator='tripmap-garmin saude_oficial {a.fonte}'>\n"
    f = open(a.saida, "w", encoding="utf-8"); f.write(cab)
    ft = open(a.saida_todos, "w", encoding="utf-8") if a.saida_todos else None
    if ft:
        ft.write(cab)
    nid, n, n_todos, sem_coord, sem_coord_emerg, reconhecidas = ID_INICIAL, 0, 0, 0, 0, 0
    for r in linhas:
        res = conv(r)
        if not res:
            continue
        tags, rot, emerg, nome = res
        c = coordenadas(r, FONTES[a.fonte]["pais"])
        reconhecidas += bool(c and nome)
        if not c or not nome:
            sem_coord += 1; sem_coord_emerg += bool(emerg); continue
        lat, lon = c
        # nome limpo (o aparelho mostra poucas letras); o tipo vai para a descrição do ponto
        tags = dict(tags, name=nome_proprio(nome), tipo_oficial=rot)
        if ft and emerg:
            no_osm(ft, nid, lat, lon, tags); nid += 1; n_todos += 1
        if a.bbox[0] <= lon <= a.bbox[2] and a.bbox[1] <= lat <= a.bbox[3]:
            no_osm(f, nid, lat, lon, tags); nid += 1; n += 1
    for x in (f, ft):
        if x:
            x.write("</osm>\n"); x.close()
    if not reconhecidas:
        # nenhuma linha virou estabelecimento no país inteiro: a fonte mudou de formato (colunas ou valores)
        msg = f"nenhuma das {len(linhas)} linhas foi reconhecida (colunas ou valores mudaram?)"
        fontes.registrar(a.fonte, msg, "só OpenStreetMap")
        sys.exit(f"{a.fonte}: {msg}")
    print(f"{a.fonte}: {len(linhas)} linhas ({'cache' if do_cache else 'baixado'}), {n} POIs na área"
          + (f", {n_todos} hospitais/urgências no país com coordenada" if ft else "")
          + f"; sem coordenada (ficam de fora): {sem_coord_emerg} hospitais/urgências e {sem_coord - sem_coord_emerg} outros",
          file=sys.stderr)
    print(f"rotulo: {FONTES[a.fonte]['rotulo']}")
    if n == 0:
        print(f"AVISO: {a.fonte} não tem estabelecimentos na área do roteiro", file=sys.stderr)


if __name__ == "__main__":
    main()
