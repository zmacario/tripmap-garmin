#!/usr/bin/env python3
"""Prepara o relevo da área do roteiro em blocos .hgt de 1" (~30 m), na ordem de fontes do pacote regional.

Fontes que este script lê (só a parte necessária, direto do servidor, sem baixar o bloco inteiro):
  anadem:     ANADEM v1 (ANA/UFRGS), modelo do terreno sem vegetação, América do Sul, 30 m
  copernicus: Copernicus DEM GLO-30 (ESA/DLR/Airbus, AWS Open Data), mundo, 30 m (topo da vegetação)
As fontes view1/view3/srtm1/srtm3 ficam com o pyhgtmap (o script ignora; o chamador cai nelas se faltar algo).

Para cada bloco de 1 grau que toca o polígono, usa a primeira fonte da lista e preenche os vazios com as
seguintes (inclusive Viewfinder já baixado em HGT_DIR/VIEW1 e VIEW3). O resultado fica em cache em
HGT_DIR/RELEVO_<fontes>/, com um .fontes ao lado dizendo o que entrou em cada bloco.

Uso:
  relevo.py preparar POLIGONO.poly HGT_DIR FONTES SAIDA.txt
    FONTES = lista separada por vírgulas (ex.: anadem,copernicus,view1,view3)
    SAIDA.txt recebe: "arquivo: <caminho .hgt>" por bloco, "fontes: <fontes usadas>" e "credito: <texto>".
    Sai com 0 se todos os blocos ficaram completos; 3 se algum bloco não pôde ser feito (use o pyhgtmap).
  relevo.py datas POLIGONO.poly HGT_DIR FONTES
    Anota em FONTES_USADAS (scripts/fontes.py) o relevo que o pyhgtmap baixou, com a data do download.
Requer: numpy, rasterio.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import fontes  # noqa: E402
import i18n  # noqa: E402
T = i18n.t

REMOTAS = ("anadem", "copernicus")
CREDITOS = {
    "anadem": "ANADEM v1 (ANA/UFRGS)",
    "copernicus": "Copernicus DEM GLO-30 (c) DLR/Airbus, ESA",
    "viewfinder": "Viewfinder Panoramas",
}
N = 3601          # pontos por lado de um bloco .hgt de 1"
VAZIO = -32768


def ler_poly(arq):
    """Pontos (lon, lat) de um .poly do osmosis (todas as partes)."""
    pts = []
    for linha in Path(arq).read_text(encoding="utf-8").splitlines():
        p = linha.split()
        if len(p) == 2:
            try:
                pts.append((float(p[0]), float(p[1])))
            except ValueError:
                pass
    return pts


def blocos(pts):
    x1 = min(p[0] for p in pts); x2 = max(p[0] for p in pts)
    y1 = min(p[1] for p in pts); y2 = max(p[1] for p in pts)
    return [(la, lo) for la in range(math.floor(y1), math.floor(y2) + 1)
            for lo in range(math.floor(x1), math.floor(x2) + 1)]


def nome_bloco(la, lo):
    return f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def mgrs_zona_banda(lon, lat):
    zona = int((lon + 180) // 6) + 1
    return f"{zona}{'CDEFGHJKLMNPQRSTUVWX'[min(int((lat + 80) // 8), 19)]}"


# Blocos MGRS publicados do ANADEM v1 (https://hge-iph.github.io/anadem/, 52 blocos). Os que faltam são mar.
ANADEM_BLOCOS = set("""17L 17M 17N 18F 18G 18H 18K 18L 18M 18N 18P 19F 19G 19H 19J 19K 19L 19M 19N 19P 20F 20G 20H
20J 20K 20L 20M 20N 20P 21F 21H 21J 21K 21L 21M 21N 21P 22H 22J 22K 22L 22M 22N 23J 23K 23L 23M 24K 24L 24M 25L
25M""".split())


def url(fonte, la, lo):
    if fonte == "anadem":
        codigo = mgrs_zona_banda(lo + 0.5, la + 0.5)
        if codigo not in ANADEM_BLOCOS:                    # fora da América do Sul ou só mar: nem tenta
            return None
        return f"{fontes.url('anadem')}anadem_v1_{codigo}.tif"
    ns = f"{'N' if la >= 0 else 'S'}{abs(la):02d}"; ew = f"{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
    nome = f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"
    return f"{fontes.url('copernicus')}{nome}/{nome}.tif"


def grade(la, lo):
    from rasterio.transform import from_origin
    p = 1 / 3600
    return from_origin(lo - p / 2, la + 1 + p / 2, p, p)


def ler_remoto(u, la, lo):
    """O bloco (la, lo) na grade .hgt, lido de um GeoTIFF remoto; NaN onde a fonte não tem dado."""
    import rasterio
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.windows import from_bounds
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                      GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2"):
        with rasterio.open("/vsicurl/" + u) as ds:
            f = 0.01
            b = transform_bounds("EPSG:4326", ds.crs, lo - f, la - f, lo + 1 + f, la + 1 + f, densify_pts=21)
            win = from_bounds(*b, ds.transform).round_offsets().round_lengths()
            nd = ds.nodata if ds.nodata is not None else -9999
            arr = ds.read(1, window=win, boundless=True, fill_value=nd).astype("float32")
            arr[(arr == nd) | (arr < -500) | (arr > 9000)] = np.nan
            dst = np.full((N, N), np.nan, dtype="float32")
            reproject(arr, dst, src_transform=ds.window_transform(win), src_crs=ds.crs, src_nodata=np.nan,
                      dst_transform=grade(la, lo), dst_crs="EPSG:4326", dst_nodata=np.nan,
                      resampling=Resampling.bilinear)
            return dst


def ler_viewfinder(hgt_dir, la, lo):
    """Viewfinder já baixado pelo pyhgtmap (VIEW1 ou VIEW3), levado à grade de 1"."""
    nome = nome_bloco(la, lo) + ".hgt"
    for sub in ("VIEW1", "VIEW3"):
        f = Path(hgt_dir) / sub / nome
        if f.exists():
            d = np.fromfile(f, dtype=">i2")
            n = int(round(math.sqrt(d.size)))
            a = d.reshape(n, n).astype("float32")
            a[a < -500] = np.nan
            if n == N:
                return a
            # 3" -> 1": interpolação bilinear simples
            t = np.linspace(0, n - 1, N)
            i0 = np.floor(t).astype(int).clip(0, n - 2); w = (t - i0)[:, None]
            linhas = a[i0] * (1 - w) + a[i0 + 1] * w
            w = (t - i0)[None, :]
            return linhas[:, i0] * (1 - w) + linhas[:, i0 + 1] * w
    return None


