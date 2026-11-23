"""Pruebas de la propuesta de lección (`leccion.py`, plan «aprender y enseñar», fase 4.3).

    python3 -m pytest scripts/test_leccion.py -q

Un ecosistema de muestra en una carpeta temporal (curso, banco, apunte, curso tomado y fichas): no lee `contenido/`,
`notas/` ni Calibre. La frontera se prueba con textos centinela que no pueden aparecer en la propuesta.
"""
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leccion as lc  # noqa: E402

AJENO = ("FRASE-DEL-APUNTE", "DEFINICION-DEL-GLOSARIO", "CITA-LITERAL-DE-CAF", "PARAFRASIS-DE-FICHA")


def escribir(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


@pytest.fixture
def eco(tmp_path, monkeypatch):
    curso = tmp_path / "docencia" / "contenido" / "cursos" / "curso-muestra"
    escribir(curso / "curso.yml", yaml.safe_dump({
        "id": "curso-muestra", "alias": ["curso_muestra"], "titulo": "Curso de muestra", "temario": "revisado",
        "unidades": [{"id": 1, "titulo": "Regresión", "temas": [
            {"id": "1.1", "titulo": "Modelo de regresión lineal simple", "archivo": None,
             "recursos": [{"tipo": "simulador", "nombre": "Recta de regresión", "archivo": "simuladores/x.py"}]},
            {"id": "1.2", "titulo": "El estimador de mínimos cuadrados", "archivo": None},
            {"id": "1.3", "titulo": "Un tema sin nada", "archivo": None}]}],
        "datasets": [{"clave": "inei/sumaria.dta", "uso": "s01 (gasto)"}, {"clave": "otra.dta", "uso": "s09"}],
        "alineamiento": {"resultados": [
            {"id": "ra1", "nivel": "relacional", "enunciado": "Interpreta la pendiente."},
            {"id": "ra2", "nivel": "multiestructural", "enunciado": "Calcula el MCO."}]},
    }, allow_unicode=True))
    ses = curso / "03-sesiones" / "s01-muestra"
    escribir(ses / "sesion.yml", yaml.safe_dump({"id": "s01-muestra", "titulo": "Muestra", "tipo": "laboratorio",
                                                "artefacto": "laboratorio.py", "bibliografia": [9884]}))
    escribir(ses / "recuperacion.yml", yaml.safe_dump({"sesion": "s01-muestra", "preguntas": [
        {"id": "s01-p01", "resultado": "ra1", "tema": "1.1", "tipo": "opcion", "enunciado": "¿Qué mide la pendiente?",
         "opciones": ["El cambio medio de y", "El nivel de y"], "respuesta": "El cambio medio de y",
         "errores": [{"opcion": "El nivel de y", "error": "confunde pendiente con intercepto"}]},
        {"id": "s01-p02", "resultado": "ra1", "tema": "1.1", "tipo": "vf", "enunciado": "Puede ser negativa.", "respuesta": True},
        {"id": "s01-p03", "resultado": "ra2", "tema": "1.2", "tipo": "abierta", "enunciado": "¿Por qué cuadrados? --> {{< x >}}",
         "respuesta": "Por la solución cerrada"},
        {"id": "s01-p04", "resultado": "ra2", "tema": "1.1", "tipo": "opcion", "enunciado": "De la IA", "opciones": ["a", "b"],
         "respuesta": "a", "origen": {"autor": "llm", "herramienta": "X", "fecha": "2026-11-23", "verificacion": "pendiente"}},
    ]}, allow_unicode=True))
    notas = tmp_path / "notas" / "40-cursos-y-formacion"
    escribir(notas / "autoestudio" / "apunte-01.md", "\n".join([
        "---", "tipo: apunte", "titulo: Apunte 01", "calibre_id: 501", "---", "", "# Apunte 01", "",
        "## 1. La recta que mejor ajusta", "", "### 1.1 Qué problema resuelve (motivación)", "", "FRASE-DEL-APUNTE uno.", "",
        "### 1.3 Ejemplo(s)", "", "x", "", "## 2. Pendiente e intercepto", "", "**Mini-chequeo (intenta antes de abrir):**", "",
        "## Glosario mínimo del apunte", "", "| Término | Definición breve |", "| --- | --- |",
        "| Pendiente | DEFINICION-DEL-GLOSARIO |", "", "## Conexiones en la bóveda", "",
        "- Curso anfitrión: [1 1 modelo](<../../../docencia/contenido/cursos/curso_muestra>) · "
        "[2 3 otro](<../../../docencia/contenido/cursos/otro-curso>)", ""]))
    escribir(notas / "caf_x" / "curso-tomado.yml", yaml.safe_dump({
        "tipo": "curso-tomado", "version": 1, "titulo": "Econometría I", "institucion": "CAF", "modalidad": "en_linea",
        "estado": "en_curso", "docencia": "curso-muestra",
        "modulos": [{"id": "m01", "titulo": "Principios del modelo de regresión lineal simple", "calibre_id": 601},
                    {"id": "m02", "titulo": "Series de tiempo", "calibre_id": 602},
                    {"id": "m03", "titulo": "Otro tema cualquiera", "calibre_id": 501}]}, allow_unicode=True))
    escribir(notas / "caf_x" / "fuentes" / "fichas" / "caf-p010.md",
             "---\ntipo: ficha_textual\ncalibre_id: 999\npagina: 10\ntema: \"1.1\"\n---\n\n## Origen literal\n«CITA-LITERAL-DE-CAF»\n")
    escribir(tmp_path / "escritura" / "articles" / "a1" / "fuentes" / "fichas" / "autor-p003.md",
             "---\ntipo: ficha_resumen\ncalibre_id: 601\npagina: 3\n---\n\n## Paráfrasis\nPARAFRASIS-DE-FICHA\n")
    escribir(tmp_path / "escritura" / "articles" / "a1" / "fuentes" / "fichas" / "otra.md",
             "---\ntipo: ficha_resumen\ncalibre_id: 7\npagina: 1\n---\n")
    for k, v in {"DOCS_ROOT": tmp_path, "CLASS_DIR": tmp_path / "docencia", "NOTES_DIR": tmp_path / "notas",
                 "WRITING_DIR": tmp_path / "escritura", "CALIBRE_DB": tmp_path / "no-hay.db"}.items():
        monkeypatch.setenv(k, str(v))
    for f in (lc.indice_apuntes, lc.cursos_tomados, lc.indice_fichas):
        f.cache_clear()
    return curso


def test_los_objetivos_son_los_resultados_que_recuperan_las_preguntas_del_tema(eco):
    p = lc.proponer(eco, "1.1")
    assert [r["id"] for r in p["objetivos"]] == ["ra1"]      # s01-p04 (ra2) es de la IA sin verificar: no cuenta
    assert p["candidatos"] == []
    assert p["hay"]


def test_sin_preguntas_del_tema_los_resultados_son_candidatos_y_un_tema_sin_nada_no_propone(eco):
    p = lc.proponer(eco, "1.3")
    assert p["objetivos"] == [] and [r["id"] for r in p["candidatos"]] == ["ra1", "ra2"]
    assert not p["hay"]                                       # los candidatos solos no bastan para rellenar


def test_el_quiz_sale_de_alineamiento_exportar_solo_con_las_del_tema(eco):
    p = lc.proponer(eco, "1.1")
    assert [q["id"] for q in p["quiz"]] == ["s01-p01", "s01-p02"]
    assert p["quiz"][0]["correcta"] == 0 and p["quiz"][0]["retro"] == [None, "confunde pendiente con intercepto"]
    assert p["quiz_origen"].startswith("docencia/scripts/alineamiento.py exportar curso-muestra s01 --formato quiz")
    assert lc.proponer(eco, "1.2")["quiz"] == []              # una abierta no va al quiz: va a ejercicios
    assert [e["id"] for e in lc.proponer(eco, "1.2")["ejercicios"]] == ["s01-p03"]


def test_el_apunte_que_declara_el_tema_da_sus_ideas_y_conceptos_por_alias_del_curso(eco):
    p = lc.proponer(eco, "1.1")
    [a] = p["apuntes"]
    assert a["ideas"] == ["La recta que mejor ajusta", "Pendiente e intercepto"]
    assert a["conceptos"] == ["Pendiente"]
    assert any("Ejemplo" in x for x in a["apoyo"]) and "mini-chequeo" in a["apoyo"]
    assert lc.proponer(eco, "1.2")["apuntes"] == []           # el apunte declara 1.1 y 2.3 (de otro curso)


def test_los_modulos_del_curso_tomado_por_titulo_y_por_la_obra_del_apunte(eco):
    mods = {m["modulo"]: m["por"] for m in lc.proponer(eco, "1.1")["modulos"]}
    assert mods == {"m01": "parecido de título", "m03": "la obra del apunte"}


def test_las_fichas_por_obra_y_las_del_curso_tomado_por_tema(eco):
    rutas = sorted(Path(f["ruta"]).name for f in lc.proponer(eco, "1.1")["fichas"])
    assert rutas == ["autor-p003.md", "caf-p010.md"]          # la de la obra 7 no es del tema


def test_frontera_nada_de_texto_ajeno_ni_del_apunte_en_la_propuesta(eco):
    p = lc.proponer(eco, "1.1")
    todo = lc.markdown(p) + json.dumps(lc.lineas(p), ensure_ascii=False) + json.dumps(p, ensure_ascii=False, default=str)
    for centinela in AJENO:
        assert centinela not in todo
    fuentes = {f["calibre_id"]: f["por"] for f in p["fuentes"]}
    assert set(fuentes) == {501, 601, 9884} and "se cita, no se copia" in fuentes[601]


def test_el_texto_de_la_propuesta_es_seguro_dentro_de_un_comentario(eco):
    texto = "\n".join(lc.lineas(lc.proponer(eco, "1.2"))["Ejercicios"])
    assert "-->" not in texto and "{{<" not in texto


def test_datasets_solo_los_de_las_sesiones_del_tema(eco):
    assert [d["clave"] for d in lc.proponer(eco, "1.1")["datasets"]] == ["inei/sumaria.dta"]
    assert lc.proponer(eco, "1.3")["datasets"] == []


def test_un_tema_que_no_existe(eco):
    with pytest.raises(KeyError):
        lc.proponer(eco, "9.9")
    assert lc.main(["proponer", str(eco), "9.9"]) == 1
    assert lc.main(["proponer", str(eco)]) == 2


def test_muchas_fichas_de_una_obra_se_resumen_por_obra():
    fichas = [{"ruta": f"/d/escritura/r/x/fuentes/fichas/f{i}.md", "tipo": "textual" if i else "fuente", "calibre_id": 10192,
               "pagina": str(10 + i), "tema": "", "verificacion": ""} for i in range(9)]
    fichas.append({"ruta": "/d/notas/c/fuentes/fichas/m.md", "tipo": "textual", "calibre_id": None, "pagina": "", "tema": "1.1",
                   "verificacion": ""})
    prop = {"fuentes": [{"calibre_id": 10192, "titulo": "Perú: evolución de la pobreza", "por": "x"}]}
    grupos = lc._por_obra(fichas)
    assert [g[0] for g in grupos] == [10192, None]
    texto = lc._fichas_de_una_obra(10192, grupos[0][1], prop)
    assert texto.startswith("Calibre 10192 «Perú: evolución de la pobreza»: 9 fichas (textual 8, fuente 1)")
    assert "f3.md" not in texto and "p. 10, 11, 12, 13, 14, 15…" in texto
    assert lc._fichas_de_una_obra(None, grupos[1][1], prop).startswith("del curso tomado, por tema: ")
