"""scripts/test_ayuda_ia.py — la ayuda de la IA por parte en los documentos de docencia (LaTeX Studio, contrato §10; plan
«aprender y enseñar», fase 4.4).

Corre las órdenes que declara la sección `ayuda:` de config/latex-studio.yml tal como las corre LaTeX Studio (las rutas
que empiezan con «.» relativas al esquema, los huecos llenos, la carpeta del documento como `{proyecto}`), sobre una
sesión de prueba en un temporal (nunca el contenido real): el deck lleva el perfil de láminas con el registro y el guion
de la sesión de contexto; la consigna, el diseño de sesión; la hoja Cornell, el perfil de apuntes; una evaluación no
lleva ayuda y dice por qué. Lo pegado se comprueba con la regla común: la lámina con su imagen se conserva y nada se
escribe. Necesita los repos hermanos (biblioteca-studio, prompts, escritura y core): sin ellos, se salta.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

FW = Path(__file__).resolve().parents[1]
ESQUEMA = FW / "config" / "latex-studio.yml"
CUADRO = FW / "config" / "ayuda-ia.yml"
HERMANOS = [FW.parent / r for r in ("biblioteca-studio", "prompts", "escritura", "core")]

DECK = r"""%!TEX program = lualatex
\documentclass[aspectratio=169]{beamer}
\title{Replicar una cifra oficial}
\begin{document}
\begin{frame}\titlepage\end{frame}

\section{Activación}
\begin{frame}{¿Cuánta pobreza hubo en 2024?}
Una pregunta para empezar.
\end{frame}

\section{Desarrollo}\label{sec:desarrollo}
\begin{frame}{El dato}
\includegraphics[width=.8\linewidth]{pobreza}

\pause
Fuente: INEI.
\end{frame}

