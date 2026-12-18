#!/usr/bin/env python3
"""Procura degraus em blocos num modelo de relevo, em terreno plano. Ferramenta de desenvolvimento.

Um modelo montado ou corrigido por blocos pode ter pequenos saltos nas bordas dos blocos. Em terreno
plano esses saltos viram curvas de nível em forma de quadrados. O teste lê a área na grade original da
fonte, sem reamostrar, e mede o desnível entre colunas e entre linhas vizinhas. Uma borda de bloco
aparece como colunas ou linhas com desnível acima do normal, repetidas a intervalos regulares.

Uso:
  checar_degraus.py --bbox LON1 LAT1 LON2 LAT2 --saida degraus.png [--fontes anadem,copernicus] [--titulo T]
Imprime, por fonte: altitude mínima/máxima, desnível típico entre pixels vizinhos, a força do intervalo
regular mais marcado entre colunas e entre linhas (indicativo) e uma nota (ok / suspeito). A figura mostra
relevo sombreado com exagero de 10x e curvas finas: é nela que os degraus aparecem de fato.
Escolha uma área dentro de um só bloco de 1 grau do Copernicus.
Requer: numpy, matplotlib, rasterio.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comparar_relevo import mgrs_zona_banda, sombra  # noqa: E402

import rasterio  # noqa: E402
from rasterio.warp import transform_bounds  # noqa: E402
from rasterio.windows import from_bounds  # noqa: E402
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CRS_GEO = "EPSG:4326"


def url(fonte, bbox):
    if fonte == "anadem":
        cx = (bbox[0] + bbox[2]) / 2; cy = (bbox[1] + bbox[3]) / 2
        return f"https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_{mgrs_zona_banda(cx, cy)}.tif"
    lat = math.floor(min(bbox[1], bbox[3])); lon = math.floor(min(bbox[0], bbox[2]))
    ns = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}"; ew = f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}"
    nome = f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"
    return f"https://copernicus-dem-30m.s3.amazonaws.com/{nome}/{nome}.tif"


def ler_nativo(u, bbox):
    """Janela da área na grade original da fonte (sem reamostrar) e o tamanho do pixel em metros."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open("/vsicurl/" + u) as ds:
            b = transform_bounds(CRS_GEO, ds.crs, *bbox, densify_pts=21)
            win = from_bounds(*b, ds.transform).round_offsets().round_lengths()
            arr = ds.read(1, window=win, boundless=True, fill_value=-9999).astype("float64")
            nd = ds.nodata if ds.nodata is not None else -9999
            arr[(arr == nd) | (arr < -500)] = np.nan
            px = abs(ds.transform.a)
            if ds.crs.is_geographic:
                px *= 111320 * math.cos(math.radians((bbox[1] + bbox[3]) / 2))
            return arr, px, str(ds.crs)


def periodo(perfil):
    """Procura um intervalo regular (12 a 60 px) em que o desnível fica acima do normal.
    Devolve (força, intervalo, fase); força ~1,0-1,4 é ruído do terreno, >= 1,8 indica bordas repetidas."""
    perfil = perfil[~np.isnan(perfil)]
    med = np.median(perfil)
    melhor = (0.0, None, None)
    for p in range(12, min(61, len(perfil) // 6)):
        for f in range(p):
            m = float(np.median(perfil[f::p]) / max(med, 1e-6))
            if m > melhor[0]:
                melhor = (m, p, f)
    return melhor


def analisar(z, px):
    with np.errstate(all="ignore"):
        dx = np.abs(np.diff(z, axis=1)); dy = np.abs(np.diff(z, axis=0))
        col = np.nanmedian(dx, axis=0); lin = np.nanmedian(dy, axis=1)
    fc, pc, _ = periodo(col); fl, pl, _ = periodo(lin)
    tipico = float(np.nanmedian(np.concatenate([dx.ravel(), dy.ravel()])))
    mesmo = pc is not None and pl is not None and abs(pc - pl) <= 2
    suspeito = max(fc, fl) >= 1.8 or (mesmo and min(fc, fl) >= 1.5)
    return dict(tipico=tipico, fc=fc, pc=pc, fl=fl, pl=pl, suspeito=suspeito, px=px)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--fontes", default="anadem,copernicus")
    ap.add_argument("--titulo", default="")
    a = ap.parse_args()
    bbox = a.bbox
    res = {}
    for f in a.fontes.split(","):
        try:
            z, px, crs = ler_nativo(url(f, bbox), bbox)
        except Exception as e:  # noqa: BLE001
            print(f"{f}: erro ao ler ({e})")
            continue
        r = analisar(z, px)
        res[f] = (z, r)
        km = lambda n: f"{n * px / 1000:.2f} km" if n else "-"  # noqa: E731
        print(f"{f}: grade {z.shape[1]}x{z.shape[0]} px de {px:.0f} m ({crs}); altitude "
              f"{np.nanmin(z):.0f}-{np.nanmax(z):.0f} m; desnível típico entre vizinhos {r['tipico']:.2f} m")
        print(f"  bordas regulares entre colunas: força {r['fc']:.2f} a cada {r['pc']} px ({km(r['pc'])})")
        print(f"  bordas regulares entre linhas:  força {r['fl']:.2f} a cada {r['pl']} px ({km(r['pl'])})")
        print(f"  nota: {'SUSPEITO (bordas repetidas a intervalo regular)' if r['suspeito'] else 'ok'}")
    if not res:
        sys.exit("nenhuma fonte lida")
    fig, eixos = plt.subplots(2, len(res), figsize=(6.2 * len(res), 11), constrained_layout=True, squeeze=False)
    for j, (f, (z, r)) in enumerate(res.items()):
        zf = np.where(np.isnan(z), np.nanmean(z), z)
        # sombra com exagero vertical forte: em terreno plano revela qualquer degrau
        eixos[0, j].imshow(sombra(zf * 10), cmap="gray", interpolation="nearest")
        eixos[0, j].set_title(f"{f}: relevo sombreado, exagero 10x")
        passo = max(1.0, float(round((np.nanmax(z) - np.nanmin(z)) / 40)))
        niveis = np.arange(math.floor(np.nanmin(z)), np.nanmax(z) + passo, passo)
        eixos[1, j].set_facecolor("#f4f1e8")
        eixos[1, j].contour(zf[::-1], levels=niveis, colors="#a0703c", linewidths=0.4)
        eixos[1, j].set_title(f"{f}: curvas a cada {passo:.0f} m")
        for ax in eixos[:, j]:
            ax.set_xticks([]); ax.set_yticks([])
    fig.suptitle((a.titulo + ": " if a.titulo else "") + "procura de degraus em terreno plano", fontsize=13)
    fig.savefig(a.saida, dpi=120)
    print(f"salvo: {a.saida}")


if __name__ == "__main__":
    main()
