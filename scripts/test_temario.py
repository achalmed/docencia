"""Pruebas de `temario.py proponer`: el curso.yml en borrador de un curso propio, desde un curso tomado (plan 4.2).

    python3 -m pytest scripts/test_temario.py -q

Un curso tomado de muestra en una carpeta temporal, con sus módulos declarados (sin Calibre): no lee `contenido/`
ni `notas/`, y `--aplicar` escribe solo en la carpeta temporal.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import temario  # noqa: E402

MODULOS = [
    {"id": "m00", "titulo": "Sílabo del curso", "calibre_id": 900},
    {"id": "m01", "titulo": "Repaso de estadística", "calibre_id": 901},
    {"id": "m02", "titulo": "Regresión simple I", "calibre_id": 902},
    {"id": "m03", "titulo": "Regresión simple II", "calibre_id": 903},
    {"id": "s04", "titulo": "Taller de datos", "ruta": "sesiones/s04"},
]
CURSO_TOMADO = {
    "tipo": "curso-tomado", "version": 1, "titulo": "Econometría de muestra", "institucion": "Institución de muestra",
    "modalidad": "presencial", "estado": "en_curso", "modulos": MODULOS,
    "evaluaciones": [{"id": "c01", "titulo": "Cuestionario 1 del curso", "tipo": "cuestionario", "modulo": "m01",
                      "ruta": "cuestionario-1.pdf"}],
    "bases": [{"ruta": "datos/base.csv", "modulo": "m02", "uso": "datos del curso"}],
}


def mods_de_muestra():
    salida = []
    for m in MODULOS:
        salida.append({"id": m["id"], "titulo": m["titulo"], "calibre_id": m.get("calibre_id"), "ruta": m.get("ruta"),
                       "evaluaciones": [{"id": "c01"}] if m["id"] == "m01" else [],
                       "bases": [{"ruta": "datos/base.csv"}] if m["id"] == "m02" else []})
    return salida


def test_la_propuesta_es_estructura_y_fuentes():
    ct = {"id": "muestra", "datos": CURSO_TOMADO}
    t, r = temario.proponer_curso(ct, mods_de_muestra(), "econometria-de-muestra",
                                  {901: {"titulo": "Estadística básica", "autor": "Ana, Pérez"}},
                                  base={"area": ["estadistica-econometria"], "dominio_fuat": "econometria"})
    assert t["estado"] == "borrador" and "temario" not in t            # el temario, sin revisar
    assert [u["titulo"] for u in t["unidades"]] == ["Repaso de estadística", "Regresión simple", "Taller de datos"]
    assert [x["id"] for x in t["unidades"][1]["temas"]] == ["2.1", "2.2"]   # las partes I y II, una unidad
    assert all(x["archivo"] is None for u in t["unidades"] for x in u["temas"])   # sin esqueletos
    assert [b["calibre_id"] for b in t["bibliografia"]] == [901, 902, 903]   # el sílabo y el taller sin obra, fuera
    assert t["bibliografia"][0]["titulo"] == "Estadística básica" and t["bibliografia"][0]["autor"] == "Ana, Pérez"
    assert t["unidades"][0]["temas"][0]["recursos"] == [{"tipo": "lectura", "calibre_id": 901}]
    assert t["area"] == ["estadistica-econometria"] and t["dominio_fuat"] == "econometria"
    assert r["fuera"] == ["m00 Sílabo del curso"] and r["sin_obra"] == ["s04"]
    assert r["evaluaciones"] == 1 and r["bases"] == 1


def test_nada_del_material_del_curso_tomado_pasa():
    ct = {"id": "muestra", "datos": CURSO_TOMADO}
    t, _ = temario.proponer_curso(ct, mods_de_muestra(), "x", area=["estadistica-econometria"])
    texto = yaml.safe_dump(t, allow_unicode=True)
    for ajeno in ("Cuestionario 1", "cuestionario-1.pdf", "base.csv", "sesiones/s04", "Institución de muestra"):
        assert ajeno not in texto
    assert t["datasets"] == [] and "banco_examenes" not in t and "alineamiento" not in t


@pytest.fixture
def entorno(tmp_path):
    notas = tmp_path / "notas"
    carpeta = notas / "40-cursos-y-formacion" / "muestra"
    (carpeta / "sesiones" / "s04").mkdir(parents=True)
    (carpeta / "curso-tomado.yml").write_text(yaml.safe_dump(CURSO_TOMADO, allow_unicode=True), encoding="utf-8")
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    env = dict(os.environ, NOTES_DIR=str(notas), CLASS_DIR=str(vacio), DATAFW_DIR=str(vacio),
               CALIBRE_DB=str(tmp_path / "no-hay" / "metadata.db"))
    env.pop("BIBLIOTECA", None)
    env.pop("QIR_BIBLIOTECA", None)
    return tmp_path, env


def proponer(env, *args):
    return subprocess.run([sys.executable, str(AQUI / "temario.py"), "proponer", "muestra", *args],
                          capture_output=True, text=True, env=env, timeout=120)


def test_sin_aplicar_solo_simula(entorno):
    tmp, env = entorno
    r = proponer(env, "--area", "estadistica-econometria", "--destino", str(tmp / "cursos"))
    assert r.returncode == 0, r.stderr
    assert "SIMULACIÓN" in r.stderr and not (tmp / "cursos").exists()
    t = yaml.safe_load(r.stdout)
    assert t["id"] == "econometria-de-muestra" and len(t["unidades"]) == 3


def test_con_aplicar_escribe_una_carpeta_nueva_que_valida(entorno):
    tmp, env = entorno
    r = proponer(env, "--area", "estadistica-econometria", "--destino", str(tmp / "cursos"), "--aplicar")
    assert r.returncode == 0, r.stderr
    curso = tmp / "cursos" / "econometria-de-muestra"
    assert sorted(p.name for p in curso.iterdir()) == ["README.md", "curso.yml"]   # sin carpetas vacías
    assert yaml.safe_load((curso / "curso.yml").read_text(encoding="utf-8"))["estado"] == "borrador"
    v = subprocess.run(["bash", str(AQUI / "validate.sh"), str(curso)], capture_output=True, text=True, timeout=120)
    assert v.returncode == 0, v.stdout + v.stderr
    # y nunca sobre una que existe
    otra = proponer(env, "--area", "estadistica-econometria", "--destino", str(tmp / "cursos"), "--aplicar")
    assert otra.returncode == 1 and "ya existe" in otra.stderr


def test_sin_area_no_se_escribe(entorno):
    tmp, env = entorno
    r = proponer(env, "--destino", str(tmp / "cursos"), "--aplicar")
    assert r.returncode == 1 and "--area" in r.stderr and not (tmp / "cursos").exists()
    r = proponer(env, "--area", "astrologia", "--destino", str(tmp / "cursos"), "--aplicar")
    assert r.returncode == 1 and "fuera de config/areas.yml" in r.stderr