\begin{frame}{El diseño muestral}
Estratos y conglomerados.
\end{frame}
\end{document}
"""

CONSIGNA = r"""\documentclass{academic-report}
\tipodocumento{Consigna}
\titulodocumento{Práctica de replicación}
\begin{document}
\encabezado
\section*{Qué se pide}
Reproduce una cifra.
\section*{Cómo se califica}
\input{../../01-diseno/rubricas/replicacion.tex}
\end{document}
"""


def _hay_hermanos() -> bool:
    return all(h.is_dir() for h in HERMANOS)


pytestmark = pytest.mark.skipif(not _hay_hermanos(), reason="sin los repos hermanos (biblioteca-studio, prompts, escritura, core)")


def _ayuda() -> dict:
    return yaml.safe_load(ESQUEMA.read_text(encoding="utf-8"))["ayuda"]


def _orden(clave: str, carpeta: Path, **huecos) -> list[str]:
    """La orden del marco como la arma LaTeX Studio (latex_app/datos.py: `_resolver` y `con`)."""
    salida = []
    for a in _ayuda()[clave]:
        a = str(a).replace("{proyecto}", str(carpeta))
        a = str((ESQUEMA.parent / a).resolve()) if a.startswith(".") else a
        salida.append(a.format(**huecos) if "{" in a else a)
    return salida


def _correr(argv: list[str], carpeta: Path) -> dict:
    env = dict(os.environ, WRITING_DIR=str(FW.parent / "escritura"), PROMPTS_DIR=str(FW.parent / "prompts"))
    r = subprocess.run(argv, capture_output=True, text=True, timeout=120, cwd=str(carpeta), env=env)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.fixture()
def sesion(tmp_path):
    s = tmp_path / "cursos" / "econometria-i" / "03-sesiones" / "s03-replicacion"
    s.mkdir(parents=True)
    (s / "sesion.yml").write_text("id: s03-replicacion\ntitulo: \"Replicación de una cifra oficial\"\ntipo: clase\n"
                                  "duracion_min: 90\nresultados_aprendizaje: [\"RA2: reproducir una cifra publicada\"]\n",
                                  encoding="utf-8")
    (s / "guion.md").write_text("# Guion\n\n## Activación\n\nUna pregunta: ¿cuánta pobreza hubo?\n", encoding="utf-8")
    (s / "deck.tex").write_text(DECK, encoding="utf-8")
    (s / "consigna.tex").write_text(CONSIGNA, encoding="utf-8")
    (s / "cornell.tex").write_text("\\documentclass{academic-report}\n\\tipodocumento{Hoja Cornell}\n\\begin{document}\n"
                                   "\\section*{Cómo se usa}\nTexto.\n\\end{document}\n", encoding="utf-8")
    (s / "practica.tex").write_text("\\documentclass{academic-exam}\n\\begin{document}\n\\section{Uno}\nP.\n\\end{document}\n",
                                    encoding="utf-8")
    return s


def test_la_seccion_ayuda_y_su_cuadro():
    a = _ayuda()
    assert {"prompt", "pegar", "revisar_prompt"} <= set(a) and "marcador" not in a
    assert "--cuadro" in a["prompt"] and "--cuadro" in a["pegar"]
    cuadro = yaml.safe_load(CUADRO.read_text(encoding="utf-8"))
    assert cuadro["partes"] == "seccion"
    for r in cuadro["documentos"]:
        assert bool(r.get("prompt")) != bool(r.get("sin_ayuda")), r["nombre"]
        if r.get("prompt"):
            assert (FW.parent / "prompts" / r["prompt"]).is_file(), r["prompt"]


def test_el_deck_lleva_el_perfil_de_laminas_con_la_sesion_de_contexto(sesion):
    p = _correr(_orden("prompt", sesion, archivo="deck.tex"), sesion)
    assert not p.get("error"), p
    assert p["fuente"]["ruta"] == "14 estudio/prompt_30_perfil_diapositivas_de_clase.md"
    assert [c["clave"] for c in p["componentes"]] == ["activacion", "desarrollo"]
    assert p["componente"] == "activacion" and p["documento"] == "deck de clase"
    assert "RA2: reproducir una cifra publicada" in p["prompt"] and "¿cuánta pobreza hubo?" in p["prompt"]
    assert "\\note{" in p["prompt"] and "no se devuelven" in p["prompt"]


def test_cada_documento_con_su_prompt(sesion):
    consigna = _correr(_orden("prompt", sesion, archivo="consigna.tex"), sesion)
    assert consigna["fuente"]["ruta"] == "05 docencia/prompt_02_diseno_de_sesion.md"
    assert [c["clave"] for c in consigna["componentes"]] == ["que-se-pide", "como-se-califica"]
    cornell = _correr(_orden("prompt", sesion, archivo="cornell.tex"), sesion)
    assert cornell["fuente"]["ruta"] == "14 estudio/prompt_31_perfil_apuntes_y_sesion_de_clase.md"
    examen = _correr(_orden("prompt", sesion, archivo="practica.tex"), sesion)
    assert "no lleva ayuda" in examen["error"] and "recuperacion.yml" in examen["error"]
    suelto = sesion.parent / "otro.tex"
    suelto.write_text("\\documentclass{academic-report}\n\\begin{document}\n\\section{A}\nx\n\\end{document}\n", encoding="utf-8")
    sin = _correr(_orden("prompt", sesion.parent, archivo="otro.tex"), sesion.parent)
    assert "no tiene prompt en el cuadro" in sin["error"]


def test_lo_pegado_se_comprueba_y_conserva_la_lamina_con_imagen(sesion, tmp_path):
    pegado, editor = tmp_path / "pegado.txt", tmp_path / "editor.tex"
    pegado.write_text("```latex\n% componente: desarrollo\n\\begin{frame}{El diseño muestral pesa}\nEstratos y conglomerados "
                      "cambian el error estándar.\n\\note{Mostrar la fórmula.}\n\\end{frame}\n```", encoding="utf-8")
    editor.write_text(DECK, encoding="utf-8")
    r = _correr(_orden("pegar", sesion, archivo="deck.tex", pegado=str(pegado), tex=str(editor)) + ["--componente", "desarrollo"], sesion)
    assert r["ok"], r["errores"]
    assert "\\includegraphics" in r["despues"] and "El diseño muestral pesa" in r["despues"]
    assert "\\label{sec:desarrollo}" not in r["antes"], "la línea de la sección no se toca"
    assert "\\end{document}" not in r["antes"]
    nuevo = DECK.replace(r["antes"], r["despues"])
    assert "\\section{Desarrollo}\\label{sec:desarrollo}" in nuevo and nuevo.rstrip().endswith("\\end{document}")
    assert (sesion / "deck.tex").read_text(encoding="utf-8") == DECK, "pegar no escribe"
    malo = tmp_path / "malo.txt"
    malo.write_text("```latex\n\\section{Otra}\n\\begin{frame}{X}\\includegraphics{a}\\end{frame}\n```", encoding="utf-8")
    m = _correr(_orden("pegar", sesion, archivo="deck.tex", pegado=str(malo), tex=str(editor)), sesion)
    assert not m["ok"] and any("figuras y tablas" in e for e in m["errores"])


def test_antes_de_copiar_se_revisan_los_datos_de_estudiantes(sesion, tmp_path):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Notas del docente: Juana Quispe, DNI 45678912, sacó 08 en la práctica.", encoding="utf-8")
    r = _correr(_orden("revisar_prompt", sesion, prompt=str(prompt)), sesion)
    assert r["sensible"] and r["nivel"] == "alto"
