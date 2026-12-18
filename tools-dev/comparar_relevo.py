#!/usr/bin/env python3
"""Compara fontes de relevo numa mesma área: relevo sombreado + curvas de nível lado a lado, e a diferença
entre duas fontes. Ferramenta de desenvolvimento (não faz parte da geração dos mapas).

Fontes:
  viewfinder: arquivos .hgt já baixados pelo pyhgtmap (procura recursivamente em --hgt-dir)
  copernicus: Copernicus GLO-30 (AWS Open Data), lido por partes, sem baixar o bloco inteiro
  anadem:     ANADEM v1 (ANA/UFRGS), bloco MGRS lido por partes do servidor da ANA

Uso:
  comparar_relevo.py --bbox LON1 LAT1 LON2 LAT2 --saida comparacao.png [--hgt-dir DIR] [--roteiro roteiro.yaml]
                     [--passo 20] [--fontes viewfinder,copernicus,anadem]
Requer: numpy, matplotlib, rasterio (pip install rasterio), pyyaml.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

try:
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.windows import from_bounds
except ImportError:
    sys.exit("instale o rasterio: pip install rasterio")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CRS_GEO = "EPSG:4326"
RES = 1 / 3600  # grade comum: 1 segundo de arco (~30 m)


def grade(bbox):
    x1, y1, x2, y2 = bbox
    w = int(round((x2 - x1) / RES)); h = int(round((y2 - y1) / RES))
    return from_origin(x1, y2, RES, RES), (h, w)


def para_grade(src_arr, src_tr, src_crs, bbox, nodata=None):
    tr, forma = grade(bbox)
    dst = np.full(forma, np.nan, dtype="float32")
    reproject(src_arr.astype("float32"), dst, src_transform=src_tr, src_crs=src_crs, src_nodata=nodata,
              dst_transform=tr, dst_crs=CRS_GEO, dst_nodata=np.nan, resampling=Resampling.bilinear)
    return dst


def ler_remoto(url, bbox):
    """Lê só a janela da área (com folga) de um GeoTIFF remoto (COG) e põe na grade comum."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open("/vsicurl/" + url) as ds:
            b = transform_bounds(CRS_GEO, ds.crs, *bbox, densify_pts=21)
            folga = 0.02 if ds.crs.is_geographic else 2000
            win = from_bounds(b[0] - folga, b[1] - folga, b[2] + folga, b[3] + folga, ds.transform)
            win = win.round_offsets().round_lengths()
            arr = ds.read(1, window=win, boundless=True, fill_value=ds.nodata if ds.nodata is not None else -9999)
            return para_grade(arr, ds.window_transform(win), ds.crs, bbox, ds.nodata if ds.nodata is not None else -9999)


def copernicus(bbox):
    lat = math.floor(min(bbox[1], bbox[3])); lon = math.floor(min(bbox[0], bbox[2]))
    ns = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}"; ew = f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}"
    nome = f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"
    return ler_remoto(f"https://copernicus-dem-30m.s3.amazonaws.com/{nome}/{nome}.tif", bbox)


