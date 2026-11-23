"""Pruebas de la orden única de publicación (`publicar.py`, plan «aprender y enseñar», fase 5.5).

    python3 -m pytest scripts/test_publicar.py -q

Arma un ecosistema de juguete en una carpeta temporal (copia del framework, un contenido y un pub con su git) y corre la
orden de verdad, con --aplicar, hasta enlazar la edición: no toca `contenido/` ni `web/` reales ni empuja nada.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

FW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FW / "scripts"))
import publicar  # noqa: E402

CORE = next(p / "core" for p in [FW, *FW.parents] if (p / "core" / "env.py").is_file())
SESIONES = [{"orden": 1, "curso": "c1", "sesion": "s01-uno", "web": "session_01_uno"},
            {"orden": 2, "curso": "c1", "sesion": "s02-dos", "web": "session_02_dos"},
            {"orden": 3, "curso": "c2", "sesion": "s01-otro", "web": "session_03_otro"}]


def test_elegir_sesiones_por_numero_carpeta_curso_y_web():
    assert publicar.elegir(SESIONES, []) == SESIONES
    assert publicar.elegir(SESIONES, ["c1/s02"]) == [SESIONES[1]]
    assert publicar.elegir(SESIONES, ["s02-dos", "session_03_otro"]) == [SESIONES[1], SESIONES[2]]
    with pytest.raises(SystemExit, match="ambigua"):
        publicar.elegir(SESIONES, ["01"])                 # s01 hay en c1 y en c2
    with pytest.raises(SystemExit, match="no está"):
        publicar.elegir(SESIONES, ["s09"])


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout


@pytest.fixture
def juguete(tmp_path):
    (tmp_path / "core").symlink_to(CORE)
    fw = tmp_path / "docencia"
    for x in ("scripts", "config", "templates", "scaffolds"):
        shutil.copytree(FW / x, fw / x, ignore=shutil.ignore_patterns("__pycache__"))
    c = fw / "contenido"
    k = c / "cursos" / "curso-juguete"
    s = k / "03-sesiones" / "s01-uno"
    s.mkdir(parents=True)
    (k / "README.md").write_text("# Curso de juguete\n", encoding="utf-8")
    (k / "curso.yml").write_text(yaml.safe_dump({
        "id": "curso-juguete", "titulo": "Curso de juguete", "estado": "borrador", "tipo": "asignatura",
        "area": ["estadistica-econometria"],
        "unidades": [{"id": 1, "titulo": "Uno", "temas": [{"id": "1.1", "titulo": "Tema", "archivo": None}]}],
    }, allow_unicode=True), encoding="utf-8")
    (s / "sesion.yml").write_text(yaml.safe_dump({"id": "s01-uno", "titulo": "Uno", "tipo": "laboratorio",
                                                  "estado": "borrador", "artefacto": "laboratorio.py"}), encoding="utf-8")
    (s / "guion.md").write_text("# Guion\n", encoding="utf-8")
    (s / "laboratorio.py").write_text("print(1)\n", encoding="utf-8")
    (s / "practica-laboratorio-estudiante.pdf").write_bytes(b"%PDF-1.4 juguete\n")
    (s / "practica-laboratorio.pdf").write_bytes(b"%PDF-1.4 version del docente\n")
    d = c / "dictados" / "2026-ii-juguete"
    d.mkdir(parents=True)
    (d / "dictado.yml").write_text(yaml.safe_dump({
        "id": "2026-ii-juguete", "periodo": "2026-ii", "institucion": "unsch", "titulo": "Juguete", "estado": "activo",
        "cursos": ["curso-juguete"], "web": {"materia": "econometria", "edicion": "2026-2-unsch"},
        "sesiones": [{"orden": 1, "curso": "curso-juguete", "sesion": "s01-uno", "web": "session_01_uno"}]},
        allow_unicode=True), encoding="utf-8")
    (c / ".gitignore").write_text("dictados/*/publicacion/\n", encoding="utf-8")
    git(c, "init", "-q")
    git(c, "add", "-A")
    git(c, "commit", "-qm", "inicial")
    pub = tmp_path / "web" / "_pubs" / "epsilon-y-beta"
    pub.mkdir(parents=True)
    (pub / "_quarto.yml").write_text("project:\n  type: website\n", encoding="utf-8")
    git(pub, "init", "-q")
    git(pub, "add", "-A")
    git(pub, "commit", "-qm", "inicial")
    return tmp_path


def correr(raiz: Path, *args: str) -> subprocess.CompletedProcess:
    entorno = {k: v for k, v in os.environ.items() if not k.endswith("_DIR")} | {"DOCS_ROOT": str(raiz)}
    return subprocess.run([sys.executable, str(raiz / "docencia" / "scripts" / "publicar.py"), *args],
                          capture_output=True, text=True, env=entorno)


def test_simular_no_escribe_nada_y_dice_lo_que_falta(juguete):
    r = correr(juguete, "2026-ii-juguete")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SIMULACIÓN" in r.stdout and "publish-session.sh" in r.stdout and "--simular" in r.stdout
    assert not (juguete / "docencia" / "contenido" / "dictados" / "2026-ii-juguete" / "publicacion").exists()
    assert not (juguete / "web" / "_pubs" / "epsilon-y-beta" / "_ediciones").exists()
    assert "correr la orden con --aplicar" in r.stdout and "empujar, cuando el autor lo decida" in r.stdout


def test_aplicar_congela_enlaza_por_hardlink_etiqueta_y_no_empuja(juguete):
    r = correr(juguete, "2026-ii-juguete", "--aplicar", "--hasta", "enlazar")
    assert r.returncode == 0, r.stdout + r.stderr
    modulo = juguete / "docencia" / "contenido" / "dictados" / "2026-ii-juguete" / "publicacion" / "session_01_uno"
    web = juguete / "web" / "_pubs" / "epsilon-y-beta" / "_ediciones" / "2026-ii-juguete" / "session_01_uno"
    pdf = web / "practice" / "practica-laboratorio.pdf"
    assert pdf.read_bytes() == b"%PDF-1.4 juguete\n"                     # la versión del estudiante, no la del docente
    assert os.path.samefile(pdf, modulo / "practice" / "practica-laboratorio.pdf")
    assert "dictado/2026-ii-juguete/s01-uno" in git(juguete / "docencia" / "contenido", "tag")
    assert "web/_pubs/epsilon-y-beta: " in r.stdout                       # el resumen dice qué cambió
    assert "4. lecciones" in r.stdout.split("Qué falta")[1]               # lo que no hizo, por --hasta
    assert "git push" not in r.stdout.split("Qué falta")[0]
    # otra vez: la sesión congelada se deja y nada se rompe
    r2 = correr(juguete, "2026-ii-juguete", "--aplicar", "--hasta", "enlazar")
    assert r2.returncode == 0 and "ya congelada" in r2.stdout


def test_con_el_estandar_roto_no_escribe(juguete):
    (juguete / "docencia" / "contenido" / "cursos" / "curso-juguete" / "03-sesiones" / "s01-uno" / "guion.md").unlink()
    r = correr(juguete, "2026-ii-juguete", "--aplicar")
    assert r.returncode == 1
    assert "no se escribe nada" in r.stdout
    assert not (juguete / "docencia" / "contenido" / "dictados" / "2026-ii-juguete" / "publicacion").exists()


def test_un_dictado_en_borrador_no_se_publica_sin_borrador(juguete):
    y = juguete / "docencia" / "contenido" / "dictados" / "2026-ii-juguete" / "dictado.yml"
    d = yaml.safe_load(y.read_text(encoding="utf-8")) | {"estado": "borrador", "por_confirmar": ["las fechas"]}
    y.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    r = correr(juguete, "2026-ii-juguete", "--aplicar")
    assert r.returncode == 1 and "por confirmar: las fechas" in r.stdout
    assert correr(juguete, "2026-ii-juguete", "--aplicar", "--borrador", "--hasta", "congelar").returncode == 0
