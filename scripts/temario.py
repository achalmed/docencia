#!/usr/bin/env python3
"""scripts/temario.py — el currículo de cada curso vive UNA sola vez en `curso.yml` (F5.1; M5 2026-09-15); desde ahí se generan todas las vistas.

Registro del curso (NORMATIVA_ARCHIVOS §7): `contenido/cursos/<slug>/curso.yml` con núcleo `id · titulo · estado · tipo` (sucesor de temario.yml, M4).

Uso (desde cualquier sitio; opera sobre todas las áreas o sobre los cursos indicados):
  temario.py migrar   [--aplicar] [CURSO_DIR ...]   README/02-contenido → curso.yml (unidades y temas) en cursos heredados sin registro
  temario.py generar  [--aplicar] [--que readme,esqueleto,skill,resumen] [CURSO_DIR ...]
  temario.py verificar [CURSO_DIR ...]              exit 1 si el README de algún curso no coincide con su temario
  temario.py proponer CURSO_TOMADO [--slug S] [--tipo T] [--area a,b] [--destino DIR] [--aplicar]
                                                    el curso.yml en borrador de un curso propio, desde un curso tomado

`proponer` (plan «aprender y enseñar», 4.2): desde un `curso-tomado.yml` (notas/40-cursos-y-formacion/<id>/, contrato
core/py-common/curso_tomado.py) propone unidades y temas desde sus módulos (los que terminan en I, II… van juntos en una
unidad; el sílabo no es un tema) y la `bibliografia` por `calibre_id` de sus obras, con `estado: borrador` y el temario
sin revisar. Solo propone estructura y fuentes: no copia lecturas, cuestionarios ni bases del curso tomado, que son
material ajeno (estándar §10.2). `area`, `materia_web` y `dominio_fuat` salen de `--area` o del curso propio que el
curso tomado declara en `docencia:`. Sin --aplicar imprime el curso.yml; con --aplicar lo escribe, con su README, en
una carpeta nueva (`--destino`, por omisión contenido/cursos) y nunca sobre una que existe.

Vistas generadas (`generar`):
  readme     README.md del curso (formato canónico del estándar; lleva frontmatter y marca GENERADO, D06);
             un curso en `borrador` sin `unidades` también lo recibe, con «Qué falta» (DOC4, 2026-09-20)
  esqueleto  RETIRADO en M5: la nota se escribe cuando existe (archivo: null hasta entonces, §7)
  web        RETIRADA (2026-11-23): web/cursos/<materia> se retiró en la fase 7 de la plataforma educativa, con 301 al
             pub de cada curso (web/scripts/redirecciones-cursos.py); el curso vive en su pub (web/scripts/cursos.py).
             `--que web` ya no escribe: lo avisa.
  skill      prompts/skills/learning/2 domains/_temarios/<dominio>.md + puntero en el dominio
  resumen    tareas/temarios-cursos.md — checklist por curso/unidad/tema (tipo: checklist; lleva marca GENERADO)

Sin --aplicar todo es simulación: se imprime qué cambiaría y no se escribe nada.
Dependencias: python3 ≥ 3.9, pyyaml.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import unicodedata
from pathlib import Path

import yaml

_d = Path(__file__).resolve()
while _d != _d.parent and not (_d / "core" / "env.py").is_file():   # core/env.py: la raíz y las carpetas por nombre
    _d = _d.parent
sys.path.insert(0, str(_d / "core"))
import env  # noqa: E402
sys.path.insert(0, str(Path(env.__file__).resolve().parent / "py-common"))
import pubs as registro_pubs  # noqa: E402  (los blogs, por _pubs/pubs.yml; ola 6)

FW = Path(__file__).resolve().parents[1]           # …/docencia
DOCS = env.DOCS_ROOT                                # …/Documents
CURSOS = FW / "contenido" / "cursos"                       # M5 (2026-09-15): los cursos viven en docencia/cursos/<slug>/ (curso.yml)
WEB_CURSOS = env.INDEX_DIR / "cursos"
DOMINIOS = env.PROMPTS_DIR / "skills" / "learning" / "2 domains"   # DOC9 (2026-09-20): el learning-skill vive en skills/learning
TAREAS = env.TASKS_DIR
RESUMEN = TAREAS / "temarios-cursos.md"                    # vista checklist (NORMATIVA_ARCHIVOS §5: derivado marcado)

EMOJI_DEFAULT = "📘"
MARCA_INI, MARCA_FIN = "<!-- temario:inicio (generado por docencia/scripts/temario.py; no editar a mano) -->", "<!-- temario:fin -->"
PUNTERO_SKILL = "<!-- curso.yml -->"   # marca de idempotencia del puntero en cada dominio (antes <!-- temario.yml -->, M6)
RE_MARCA_README = re.compile(r"^<!-- GENERADO por docencia/scripts/temario\.py .*-->$", re.M)   # (DOC4, 2026-09-20)


def sin_marca(texto: str) -> str:
    """Compara READMEs ignorando la fecha de la marca de derivado (§5): cambia cada día y no es desfase."""
    return RE_MARCA_README.sub("", texto)
PLACEHOLDER_DESC = re.compile(r"^(Estructura 00–09\.?|Curso( completo)? \(estructura 00–09\)\.?)$")

# Correspondencias que no se deducen del nombre (curso → dominio FUAT)
DOMINIO_OVERRIDE = {
    "crecimiento_economico": "crecimiento_desarrollo",
    "economia_del_desarrollo": "crecimiento_desarrollo",
    "economia_de_los_rrnn_y_ambientales": "recursos_naturales_ambientales",
    "evaluacion_privada_de_proyectos": "evaluacion_proyectos",
    "evaluacion_social_de_proyectos": "evaluacion_proyectos",
    "formulacion_de_proyectos": "evaluacion_proyectos",
    "estadistica": "econometria",
    "estadistica_para_economistas": "econometria",
    "economia_rrnn_ambientales": "recursos_naturales_ambientales",
    "evaluacion_social_proyectos": "evaluacion_proyectos",
    "economia_politica": "humanidades_ciencias_sociales",
    "filosofia_politica": "humanidades_ciencias_sociales",
    "sistema_apa": "lectura_academica",
    "monografias": "lectura_academica",
    "ensayo": "lectura_academica",
    "seminario_de_investigacion": "lectura_academica",
}


# ---------------------------------------------------------------- utilidades
def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def slug_web(s: str) -> str:
    return slug(s).replace("_", "-")


def cursos_objetivo(args_cursos: list[str]) -> list[Path]:
    if args_cursos:
        return [Path(c).resolve() for c in args_cursos]
    return sorted(p for p in CURSOS.glob("*") if (p / "curso.yml").exists())


def leer_yaml(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def dump_yaml(d: dict) -> str:
    return yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=1000)


def dominios_disponibles() -> dict[str, Path]:
    return {p.stem: p for p in DOMINIOS.glob("*/*.md") if not p.stem.startswith("_")}


def slugs_web() -> set[str]:
    return {p.name for p in WEB_CURSOS.iterdir() if p.is_dir() and not p.name.startswith("_")} if WEB_CURSOS.is_dir() else set()


# ---------------------------------------------------------------- lectura de fuentes actuales
RE_H1 = re.compile(r"^#\s+(\S+)\s+(.+)$", re.M)
RE_UNIDAD = re.compile(r"^###\s+(\d+)\.\s+(.+?)\s*\(\d+\s+temas?\)\s*$", re.M)
RE_TEMA = re.compile(r"^-\s+`(\d+)\.(\d+)`\s+(.+?)\s*$", re.M)
RE_ARCH = re.compile(r"^(\d+)(?:[\s-](\d+))?[\s-](.+)\.md$")     # `1-2-tema.md` (kebab, M7) y el legado `1 2 tema.md`


def parse_readme(txt: str) -> dict:
    d: dict = {}
    m = RE_H1.search(txt)
    if m:
        tok, resto = m.group(1), m.group(2)
        if re.match(r"^\W+$", tok):
            d["emoji"], d["titulo"] = tok, resto.strip()
        else:
            d["emoji"], d["titulo"] = EMOJI_DEFAULT, (tok + " " + resto).strip()
    # descripción: primer párrafo tras el H1 que no sea viñeta ni encabezado
    lines = txt.split("\n")
    i = 1 if lines and lines[0].startswith("#") else 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and not lines[i].startswith(("-", "#", "|", ">")):
        desc = lines[i].strip()
        d["descripcion"] = "" if PLACEHOLDER_DESC.match(desc) else desc
    for clave, rx in (("semestre", r"\*\*Semestre:\*\*\s*(.+)$"), ("prerrequisitos", r"\*\*Prerrequisitos:\*\*\s*(.+)$"), ("etiqueta", r"\*\*Etiqueta común:\*\*\s*`([^`]+)`")):
        mm = re.search(rx, txt, re.M)
        if mm:
            d[clave] = mm.group(1).strip()
    # unidades y temas
    unidades = []
    for mu in RE_UNIDAD.finditer(txt):
        unidades.append({"id": int(mu.group(1)), "titulo": mu.group(2).strip(), "temas": []})
    por_id = {u["id"]: u for u in unidades}
    for mt in RE_TEMA.finditer(txt):
        u = por_id.get(int(mt.group(1)))
        if u is not None:
            u["temas"].append({"id": f"{mt.group(1)}.{mt.group(2)}", "titulo": mt.group(3).strip()})
    if unidades:
        d["unidades"] = unidades
    return d


def unidades_desde_carpetas(curso: Path) -> list[dict]:
    """Cursos sin README estructurado: el currículo está en 02-contenido/<n>-<m>-<tema>.md (plano desde M3)."""
    unidades = []
    por_unidad: dict[int, list[Path]] = {}
    for f in sorted((curso / "02-contenido").glob("*.md")) if (curso / "02-contenido").is_dir() else []:
        mu = re.match(r"^(\d+)", f.name)
        if mu and f.name != "README.md":
            por_unidad.setdefault(int(mu.group(1)), []).append(f)
    for n, fs in sorted(por_unidad.items()):
        temas, k = [], 0
        for f in sorted(fs, key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name)]):
            m = RE_ARCH.match(f.name)
            if not m:
                continue
            k += 1
            sub = int(m.group(2)) if m.group(2) else k
            titulo = m.group(3).strip()
            h1 = re.search(r"^#\s+(.+)$", f.read_text(encoding="utf-8", errors="ignore"), re.M)
            if h1 and len(h1.group(1)) < 120:
                titulo = re.sub(r"^\W+", "", h1.group(1)).strip()
            temas.append({"id": f"{n}.{sub}", "titulo": titulo, "archivo": str(f.relative_to(curso))})
        if temas:
            unidades.append({"id": n, "titulo": f"Unidad {n:02d}", "temas": temas})
    return unidades


def ruta_archivo(curso: Path, archivo: str) -> Path:
    """Ruta en disco del `archivo:` de un tema: la nota en `02-contenido/` del curso o, desde la fase 5 de la plataforma
    educativa (2026-10-20), la lección en su pub, relativa a DOCS_ROOT (`web/_pubs/<pub>/<sección>/<post>/index.qmd`)."""
    return DOCS / archivo if str(archivo).startswith("web/") else curso / archivo


def ruta_tema(curso: Path, uid: int, tid: str, titulo: str) -> str:
    """Archivo del tema si YA existe en 02-contenido/ (<n>-<m>-*.md); si no, None (§7: la nota se escribe cuando existe)."""
    n, m = tid.split(".")
    carpeta = curso / "02-contenido"
    if carpeta.is_dir():
        for f in list(carpeta.glob(f"{int(n)}-{int(m)}-*.md")):
            return str(f.relative_to(curso))
    return None


# ---------------------------------------------------------------- migrar
def migrar(curso: Path, aplicar: bool, webs: set[str], doms: dict[str, Path]) -> str:
    ty = curso / "curso.yml"
    base = leer_yaml(ty) if ty.exists() else {}
    rd = curso / "README.md"
    parsed = parse_readme(rd.read_text(encoding="utf-8")) if rd.exists() else {}
    t: dict = {}
    t["id"] = curso.name                                # §4.5: id = slug de la carpeta (kebab)
    t["titulo"] = base.get("titulo") or parsed.get("titulo") or curso.name
    t["estado"] = base.get("estado") or "borrador"
    t["tipo"] = base.get("tipo") or "asignatura"        # asignatura | herramienta | nivelacion | taller
    t["emoji"] = parsed.get("emoji") or base.get("emoji") or EMOJI_DEFAULT
    t["descripcion"] = base.get("descripcion") if base.get("descripcion") is not None else parsed.get("descripcion", "")
    t["area"] = base.get("area") or []
    t["rol"] = base.get("rol", "docente")
    t["nivel"] = base.get("nivel", "pregrado")
    t["semestre"] = base.get("semestre") if base.get("semestre") not in (None, "null") else parsed.get("semestre")
    pr = base.get("prerrequisitos")
    t["prerrequisitos"] = pr if pr not in (None, [], "[]") else parsed.get("prerrequisitos", "")
    t["etiqueta"] = base.get("etiqueta") or parsed.get("etiqueta") or t["id"]
    # materia_web: por nombre (Macro I/II → macroeconomia; varios cursos → una ficha)
    if base.get("materia_web") or base.get("web_slug"):
        t["materia_web"] = base.get("materia_web") or base.get("web_slug")
    else:
        cand = slug_web(re.sub(r"\s+(i{1,3}|iv)$", "", t["titulo"].strip(), flags=re.I))
        t["materia_web"] = cand if cand in webs else None
    # dominio FUAT
    if base.get("dominio_fuat"):
        t["dominio_fuat"] = base["dominio_fuat"]
    else:
        cid = t["id"]
        cand = DOMINIO_OVERRIDE.get(cid) or re.sub(r"_(i{1,3}|iv)$", "", cid)
        if cand not in doms:
            cand2 = slug(area_txt(t))
            cand = cand2 if cand2 in doms else None
        t["dominio_fuat"] = cand
    # unidades
    unidades = base.get("unidades") or parsed.get("unidades") or unidades_desde_carpetas(curso)
    for u in unidades:
        for tema in u["temas"]:
            tema.setdefault("archivo", ruta_tema(curso, int(u["id"]), str(tema["id"]), tema["titulo"]))
    t["unidades"] = unidades
    texto = cabecera_temario(curso, t["id"]) + dump_yaml(t)
    ntemas = sum(len(u["temas"]) for u in unidades)
    estado = f"{t['id']:<40} unidades={len(unidades):<2} temas={ntemas:<3} web={t['materia_web'] or '-':<32} dominio={t['dominio_fuat'] or '-'}"
    if aplicar:
        ty.write_text(texto, encoding="utf-8")
    return estado


def cabecera_temario(curso: Path, cid: str) -> str:  # cabecera de curso.yml (nombre histórico)
    """Las tres líneas de comentario del registro del curso (identidad §6.2; el resto, cómo se usa)."""
    return (f"# cursos/{curso.name}/curso.yml — registro del curso {cid}: fuente única del currículo (unidades, temas, recursos, datos)\n"
            "# Se editan aquí unidades, temas y recursos; README, ficha web,\n"
            "# temario del learning-skill y checklist de estudio se GENERAN con: docencia/scripts/temario-generar.sh\n")


# ---------------------------------------------------------------- generadores
def area_txt(t: dict) -> str:
    a = t.get("area")
    return ", ".join(a) if isinstance(a, list) else str(a or "")


def cabecera_readme(t: dict, estado: str, sufijo: str = "") -> list[str]:
    """Frontmatter (§15.1), marca de derivado (§5, D06) y H1 §9.6 del README de un curso."""
    hoy = __import__("datetime").date.today().isoformat()
    return ["---", "tipo: readme", f"estado: {estado}", "---",
            f"<!-- GENERADO por docencia/scripts/temario.py desde curso.yml ({hoy}); no editar -->", "",
            f"# {t['id']}/ — {t.get('emoji', EMOJI_DEFAULT)} {t['titulo']}{sufijo}", ""]


def seccion_recursos(t: dict) -> list[str]:
    """«Recursos enlazados»: recursos de tema (post, simulador…) y bancos de exámenes rendidos."""
    out = []
    recs = [(u, tema, r) for u in t.get("unidades", []) for tema in u["temas"] for r in tema.get("recursos", [])]
    if recs or t.get("banco_examenes"):
        out += ["## Recursos enlazados", ""]
        for u, tema, r in recs:
            if r.get("tipo") == "simulador":
                out.append(f"- `{tema['id']}` {tema['titulo']} → 🧪 simulador `{r['modelo']}` «{r.get('nombre', '')}» (`{r.get('archivo', '')}`)")
            else:
                out.append(f"- `{tema['id']}` {tema['titulo']} → {r.get('tipo')}: {r.get('ruta') or r.get('url') or r.get('calibre_id')}")
        for b in t.get("banco_examenes", []) or []:
            out.append(f"- Banco de exámenes rendidos: `{b['ruta']}` ({b.get('expedientes', 0)} expedientes)")
        out.append("")
    return out


def seccion_bibliografia_y_ajeno(t: dict) -> list[str]:
    out = []
    if t.get("bibliografia"):
        out += ["## Bibliografía en Calibre", "", "Material externo del curso catalogado en la biblioteca (F5.4); se cita por `calibre_id`:", ""]
        out += [f"- `{b['calibre_id']}` {b.get('titulo', '')} — {b.get('autor', 'Desconocido')}" for b in t["bibliografia"]]
        out.append("")
    if t.get("ajeno"):
        out += ["## Material ajeno (vendor)", "", "Lo escribió un tercero y se conserva tal cual, sin cabecera propia; el validador de la normativa no lo recorre (NORMATIVA_ARCHIVOS §5):", ""]
        out += [f"- `{a['ruta']}` — {a.get('descripcion', '')}" for a in t["ajeno"]]
        out.append("")
    return out


PIE_README = "> Este README se genera desde `curso.yml` (`docencia/scripts/temario-generar.sh`). Edita el registro del curso, no este archivo."


def render_readme_borrador(t: dict) -> str:
    """README de un curso en `borrador` sin temario (`unidades: []`): lo que el registro ya tiene y qué falta (§15.9, DOC4)."""
    out = cabecera_readme(t, t.get("estado") or "borrador", " (borrador, sin temario)")
    if t.get("descripcion"):
        out += [t["descripcion"], ""]
    ficha = [f"**Tipo:** {t['tipo']}" if t.get("tipo") else None, f"**Rol:** {t['rol']}" if t.get("rol") else None,
             f"**Nivel:** {t['nivel']}" if t.get("nivel") else None]
    out.append("- " + " · ".join(x for x in ficha if x))
    if area_txt(t):
        out.append(f"- **Área:** {area_txt(t)}")
    for clave, rotulo in (("docente", "Docente"), ("creditos", "Créditos"), ("horas", "Horas")):
        if t.get(clave) not in (None, ""):
            out.append(f"- **{rotulo}:** {t[clave]}")
    if t.get("semestre") not in (None, ""):
        out.append(f"- **Semestre:** {t['semestre']}")
    if t.get("malla"):
        out.append(f"- **Malla:** {t['malla'].get('plan')} · orden {t['malla'].get('orden')}" + (f" · ciclo {t['malla']['ciclo']}" if t['malla'].get('ciclo') else ""))
    if t.get("prerrequisitos"):
        pre = t["prerrequisitos"]; out.append(f"- **Prerrequisitos:** {', '.join(pre) if isinstance(pre, list) else pre}")
    out.append(f"- **Etiqueta común:** `{t['etiqueta']}`")
    if t.get("alias"):
        out.append("- **Alias:** " + ", ".join(f"`{a}`" for a in t["alias"]))
    out.append(f"- **Ficha web:** {('`' + t['materia_web'] + '`') if t.get('materia_web') else 'sin ficha'}"
               + (f" · **Dominio FUAT:** `{t['dominio_fuat']}`" if t.get("dominio_fuat") else ""))
    out.append("- **Total de temas:** 0")
    out += ["", "## Qué falta", "",
            "El temario no está escrito: `unidades: []` en `curso.yml`. Este README solo refleja lo que el registro ya tiene y se regenera solo. Para escribirlo:", "",
            "1. Declara `unidades:` en `curso.yml` (cada unidad con `id`, `titulo` y `temas: [{id, titulo, archivo}]`; `archivo: null` mientras la nota no exista, NORMATIVA §7).",
            f"2. Regenera las vistas desde `docencia`: `./scripts/temario-generar.sh generar --que readme --aplicar docencia/cursos/{t['id']}` (sin `--aplicar` simula).",
            "3. Cuando el curso se dicte, pasa el registro a `estado: activo`.", "",
            "Mientras tanto `./scripts/temario-generar.sh verificar` lo lista como «sin unidades (temario por completar)».", ""]
    out += seccion_recursos(t)
    if t.get("datasets"):
        out += ["## Datos", "", "Datasets que el registro declara (`datasets:`); los `catalogado` viven en `datafw` y su clave es un `dataset_id`, no una ruta de este curso:", ""]
        for d in t["datasets"]:
            clave = f"{d.get('clave', '')} (clave de datafw)" if d.get("estado") == "catalogado" else f"`{d.get('clave', '')}`"
            out.append(f"- {clave} — uso `{d.get('uso', '')}`" + (f", {d['mb']} MB" if d.get("mb") is not None else "") + (f", {d['estado']}" if d.get("estado") else ""))
        out.append("")
    out += seccion_bibliografia_y_ajeno(t)
    out += [PIE_README, ""]
    return "\n".join(out)


def seccion_alineamiento(t: dict) -> list[str]:
    """Resultados y evaluaciones del curso (estándar §10); la matriz con las sesiones la imprime alineamiento.py."""
    al = t.get("alineamiento")
    if not al:
        return []
    out = ["## Alineamiento", ""]
    if al.get("alcance"):
        out += [f"Alcance: {al['alcance']}.", ""]
    out += ["**Resultados de aprendizaje**", ""]
    out += [f"- `{r['id']}` {r['enunciado']}" + (f" (SOLO: {r['nivel'].replace('_', ' ')})" if r.get("nivel") else "")
            for r in al.get("resultados") or []]
    out += ["", "**Evaluaciones**", ""]
    for e in al.get("evaluaciones") or []:
        peso = f", {e['peso']} %" if e.get("peso") else ""
        out.append(f"- {e['titulo']} ({e['tipo']}{peso}; IA: {e.get('politica_ia', '?')}) → "
                   + ", ".join(f"`{x}`" for x in e.get("resultados") or []))
    out += ["", f"Matriz con sesiones: `python3 scripts/alineamiento.py matriz {t['id']}`; anexo del sílabo: "
            "`01-diseno/alineamiento/alineamiento.tex`. Por qué · " + al.get("fuente", "Biggs (1996)"), ""]
    return out


def render_readme(t: dict) -> str:
    if not t.get("unidades"):
        return render_readme_borrador(t)
    total = sum(len(u["temas"]) for u in t.get("unidades", []))
    out = cabecera_readme(t, "activo")
    if t.get("descripcion"):
        out += [t["descripcion"], ""]
    if t.get("semestre") not in (None, ""):
        out.append(f"- **Semestre:** {t['semestre']}")
    if t.get("malla"):
        out.append(f"- **Malla:** {t['malla'].get('plan')} · orden {t['malla'].get('orden')}" + (f" · ciclo {t['malla']['ciclo']}" if t['malla'].get('ciclo') else ""))   # M4
    if t.get("prerrequisitos"):
        pre = t["prerrequisitos"]; out.append(f"- **Prerrequisitos:** {', '.join(pre) if isinstance(pre, list) else pre}")   # M4: lista
    out.append(f"- **Etiqueta común:** `{t['etiqueta']}`")
    out.append(f"- **Total de temas:** {total}")
    out += ["", "## Estructura", ""]
    for u in t.get("unidades", []):
        n = len(u["temas"])
        out.append(f"### {u['id']}. {u['titulo']} ({n} tema{'s' if n != 1 else ''})")
        out.append("")
        for tema in u["temas"]:
            out.append(f"- `{tema['id']}` {tema['titulo']}")
        out.append("")
    out += seccion_alineamiento(t)
    out += seccion_recursos(t)
    out += seccion_bibliografia_y_ajeno(t)
    out += ["## Metadata de cada archivo", "",
            f"Cada `.md` es un apunte del régimen del vault (NORMATIVA_ARCHIVOS §6.2, §10.4): nombre en kebab-case (`1-2-tema.md`) y frontmatter con `tipo: apunte`, `titulo`, `estado` y dos etiquetas: una común (`{t['etiqueta']}`) y otra específica del tema en `snake_case`.",
            "", "```yaml", "---", "tipo: apunte", 'titulo: "..."', "estado: activo", "tags:", f"  - {t['etiqueta']}", "  - <tema>", "---", "```", "",
            PIE_README, ""]
    return "\n".join(out)


def generar_readme(curso: Path, t: dict, aplicar: bool) -> str:
    nuevo = render_readme(t)                       # sin unidades: README de borrador con marca (§15.9)
    rd = curso / "README.md"
    actual = rd.read_text(encoding="utf-8") if rd.exists() else ""
    if sin_marca(actual) == sin_marca(nuevo):
        return "= README al día"
    if aplicar:
        rd.write_text(nuevo, encoding="utf-8")
    return "→ README regenerado" if aplicar else "→ README cambiaría"


def generar_esqueleto(curso: Path, t: dict, aplicar: bool) -> str:
    return "esqueleto: retirado en M5 (§7: la nota se escribe cuando existe; archivo: null hasta entonces)"


def sufijo_recursos(tema: dict) -> str:
    sims = [r for r in tema.get("recursos", []) if r.get("tipo") == "simulador"]
    return (" — 🧪 " + "; ".join(f"{r['modelo']} {r.get('nombre', '')}".strip() for r in sims)) if sims else ""


def bloque_temario_md(t: dict, rutas_desde: Path | None, curso_dir: Path) -> list[str]:
    out = []
    for u in t.get("unidades", []):
        out.append(f"**{u['id']}. {u['titulo']}**")
        out.append("")
        for tema in u["temas"]:
            out.append(f"- `{tema['id']}` {tema['titulo']}{sufijo_recursos(tema)}")
        out.append("")
    if t.get("banco_examenes"):
        out.append("**Banco de exámenes rendidos:** " + " · ".join(f"`{b['ruta'].split('/')[-1]}` ({b.get('expedientes', 0)} exp.)" for b in t["banco_examenes"]))
        out.append("")
    if t.get("bibliografia"):
        out.append(f"**Bibliografía en Calibre ({len(t['bibliografia'])}):**")
        out.append("")
        out += [f"- {b.get('titulo', '')} — {b.get('autor', 'Desconocido')} (calibre `{b['calibre_id']}`)" for b in t["bibliografia"]]
        out.append("")
    return out


def generar_skill(cursos_t: list[tuple[Path, dict]], aplicar: bool) -> list[str]:
    doms = dominios_disponibles()
    por_dom: dict[str, list[tuple[Path, dict]]] = {}
    for c, t in cursos_t:
        if t.get("dominio_fuat") in doms:
            por_dom.setdefault(t["dominio_fuat"], []).append((c, t))
    salida = []
    gen_dir = DOMINIOS / "_temarios"
    for d, lst in sorted(por_dom.items()):
        # frontmatter de documento (NORMATIVA_ARCHIVOS §6.2; la forma que M8 dejó en prompts/) y la marca de derivado (§5)
        out = ["---", "tipo: doc", f"titulo: 'Temario oficial — dominio `{d}`'", "estado: activo", "---",
               f"# Temario oficial — dominio `{d}`", "",
               "> Generado por `docencia/scripts/temario.py` desde el `curso.yml` de cada curso (F5.1). No editar: edita el registro del curso.", ""]
        for c, t in lst:
            out.append(f"## {t['titulo']} (`{t['id']}`, área {area_txt(t)})")
            out.append("")
            out += bloque_temario_md(t, None, c)
            out.append(f"Archivos de tema: `{c.relative_to(DOCS)}/02-contenido/`")
            out.append("")
        gen = gen_dir / f"{d}.md"
        nuevo = "\n".join(out)
        cambio = (not gen.exists()) or gen.read_text(encoding="utf-8") != nuevo
        if cambio and aplicar:
            gen_dir.mkdir(exist_ok=True)
            gen.write_text(nuevo, encoding="utf-8")
        # puntero en el dominio (una sola vez, tras «## Temario»)
        dom = doms[d]
        txt = dom.read_text(encoding="utf-8")
        if PUNTERO_SKILL not in txt and "## Temario" in txt:
            puntero = (f"## Temario\n\n{PUNTERO_SKILL}\n> **Temario oficial (fuente única):** [`_temarios/{d}.md`](../_temarios/{d}.md), generado desde el `curso.yml` "
                       f"de: {', '.join(t['titulo'] for _, t in lst)}. Lo que sigue es la guía didáctica por bloques del dominio; si un tema no está en el temario oficial, no forma parte del curso.\n")
            txt2 = txt.replace("## Temario\n", puntero, 1)
            if aplicar:
                dom.write_text(txt2, encoding="utf-8")
            salida.append(f"  skill {d}: include {'escrito' if aplicar else 'por escribir'} + puntero {'insertado' if aplicar else 'por insertar'} ({len(lst)} curso(s))")
        else:
            salida.append(f"  skill {d}: include {'actualizado' if cambio and aplicar else ('cambiaría' if cambio else 'al día')}; puntero presente")
    sin = [t["id"] for _, t in cursos_t if not t.get("dominio_fuat")]
    if sin:
        salida.append(f"  sin dominio FUAT ({len(sin)}): {', '.join(sin)}")
    return salida


def generar_resumen(cursos_t: list[tuple[Path, dict]], aplicar: bool) -> str:
    """La checklist de estudio: nota del vault (`tipo: checklist`) marcada como derivado (NORMATIVA_ARCHIVOS §5)."""
    hoy = __import__("datetime").date.today().isoformat()
    out = ["---", "tipo: checklist", "titulo: Temarios de los cursos", "estado: activo", "tags: [checklist, temarios]", "---",
           f"<!-- GENERADO por docencia/scripts/temario.py desde docencia/cursos/*/curso.yml ({hoy}); no editar -->", "",
           "# Temarios de los cursos", "",
           "> Vista completa por curso/unidad/tema generada desde cada `curso.yml` (edita el registro del curso, no esta nota). El tablero vivo de estudio sigue en `kanban cursos.md`.", ""]
    for c, t in cursos_t:
        out.append(f"## {t.get('emoji', EMOJI_DEFAULT)} {t['titulo']} — `{t['id']}` ({area_txt(t)})")
        out.append("")
        for u in t.get("unidades", []):
            out.append(f"- **{u['id']}. {u['titulo']}**")
            for tema in u["temas"]:
                out.append(f"  - [ ] `{tema['id']}` [{tema['titulo']}](<../{ruta_archivo(c, tema['archivo']).relative_to(DOCS)}>)" if tema.get("archivo") else f"  - [ ] `{tema['id']}` {tema['titulo']}")
        out.append("")
    f = RESUMEN
    nuevo = "\n".join(out)
    if f.exists() and re.sub(r"\(\d{4}-\d{2}-\d{2}\)", "", f.read_text(encoding="utf-8")) == re.sub(r"\(\d{4}-\d{2}-\d{2}\)", "", nuevo):
        return "resumen: al día"                        # la fecha de la marca no cuenta como cambio
    if aplicar:
        f.write_text(nuevo, encoding="utf-8")
    return f"resumen: {'escrito' if aplicar else 'cambiaría'} ({f.relative_to(DOCS)})"


# ---------------------------------------------------------------- proponer (desde un curso tomado)
RE_PARTE = re.compile(r"\s+(I{1,3}|IV|VI{0,3}|IX|X)\s*$")        # «… simple I», «… simple II»: partes de una unidad
RE_SILABO = re.compile(r"\b(s[ií]labo|syllabus|programa del curso|presentaci[oó]n del curso|gu[ií]a del curso)\b", re.I)
RE_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _tallo(titulo: str) -> tuple[str, bool]:
    """(título sin su parte, si tenía parte): «Principios … simple II» → («Principios … simple», True)."""
    m = RE_PARTE.search(titulo)
    return (titulo[:m.start()].strip(), True) if m else (titulo.strip(), False)


def proponer_curso(ct: dict, mods: list[dict], slug: str, obras: dict[int, dict] | None = None,
                   base: dict | None = None, tipo: str = "asignatura", area: list[str] | None = None) -> tuple[dict, dict]:
    """(curso.yml propuesto, resumen) desde un curso tomado (`curso_tomado.leer`) y sus módulos (`curso_tomado.modulos`).

    Estructura y fuentes, nada más: cada módulo es un tema (con su obra como `recursos: [{tipo: lectura, calibre_id}]`),
    los módulos seguidos con el mismo título y una parte I, II… forman una unidad y el sílabo queda fuera. `obras` da
    título y autor por `calibre_id` (Calibre); `base`, el curso propio que el curso tomado alimenta, del que se toman
    `area`, `materia_web`, `dominio_fuat` y `nivel`. Las evaluaciones y bases del curso tomado no pasan (§10.2).
    """
    d, obras, base = ct.get("datos") or {}, obras or {}, base or {}
    fuera = [m for m in mods if RE_SILABO.search(m["titulo"])]
    usados = [m for m in mods if m not in fuera]
    grupos: list[tuple[str, list[dict]]] = []
    for m in usados:
        tallo, parte = _tallo(m["titulo"])
        if parte and grupos and grupos[-1][0] == tallo:
            grupos[-1][1].append(m)
        else:
            grupos.append((tallo if parte else m["titulo"].strip(), [m]))
    unidades, bibliografia, vistos = [], [], set()
    origen = f"notas/40-cursos-y-formacion/{ct['id']}/curso-tomado.yml"
    for n, (titulo, ms) in enumerate(grupos, 1):
        temas = []
        for k, m in enumerate(ms, 1):
            tema = {"id": f"{n}.{k}", "titulo": m["titulo"].strip(), "archivo": None}
            cid = m.get("calibre_id")
            if cid:
                tema["recursos"] = [{"tipo": "lectura", "calibre_id": cid}]
                if cid not in vistos:
                    vistos.add(cid)
                    o = obras.get(cid) or {}
                    bibliografia.append({"calibre_id": cid, "titulo": o.get("titulo") or m["titulo"].strip(),
                                         "autor": o.get("autor") or "", "origen": f"{origen} ({m['id']})"})
            temas.append(tema)
        unidades.append({"id": n, "titulo": titulo, "temas": temas})
    t = {"id": slug, "titulo": str(d.get("titulo") or slug), "estado": "borrador", "tipo": tipo, "emoji": EMOJI_DEFAULT,
         "descripcion": "", "area": list(area or base.get("area") or []), "rol": "docente",
         "nivel": base.get("nivel") or "pregrado", "prerrequisitos": [], "etiqueta": slug.replace("-", "_"),
         "materia_web": base.get("materia_web"), "dominio_fuat": base.get("dominio_fuat"), "unidades": unidades,
         "bibliografia": bibliografia, "datasets": [], "ajeno": []}
    resumen = {"unidades": len(unidades), "temas": sum(len(u["temas"]) for u in unidades), "obras": len(bibliografia),
               "fuera": [f"{m['id']} {m['titulo']}" for m in fuera],
               "sin_obra": [m["id"] for m in usados if not m.get("calibre_id")],
               "evaluaciones": sum(len(m.get("evaluaciones") or []) for m in mods),
               "bases": sum(len(m.get("bases") or []) for m in mods)}
    return t, resumen


def cabecera_propuesta(t: dict, ct: dict, hoy: str) -> str:
    return (cabecera_temario(Path(t["id"]), t["id"])
            + f"# Propuesto el {hoy} por `temario.py proponer` desde el curso tomado {ct['id']}"
              f" (notas/40-cursos-y-formacion/{ct['id']}/curso-tomado.yml):\n"
            "# estructura y fuentes por calibre_id, sin material del curso tomado (estándar §10.2). El temario está sin\n"
            "# revisar: se reescribe con palabras propias y se revisa (decisión C1) antes de `temario: revisado`.\n")


def _obras_de_calibre(ids: list[int]) -> dict[int, dict]:
    """{calibre_id: {titulo, autor}} de Calibre en solo lectura; sin Calibre, vacío (queda el título del módulo)."""
    try:
        import biblioteca as bib
        salida = {}
        for cid in ids:
            x = bib.datos(cid) or {}
            salida[cid] = {"titulo": x.get("titulo") or "", "autor": (x.get("autores") or [""])[0]}
        return salida
    except Exception as e:   # noqa: BLE001  (una base que falta o no se abre: se propone igual)
        print(f"[!!] sin Calibre ({e}): título del módulo y autor vacío", file=sys.stderr)
        return {}


def cmd_proponer(a) -> int:
    import curso_tomado as ctm
    if len(a.cursos) != 1:
        print("[XX] proponer toma un curso tomado: su id (carpeta de notas/40-cursos-y-formacion) o su ruta", file=sys.stderr)
        return 2
    ct = ctm.leer(a.cursos[0])
    if ct.get("error"):
        print(f"[XX] {ct['error']}", file=sys.stderr)
        return 1
    try:
        conexion = ctm.conectar()
    except Exception as e:   # noqa: BLE001
        print(f"[!!] sin Calibre ({e}): solo los módulos declarados en el curso tomado", file=sys.stderr)
        conexion = None
    try:
        mods = ctm.modulos(ct, conexion=conexion) if conexion is not None or (ct["datos"] or {}).get("modulos") else []
    finally:
        if conexion is not None:
            conexion.close()
    clase = Path(os.environ.get("CLASS_DIR") or FW)
    base_cursos = clase / "contenido" / "cursos"
    destino = Path(a.destino).expanduser().resolve() if a.destino else base_cursos
    slug = a.slug or slug_web(str(ct["datos"].get("titulo") or ct["id"]))
    if not RE_SLUG.match(slug):
        print(f"[XX] el slug debe ser kebab-case ASCII: {slug}", file=sys.stderr)
        return 2
    propio = ct["datos"].get("docencia")
    base = leer_yaml(base_cursos / propio / "curso.yml") if propio and (base_cursos / propio / "curso.yml").is_file() else {}
    area = [x.strip() for x in a.area.split(",") if x.strip()] if a.area else None
    obras = _obras_de_calibre([m["calibre_id"] for m in mods if m.get("calibre_id")])
    t, r = proponer_curso(ct, mods, slug, obras, base, a.tipo, area)
    hoy = dt.date.today().isoformat()
    texto = cabecera_propuesta(t, ct, hoy) + dump_yaml(t)
    print(texto, end="")
    voc = {x["id"] for x in yaml.safe_load((FW / "config" / "areas.yml").read_text(encoding="utf-8"))["areas"]}
    malas = [x for x in t["area"] if x not in voc]
    carpeta = destino / slug
    print(f"\n{r['unidades']} unidades · {r['temas']} temas · {r['obras']} obras en `bibliografia` (por calibre_id)", file=sys.stderr)
    for m in r["fuera"]:
        print(f"  fuera del temario: {m} (sílabo del curso tomado)", file=sys.stderr)
    if r["sin_obra"]:
        print(f"  módulos sin obra en Calibre: {', '.join(r['sin_obra'])} (búsquese su fuente antes de citarla)", file=sys.stderr)
    if r["evaluaciones"] or r["bases"]:
        print(f"  {r['evaluaciones']} evaluaciones y {r['bases']} bases del curso tomado no pasan al curso propio: son material "
              "ajeno (estándar §10.2); el banco y los datos se escriben propios", file=sys.stderr)
    if propio and base:
        print(f"  área, materia y dominio, del curso propio «{propio}» que el curso tomado alimenta", file=sys.stderr)
    problema = ""
    if not t["area"]:
        problema = "sin `area`: pásala con --area (vocabulario de config/areas.yml)"
    elif malas:
        problema = f"área fuera de config/areas.yml: {', '.join(malas)}"
    elif carpeta.exists():
        problema = f"ya existe {carpeta}: no se sobrescribe; elige otro --slug"
    if problema:
        print(f"[{'XX' if a.aplicar else '!!'}] {problema}", file=sys.stderr)
        if a.aplicar:
            return 1
    if not a.aplicar:
        print(f"SIMULACIÓN: --aplicar escribiría {carpeta}/curso.yml y su README", file=sys.stderr)
        return 0
    carpeta.mkdir(parents=True)
    (carpeta / "curso.yml").write_text(texto, encoding="utf-8")
    (carpeta / "README.md").write_text(render_readme(t), encoding="utf-8")
    print(f"ESCRITO: {carpeta}/curso.yml y README.md (estado: borrador, temario sin revisar)", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("accion", choices=["migrar", "generar", "verificar", "proponer"])
    ap.add_argument("cursos", nargs="*")
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--que", default="readme,esqueleto,skill,resumen")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--slug", help="proponer: el slug del curso propio (por omisión, del título)")
    ap.add_argument("--tipo", default="asignatura", choices=["asignatura", "herramienta", "nivelacion", "taller"])
    ap.add_argument("--area", help="proponer: áreas separadas por comas (config/areas.yml)")
    ap.add_argument("--destino", help="proponer: la carpeta de cursos donde va el nuevo (por omisión, contenido/cursos)")
    a = ap.parse_args()
    if a.accion == "proponer":
        return cmd_proponer(a)
    cursos = cursos_objetivo(a.cursos)
    log = (lambda *x: None) if a.quiet else print

    if a.accion == "migrar":
        webs, doms = slugs_web(), dominios_disponibles()
        estados = [migrar(c, a.aplicar, webs, doms) for c in cursos]
        for e in estados:
            log(e)
        # ids duplicados entre áreas → sufijo de área (solo si se aplicó)
        if a.aplicar:
            ids: dict[str, list[Path]] = {}
            for c in cursos:
                ty = c / "curso.yml"
                if ty.exists():
                    ids.setdefault(leer_yaml(ty)["id"], []).append(c)
            for cid, lst in ids.items():
                if len(lst) > 1:
                    for c in lst:
                        t = leer_yaml(c / "curso.yml"); t["id"] = f"{cid}-{slug(area_txt(t))}"; t["etiqueta"] = t["id"]
                        (c / "curso.yml").write_text(cabecera_temario(c, t["id"]) + dump_yaml(t), encoding="utf-8")
                        log(f"  id duplicado «{cid}» → {t['id']} ({c.name})")
        log(f"\n{'ESCRITOS' if a.aplicar else 'SIMULACIÓN'}: {len(cursos)} curso.yml")
        return 0

    cursos_t = [(c, leer_yaml(c / "curso.yml")) for c in cursos if (c / "curso.yml").exists()]
    if a.accion == "verificar":
        drift = 0
        for c, t in cursos_t:
            rd = c / "README.md"
            if not t.get("unidades"):
                log(f"  sin unidades (temario por completar): {c.relative_to(DOCS)}")
            if not rd.exists() or sin_marca(rd.read_text(encoding="utf-8")) != sin_marca(render_readme(t)):
                drift += 1
                log(f"  README desfasado: {c.relative_to(DOCS)}")
            faltan = [x["archivo"] for u in t.get("unidades", []) for x in u["temas"] if x.get("archivo") and not ruta_archivo(c, x["archivo"]).exists()]   # archivo: null = nota aún no escrita (M3)
            if faltan:
                log(f"  {len(faltan)} archivo(s) de tema declarados y ausentes en {c.name} (pon archivo: null o escribe la nota)")
        log(f"{'OK' if drift == 0 else 'DRIFT'}: {len(cursos_t)} cursos, {drift} README desfasados")
        return 1 if drift else 0

    que = set(a.que.split(","))
    for c, t in cursos_t:
        partes = []
        if "readme" in que:
            partes.append(generar_readme(c, t, a.aplicar))
        if "esqueleto" in que:
            partes.append(generar_esqueleto(c, t, a.aplicar))
        log(f"{t['id']:<40} " + " · ".join(partes))
    if "web" in que:                                   # vista retirada (2026-11-23): web/cursos ya no existe
        log("  web: vista retirada; web/cursos/<materia> pasó al pub de cada curso en la fase 7 (301). "
            "Las lecciones del pub las arma web/scripts/cursos.py; nada se escribió.")
    if "skill" in que:
        log("\n".join(generar_skill(cursos_t, a.aplicar)))
    if "resumen" in que:
        log(generar_resumen(cursos_t, a.aplicar))
    log(f"\n{'APLICADO' if a.aplicar else 'SIMULACIÓN (usa --aplicar)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
