#!/usr/bin/env python3
"""Registro de fontes com falha (scripts/fontes.py) e validação de pacotes (scripts/validar_pacote.py), sem internet."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
os.environ["TRIPMAP_LANG"] = "pt-BR"   # os textos conferidos abaixo estão em português
sys.path.insert(0, str(RAIZ / "scripts"))
import fontes  # noqa: E402
import validar_pacote as vp  # noqa: E402

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    arq = t / "falhas.jsonl"
    # sem FONTES_FALHAS, registrar não faz nada
    os.environ.pop("FONTES_FALHAS", None)
    fontes.registrar("deis_cl", "timeout", "só OpenStreetMap")
    assert not arq.exists()
    os.environ.update(FONTES_FALHAS=str(arq), FONTES_PACOTE="cl")
    # a consulta (com o retângulo do roteiro) nunca fica no registro
    fontes.registrar("snaspe_cl", "HTTP Error 500 em https://ideserver.sma.gob.cl/q?geometry=-72.9,-51.0,-72.8,-50.9&f=json",
                     "cache de 40 dia(s)")
    fontes.registrar("anadem", "timeout", "fonte seguinte: copernicus",
                     url_="https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_18F.tif?x=1")
    fontes.registrar("anadem", "timeout", "fonte seguinte: copernicus",
                     url_="https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_18F.tif")
    fontes.registrar("deis_cl", "erro 1", "cache de 11/2026")
    fontes.registrar("deis_cl", "erro 2", "só OpenStreetMap", se_novo=True)    # já registrada: ignora
    texto = arq.read_text(encoding="utf-8")
    assert "-72.9" not in texto and "geometry=" not in texto, texto
    fs = fontes.ler(arq)
    assert [f["fonte"] for f in fs] == ["snaspe_cl", "anadem", "deis_cl"], fs
    assert fs[2]["reserva"] == "cache de 11/2026" and fs[0]["pacote"] == "cl", fs
    # relatório do fim da geração, com link de issue preenchido
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "fontes.py"), "relatorio", str(arq)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "fontes_com_falha: 3" in p.stdout and "DEIS/MINSAL (Chile) [deis_cl, pacote cl]" in p.stdout, p.stdout
    assert "issues/new?template=broken-source.yml" in p.stdout and "bin/tripmap check --network cl" in p.stdout, p.stdout
    vazio = t / "vazio.jsonl"; vazio.write_text("")
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "fontes.py"), "relatorio", str(vazio)],
                       capture_output=True, text=True)
    assert p.stdout.strip() == "fontes_com_falha: 0", p.stdout
    # ficha: só fontes de dados (saúde, áreas, relevo), com o conselho de ligar para os números se a saúde falhou
    fontes.registrar("natural_earth", "timeout", "sem preferência pelo mesmo país")
    f = fontes.resumo_ficha(arq)
    assert "Natural Earth" not in f and "DEIS/MINSAL (Chile) (usado: cache de 11/2026)" in f and "ligue" in f, f

    # OSM antigo, porque o download falhou: também vai para a ficha
    osm_f = t / "osm.jsonl"; os.environ["FONTES_FALHAS"] = str(osm_f)
    fontes.registrar("osm", "timeout", "x.osm.pbf baixado em 2026-11-01")
    assert "arquivo antigo: x.osm.pbf baixado em 2026-11-01" in fontes.resumo_ficha(osm_f), fontes.resumo_ficha(osm_f)
    os.environ["FONTES_FALHAS"] = str(arq)

    # fontes usadas, com datas: a que falta é dita, nunca omitida
    uso = t / "usadas.jsonl"
    fontes.usar("osm", "2026-12-22T21:21:12Z", "2026-12-23", "br")      # sem FONTES_USADAS não faz nada
    assert not uso.exists() and fontes.usadas(uso) == [] and fontes.data_osm(uso) == ""
    os.environ["FONTES_USADAS"] = str(uso)
    fontes.usar("natural_earth", baixado="2026-12-01")
    fontes.usar("copernicus")
    fontes.usar("emergencia", "2023-06-22", "", "Anatel", "2026-10-27")
    fontes.usar("osm", "2026-12-22T21:21:12Z", "2026-12-23", "br")
    fontes.usar("osm", "2026-12-20T21:21:12Z", "2026-12-23", "ar")
    os.environ.pop("FONTES_USADAS")
    assert fontes.usadas(uso) == [
        "Mapa: OpenStreetMap (br). Dados até 22/12/2026, baixado em 23/12/2026.",
        "Mapa: OpenStreetMap (ar). Dados até 20/12/2026, baixado em 23/12/2026.",
        "Números de emergência: Anatel. Dados de 22/06/2023, conferido em 27/10/2026.",
        "Relevo: Copernicus DEM GLO-30. Dados de 2011-2015, data do download desconhecida.",
        "Contorno dos países: Natural Earth. Data dos dados não informada, baixado em 01/12/2026."], fontes.usadas(uso)
    assert fontes.data_osm(uso) == "20/12/2026", "com vários extratos vale o mais antigo"

    # saude_oficial: servidor fora e sem cache registra a falha com o endereço do catálogo
    import saude_oficial as so
    so.CACHE = t / "saude"
    def fora(*a, **k):
        raise OSError("servidor fora")
    so.urllib.request.urlopen = fora
    so.time.sleep = lambda s: None
    arq.unlink()
    try:
        so.arquivo_do_mes("refes_ar"); raise AssertionError("deveria falhar")
    except OSError:
        pass
    fs = fontes.ler(arq)
    assert fs and fs[0]["fonte"] == "refes_ar" and fs[0]["url"] == fontes.url("refes_ar") and "OpenStreetMap" in fs[0]["reserva"], fs
    os.environ.pop("FONTES_FALHAS")

    # validar_pacote: pacotes do repositório passam; um pacote com defeitos não
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()) as saida:
        assert vp.main([]) == 0, saida.getvalue()
    ruim = t / "regions" / "xx"; ruim.mkdir(parents=True)
    (ruim / "region.yaml").write_text("""nome: Teste
iso: XY
mapa: {pais_nome: Teste, pais_abrev: TS, mao: direita, tags_nome: "name, name:es"}
emergencia_fonte: {nome: Teste, conferido: ontem}
emergencia:
  Policia: 911
  Bomberos: "abc"
fontes:
  saude: [deis_cl, nova_fonte]
  areas: [osm]
  relevo: [copernicus]
parques: dados/parques.yaml
extra: 1
""", encoding="utf-8")
    erros, avisos = vp.validar(ruim / "region.yaml")
    junto = "\n".join(erros)
    for trecho in ("chave desconhecida 'extra'", "regions/xy/", "pais_abrev", "mao", "tags_nome", "entre aspas",
                   "'Bomberos: abc'", "emergencia_fonte precisa", "'deis_cl' é de outro país", "desconhecida 'nova_fonte'", "categoria desconhecida 'areas'",
                   "parques: arquivo"):
        assert trecho in junto, (trecho, erros)
    assert any("Mantenedor" in a for a in avisos) and any("view1/view3" in a for a in avisos), avisos
print("teste_fontes ok")
