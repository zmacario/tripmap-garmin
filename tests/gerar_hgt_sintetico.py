#!/usr/bin/env python3
"""Gera um arquivo .hgt de 3" (1201x1201) com um morro em forma de cone, para testar as curvas sem internet.
Uso: gerar_hgt_sintetico.py SAIDA.hgt LAT_CANTO LON_CANTO"""
import math, struct, sys
saida, lat0, lon0 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
N = 1201; clat, clon = -22.48, -43.05
with open(saida, "wb") as f:
    for i in range(N):
        lat = lat0 + 1 - i / (N - 1)
        linha = bytearray()
        for j in range(N):
            lon = lon0 + j / (N - 1)
            d = math.hypot((lat - clat) * 110.5, (lon - clon) * 102.0)
            linha += struct.pack(">h", int(max(800, 2200 - 120 * d)))
        f.write(linha)
