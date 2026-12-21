#!/usr/bin/env python3
"""scripts/saude_oficial.py sem internet: bases do Chile, Argentina, Peru e Uruguai em cache fictício."""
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
IPRESS_CAB = ("Institución,Código Único,Nombre del establecimiento,Clasificación,Tipo,Departamento,Provincia,Distrito,UBIGEO,"
              "Dirección,Código DISA,Código Red,Código Microrred,DISA,Red,Microrred,Código UE,Unidad Ejecutora,Categoria,Teléfono,"
              "Tipo Doc.Categorización,Nro.Doc.Categorización,Horario,Inicio de Actividad,"
              "Director Médico y/o Responsable de la Atención de Salud,Estado,Situación,Condición,Inspección,NORTE,ESTE,COTA,CAMAS")


def ipress(cod, nome, clas, cat, tel, hor, lon, lat, sit="EN FUNCIONAMIENTO"):
    v = ["GOBIERNO REGIONAL", cod, nome, clas, "X", "ANCASH", "HUARAZ", "HUARAZ", "020101", "AV. S/N", "", "", "", "", "", "", "",
         "", cat, tel, "", "", hor, "", "Fulano de Tal", "ACTIVADO", sit, "", "", lon, lat, "3400", ""]
    return ",".join(f'"{x}"' if "," in x else x for x in v)


IPRESS = "\r\n".join([IPRESS_CAB,
    ipress("00001543", "VICTOR RAMOS GUARDIA - HUARAZ", "HOSPITALES O CLINICAS DE ATENCION ESPECIALIZADA", "II-2",
           "043-424146 ; RADIO:1,5.800.0 KHZ", "24 HORAS", "-77.529311", "-9.534568"),
    ipress("00001544", "PUESTO DE SALUD MACASHCA", "PUESTOS DE SALUD O POSTAS DE SALUD", "I-1", "43426955", "8:00 - 14:00",
           "-77.49673333", "-9.56507333"),
    ipress("00001545", "CONSULTORIO DR. TESTE", "CONSULTORIOS MEDICOS Y DE OTROS PROFESIONALES DE LA SALUD", "I-1", "", "",
           "-77.53", "-9.53"),
    ipress("00001546", "CENTRO DE SALUD SEM COORD", "CENTROS DE SALUD O CENTROS MEDICOS", "I-3", "", "24 HORAS", "", ""),
    ipress("00001547", "CENTRO DE SALUD FECHADO", "CENTROS DE SALUD O CENTROS MEDICOS", "I-3", "", "", "-77.52", "-9.52",
           sit="CERRADO")]) + "\r\n"
ASSE = ('\ufeff"GID";"OID";"Nombre";"Departamento";"Localidad";"Nivel";"Categoria";"Region ASSE";"Calle";"Nro Puerta";"Esquina";'
        '"Telefono";"Latitud";"Longitud";"Puerta Emergencia";"Puerta Urgencia"\n'
        '"96338";"";"CENTRO DEPARTAMENTAL LAVALLEJA";"LAVALLEJA";"MINAS";"TERCER NIVEL";"HOSPITAL";"REGION ESTE";"AVDA. VARELA";"1185";'
        '"";"44422483";"-34.36835";"-55.22737";"SI";"NO"\n'
        '"96339";"";"POLICLINICA TESTE";"LAVALLEJA";"MINAS";"PRIMER NIVEL";"POLICLINICA";"REGION ESTE";"";"";"";"S/D";"-34.37";"-55.23";"NO";"SI"\n'
        '"96340";"";"SALUD MENTAL TESTE";"LAVALLEJA";"MINAS";"SIN NIVEL";"DISP SALUD MENTAL";"";"";"";"";"";"-34.371";"-55.231";"NO";"NO"\n')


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

    (t / "ipress_pe" / MES).mkdir(parents=True)
    (t / "ipress_pe" / MES / "dados.csv").write_bytes(IPRESS.encode("latin-1"))
    s, todos, out = rodar("ipress_pe", t, (-77.7, -9.7, -77.4, -9.4))
    assert 'v="Victor Ramos Guardia - Huaraz"' in s and "+51 43 424146" in s and "hospital II-2, 24 h" in s, s
    assert 'k="emergency" v="yes"' in s.replace("'", '"') and 'v="24/7"' in s, s
    assert 'v="Puesto de Salud Macashca"' in s and "+51 43 426955" in s, s
    assert "Consultorio" not in s and "Fechado" not in s and "Sem Coord" not in s and "Fulano" not in s, s
    assert "Victor Ramos" in todos and "Macashca" not in todos and "rotulo: IPRESS/SUSALUD" in out, todos

    (t / "asse_uy" / MES).mkdir(parents=True)
    (t / "asse_uy" / MES / "dados.csv").write_text(ASSE, encoding="utf-8")
    s, todos, out = rodar("asse_uy", t, (-55.5, -34.5, -55.0, -34.2))
    assert 'v="Centro Departamental Lavalleja"' in s and "+598 4442 2483" in s and "puerta de emergencia" in s, s
    assert 'v="Policlinica Teste"' in s and "puerta de urgencia" in s and "Salud Mental" not in s, s
    assert "Policlinica Teste" in todos and "rotulo: ASSE (Uruguay)" in out   # porta de urgência = atende urgência
print("teste_saude_oficial ok")
