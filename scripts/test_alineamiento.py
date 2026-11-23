"""Pruebas del ítem del banco de recuperación (estándar §10.2) y de sus exportaciones.

    python3 -m pytest scripts/test_alineamiento.py -q

Un curso de muestra en una carpeta temporal: no lee `contenido/`.
"""
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alineamiento as al  # noqa: E402

BANCO = {
    "sesion": "s01-muestra",
    "fuente": "Roediger y Karpicke (2006)",
    "preguntas": [
        {"id": "s01-p01", "resultado": "ra1", "tipo": "opcion", "enunciado": "¿Qué aumenta más el error estándar?",
         "opciones": ["La estratificación", "Los conglomerados", "El tamaño"], "respuesta": "Los conglomerados",
         "explicacion": "Los hogares de un conglomerado se parecen", "bloom": "comprender", "dificultad": "media",
         "tema": "1-1", "cita": {"calibre_id": 11219, "pagina": "249"},
         "errores": [{"opcion": "La estratificación", "error": "cree que estratificar siempre empeora la precisión"}]},
        {"id": "s01-p02", "resultado": "ra1", "tipo": "vf", "enunciado": "El efecto de diseño puede ser menor que 1.",
         "respuesta": True, "bloom": "recordar"},
        {"id": "s01-p03", "resultado": "ra1", "tipo": "numerica", "enunciado": "¿Cuánto vale 0,519² / 0,243²?",
         "respuesta": "≈ 4,6 (el cociente de varianzas)", "valor": 4.56, "tolerancia": 0.1, "puntos": 2},
        {"id": "s01-p04", "resultado": "ra1", "tipo": "abierta", "enunciado": "¿Por qué se agrupan los errores?",
         "respuesta": "Por el diseño por conglomerados", "errores": [{"error": "confunde agrupar con ponderar"}]},
        {"id": "s01-p05", "resultado": "ra1", "tipo": "opcion", "enunciado": "Propuesta de la IA sin revisar",
         "opciones": ["a", "b"], "respuesta": "a",
         "origen": {"autor": "llm", "herramienta": "Gemini Notebook", "fecha": "2026-11-23", "verificacion": "pendiente"}},
    ],
}


@pytest.fixture
def curso(tmp_path):
    c = tmp_path / "curso-muestra"
    s = c / "03-sesiones" / "s01-muestra"
    s.mkdir(parents=True)
    (c / "curso.yml").write_text(yaml.safe_dump({
        "id": "curso-muestra", "titulo": "Curso de muestra",
        "unidades": [{"id": "u1", "titulo": "Uno", "temas": [{"id": "1-1", "titulo": "Diseño", "archivo": None}]}],
    }, allow_unicode=True), encoding="utf-8")
    (s / "sesion.yml").write_text(yaml.safe_dump({"id": "s01-muestra", "titulo": "Muestra",
                                                  "resultados_aprendizaje": ["ra1"]}), encoding="utf-8")
    (s / "recuperacion.yml").write_text(yaml.safe_dump(BANCO, allow_unicode=True), encoding="utf-8")
    return c


def informe(curso):
    inf = al.Informe(curso.name)
    al.verificar_sesiones(curso, inf, {"ra1"})
    return inf


def test_el_banco_con_los_campos_nuevos_es_valido_y_lo_de_la_ia_sin_verificar_es_aviso(curso):
    inf = informe(curso)
    assert inf.errores == []
    assert len(inf.avisos) == 1 and "s01-p05" in inf.avisos[0] and "sin verificar" in inf.avisos[0]


@pytest.mark.parametrize("cambio, mensaje", [
    ({"tipo": "vf", "respuesta": "verdadero", "opciones": None}, "true o false"),
    ({"bloom": "memorizar"}, "bloom"),
    ({"dificultad": "alta"}, "dificultad"),
    ({"tema": "9-9"}, "temario"),
    ({"cita": {"calibre_id": "11219"}}, "calibre_id"),
    ({"errores": [{"opcion": "Los conglomerados", "error": "x"}]}, "no es un distractor"),
    ({"errores": [{"opcion": "Otra", "error": "x"}]}, "que no está"),
    ({"errores": [{"opcion": "La estratificación"}]}, "su `error`"),
    ({"valor": 3}, "`valor`"),
    ({"puntos": 0}, "`puntos`"),
    ({"origen": {"autor": "llm"}}, "herramienta"),
    ({"origen": {"autor": "máquina"}}, "origen.autor"),
])
def test_cada_campo_mal_puesto_es_error_con_su_fuente(curso, cambio, mensaje):
    p = dict(BANCO["preguntas"][0]) | cambio
    p = {k: v for k, v in p.items() if v is not None}
    errores, _ = al.problemas_item(p, {"1-1"})
    assert any(mensaje in m for m, _ in errores), errores
    assert all(f in al.FUENTE for _, f in errores)