def tem_rasterio():
    try:
        import rasterio  # noqa: F401
        return True
    except ImportError:
        return False


def preparar(poly, hgt_dir, fontes_lista, saida):
    fontes_ = [f.strip() for f in fontes_lista.split(",") if f.strip()]
    remotas = [f for f in fontes_ if f in REMOTAS]
    if not remotas:
        Path(saida).write_text("", encoding="utf-8")
        print(T("cli.dem_no_remote"))
        return 3
    cache = Path(hgt_dir) / ("RELEVO_" + "+".join(remotas))
    cache.mkdir(parents=True, exist_ok=True)
    # sem rasterio, só os blocos já prontos no cache servem (não dá para ler as fontes remotas)
    if not tem_rasterio() and not all((cache / f"{nome_bloco(la, lo)}.hgt").exists()
                                      and (cache / f"{nome_bloco(la, lo)}.fontes").exists()
                                      for la, lo in blocos(ler_poly(poly))):
        print(T("cli.dem_no_rasterio"))
        return 3
    usar_view = any(f.startswith("view") for f in fontes_)
    linhas, usadas, falhou = [], [], False
    baixados = {}   # fonte -> data do bloco mais antigo
    for la, lo in blocos(ler_poly(poly)):
        nome = nome_bloco(la, lo)
        arq = cache / f"{nome}.hgt"; meta = cache / f"{nome}.fontes"
        if arq.exists() and meta.exists():
            entrou = meta.read_text(encoding="utf-8").split()
        else:
            z, entrou, erro = None, [], False
            for f in remotas:
                u = url(f, la, lo)
                if not u:
                    continue
                try:
                    parte = ler_remoto(u, la, lo)
                except Exception as e:  # noqa: BLE001 (servidor fora do ar, bloco inexistente etc.)
                    print(T("cli.dem_unavailable", tile=nome, src=f, err=str(e)[:120]))
                    seguintes = [x for x in fontes_ if x != f and fontes_.index(x) > fontes_.index(f)]
                    fontes.registrar(f, e, T("cli.next_source", srcs=", ".join(seguintes) or T("cli.none")), url_=u)
                    erro = True
                    continue
                if np.isnan(parte).all():
                    continue
                z = parte if z is None else np.where(np.isnan(z), parte, z)
                entrou.append(f)
                if not np.isnan(z).any():
                    break
            if z is not None and np.isnan(z).any() and usar_view:
                v = ler_viewfinder(hgt_dir, la, lo)
                if v is not None:
                    z = np.where(np.isnan(z), v, z); entrou.append("viewfinder")
            if z is None:
                print(T("cli.dem_none_answered", tile=nome))
                falhou = True
                continue
            vazios = float(np.isnan(z).mean())
            if vazios > 0.5:   # mar aberto é vazio legítimo; acima disso, desconfie
                print(T("cli.dem_empty", tile=nome, pct=f"{vazios:.0%}"))
            np.where(np.isnan(z), VAZIO, np.round(z)).astype(">i2").tofile(arq)
            # com fonte fora do ar, o bloco serve para hoje mas é refeito na próxima vez
            (cache / f"{nome}.provisorio" if erro else meta).write_text(" ".join(entrou) + "\n", encoding="utf-8")
            if not erro:
                (cache / f"{nome}.provisorio").unlink(missing_ok=True)
        print(T("cli.dem_tile", tile=nome, srcs=", ".join(entrou)))
        linhas.append(f"arquivo: {arq}")
        usadas += [f for f in entrou if f not in usadas]
        for f in entrou:
            baixados[f] = min(baixados.get(f, math.inf), arq.stat().st_mtime)
    credito = "Relevo: " + "; ".join(CREDITOS[f] for f in usadas) if usadas else ""
    linhas += [f"fontes: {','.join(usadas)}", f"credito: {credito}"]
    Path(saida).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    if not falhou:   # senão o pyhgtmap refaz tudo com outras fontes (ver datas)
        for f in usadas:
            if f == "viewfinder":
                datas(poly, hgt_dir, fontes_lista)
            else:
                fontes.usar(f, baixado=fontes.dia(baixados[f]))
    return 3 if falhou else 0


def datas(poly, hgt_dir, fontes_lista):
    """Fontes do pyhgtmap: em cada bloco vale a primeira da lista que já está em HGT_DIR."""
    ids = [f.strip() for f in fontes_lista.split(",") if f.strip() and f.strip() not in REMOTAS]
    achadas = {}
    for la, lo in blocos(ler_poly(poly)):
        for f in ids:
            arq = Path(hgt_dir) / f.upper() / f"{nome_bloco(la, lo)}.hgt"
            if arq.is_file():
                achadas[f] = min(achadas.get(f, math.inf), arq.stat().st_mtime)
                break
    for f in achadas or ids:
        fontes.usar(f, baixado=fontes.dia(achadas[f]) if f in achadas else "")


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "preparar":
        sys.exit(preparar(*sys.argv[2:]))
    if len(sys.argv) == 5 and sys.argv[1] == "datas":
        sys.exit(datas(*sys.argv[2:]))
    sys.exit(__doc__)
