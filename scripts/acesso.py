#!/usr/bin/env python3
"""Até onde o carro chega, segundo o OSM: proibições, portões, bloqueios e trechos para 4x4 (usado por ida_volta.py).

O OSM é incompleto e às vezes erra (um portão marcado pode estar sempre aberto). Por isso nada some do mapa: o que
pode barrar o carro só encarece o caminho. Se há outro caminho razoável, o carro vai por ele; se não há, o trajeto
passa pelo obstáculo, e o relatório e a ficha dizem onde ele está e quanto falta.
"""
# do mais específico ao mais geral: vale a primeira que existir (motor_vehicle=yes vence access=no)
CHAVES_ACESSO = ("motorcar", "motor_vehicle", "vehicle", "access")
PROIBIDO = {"no"}
RESTRITO = {"private", "permit", "agricultural", "forestry", "delivery", "military", "emergency", "official", "residents"}
CLIENTES = {"customers"}      # só para clientes (pousada, refúgio): passa quem for hóspede ou combinar antes
SUAVIDADE_4X4 = {"horrible", "very_horrible"}
# barreiras pontuais por onde um carro não passa, se nada disser o contrário
BARREIRA_FIXA = {"bollard", "block", "jersey_barrier", "log", "debris", "cycle_barrier", "motorcycle_barrier", "stile",
                 "kissing_gate", "turnstile", "chain", "planter", "rock", "boulder", "horse_stile", "wicket_gate"}
PORTAO = {"gate", "lift_gate", "swing_gate", "sliding_gate", "hampshire_gate"}
# portão sem informação só interessa em via pequena: em estrada é praça de pedágio, balança ou posto de fronteira
VIAS_MENORES = {"tertiary", "unclassified", "residential", "living_street", "service", "track", "tertiary_link"}

# tipo -> minutos a mais (o maior desvio que vale a pena para evitar o obstáculo)
PENA_MIN = {"forbidden": 240, "barrier": 240, "gate_locked": 240, "private": 60, "gate_private": 60, "4x4": 45,
            "customers": 30, "rough": 10, "gate": 5}
GRAVES = {"forbidden", "barrier", "gate_locked", "private", "gate_private", "4x4", "customers"}


def acesso(t):
    """Valor de acesso que vale para um carro ('' = sem informação)."""
    return next((str(t[k]).strip().lower() for k in CHAVES_ACESSO if t.get(k)), "")


def _nivel(t):
    """'no', 'private', 'customers' ou ''. Vários valores (ex.: 'private;customers') valem pelo mais permissivo."""
    vals = [v.strip() for v in acesso(t).split(";") if v.strip()]
    if not vals or any(v not in PROIBIDO | RESTRITO | CLIENTES for v in vals):
        return ""
    if any(v in CLIENTES for v in vals):
        return "customers"
    return "private" if any(v in RESTRITO for v in vals) else "no"


def tipo_via(t, veiculo=""):
    """O que pode impedir um carro de passar por esta via, ou None. veiculo '4x4': o piso ruim deixa de contar."""
    n = _nivel(t)
    if n == "no":
        return "forbidden"
    s = str(t.get("smoothness", "")).lower()
    if s == "impassable":
        return "forbidden"
    if n in ("private", "customers"):
        return n
    if veiculo == "4x4":
        return None
    if str(t.get("4wd_only", "")).lower() in ("yes", "recommended") or s in SUAVIDADE_4X4:
        return "4x4"
    if s == "very_bad" or t.get("tracktype") == "grade5":
        return "rough"
    return None


def tipo_no(t):
    """O que um nó com barrier=* faz com o carro: 'barrier', 'gate_locked', 'gate_private', 'gate' ou None."""
    b = str(t.get("barrier", "")).lower()
    if b not in BARREIRA_FIXA | PORTAO:
        return None
    n, a = _nivel(t), acesso(t)
    if b in BARREIRA_FIXA:
        return "barrier" if n in ("no", "private") or not a else None
    if str(t.get("locked", "")).lower() == "yes" or n == "no":
        return "gate_locked"
    if n == "private":
        return "gate_private"
    if n == "customers":
        return "customers"
    return None if a else "gate"        # acesso liberado no próprio portão: não é obstáculo


def obstaculos(caminho, km_acum, aresta_tipo, no_tipo, coords, total_km):
    """Obstáculos ao longo do caminho, na ordem. aresta_tipo(a, b) -> (tipo, nome, id) ou None; no_tipo(i) -> idem.
    Trechos seguidos do mesmo tipo viram um só (a emenda entre vias diferentes não repete o aviso)."""
    out = []
    def novo(tipo, km0, km1, i, nome, ident):
        out.append({"tipo": tipo, "km": round(km0, 2), "km_fim": round(km1, 2), "faltam_km": round(total_km - km0, 2),
                    "lat": round(coords[i][1], 5), "lon": round(coords[i][0], 5), "nome": nome or "", "osm": ident or ""})
    aberto = None
    for k, (a, b) in enumerate(zip(caminho, caminho[1:])):
        nt = no_tipo(a) if k else None      # o nó em que o carro começa ou termina não o impede de nada
        if nt:
            novo(nt[0], km_acum[k], km_acum[k], a, nt[1], nt[2])
        at = aresta_tipo(a, b)
        if at and aberto is not None and aberto["tipo"] == at[0]:
            aberto["km_fim"] = round(km_acum[k + 1], 2)
            aberto["nome"] = aberto["nome"] or at[1] or ""
        elif at:
            novo(at[0], km_acum[k], km_acum[k + 1], a, at[1], at[2]); aberto = out[-1]
        else:
            aberto = None
    return out