def test_un_banco_viejo_sigue_valiendo():
    viejo = {"id": "x", "resultado": "ra1", "tipo": "numerica", "enunciado": "¿?", "respuesta": "4,5 (cociente)"}
    assert al.problemas_item(viejo, None) == ([], [])
    assert al.item_cerrado(viejo) is None   # sin `valor`, no se corrige sola


def test_la_clave_comun_del_aula_y_la_api():
    p1, p2, p3, p4, _ = BANCO["preguntas"]
    assert al.item_cerrado(p1)["clave"] == 1
    assert al.item_cerrado(p2)["clave"] is True
    assert al.item_cerrado(p3)["clave"] == 4.56 and al.item_cerrado(p3)["tolerancia"] == 0.1
    assert al.item_cerrado(p4) is None


def test_el_quiz_del_aula_con_la_retroalimentacion_por_distractor(curso):
    q = al.quiz_aula(al.items_para_exportar(curso, []))
    assert [x["id"] for x in q] == ["s01-p01", "s01-p02", "s01-p03"]   # sin la abierta ni lo de la IA sin verificar
    assert q[0]["correcta"] == 1 and q[0]["retro"] == ["cree que estratificar siempre empeora la precisión", None, None]
    assert q[1] == {"id": "s01-p02", "tipo": "vf", "enunciado": BANCO["preguntas"][1]["enunciado"], "respuesta": True}
    assert q[2]["respuesta"] == 4.56 and q[2]["tolerancia"] == 0.1 and q[2]["explicacion"].startswith("≈ 4,6")


def test_el_examen_de_la_api_cumple_su_esquema(curso):
    cuerpo = al.examen_api(curso, al.items_para_exportar(curso, []), "Curso de muestra · s01")
    assert [p["tipo"] for p in cuerpo["preguntas"]] == ["opcion", "vf", "numerica"]
    assert cuerpo["preguntas"][2]["puntos"] == 2.0 and cuerpo["publicado"] is False and cuerpo["revelar_claves"] is False
    api = Path(al.FRAMEWORK).parent / "web" / "_aula" / "api"
    if not (api / "aula" / "esquemas.py").is_file():
        pytest.skip("sin web/_aula/api al lado")
    pydantic = pytest.importorskip("pydantic")
    del pydantic
    sys.path.insert(0, str(api))
    try:
        from aula.esquemas import ExamenNuevo
    except ImportError as ex:   # la API necesita sus dependencias (su entorno)
        pytest.skip(f"la API no se importa aquí: {ex}")
    ExamenNuevo.model_validate(json.loads(json.dumps(cuerpo)))


def test_el_examen_academic_exam_con_y_sin_claves(curso):
    items = al.items_para_exportar(curso, [])
    docente = al.examen_tex(curso, items, "Banco", claves=True)
    estudiante = al.examen_tex(curso, items, "Banco", claves=False)
    assert docente.startswith(r"\documentclass[claves]{academic-exam}")
    assert estudiante.startswith(r"\documentclass{academic-exam}")
    assert r"\opcion \correcta{Los conglomerados}" in docente
    assert r"\vf[V]{El efecto de diseño puede ser menor que 1.}" in docente
    assert r"\begin{pregunta}[2][Numérica · s01]" in docente
    assert "error común en «La estratificación»" in docente and "error común: confunde agrupar" in docente
    assert "Propuesta de la IA" not in docente


def test_lo_de_la_ia_sin_verificar_no_llega_al_mazo_ni_al_cuestionario(curso):
    assert "s01-p05" not in {t["id"].split(":")[1] for t in al.tarjetas(curso, [])}
    s = al.sesiones(curso)[0]
    assert "s01-p05" not in {p["id"] for _, p in al.cuestionario(curso, s, False, 2026)}
    assert any(t["respuesta"] == "Verdadero" for t in al.tarjetas(curso, []))


def test_tex_escapa_cada_caracter_una_sola_vez():
    # La barra invertida no debe volver a escaparse en sus llaves.
    assert al.tex("a\\b") == r"a\textbackslash{}b"
    assert al.tex("50 % & {x}_1 ~ 2^3 $ #") == r"50 \% \& \{x\}\_1 \textasciitilde{} 2\^{}3 \$ \#"
    assert al.tex("4,55") == "4,55"
    assert al.tex(None) == ""
