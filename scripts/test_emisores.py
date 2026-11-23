"""Pruebas de los emisores del esquema de docencia: los prompts de `prompts/05 docencia` (plan «aprender y enseñar», 4.1).

    python3 -m pytest scripts/test_emisores.py -q

Cada prompt trae en «7 Formato de salida» lo que emite, con marcadores `<…>` donde la IA completa. La prueba extrae
esos bloques, pone en cada marcador un valor de ejemplo válido (el mismo marcador, el mismo valor; de `<a|b>`, la primera
opción) y los valida con este validador (`alineamiento.py`): la forma del `alineamiento:` de `curso.yml` (01), la sesión,
su banco y su guion (02) y el ítem del banco (03). Si un prompt o el esquema cambian y dejan de cuadrar, falla.

Lee los prompts de PROMPTS_DIR (core/env); sin ellos, se salta. Las sesiones de muestra van a una carpeta temporal.
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alineamiento as al  # noqa: E402

FRAMEWORK = Path(__file__).resolve().parents[1]
# Los valores de ejemplo que el YAML necesita tal cual (sin comillas): números, ids de sesión y fechas.
CRUDOS = {"n": "1", "sNN-slug": "s01-ejemplo", "sNN": "s01", "AAAA-MM-DD": "2026-11-24"}
POR_CLAVE = {"peso": "100"}   # `peso: <n>`: la única sumativa del ejemplo pesa 100
# Las claves del instrumento del 03 que no van al banco (el prompt lo dice en su comentario).
DEL_INSTRUMENTO = {"tiempo_estimado_min", "fuente_del_dato", "reutilizable"}
RE_MARCA = re.compile(r"<([^<>\n]+)>")
AVISO_IA = "propuesto por la IA y sin verificar"


def carpeta_prompts() -> Path | None:
    raiz = os.environ.get("PROMPTS_DIR") or getattr(getattr(al, "env", None), "PROMPTS_DIR", None)
    carpeta = Path(raiz) / "05 docencia" if raiz else None
    return carpeta if carpeta and carpeta.is_dir() else None


def prompt(nombre: str) -> str:
    carpeta = carpeta_prompts()
    if carpeta is None:
        pytest.skip("sin prompts/05 docencia (PROMPTS_DIR)")
    return (carpeta / f"{nombre}.md").read_text(encoding="utf-8")


def ejemplo(texto: str) -> str:
    """El texto con cada marcador `<…>` cambiado por un valor de ejemplo válido."""
    def poner(m):
        marca = m.group(1).strip()
        clave = re.search(r"(\w+):\s*$", texto[:m.start()])
        if marca == "n" and clave and clave.group(1) in POR_CLAVE:
            return POR_CLAVE[clave.group(1)]
        if marca in CRUDOS:
            return CRUDOS[marca]
        if "|" in marca:
            return marca.split("|")[0].strip()
        return json.dumps(f"Ejemplo: {marca}", ensure_ascii=False)
    return RE_MARCA.sub(poner, texto)


def bloques(texto: str) -> list[tuple[str, str]]:
    """(lenguaje, contenido con los marcadores ya cambiados) de cada bloque de «7 Formato de salida»."""
    seccion = texto.split("## 7 Formato de salida", 1)[1].split("\n## 8 ", 1)[0]
    return [(lang, ejemplo(cuerpo)) for lang, cuerpo in re.findall(r"^```(\w+)\n(.*?)^```", seccion, flags=re.S | re.M)]


def yamls(texto: str) -> list[dict]:
    return [yaml.safe_load(c) for lang, c in bloques(texto) if lang == "yaml"]


def el_que_tiene(docs: list[dict], clave: str) -> dict:
    hallados = [d for d in docs if isinstance(d, dict) and clave in d]
    assert len(hallados) == 1, f"«7 Formato de salida» debe traer un bloque YAML con `{clave}` (hay {len(hallados)})"
    return hallados[0]


def distractores_sin_error(p: dict) -> set[str]:
    if p.get("tipo") != "opcion":
        return set()
    con_error = {str(e.get("opcion")) for e in p.get("errores") or [] if "opcion" in e}
    return {str(o) for o in p.get("opciones") or [] if str(o) != str(p.get("respuesta"))} - con_error


def claves_del_scaffold() -> set[str]:
    texto = re.sub(r"\{\{\w+\}\}", "x", (FRAMEWORK / "scaffolds" / "sesion" / "sesion.yml").read_text(encoding="utf-8"))
    return set(yaml.safe_load(texto))


# ---------------------------------------------------------------------------------------------------- 01

def test_el_prompt_01_emite_el_alineamiento_de_curso_yml():
    docs = yamls(prompt("prompt_01_diseno_de_curso"))
    bloque = el_que_tiene(docs, "alineamiento")
    assert set(bloque) == {"alineamiento", "politica_ia"}, "el bloque para curso.yml trae solo esas dos claves"
    errores, avisos = al.forma_alineamiento(bloque)
    assert errores == [] and avisos == [], (errores, avisos)
    # el diseño de trabajo habla de los mismos resultados
    ids = {r["id"] for r in bloque["alineamiento"]["resultados"]}
    diseno = el_que_tiene(docs, "objetivos_generales")
    assert {o["resultado"] for o in diseno["objetivos_generales"]} <= ids
    assert {o["deriva_de"] for u in diseno["unidades"] for o in u["objetivos"]} <= ids


# ---------------------------------------------------------------------------------------------------- 02

@pytest.fixture
def sesion_del_02(tmp_path):
    """El curso de muestra con la sesión que emite el 02: sesion.yml, recuperacion.yml y guion.md."""
    texto = prompt("prompt_02_diseno_de_sesion")
    docs = yamls(texto)
    sy, banco = el_que_tiene(docs, "artefacto"), el_que_tiene(docs, "preguntas")
    guiones = [c for lang, c in bloques(texto) if lang == "markdown"]
    assert len(guiones) == 1, "el 02 trae las secciones del guion en un bloque markdown"
    curso = tmp_path / "curso-muestra"
    s = curso / "03-sesiones" / sy["id"]
    s.mkdir(parents=True)
    temas = [{"id": p["tema"], "titulo": "Tema", "archivo": None} for p in banco["preguntas"] if "tema" in p]
    (curso / "curso.yml").write_text(yaml.safe_dump({"id": curso.name, "titulo": "Muestra", "unidades": [
        {"id": 1, "titulo": "Uno", "temas": temas}]}, allow_unicode=True), encoding="utf-8")
    (s / "sesion.yml").write_text(yaml.safe_dump(sy, allow_unicode=True), encoding="utf-8")
    (s / "recuperacion.yml").write_text(yaml.safe_dump(banco, allow_unicode=True), encoding="utf-8")
    (s / "guion.md").write_text("# Guion\n\n" + guiones[0], encoding="utf-8")
    return curso, sy, banco


def test_el_prompt_02_emite_una_sesion_que_valida(sesion_del_02):
    curso, sy, banco = sesion_del_02
    inf = al.Informe(curso.name)
    al.verificar_sesiones(curso, inf, set(sy["resultados_aprendizaje"]))
    assert inf.errores == [], inf.errores
    assert all(AVISO_IA in a for a in inf.avisos), inf.avisos   # lo único: lo que propuso la IA, sin verificar
    assert len(inf.avisos) == len(banco["preguntas"])


def test_el_sesion_yml_del_02_tiene_las_claves_del_scaffold(sesion_del_02):
    _, sy, banco = sesion_del_02
    assert set(sy) == claves_del_scaffold() | {"dinamica"}
    assert sy["dinamica"] in al.DINAMICAS and banco["sesion"] == sy["id"]


def test_los_errores_anticipados_del_02_son_los_distractores(sesion_del_02):
    _, _, banco = sesion_del_02
    assert {p["tipo"] for p in banco["preguntas"]} >= {"opcion", "numerica"}
    for p in banco["preguntas"]:
        assert not distractores_sin_error(p), p["id"]
        assert p.get("errores"), f"{p['id']}: sin su error anticipado"


def test_el_banco_del_02_verificado_llega_al_aula_con_su_retroalimentacion(sesion_del_02):
    curso, sy, banco = sesion_del_02
    for p in banco["preguntas"]:
        p["origen"]["verificacion"] = "verificada"   # lo que hace el docente al revisarlo
    (curso / "03-sesiones" / sy["id"] / "recuperacion.yml").write_text(yaml.safe_dump(banco, allow_unicode=True),
                                                                        encoding="utf-8")
    quiz = al.quiz_aula(al.items_para_exportar(curso, []))
    assert [q["tipo"] for q in quiz] == ["opcion", "numerica"]   # la abierta no se corrige sola
    assert quiz[0]["retro"][0] is None and all(quiz[0]["retro"][1:])   # la correcta sin retro; cada distractor, la suya


# ---------------------------------------------------------------------------------------------------- 03

def items_del_03(texto: str | None = None) -> list[dict]:
    return el_que_tiene(yamls(texto or prompt("prompt_03_evaluacion_y_rubrica")), "items")["items"]


def test_el_prompt_03_emite_items_del_banco():
    items = items_del_03()
    assert {p["tipo"] for p in items} >= {"opcion", "numerica", "abierta"}
    for p in items:
        assert set(p) & DEL_INSTRUMENTO, f"{p['id']}: el ítem del instrumento lleva su tiempo y si es reutilizable"
        banco = {k: v for k, v in p.items() if k not in DEL_INSTRUMENTO}
        errores, avisos = al.problemas_item(banco, None)
        assert errores == [], (p["id"], errores)
        assert [m for m, _ in avisos if AVISO_IA not in m] == [], (p["id"], avisos)
        assert not distractores_sin_error(p), p["id"]


def test_la_prueba_falla_si_el_prompt_se_sale_del_esquema():
    texto = prompt("prompt_03_evaluacion_y_rubrica")
    for cambio, mensaje in ((("tipo: opcion", "tipo: eleccion"), "tipo «eleccion»"),
                            (("    bloom: aplicar\n", "    bloom: memorizar\n"), "bloom «memorizar»"),
                            (("    tolerancia: <n>\n", "    tolerancia: <n>\n    clave_nueva: <n>\n"), "clave_nueva")):
        items = items_del_03(texto.replace(*cambio))
        mensajes = [m for p in items for par in al.problemas_item({k: v for k, v in p.items()
                                                                    if k not in DEL_INSTRUMENTO}, None) for m, _ in par]
        assert any(mensaje in m for m in mensajes), (cambio, mensajes)


def test_un_mismo_marcador_da_el_mismo_valor():
    assert ejemplo("a: <x>\nb: <x>\nc: <y>") == 'a: "Ejemplo: x"\nb: "Ejemplo: x"\nc: "Ejemplo: y"'
    assert ejemplo("peso: <n>, puntos: <n>, tipo: <opcion|vf>, id: <sNN>-p01") == "peso: 100, puntos: 1, tipo: opcion, id: s01-p01"


# Las formas que dio una IA sin contexto con 05/03 1.4.0 (prueba de la fase 6, 2026-11-24, sobre econometria-i): el
# contenido salió bien, pero cuatro formas no cuadraban con el ítem. El validador las rechaza y la versión corregida pasa.
OPCIONES = ["Aumenta el error estándar", "No cambia nada en la estimación puntual ni en su error estándar",
            "Lo reduce siempre"]
MAL_Y_BIEN = [
    ("la `opcion` del error, abreviada",
     {"id": "f6-p1", "resultado": "ra1", "tipo": "opcion", "enunciado": "¿Qué hace el diseño por conglomerados?",
      "opciones": OPCIONES, "respuesta": OPCIONES[0], "errores": [{"opcion": "No cambia nada...", "error": "ignora el diseño"}]},
     {"errores": [{"opcion": OPCIONES[1], "error": "ignora el diseño"}]}, "que no está"),
    ("`opcion` en una de verdadero o falso",
     {"id": "f6-p2", "resultado": "ra2", "tipo": "vf", "enunciado": "Un valor p de 0,04 prueba la hipótesis.",
      "respuesta": False, "errores": [{"opcion": "false", "error": "lee el valor p como probabilidad de la hipótesis"}]},
     {"errores": [{"error": "lee el valor p como probabilidad de la hipótesis"}]}, "solo va en una pregunta de opción"),
    ("`opcion` en una numérica",
     {"id": "f6-p3", "resultado": "ra4", "tipo": "numerica", "enunciado": "¿Cuál es el CV en %?", "respuesta": "20 %",
      "valor": 20, "tolerancia": 0.5, "errores": [{"opcion": "40", "error": "duplica el error estándar"}]},
     {"errores": [{"error": "responde 40: duplica el error estándar"}]}, "solo va en una pregunta de opción"),
    ("`cita` con el número de Calibre «pendiente»",
     {"id": "f6-p4", "resultado": "ra4", "tipo": "vf", "enunciado": "Un CV de 30 % es publicable.", "respuesta": True,
      "cita": {"calibre_id": "pendiente", "pagina": "pendiente"}},
     {"cita": None}, "calibre_id"),
]


@pytest.mark.parametrize("caso, mal, arreglo, mensaje", MAL_Y_BIEN, ids=[c[0] for c in MAL_Y_BIEN])
def test_las_formas_que_dio_la_ia_en_la_fase_6_se_rechazan_y_su_arreglo_pasa(caso, mal, arreglo, mensaje):
    errores, _ = al.problemas_item(mal, None)
    assert any(mensaje in m for m, _ in errores), (caso, errores)
    bien = {k: v for k, v in (mal | arreglo).items() if v is not None}
    assert al.problemas_item(bien, None) == ([], []), caso
    assert al.item_cerrado(bien) is not None   # vf y numérica con `valor` (la forma que sí salió bien) se corrigen solas


def test_el_prompt_03_dice_las_cuatro_formas():
    texto = prompt("prompt_03_evaluacion_y_rubrica")
    for frase in ("texto completo de esa opción", "`respuesta: true` o `false`", "sin `opcion`", "omite `cita`"):
        assert frase in texto, frase
