#!/usr/bin/env python3
"""A página 1 da ficha nunca corta nem omite em silêncio (dados inventados): com contatos e textos médicos de vários
tamanhos, nos três idiomas e com a emergência repetida no idioma local, tudo o que entrou sai em alguma página, e nada
encosta no rodapé."""
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if len(sys.argv) < 2:   # o idioma é lido uma vez, ao importar: um processo por idioma
    ps = [subprocess.Popen([sys.executable, "-I", __file__, l], env=dict(os.environ, TRIPMAP_LANG=l)) for l in ("en", "pt-BR", "es")]
    if any([p.wait() for p in ps]):
        sys.exit(1)
    print("teste_ficha ok")
    sys.exit()

sys.path.insert(0, str(RAIZ / "scripts"))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import ficha  # noqa: E402

ficha.EMERGENCIA = [("Policía", "105"), ("Bomberos", "116"), ("SAMU", "106")]
AP = ficha.t("sheet.label.on_device")
LONGO = " ".join(f"palavra{i}" for i in range(45))


class Pdf:
    def savefig(self, fig):
        self.textos = [(tx.get_position()[1], tx.get_va(), tx.get_text(), tx.get_window_extent(fig.canvas.get_renderer()))
                       for tx in fig.texts]
        self.larg = fig.dpi * fig.get_figwidth()


def pontos(n):
    return [{"pref": pref, "nome": f"{pref} apoio {i}", "km": 1.0 + i, "tel": "+00 000 0000; +00 000 0001; +00 000 0002",
             "lat": -9.0, "lon": -77.6, "tipo": ""} for pref in ("PS", "RESG", "BOMB", "POL", "PORT") for i in range(n)]


def contatos(n, medico):
    env = {"TITULAR_NOME": "Alex Exemplo", "TITULAR_TIPO_SANGUINEO": "O+"}
    env.update({f"TITULAR_{k}": f"{k} {medico}" for k in ("ALERGIAS", "CONDICOES", "MEDICAMENTOS", "PLANO_SAUDE")})
    for i in range(1, n + 1):
        env.update({f"CONTATO{i}_NOME": f"Pessoa {i}", f"CONTATO{i}_RELACAO": "irmã", f"CONTATO{i}_TELEFONE": f"+00 000 000 000{i}"})
    return env


r = {"nome": "Trilha Teste", "tipo": "trekking"}
for local in ("en", "es"):
    ficha.LINGUA_LOCAL = local
    for n in (0, 1, 3, 9):
        for medico in ("nenhuma", LONGO[:150], LONGO):
            for np_ in (0, 1, 4):
                caso = (sys.argv[1], local, n, len(medico), np_)
                resumo = {"ini_nome": "Início X", "ini": (-9.0, -77.6), "fim_nome": "Fim X", "fim": (-9.1, -77.6), "km": 6.5,
                          "altitude": "ALT " + LONGO[:90], "agua": "AGUA " + LONGO[:120], "combustivel": "COMB x",
                          "fuga": "FUGA x", "ida_volta": "IDA " + LONGO[:150], "aparelho": "APAR " + LONGO[:200],
                          "obstaculos": "OBST " + LONGO[:150]}
                pdf, env, pts = Pdf(), contatos(n, medico), pontos(np_)
                ficha.pagina_emergencia(pdf, r, env, pts, resumo)
                resto = resumo["resto_p1"]
                p1 = "\n".join(s for _, _, s, _ in pdf.textos)
                # nada (fora o rodapé) desce da margem de baixo nem passa da direita
                corpo = [(y, s, c) for y, va, s, c in pdf.textos if va == "top" and y > 0.034]
                # aviso de responsabilidade: inteiro, sempre na página 1, sem encostar no que está em volta
                av = [(s, c) for y, va, s, c in pdf.textos if va == "center" and y < ficha.PE_P1]
                assert " ".join(s for s, _ in av) == ficha.t("sources.notice"), (caso, av)
                assert max(c.y1 for _, c in av) < min(c.y0 for _, _, c in corpo), (caso, "aviso encosta no corpo")
                assert min(c.y0 for _, c in av) > max(c.y1 for y, va, _, c in pdf.textos if va == "top" and y <= 0.034), (caso, "rodapé")
                assert min(y for y, _, _ in corpo) >= ficha.PE_P1 - 0.001, (caso, min(corpo)[:2])
                assert max(c.x1 for _, _, c in corpo) <= pdf.larg * 0.985, (caso, max((c.x1, s) for _, s, c in corpo))
                assert max(c.x1 for _, _, _, c in pdf.textos) <= pdf.larg, (caso, "rodapé")
                # contatos sempre na página 1
                assert all(f"+00 000 000 000{i}" in p1 for i in range(1, n + 1)), caso
                # texto médico: inteiro aqui, ou com aviso aqui e inteiro na última página
                for k, v in env.items():
                    if k.startswith("TITULAR_") and v.split()[-1] not in p1.split():
                        assert v in [m[1] for m in resto["medicos"]] and ficha.t("sheet.p1.full_last_page") in p1, (caso, k)
                # linhas do percurso: aqui ou na última página, com aviso
                for chave in ("ALT", "AGUA", "COMB", "FUGA", "IDA", "APAR", "OBST"):
                    fora = any(v.startswith(chave + " ") for _, v in resto["linhas"])
                    assert fora != any(s.startswith(chave + " ") for _, _, s, _ in pdf.textos), (caso, chave)
                if resto["linhas"]:
                    assert ficha.t("sheet.p1.route_last_page", what="@").split("@")[0] in p1, caso
                # apoio: ao menos o mais próximo de cada grupo aqui, ou na última página, com aviso
                for pref in {p["pref"] for p in pts}:
                    if f"{pref} apoio 0" not in p1:
                        assert any(p["nome"] == f"{pref} apoio 0" for _, g in resto["apoio"] for p in g), (caso, pref)
                        assert ficha.t("sheet.p1.support_last_page") in p1, (caso, pref)
                if n <= 3 and len(medico) <= 150 and np_:
                    assert not resto["apoio"], (caso, "três contatos completos: o apoio fica na página 1")
