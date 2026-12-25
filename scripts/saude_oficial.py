#!/usr/bin/env python3
"""Estabelecimentos de saúde de bases oficiais de outros países, no mesmo formato do fetch_cnes.py (.osm com POIs).

Fontes (escolhidas no pacote regional, fontes.saude):
  deis_cl:  Chile, "Base de Establecimientos de Salud" do DEIS/MINSAL em datos.gob.cl (CKAN, CC0). Tem telefone,
            serviço de urgência (UEH, SAPU, SAR, SUR) e situação (vigente ou fechado).
  refes_ar: Argentina, REFES georreferenciado do SISA/Ministerio de Salud (zip de URL fixa, refeito todo dia).
            Tem tipologia (com/sem internação, guarda permanente); não tem telefone nem situação.
  ipress_pe: Peru, IPRESS da SUSALUD em datosabiertos.gob.pe (DKAN). Categoria (I-1 a III-E), horário e telefone;
            só ~40% têm coordenada, e as colunas vêm trocadas (NORTE = longitude, ESTE = latitude).
  asse_uy:  Uruguai, "Unidades Asistenciales de ASSE" em catalogodatos.gub.uy (CKAN): só a rede pública, com
            porta de emergência e de urgência (SI/NO).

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
import i18n  # noqa: E402
T = i18n.t

CACHE = Path(os.environ.get("SAUDE_CACHE", Path(__file__).resolve().parent.parent / "data" / "saude"))
UA = {"User-Agent": "tripmap-garmin/0.2"}
ID_INICIAL = 51_000_000_000   # acima dos IDs do OSM e dos do CNES

FONTES = {
    # endereços em scripts/fontes.py
    "deis_cl": {"rotulo": "DEIS/MINSAL (Chile)", "pais": (-56.5, -110.0, -17.0, -66.0), "ckan": fontes.url("deis_cl")},
    "refes_ar": {"rotulo": "REFES/SISA (Argentina)", "pais": (-55.5, -74.0, -21.0, -53.0), "url": fontes.url("refes_ar")},
    "ipress_pe": {"rotulo": "IPRESS/SUSALUD (Perú)", "pais": (-18.5, -81.5, 0.1, -68.5), "ckan": fontes.url("ipress_pe"),
                  "coord": ("ESTE", "NORTE")},           # sic: ESTE traz a latitude e NORTE a longitude
    "asse_uy": {"rotulo": "ASSE (Uruguay)", "pais": (-35.1, -58.6, -30.0, -53.0), "ckan": fontes.url("asse_uy"),
                "recurso": "Unidades asistenciales"},    # o outro CSV do pacote é o dicionário de dados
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
            print(T("cli.retry", i=i + 1, err=e, s=2 ** i), file=sys.stderr)
            time.sleep(2 ** i)


def recurso_csv(fonte):
    """Recurso atual (endereço e datas) do CSV de uma fonte publicada num portal CKAN (o portal troca o endereço a cada edição)."""
    cfg = FONTES[fonte]
    with urllib.request.urlopen(urllib.request.Request(cfg["ckan"], headers=UA), timeout=60) as r:
        pkg = json.load(r)["result"]
    if isinstance(pkg, list):          # DKAN (Peru) devolve uma lista com o pacote
        pkg = pkg[0]
    csvs = [x for x in pkg["resources"] if (x.get("format") or "").lower() == "csv" or x["url"].lower().endswith(".csv")]
    if cfg.get("recurso"):
        csvs = [x for x in csvs if (x.get("name") or "").strip().lower() == cfg["recurso"].lower()] or csvs
    if not csvs:
        raise RuntimeError("o pacote do CKAN não tem recurso CSV")
    return max(csvs, key=lambda x: x.get("last_modified") or x.get("created") or "")


def url_do_csv(fonte):
    return recurso_csv(fonte)["url"]


def data_dos_dados(arq):
    """Data que a origem dá aos dados: a do CSV no portal (guardada ao baixar) ou a do arquivo dentro do zip; ou vazia."""
    if arq.suffix == ".zip":
        with zipfile.ZipFile(arq) as z:
            ds = [i.date_time[:3] for i in z.infolist() if i.filename.lower().endswith((".csv", ".txt"))]
        return "{:04d}-{:02d}-{:02d}".format(*ds[0]) if ds and ds[0][0] > 1980 else ""   # 1980 = zip sem data
    lado = arq.with_name("origem.json")
    return json.loads(lado.read_text(encoding="utf-8")).get("dados", "") if lado.is_file() else ""


def arquivo_do_mes(fonte):
    """Arquivo da fonte para este mês (baixa uma vez por mês; sem rede, usa o mais recente em cache)."""
    pasta = CACHE / fonte / date.today().strftime("%Y%m")
    existentes = sorted(pasta.glob("dados.*"))
    if existentes:
        return existentes[0], True
    cfg = FONTES[fonte]
    try:
        if "ckan" in cfg:
            rec = recurso_csv(fonte)
            arq = baixar(rec["url"], pasta / "dados.csv")
            quando = str(rec.get("last_modified") or rec.get("created") or "")
            quando = quando[:10] if re.match(r"\d{4}-\d\d-\d\d", quando) else ""   # outro formato: ambíguo, fica sem data
            (pasta / "origem.json").write_text(json.dumps({"dados": quando}), encoding="utf-8")
            return arq, False
        return baixar(cfg["url"], pasta / "dados.zip"), False
    except Exception as e:  # noqa: BLE001
        antigos = sorted((CACHE / fonte).glob("*/dados.*"))
        if antigos:
            mes = antigos[-1].parent.name
            print(T("warn") + T("cli.source_cache_month", src=fonte, err=e, month=mes), file=sys.stderr)
            fontes.registrar(fonte, e, T("sources.cache_month", m=f"{mes[4:]}/{mes[:4]}"))
            return antigos[-1], True
        fontes.registrar(fonte, e, T("sources.only_osm"))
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


def tel_pe(txt):
    """Primeiro número do texto livre do IPRESS: +51 1 224 1907 (Lima), +51 43 424146 (regiões), +51 984 652 044."""
    for g in re.findall(r"[\d][\d\s-]{5,}\d", txt or ""):
        n = re.sub(r"\D", "", g).lstrip("0")
        if len(n) == 9 and n[0] == "9":
            return f"+51 {n[:3]} {n[3:6]} {n[6:]}"
        if len(n) == 7:                      # Lima sem o código 1
            return f"+51 1 {n[:3]} {n[3:]}"
        if len(n) == 8 and n[0] == "1":
            return f"+51 1 {n[1:4]} {n[4:]}"
        if len(n) == 8:                      # código de área de 2 dígitos + 6
            return f"+51 {n[:2]} {n[2:]}"
    return ""


IPRESS_OK = ("PUESTOS DE SALUD", "CENTROS DE SALUD", "POLICLINICOS", "HOSPITALES", "INSTITUTOS DE SALUD")


def ipress_pe(r):
    sit = campo(r, "Situación", "Situacion").upper()
    if sit and "FUNCIONAMIENTO" not in sit:
        return None
    clas = campo(r, "Clasificación", "Clasificacion").upper()
    if not any(x in clas for x in IPRESS_OK):
        return None                            # consultórios particulares, laboratórios, óticas, odontologia...
    cat = campo(r, "Categoria", "Categoría").upper().replace(" ", "")
    h24 = "24 HORAS" in campo(r, "Horario").upper()
    t = {"source": "IPRESS/SUSALUD"}
    if cat.startswith("II") or "HOSPITALES" in clas or "INSTITUTOS" in clas:   # II-1 em diante: hospital com emergência
        t["amenity"] = "hospital"
        if cat.startswith("II") or h24:
            t["emergency"] = "yes"
        rot = f"hospital {cat}" if cat.startswith(("II", "I-")) else "hospital"
    else:
        t.update(amenity="clinic")
        if h24:
            t["emergency"] = "yes"
        rot = ("puesto de salud" if "PUESTOS" in clas else "centro de salud") + (f" {cat}" if cat.startswith("I-") else "")
    if h24:
        t["opening_hours"] = "24/7"; rot += ", 24 h"
    tel = tel_pe(campo(r, "Teléfono", "Telefono"))
    if tel:
        t["phone"] = tel
    cod = campo(r, "Código Único", "Codigo Unico")
    if cod:
        t["ref:IPRESS"] = cod
    emerg = t["amenity"] == "hospital" or t.get("emergency") == "yes"
    return t, rot, emerg, campo(r, "Nombre del establecimiento")


def asse_uy(r):
    cat = campo(r, "Categoria").upper()
    emerg_p = campo(r, "Puerta Emergencia").upper() == "SI"
    urg_p = campo(r, "Puerta Urgencia").upper() == "SI"
    t = {"source": "ASSE"}
    if cat == "HOSPITAL":
        t.update(amenity="hospital"); rot = "hospital"
    elif cat in ("CENTRO DE SALUD", "POLICLINICA", "CONSULTORIO"):
        t.update(amenity="clinic"); rot = {"CENTRO DE SALUD": "centro de salud", "POLICLINICA": "policlínica",
                                           "CONSULTORIO": "consultorio"}[cat]
    else:
        return None                            # salud mental, colonias, "SIN DATO"
    if emerg_p or urg_p:
        t["emergency"] = "yes"; rot += ", puerta de emergencia" if emerg_p else ", puerta de urgencia"
    tel = re.sub(r"\D", "", campo(r, "Telefono"))
    if len(tel) == 8:
        t["phone"] = f"+598 {tel[:4]} {tel[4:]}"
    cod = campo(r, "GID")
    if cod:
        t["ref:ASSE"] = cod
    return t, rot, t["amenity"] == "hospital" or t.get("emergency") == "yes", campo(r, "Nombre")


def coordenadas(r, pais, cols=None):
    if cols:
        lat, lon = num(campo(r, cols[0])), num(campo(r, cols[1]))
    else:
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
    conv = {"deis_cl": deis_cl, "refes_ar": refes_ar, "ipress_pe": ipress_pe, "asse_uy": asse_uy}[a.fonte]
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
        c = coordenadas(r, FONTES[a.fonte]["pais"], FONTES[a.fonte].get("coord"))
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
        msg = T("cli.health_no_rows", n=len(linhas))
        fontes.registrar(a.fonte, msg, T("cli.only_osm"))
        sys.exit(f"{a.fonte}: {msg}")
    print(T("cli.health_rows", src=a.fonte, n=len(linhas), origin=T("cli.cached") if do_cache else T("cli.downloaded"), k=n)
          + (T("cli.health_country", n=n_todos) if ft else "")
          + T("cli.health_no_coords", e=sem_coord_emerg, o=sem_coord - sem_coord_emerg),
          file=sys.stderr)
    fontes.usar(a.fonte, data_dos_dados(arq), fontes.dia(arq.stat().st_mtime))
    print(f"rotulo: {FONTES[a.fonte]['rotulo']}")
    if n == 0:
        print(T("warn") + T("cli.health_none", src=a.fonte), file=sys.stderr)


if __name__ == "__main__":
    main()
