#!/usr/bin/env python3
"""scripts/saude_oficial.py sem internet: bases do Chile (DEIS) e da Argentina (REFES) em cache fictício."""
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MES = date.today().strftime("%Y%m")

DEIS = """EstablecimientoCodigo;EstablecimientoGlosa;TipoEstablecimientoGlosa;TieneServicioUrgencia;TipoUrgencia;TelefonoMovil_TelefonoFijo;Latitud;Longitud;EstadoFuncionamiento;FechaCierre
112100;Hospital Teste Natales;Hospital;SI;Unidad de Emergencia Hospitalaria (UEH);612291012;-51,7300;-72,5000;Vigente en operación habitual;
112101;SAPU Teste;Servicio de Atención Primaria de Urgencia;SI;Ambulatoria (SAPU);612411000;-51.7310;-72.5010;vigente;
112102;Posta Rural Teste;Posta de Salud Rural (PSR);NO;No Aplica;95838851;-51.0000;-72.9000;Vigente;
112103;Laboratorio Teste;Laboratorio Clínico;NO;No Aplica;;-51.7320;-72.5020;Vigente;
112104;Hospital Fechado;Hospital;SI;UEH;;-51.7330;-72.5030;Cerrado Definitivo;2020-01-01
112105;Hospital Longe;Hospital;SI;UEH;222222222;-33.45;-70.66;Vigente;
"""
REFES = """ESTABLECIMIENTO_ID,ESTABLECIMIENTO_NOMBRE,TIPOLOGIA_SIGLA,TIPOLOGIA_NOMBRE,LATITUD,LONGITUD
1,PUESTO SANITARIO TESTE,ESCIG,Bajo riesgo con internación simple,-49.33,-72.88
2,CAPS TESTE,ESSID,Sin internación de diagnóstico y tratamiento,-49.331,-72.881
3,GUARDIA TESTE,ESSIGP,Con guardia permanente,-49.332,-72.882
4,SEM COORD,ESCIG,Bajo riesgo,,
"""


def rodar(fonte, cache, bbox):
    out = Path(cache) / "s.osm"; todos = Path(cache) / "t.osm"
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "saude_oficial.py"), fonte, str(out),
                        "--bbox", *map(str, bbox), "--saida-todos", str(todos)],
                       capture_output=True, text=True, env=dict(os.environ, SAUDE_CACHE=str(cache)))
    assert p.returncode == 0, p.stderr
    return out.read_text(encoding="utf-8"), todos.read_text(encoding="utf-8"), p.stdout


with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "deis_cl" / MES).mkdir(parents=True)
    (t / "deis_cl" / MES / "dados.csv").write_text(DEIS, encoding="utf-8")
    s, todos, out = rodar("deis_cl", t, (-74, -52, -71, -50))
    assert "v=\"Hospital Teste Natales\"" in s and "+56 61 229 1012" in s and "Urgencia hospitalaria" in s, s
    assert "v=\"SAPU Teste\"" in s and "v=\"Posta Rural Teste\"" in s, s
    assert "Laboratorio" not in s and "Fechado" not in s and "Longe" not in s, s
    assert "Hospital Longe" in todos and "Posta Rural Teste" not in todos, todos   # país inteiro: só hospital/urgência
    assert "rotulo: DEIS/MINSAL (Chile)" in out

    (t / "refes_ar" / MES).mkdir(parents=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("refes_georef.csv", REFES.encode("latin-1"))
    (t / "refes_ar" / MES / "dados.zip").write_bytes(buf.getvalue())
    s, todos, out = rodar("refes_ar", t, (-73.2, -49.5, -72.7, -49.2))
    assert "v=\"Puesto Sanitario Teste\"" in s and "con internación" in s and "amenity\" v=\"hospital\"" in s.replace("'", "\""), s
    assert "v=\"Guardia Teste\"" in s and "emergency" in s and "v=\"CAPS Teste\"" in s, s
    assert "SEM COORD" not in s and "CAPS Teste" not in todos, todos
print("teste_saude_oficial ok")
