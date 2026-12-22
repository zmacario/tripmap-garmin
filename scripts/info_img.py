#!/usr/bin/env python3
"""Mostra, de mapas Garmin .img (gmapsupp), o que decide como o aparelho os empilha: descrição, família,
prioridade de desenho e transparência de cada bloco (TRE), e se há arquivo de estilo (TYP).
Só leitura. Uso: info_img.py MAPA.img [...]  |  --json para saída em JSON (usada pelo teste rápido)."""
import collections, json, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import i18n  # noqa: E402
T = i18n.t


def ler(path):
    with open(path, "rb") as f:
        h = f.read(0x600)
        bs = 1 << (h[0x61] + h[0x62])
        desc = (h[0x49:0x5D] + h[0x65:0x84]).split(b"\0")[0].decode("latin-1").strip()
        ents, pos = collections.OrderedDict(), 0x600
        while True:                                  # tabela de arquivos (FAT): entradas de 512 bytes
            f.seek(pos); e = f.read(512); pos += 512
            if len(e) < 512 or e[0] != 1:
                break
            nome = e[1:9].decode("latin-1").strip() + "." + e[9:12].decode("latin-1")
            tam, parte = struct.unpack("<IH", e[12:18])
            d = ents.setdefault(nome, {"tam": 0, "blocos": []})
            if parte == 0:
                d["tam"] = tam
            d["blocos"] += [b for b in struct.unpack("<240H", e[32:512]) if b != 0xFFFF]

        def conteudo(nome, n):
            out = b""
            for b in ents[nome]["blocos"]:
                f.seek(b * bs); out += f.read(bs)
                if len(out) >= n:
                    break
            return out[:n]

        prio, transp = collections.Counter(), collections.Counter()
        for n in [n for n in ents if n.endswith(".TRE")]:
            t = conteudo(n, 0x80)
            if struct.unpack("<H", t[0:2])[0] > 0x40:
                prio[t[0x40]] += 1                   # prioridade de desenho (mkgmap --draw-priority)
                transp["transparente" if t[0x3F] & 2 else "opaco"] += 1
        familias = set()
        for n in [n for n in ents if n.endswith(".MPS")]:
            b, i = conteudo(n, ents[n]["tam"]), 0
            while i + 3 <= len(b):
                tipo, ln = b[i], struct.unpack("<H", b[i + 1:i + 3])[0]
                if tipo in (0x46, 0x4C) and ln >= 4:
                    familias.add(struct.unpack("<HH", b[i + 3:i + 7])[1])
                i += 3 + ln
    return {"arquivo": path, "descricao": desc, "familias": sorted(familias), "prioridade": dict(prio),
            "transparencia": dict(transp), "typ": sum(1 for n in ents if n.endswith(".TYP")),
            "blocos_mapa": sum(1 for n in ents if n.endswith(".TRE"))}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    res = [ler(a) for a in args]
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for r in res:
            print(T("cli.img_info", file=r['arquivo'], desc=repr(r['descricao']), fam=r['familias'], prio=r['prioridade'],
                    tr=r['transparencia'], typ=r['typ'], n=r['blocos_mapa']))
