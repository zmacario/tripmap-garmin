#!/usr/bin/env python3
"""Testes de scripts/relevo.py sem internet: ordem das fontes, preenchimento de vazios, cache e reserva."""
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import relevo  # noqa: E402

POLY = "area\n1\n   -44.9 -22.5\n   -44.8 -22.5\n   -44.8 -22.4\n   -44.9 -22.4\nEND\nEND\n"


def main():
    assert relevo.mgrs_zona_banda(-44.5, -22.5) == "23K"
    assert relevo.url("anadem", -23, -45).endswith("anadem_v1_23K.tif")
    assert relevo.url("anadem", 45, 6) is None                       # fora da América do Sul
    assert relevo.url("anadem", -51, -73).endswith("_18F.tif")       # Torres del Paine (Chile)
    assert relevo.url("anadem", -33, -70).endswith("_19H.tif")       # Mendoza (Argentina)
    assert relevo.url("anadem", -45, -57) is None                    # Atlântico Sul (bloco 21G não existe)
    assert "S23_00_W045" in relevo.url("copernicus", -23, -45)
    assert relevo.blocos([(-44.9, -22.5), (-43.1, -22.4)]) == [(-23, -45), (-23, -44)]

    with tempfile.TemporaryDirectory() as t:
        t = Path(t); (t / "p.poly").write_text(POLY, encoding="utf-8")
        # só fontes do pyhgtmap: o script não faz nada e pede a reserva (código 3)
        assert relevo.preparar(t / "p.poly", t / "hgt", "view1,view3", t / "s.txt") == 3

        chamadas = []
        relevo.tem_rasterio = lambda: True                           # as leituras abaixo são falsas

        def falso(u, la, lo):
            chamadas.append(u)
            if "snirh" in u:                                        # ANADEM com um vazio no canto
                z = np.full((relevo.N, relevo.N), 1000.0, dtype="float32"); z[:10, :10] = np.nan
                return z
            return np.full((relevo.N, relevo.N), 2000.0, dtype="float32")
        relevo.ler_remoto = falso
        assert relevo.preparar(t / "p.poly", t / "hgt", "anadem,copernicus,view3", t / "s.txt") == 0
        s = (t / "s.txt").read_text(encoding="utf-8")
        assert "fontes: anadem,copernicus" in s and "ANADEM v1" in s and "Copernicus" in s, s
        arq = t / "hgt" / "RELEVO_anadem+copernicus" / "S23W045.hgt"
        z = np.fromfile(arq, dtype=">i2").reshape(relevo.N, relevo.N)
        assert z[0, 0] == 2000 and z[100, 100] == 1000               # vazio do ANADEM preenchido pelo Copernicus
        n = len(chamadas)
        relevo.preparar(t / "p.poly", t / "hgt", "anadem,copernicus,view3", t / "s.txt")
        assert len(chamadas) == n                                    # segunda vez: vem do cache

        # ANADEM fora do ar: usa o Copernicus, mas não guarda o bloco como definitivo
        def fora(u, la, lo):
            if "snirh" in u:
                raise OSError("403")
            return np.full((relevo.N, relevo.N), 2000.0, dtype="float32")
        relevo.ler_remoto = fora
        assert relevo.preparar(t / "p.poly", t / "h2", "anadem,copernicus", t / "s2.txt") == 0
        d = t / "h2" / "RELEVO_anadem+copernicus"
        assert (d / "S23W045.provisorio").exists() and not (d / "S23W045.fontes").exists()
        assert "fontes: copernicus" in (t / "s2.txt").read_text(encoding="utf-8")

        # nenhuma fonte responde: código 3 (gerar_roteiro.sh cai no pyhgtmap)
        relevo.ler_remoto = lambda u, la, lo: (_ for _ in ()).throw(OSError("fora do ar"))
        assert relevo.preparar(t / "p.poly", t / "h3", "anadem,copernicus", t / "s3.txt") == 3

        # Viewfinder 3" já baixado preenche o que as fontes remotas não têm
        (t / "h4" / "VIEW3").mkdir(parents=True)
        np.full((1201, 1201), 500, dtype=">i2").tofile(t / "h4" / "VIEW3" / "S23W045.hgt")
        relevo.ler_remoto = lambda u, la, lo: np.full((relevo.N, relevo.N), np.nan, dtype="float32") \
            if "snirh" in u else _meio_vazio()
        assert relevo.preparar(t / "p.poly", t / "h4", "anadem,copernicus,view3", t / "s4.txt") == 0
        z = np.fromfile(t / "h4" / "RELEVO_anadem+copernicus" / "S23W045.hgt", dtype=">i2").reshape(relevo.N, relevo.N)
        assert z[0, 0] == 500 and z[-1, -1] == 2000
        assert "fontes: copernicus,viewfinder" in (t / "s4.txt").read_text(encoding="utf-8")
    print("teste_relevo ok")


def _meio_vazio():
    z = np.full((relevo.N, relevo.N), 2000.0, dtype="float32"); z[:1800] = np.nan
    return z


if __name__ == "__main__":
    main()