def mgrs_zona_banda(lon, lat):
    zona = int((lon + 180) // 6) + 1
    bandas = "CDEFGHJKLMNPQRSTUVWX"
    return f"{zona}{bandas[min(int((lat + 80) // 8), 19)]}"


def anadem(bbox):
    cx = (bbox[0] + bbox[2]) / 2; cy = (bbox[1] + bbox[3]) / 2
    codigo = mgrs_zona_banda(cx, cy)
    return ler_remoto(f"https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_{codigo}.tif", bbox)


def viewfinder(bbox, hgt_dir):
    """Um mosaico por pasta (VIEW1 = 1", VIEW3 = 3") com os .hgt que cobrem a área."""
    out = {}
    lat0 = math.floor(bbox[1]); lon0 = math.floor(bbox[0])
    ns = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}"; ew = f"{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"
    for f in sorted(Path(hgt_dir).rglob(f"{ns}{ew}.hgt")):
        n = int(math.sqrt(f.stat().st_size / 2))
        arr = np.fromfile(f, dtype=">i2").reshape(n, n)
        passo = 1 / (n - 1)
        tr = from_origin(lon0 - passo / 2, lat0 + 1 + passo / 2, passo, passo)
        rot = f"Viewfinder {f.parent.name} ({round(3600 * passo)}\")"
        out[rot] = para_grade(arr, tr, CRS_GEO, bbox, nodata=-32768)
    return out


def sombra(z, az=315, alt=45):
    dy, dx = np.gradient(z, 30.0)
    inc = np.arctan(np.hypot(dx, dy)); asp = np.arctan2(-dx, dy)
    a = np.radians(360 - az + 90); e = np.radians(alt)
    return np.clip(np.sin(e) * np.cos(inc) + np.cos(e) * np.sin(inc) * np.cos(a - asp), 0, 1)


def valor(z, bbox, lon, lat):
    i = int((bbox[3] - lat) / RES); j = int((lon - bbox[0]) / RES)
    r = 10  # máximo num raio de ~300 m (cumes)
    bloco = z[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1]
    return float(np.nanmax(bloco)) if bloco.size else float("nan")


def desenho_garmin(camadas, bbox, pontos, a):
    """Painéis lado a lado no estilo da tela do aparelho: fundo claro, curvas finas a cada --passo m e
    mestras a cada 5 passos com a altitude, trilha em magenta e pontos do roteiro."""
    import json
    linhas = []
    if a.tracado:
        g = json.loads(Path(a.tracado).read_text(encoding="utf-8"))
        g = g.get("geometry", g)
        partes = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        linhas = [np.array(c) for c in partes]
    ordem = {"Viewfinder": 0, "ANADEM": 1, "Copernicus": 2}
    chaves = sorted(camadas, key=lambda k: ordem.get(k.split(" ")[0], 9))
    n = len(chaves)
    fig, eixos = plt.subplots(1, n, figsize=(6.2 * n, 6.8), constrained_layout=True)
    eixos = np.atleast_1d(eixos)
    lat0 = (bbox[1] + bbox[3]) / 2
    for ax, k in zip(eixos, chaves):
        z = camadas[k]
        zf = np.where(np.isnan(z), np.nanmean(z), z)
        xs = np.linspace(bbox[0], bbox[2], z.shape[1]); ys = np.linspace(bbox[3], bbox[1], z.shape[0])
        ax.set_facecolor("#f4f1e8")
        niveis = np.arange(math.floor(np.nanmin(z) / a.passo) * a.passo, np.nanmax(z) + a.passo, a.passo)
        ax.contour(xs, ys, zf, levels=niveis, colors="#a0703c", linewidths=0.45)
        mestras = niveis[niveis % (a.passo * 5) == 0]
        cs = ax.contour(xs, ys, zf, levels=mestras, colors="#7a4a1a", linewidths=1.1)
        ax.clabel(cs, fmt="%d", fontsize=7, inline_spacing=2)
        for ln in linhas:
            ax.plot(ln[:, 0], ln[:, 1], color="#d0008a", lw=2.2, alpha=0.9)
        for nome, lo, la in pontos:
            if bbox[0] <= lo <= bbox[2] and bbox[1] <= la <= bbox[3]:
                ax.plot(lo, la, "^", ms=7, color="black")
                ax.annotate(f"{nome.split('(')[0].strip()[:22]}\n{valor(zf, bbox, lo, la):.0f} m", (lo, la),
                            fontsize=8, xytext=(6, 4), textcoords="offset points",
                            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.8))
        ax.set_xlim(bbox[0], bbox[2]); ax.set_ylim(bbox[1], bbox[3])
        ax.set_aspect(1 / math.cos(math.radians(lat0)))
        ax.set_xticks([]); ax.set_yticks([])
        # escala de 500 m
        km_lon = 111.32 * math.cos(math.radians(lat0))
        x0 = bbox[0] + 0.05 * (bbox[2] - bbox[0]); y0 = bbox[1] + 0.05 * (bbox[3] - bbox[1])
        ax.plot([x0, x0 + 0.5 / km_lon], [y0, y0], color="black", lw=3)
        ax.annotate("500 m", (x0, y0), xytext=(0, 5), textcoords="offset points", fontsize=8)
        rotulo = ("Hoje: " if k.startswith("Viewfinder") else "Proposto: " if k.startswith("ANADEM") else
                  "Reserva: " if k.startswith("Copernicus") else "") + k.split(" (")[0] + \
                 (" (90 m)" if '3"' in k else " (30 m)")
        ax.set_title(rotulo, fontsize=12)
    fig.suptitle((a.titulo + ": " if a.titulo else "") +
                 f"curvas a cada {a.passo:.0f} m, mestras a cada {5 * a.passo:.0f} m", fontsize=13)
    fig.savefig(a.saida, dpi=150)
    print(f"salvo: {a.saida}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--hgt-dir")
    ap.add_argument("--roteiro")
    ap.add_argument("--passo", type=float, default=20)
    ap.add_argument("--fontes", default="viewfinder,copernicus,anadem")
    ap.add_argument("--garmin", action="store_true",
                    help="desenho parecido com a tela do GPSMAP: fundo claro, só curvas, sem o painel de diferença")
    ap.add_argument("--tracado", help="GeoJSON com o traçado da trilha (linha), desenhado por cima")
    ap.add_argument("--titulo", default="")
    a = ap.parse_args()
    bbox = a.bbox
    camadas = {}
    for fonte in a.fontes.split(","):
        try:
            if fonte == "viewfinder" and a.hgt_dir:
                camadas.update(viewfinder(bbox, a.hgt_dir))
            elif fonte == "copernicus":
                camadas["Copernicus GLO-30 (DSM, 1\")"] = copernicus(bbox)
            elif fonte == "anadem":
                camadas["ANADEM v1 (DTM, 1\")"] = anadem(bbox)
        except Exception as e:  # uma fonte fora do ar não impede as outras
            print(f"AVISO: {fonte} indisponível: {e}", file=sys.stderr)
    if not camadas:
        sys.exit("nenhuma fonte de relevo disponível")
    pontos = []
    if a.roteiro:
        import yaml
        r = yaml.safe_load(Path(a.roteiro).read_text(encoding="utf-8"))
        pontos = [(p["nome"], float(p["lon"]), float(p["lat"])) for p in r.get("pontos", [])]
    ext = (bbox[0], bbox[2], bbox[1], bbox[3])
    if a.garmin:
        return desenho_garmin(camadas, bbox, pontos, a)
    chaves = list(camadas)
    dif = None
    cop = next((k for k in chaves if k.startswith("Copernicus")), None)
    ana = next((k for k in chaves if k.startswith("ANADEM")), None)
    if cop and ana:
        dif = camadas[ana] - camadas[cop]
    n = len(chaves) + (1 if dif is not None else 0)
    fig, eixos = plt.subplots(1, n, figsize=(5.2 * n, 5.6), constrained_layout=True)
    eixos = np.atleast_1d(eixos)
    vmin = np.nanmin([np.nanmin(v) for v in camadas.values()]); vmax = np.nanmax([np.nanmax(v) for v in camadas.values()])
    for ax, k in zip(eixos, chaves):
        z = camadas[k]
        zf = np.where(np.isnan(z), np.nanmean(z), z)
        ax.imshow(sombra(zf), cmap="gray", extent=ext, vmin=0, vmax=1)
        ax.imshow(zf, cmap="terrain", extent=ext, alpha=0.35, vmin=vmin, vmax=vmax)
        niveis = np.arange(math.floor(np.nanmin(z) / a.passo) * a.passo, np.nanmax(z) + a.passo, a.passo)
        xs = np.linspace(bbox[0], bbox[2], z.shape[1]); ys = np.linspace(bbox[3], bbox[1], z.shape[0])
        ax.contour(xs, ys, zf, levels=niveis, colors="#5a3a1a", linewidths=0.35)
        mestras = niveis[niveis % (a.passo * 5) == 0]
        cs = ax.contour(xs, ys, zf, levels=mestras, colors="#5a3a1a", linewidths=0.9)
        ax.clabel(cs, fmt="%d", fontsize=6)
        titulo = k
        for nome, lo, la in pontos:
            ax.plot(lo, la, "o", ms=4, color="#c00000")
            ax.annotate(nome.split("(")[0].strip()[:18], (lo, la), fontsize=6, color="#c00000",
                        xytext=(3, 3), textcoords="offset points")
        if pontos:
            nome, lo, la = max(pontos, key=lambda p: valor(zf, bbox, p[1], p[2]))
            titulo += f"\n{nome.split('(')[0].strip()[:22]}: {valor(zf, bbox, lo, la):.0f} m"
        ax.set_title(titulo, fontsize=9); ax.tick_params(labelsize=6)
        ax.set_aspect(1 / math.cos(math.radians((bbox[1] + bbox[3]) / 2)))
        print(f"{k}: min {np.nanmin(z):.0f} m, max {np.nanmax(z):.0f} m")
    if dif is not None:
        ax = eixos[-1]
        lim = np.nanpercentile(np.abs(dif), 98)
        im = ax.imshow(dif, cmap="RdBu", extent=ext, vmin=-lim, vmax=lim)
        ax.set_title(f"ANADEM - Copernicus (m)\nmediana {np.nanmedian(dif):.1f} m; |dif| p95 {np.nanpercentile(np.abs(dif), 95):.1f} m", fontsize=9)
        ax.tick_params(labelsize=6); fig.colorbar(im, ax=ax, shrink=0.7)
        ax.set_aspect(1 / math.cos(math.radians((bbox[1] + bbox[3]) / 2)))
        print(f"ANADEM - Copernicus: mediana {np.nanmedian(dif):.1f} m, p5 {np.nanpercentile(dif, 5):.1f}, p95 {np.nanpercentile(dif, 95):.1f}")
    fig.suptitle(f"Comparação de relevo, curvas a cada {a.passo:.0f} m", fontsize=11)
    fig.savefig(a.saida, dpi=170)
    print(f"salvo: {a.saida}")


if __name__ == "__main__":
    main()
