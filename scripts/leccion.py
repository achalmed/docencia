#!/usr/bin/env python3
"""leccion.py — la propuesta de una lección del pub desde lo que ya existe (plan «aprender y enseñar», fase 4.3).

Objetivo: que la lección de un tema no nazca vacía cuando el ecosistema ya sabe algo de él. La propuesta reúne, por
  sección guía de la lección (Objetivos, Desarrollo, Ejemplos, Ejercicios, Autoevaluación, Recursos):
  - los resultados del `alineamiento` del curso que el tema trabaja (los que recuperan las preguntas del banco que
    declaran `tema:` de ese tema); si ninguna lo declara, los resultados del curso como candidatos;
  - las ideas que ordenan los apuntes del autor (`notas/40-cursos-y-formacion/…`) que declaran ese tema en su línea
    «Curso anfitrión» (contrato del preset `apuntes_clase`): sus encabezados y los conceptos de su glosario, para
    escribirlos con palabras propias, y a qué sección del apunte volver por ejemplos y ejercicios;
  - lo estudiado en el curso tomado que alimenta el curso (`curso-tomado.yml` con `docencia: <curso>`): los módulos
    cuyo título se parece al del tema o cuya obra es la del apunte, por su `calibre_id`;
  - las fichas propias de esas obras (en los escritos de escritura y en el `fuentes/fichas/` del curso tomado), por su
    archivo y su página;
  - del banco del curso: las preguntas abiertas del tema como ejercicios y la autoevaluación, que es el `quiz:` que da
    `alineamiento.py exportar CURSO sNN --formato quiz`, filtrado a las preguntas del tema;
  - los recursos del tema en `curso.yml` (simuladores, posts), los datasets del curso y la bibliografía de las sesiones
    del tema, por `calibre_id`.
Frontera (plan §2, estándar §10.2): nunca se copia texto de material ajeno (CAF u otro curso tomado, ni una cita
  literal de una ficha). La propuesta da estructura, preguntas propias del banco y fuentes; el autor escribe. Del apunte
  solo salen sus encabezados y los términos de su glosario; de una ficha, su archivo y su página; de un curso tomado, el
  título del módulo y su `calibre_id`. Lo que la IA propuso sin verificar no entra (el banco ya lo deja fuera al exportar).
Límite: solo lee (curso.yml, los bancos, las notas, las fichas y Calibre en solo lectura); quien escribe la lección es
  `web/scripts/cursos.py`, con `--aplicar`. El parecido de títulos entre tema y módulo es una pista, no una decisión.
Rutas por core/env.py (CLASS_DIR, NOTES_DIR, WRITING_DIR, PY_COMMON, CALIBRE_DB).

Uso:
  python3 scripts/leccion.py proponer CURSO TEMA [--formato md|json]   # la propuesta de un tema
  python3 scripts/leccion.py listar CURSO                              # qué hay para cada tema del curso
CURSO es el slug (contenido/cursos/<slug>) o la ruta; TEMA, el `id` del tema en curso.yml («1.2»).
Salida: 0 bien · 1 el tema no existe · 2 error de uso.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

FRAMEWORK = Path(__file__).resolve().parents[1]
ALINEAMIENTO = FRAMEWORK / "scripts" / "alineamiento.py"

_d = FRAMEWORK
while _d != _d.parent and not (_d / "core" / "env.py").is_file():
    _d = _d.parent
_s = importlib.util.spec_from_file_location("core_env_leccion", _d / "core" / "env.py")
env = importlib.util.module_from_spec(_s)
_s.loader.exec_module(env)


def _ruta(variable: str, defecto) -> Path:
    """La carpeta de core/env, o la que diga el entorno al llamar (las pruebas la cambian después de importar)."""
    return Path(os.environ.get(variable) or defecto)


def cursos_raiz() -> Path:
    return _ruta("CLASS_DIR", env.CLASS_DIR) / "contenido" / "cursos"


def notas_cursos() -> Path:
    return _ruta("NOTES_DIR", env.NOTES_DIR) / "40-cursos-y-formacion"


SECCIONES = ("Objetivos", "Desarrollo", "Ejemplos", "Ejercicios", "Autoevaluación", "Recursos")
# encabezados del preset apuntes_clase que son andamiaje del apunte y no ideas del tema
ANDAMIAJE = re.compile(r"^(plan del apunte|glosario|chequeo|mini.?chequeo|conexiones|respuestas|s[ií]ntesis|el mapa antes"
                       r"|qu[eé] problema resuelve|desarrollo|ejemplos?(\(s\))?|errores frecuentes|ejercicios|recursos"
                       r"|referencias|bibliograf[ií]a|fuentes|índice|indice)\b", re.I)
VACIAS = set("""a al de del la las el los en con y o u e para por un una unos unas que se su sus como sobre sin entre
lo le les es son no i ii iii iv v the of and to in for with on an introduccion principios repaso tema
modelo modelos general generales analisis metodo metodos teoria aplicada aplicado aplicaciones basico basica""".split())
# las palabras genéricas («modelo», «general») no distinguen un tema de otro: como en mapa-lecciones.py (GENERICAS)
UMBRAL_TITULO = 0.4   # Jaccard de palabras entre el título del tema y el del módulo del curso tomado (pista, no decisión)


# ---------------------------------------------------------------------------------------------------- utilidades

def leer_yaml(p: Path) -> dict:
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def normal(t: str) -> str:
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()


def palabras(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", normal(t)) if w not in VACIAS and not w.isdigit() and len(w) > 1}


def jaccard(a: str, b: str) -> float:
    x, y = palabras(a), palabras(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def frontmatter(texto: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", texto, re.S)
    if not m:
        return {}, texto
    try:
        return (yaml.safe_load(m.group(1)) or {}), m.group(2)
    except yaml.YAMLError:
        return {}, m.group(2)


def _modulo(nombre: str, ruta: Path):
    if nombre in sys.modules:
        return sys.modules[nombre]
    s = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(s)
    sys.modules[nombre] = m
    s.loader.exec_module(m)
    return m


def curso_dir(arg: str | Path) -> Path:
    p = Path(arg)
    if (p / "curso.yml").is_file():
        return p.resolve()
    if (cursos_raiz() / str(arg) / "curso.yml").is_file():
        return cursos_raiz() / str(arg)
    raise SystemExit(f"No es un curso: {arg}")


def temas_de(cy: dict) -> list[dict]:
    out = []
    for u in cy.get("unidades") or []:
        for t in u.get("temas") or []:
            out.append(dict(t, id=str(t["id"]), unidad=u.get("id"), unidad_titulo=u.get("titulo", "")))
    return out


def ids_del_curso(cy: dict, carpeta: Path) -> set[str]:
    return {str(x) for x in [cy.get("id"), carpeta.name, cy.get("etiqueta"), *(cy.get("alias") or [])] if x}


# ---------------------------------------------------------------------------------------------------- el banco

def sesiones(curso: Path) -> list[Path]:
    return sorted(p for p in (curso / "03-sesiones").glob("s[0-9][0-9]-*") if (p / "sesion.yml").is_file())


def publicable(p: dict) -> bool:
    """La regla de alineamiento.py: lo que propuso la IA y no se verificó no sale (C3.3)."""
    o = p.get("origen") or {}
    return not (isinstance(o, dict) and o.get("autor") == "llm" and o.get("verificacion") != "verificada")


def preguntas_del_tema(curso: Path, tid: str) -> list[tuple[Path, dict]]:
    out = []
    for s in sesiones(curso):
        banco = leer_yaml(s / "recuperacion.yml")
        for p in banco.get("preguntas") or []:
            if isinstance(p, dict) and str(p.get("tema", "")) == tid and publicable(p):
                out.append((s, p))
    return out


def autocorregible(p: dict) -> bool:
    """La que el aula corrige sola (alineamiento.py item_cerrado): opción, vf y numérica con `valor`."""
    if p.get("tipo") in ("opcion", "vf"):
        return True
    return p.get("tipo") == "numerica" and isinstance(p.get("valor"), (int, float)) and not isinstance(p.get("valor"), bool)


def quiz_del_tema(curso: Path, preguntas: list[tuple[Path, dict]]) -> tuple[list[dict], str]:
    """El `quiz:` de la lección: `alineamiento.py exportar CURSO sNN… --formato quiz`, solo con las preguntas del tema.

    Se pide al dueño del banco (no se rehace aquí): así el quiz de la lección es una vista del banco, con su
    retroalimentación por distractor y sin lo que la IA propuso sin verificar."""
    ids = [str(p["id"]) for _, p in preguntas if autocorregible(p)]
    if not ids:
        return [], ""
    nombres = sorted({s.name[:3] for s, p in preguntas if str(p["id"]) in ids})
    orden = [sys.executable, str(ALINEAMIENTO), "exportar", str(curso), *nombres, "--formato", "quiz"]
    r = subprocess.run(orden, capture_output=True, text=True)
    if r.returncode:
        return [], ""
    lista = (yaml.safe_load(r.stdout) or {}).get("quiz") or []
    quiz = [q for q in lista if str(q.get("id")) in ids]
    origen = f"docencia/scripts/alineamiento.py exportar {curso.name} {' '.join(nombres)} --formato quiz"
    return quiz, origen


# ---------------------------------------------------------------------------------------------------- los apuntes

ANFITRION = re.compile(r"Curso anfitri[oó]n\s*:?\**\s*(.*)$", re.I)
ENLACE = re.compile(r"\[([^\]]+)\]\(<?([^)>]+)>?\)")
TEMA_EN_TEXTO = re.compile(r"^\s*(\d+)[ .\-_](\d+)\b")
TEMA_EN_ARCHIVO = re.compile(r"/(\d+)-(\d+)-[^/]*\.md$")
CURSO_EN_RUTA = re.compile(r"cursos/([a-z0-9][a-z0-9_-]*)")


@lru_cache(maxsize=None)
def indice_apuntes(raiz: str) -> tuple[tuple[str, str, str], ...]:
    """((curso, tema, ruta del apunte), …): cada tema que un apunte declara en su línea «Curso anfitrión»."""
    out = []
    base = Path(raiz)
    if not base.is_dir():
        return ()
    for md in sorted(base.rglob("*.md")):
        if md.name.startswith("00") or md.name == "README.md":
            continue
        try:
            texto = md.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for linea in texto.splitlines():
            m = ANFITRION.search(linea)
            if not m:
                continue
            for etiqueta, destino in ENLACE.findall(m.group(1)):
                c = CURSO_EN_RUTA.search(destino)
                t = TEMA_EN_ARCHIVO.search(destino) or TEMA_EN_TEXTO.match(etiqueta)
                if c and t:
                    out.append((c.group(1), f"{int(t.group(1))}.{int(t.group(2))}", str(md)))
    return tuple(out)


def ideas_del_apunte(md: Path) -> dict:
    """Lo que el apunte ordena, sin copiar su texto: encabezados, términos del glosario y dónde están sus ejemplos y
    chequeos (para volver a ellos), con la obra que estudia."""
    fm, cuerpo = frontmatter(md.read_text(encoding="utf-8"))
    ideas, apoyo, conceptos = [], [], []
    en_glosario = False
    for linea in cuerpo.splitlines():
        h = re.match(r"^(#{2,3})\s+(.*?)\s*$", linea)
        if h:
            titulo = re.sub(r"^[\d.]+\s*", "", h.group(2)).strip(" *")
            en_glosario = titulo.lower().startswith("glosario")
            rotulo = re.match(r"^([\d.]+)", h.group(2))
            if re.match(r"(?i)ejemplo|errores frecuentes|mini.?chequeo|chequeo", titulo):
                apoyo.append((f"§{rotulo.group(1)} " if rotulo else "") + titulo)
            elif not ANDAMIAJE.match(titulo) and len(h.group(1)) == 2 and titulo:
                ideas.append(titulo)
            continue
        if re.match(r"^\*\*Mini-chequeo", linea):
            apoyo.append("mini-chequeo")
        if en_glosario:
            c = re.match(r"^\|\s*([^|]+?)\s*\|", linea)
            if c and not set(c.group(1)) <= set("-: ") and c.group(1).lower() not in ("término", "termino"):
                conceptos.append(re.sub(r"[*_`]", "", c.group(1)).strip())
    return {"ruta": str(md), "titulo": str(fm.get("titulo") or md.stem), "calibre_id": fm.get("calibre_id"),
            "zotero_key": fm.get("zotero_key") or "", "ideas": ideas, "conceptos": conceptos,
            "apoyo": list(dict.fromkeys(apoyo))}


def apuntes_del_tema(ids_curso: set[str], tid: str) -> list[dict]:
    rutas = sorted({r for c, t, r in indice_apuntes(str(notas_cursos())) if c in ids_curso and t == tid})
    return [ideas_del_apunte(Path(r)) for r in rutas]


# ---------------------------------------------------------------------------------------------------- curso tomado

def _curso_tomado():
    ruta = _ruta("PY_COMMON", env.PY_COMMON) / "curso_tomado.py"
    return _modulo("core_curso_tomado_leccion", ruta) if ruta.is_file() else None


def calibre():
    """Calibre en solo lectura, o None si no está."""
    db = _ruta("CALIBRE_DB", env.CALIBRE_DB)
    if not db.is_file():
        return None
    try:
        return sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.Error:
        return None


@lru_cache(maxsize=None)
def cursos_tomados(cid: str) -> tuple[dict, ...]:
    """Los cursos tomados que alimentan este curso (`docencia: <id>`), con sus módulos (obras de Calibre o los
    declarados), sin los abandonados."""
    ct = _curso_tomado()
    if ct is None:
        return ()
    out = []
    con = None
    try:
        for c in ct.cursos(notas_cursos()):
            d = c.get("datos") or {}
            if str(d.get("docencia") or "") != cid or d.get("estado") == "abandonado":
                continue
            if d.get("modulos"):
                mods = [{"id": str(m["id"]), "titulo": str(m.get("titulo") or m["id"]),
                         "calibre_id": m.get("calibre_id") if isinstance(m.get("calibre_id"), int) else None}
                        for m in d["modulos"] if isinstance(m, dict) and m.get("id")]
            elif d.get("coleccion"):
                con = con or calibre()
                mods = []
                if con is not None:
                    try:
                        mods = [{"id": ct._id_modulo(o, k), "titulo": o["titulo"], "calibre_id": o["calibre_id"]}
                                for k, o in enumerate(ct.obras_de(d["coleccion"], con))]
                    except sqlite3.Error:
                        mods = []
            else:
                mods = []
            out.append({"id": c["id"], "carpeta": c["carpeta"], "titulo": str(d.get("titulo") or c["id"]),
                        "institucion": str(d.get("institucion") or ""), "modulos": mods})
    finally:
        if con is not None:
            con.close()
    return tuple(out)


def modulos_del_tema(cid: str, tema: dict, obras_apunte: set) -> list[dict]:
    out = []
    for c in cursos_tomados(cid):
        for m in c["modulos"]:
            if m["calibre_id"] is not None and m["calibre_id"] in obras_apunte:
                por = "la obra del apunte"
            elif jaccard(tema["titulo"], m["titulo"]) >= UMBRAL_TITULO:
                por = "parecido de título"
            else:
                continue
            out.append({"curso": c["id"], "curso_titulo": c["titulo"], "institucion": c["institucion"], "modulo": m["id"],
                        "titulo": m["titulo"], "calibre_id": m["calibre_id"], "por": por})
    return out


# ---------------------------------------------------------------------------------------------------- fichas

@lru_cache(maxsize=None)
def indice_fichas(raiz: str) -> tuple[dict, ...]:
    """Las fichas propias de una carpeta (frontmatter): de los escritos (`<familia>/<escrito>/fuentes/fichas/`) o de un
    curso tomado (`<curso>/fuentes/fichas/`). Solo su archivo, tipo, obra, página, tema y verificación: nunca su texto."""
    out = []
    for base in (Path(raiz),):
        for f in sorted(list(base.glob("*/*/fuentes/fichas/*.md")) + list(base.glob("fuentes/fichas/*.md"))):
            if f.name.startswith("00-") or f.name == "README.md":
                continue
            try:
                fm, _ = frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if not fm:
                continue
            ver = fm.get("verificacion")
            out.append({"ruta": str(f), "tipo": str(fm.get("tipo") or "").replace("ficha_", ""),
                        "calibre_id": fm.get("calibre_id") if isinstance(fm.get("calibre_id"), int) else None,
                        "pagina": str(fm.get("pagina") or ""), "tema": str(fm.get("tema") or ""),
                        "verificacion": str(ver.get("estado") if isinstance(ver, dict) else ver or "")})
    return tuple(out)


def fichas_del_tema(cid: str, tid: str, obras: set) -> list[dict]:
    raices = [str(_ruta("WRITING_DIR", env.WRITING_DIR))] + [c["carpeta"] for c in cursos_tomados(cid)]
    tomados = tuple(c["carpeta"] for c in cursos_tomados(cid))
    out = []
    for f in (x for r in raices for x in indice_fichas(r)):
        de_un_tomado = f["ruta"].startswith(tomados) if tomados else False
        if (f["calibre_id"] is not None and f["calibre_id"] in obras) or (de_un_tomado and f["tema"] == tid):
            out.append(f)
    return out


# ---------------------------------------------------------------------------------------------------- la propuesta

def titulos_calibre(ids: list[int]) -> dict[int, str]:
    con = calibre()
    if con is None or not ids:
        return {}
    try:
        filas = con.execute(f"SELECT id, title FROM books WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
        return {i: t for i, t in filas}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def proponer(curso_arg: str | Path, tid: str) -> dict:
    """La propuesta de la lección del tema `tid`: un dict por sección guía y `hay` (si algo es propio del tema).

    Lanza KeyError si el tema no existe en curso.yml."""
    curso = curso_dir(curso_arg)
    cy = leer_yaml(curso / "curso.yml")
    cid = str(cy.get("id") or curso.name)
    tema = next((t for t in temas_de(cy) if t["id"] == str(tid)), None)
    if tema is None:
        raise KeyError(f"{cid} no tiene el tema {tid}")
    al = cy.get("alineamiento") or {}
    resultados = {str(r["id"]): r for r in al.get("resultados") or [] if isinstance(r, dict) and r.get("id")}
    preguntas = preguntas_del_tema(curso, tema["id"])
    usados = [r for r in resultados if r in {str(p.get("resultado")) for _, p in preguntas}]
    quiz, quiz_origen = quiz_del_tema(curso, preguntas)
    apuntes = apuntes_del_tema(ids_del_curso(cy, curso), tema["id"])
    obras_apunte = {a["calibre_id"] for a in apuntes if isinstance(a["calibre_id"], int)}
    modulos = modulos_del_tema(cid, tema, obras_apunte)
    ses_tema = sorted({s for s, _ in preguntas})
    biblio_ses = []
    for s in ses_tema:
        for b in leer_yaml(s / "sesion.yml").get("bibliografia") or []:
            if isinstance(b, int) and b not in biblio_ses:
                biblio_ses.append(b)
    obras = obras_apunte | {m["calibre_id"] for m in modulos if m["calibre_id"]} | set(biblio_ses)
    fichas = fichas_del_tema(cid, tema["id"], obras)
    titulos = titulos_calibre(sorted(set(biblio_ses) | obras_apunte))
    fuentes = []
    for a in apuntes:
        if isinstance(a["calibre_id"], int):
            fuentes.append({"calibre_id": a["calibre_id"], "titulo": titulos.get(a["calibre_id"], ""),
                            "por": "la obra que estudia tu apunte"})
    for m in modulos:
        if m["calibre_id"]:
            fuentes.append({"calibre_id": m["calibre_id"], "titulo": m["titulo"],
                            "por": f"módulo {m['modulo']} del curso tomado «{m['curso_titulo']}»: se cita, no se copia"})
    for b in biblio_ses:
        fuentes.append({"calibre_id": b, "titulo": titulos.get(b, ""), "por": "bibliografía de la sesión del tema"})
    for b in cy.get("bibliografia") or []:
        if isinstance(b, dict) and b.get("calibre_id"):
            fuentes.append({"calibre_id": b["calibre_id"], "titulo": str(b.get("titulo") or ""), "por": "bibliografía del curso"})
    vistas, unicas = set(), []
    for f in fuentes:
        if f["calibre_id"] not in vistas:
            vistas.add(f["calibre_id"])
            unicas.append(f)
    recursos = [r for r in tema.get("recursos") or [] if isinstance(r, dict)]
    ejercicios = [(s.name[:3], p) for s, p in preguntas if not autocorregible(p)]
    prop = {
        "curso": cid, "curso_titulo": str(cy.get("titulo") or cid), "tema": tema["id"], "titulo": tema["titulo"],
        "objetivos": [dict(resultados[r], id=r) for r in usados],
        "candidatos": [] if usados else [dict(r, id=k) for k, r in resultados.items()],
        "apuntes": apuntes, "modulos": modulos, "fichas": fichas, "fuentes": unicas, "recursos": recursos,
        # un dataset va con el tema si su `uso` nombra una sesión del tema (o no nombra ninguna)
        "datasets": [d for d in cy.get("datasets") or [] if isinstance(d, dict) and ses_tema and (
            not re.search(r"\bs\d\d\b", str(d.get("uso") or "")) or any(s.name[:3] in str(d.get("uso")) for s in ses_tema))],
        "sesiones": [{"sesion": s.name, "artefacto": str(leer_yaml(s / "sesion.yml").get("artefacto") or "")} for s in ses_tema],
        "ejercicios": [{"id": str(p["id"]), "sesion": n, "tipo": p.get("tipo"), "enunciado": str(p.get("enunciado", ""))}
                       for n, p in ejercicios],
        "quiz": quiz, "quiz_origen": quiz_origen,
    }
    prop["hay"] = bool(prop["objetivos"] or apuntes or modulos or fichas or preguntas or recursos)
    return prop


# ---------------------------------------------------------------------------------------------------- texto

def _limpio(t) -> str:
    """Texto seguro dentro de un comentario HTML de un .qmd: sin cierre de comentario ni shortcodes de Quarto."""
    t = " ".join(str(t).split())
    return t.replace("-->", "→").replace("<!--", "‹!").replace("{{<", "{ {<").replace(">}}", "> }}")


def lineas(prop: dict) -> dict[str, list[str]]:
    """Por sección guía, las líneas de la propuesta (sin marcas de comentario: quien las inserta decide la forma)."""
    s = {k: [] for k in SECCIONES}
    cid = prop["curso"]
    if prop["objetivos"]:
        s["Objetivos"].append(f"Resultados del alineamiento de {cid} que trabaja el tema (por las preguntas del banco que lo declaran):")
        s["Objetivos"] += [f"- {r['id']} ({r.get('nivel', '')}): {_limpio(r.get('enunciado', ''))}" for r in prop["objetivos"]]
        s["Objetivos"].append("Escribe de tres a cinco objetivos observables de la lección que los concreten.")
    elif prop["candidatos"]:
        s["Objetivos"].append(f"Ninguna pregunta del banco declara este tema (`tema: \"{prop['tema']}\"` en recuperacion.yml). "
                              f"Resultados del curso, como candidatos: " + "; ".join(
                                  f"{r['id']} ({r.get('nivel', '')})" for r in prop["candidatos"]) + ". Elige los que trabaja.")
    for a in prop["apuntes"]:
        rel = _rel(a["ruta"])
        if a["ideas"]:
            s["Desarrollo"].append(f"Ideas que ordena tu apunte {rel} (para escribirlas con tus palabras; el apunte no se copia):")
            s["Desarrollo"] += [f"- {_limpio(i)}" for i in a["ideas"]]
        if a["conceptos"]:
            s["Desarrollo"].append("Conceptos que el apunte define: " + ", ".join(_limpio(c) for c in a["conceptos"]) + ".")
        ej = [x for x in a["apoyo"] if re.search(r"(?i)ejemplo|errores", x)]
        ch = [x for x in a["apoyo"] if re.search(r"(?i)chequeo", x)]
        if ej:
            s["Ejemplos"].append(f"Tu apunte {rel} tiene " + "; ".join(_limpio(x) for x in ej)
                                 + ": vuelve a ellos y escribe ejemplos propios (los errores frecuentes sirven de distractores del banco).")
        if ch:
            s["Ejercicios"].append(f"Tu apunte {rel} trae un chequeo de recuperación: inspírate en él y escribe los tuyos.")
    por_curso: dict[str, list[dict]] = {}
    for m in prop["modulos"]:
        por_curso.setdefault(m["curso"], []).append(m)
    for ms in por_curso.values():
        s["Desarrollo"].append(f"Lo estudiaste en el curso tomado «{_limpio(ms[0]['curso_titulo'])}»"
                               + (f" ({_limpio(ms[0]['institucion'])})" if ms[0]["institucion"] else "") + ": " + "; ".join(
                                   f"{m['modulo']} «{_limpio(m['titulo'])}»" + (f" (Calibre {m['calibre_id']})" if m["calibre_id"] else "")
                                   + f", por {m['por']}" for m in ms) + ". Es material ajeno: se cita, no se copia.")
    if prop["fichas"]:
        s["Desarrollo"].append(f"Tus fichas de esas obras ({len(prop['fichas'])}), por obra: " + "; ".join(
            _fichas_de_una_obra(cid, fs, prop) for cid, fs in _por_obra(prop["fichas"])).rstrip(".…") + ".")
    for x in prop["sesiones"]:
        if x["artefacto"]:
            s["Ejemplos"].append(f"La sesión {x['sesion']} trabaja el tema: su {x['artefacto']} puede dar un ejemplo resuelto.")
    if prop["datasets"]:
        s["Ejemplos"].append("Datos del curso para los ejemplos (datafw): " + "; ".join(
            f"{_limpio(d.get('clave', ''))}" + (f" ({_limpio(d['uso'])})" if d.get("uso") else "") for d in prop["datasets"]) + ".")
    if prop["ejercicios"]:
        s["Ejercicios"].append("Preguntas abiertas del banco sobre el tema (tuyas; se corrigen en la puesta en común):")
        s["Ejercicios"] += [f"- {e['id']} ({e['sesion']}): {_limpio(e['enunciado'])}" for e in prop["ejercicios"]]
    if prop["quiz"]:
        s["Autoevaluación"].append(f"El `quiz:` del frontmatter ({len(prop['quiz'])} preguntas) es una vista del banco: "
                                   f"`{prop['quiz_origen']}`, solo las del tema. Se cambia en recuperacion.yml, no aquí.")
    elif prop["hay"]:
        s["Autoevaluación"].append(f"El banco no tiene preguntas del tema que se corrijan solas: declara `tema: \"{prop['tema']}\"` "
                                   "en las de opción, vf o numérica con `valor` de recuperacion.yml.")
    if prop["fuentes"]:
        s["Recursos"].append("Fuentes por su número de Calibre:")
        s["Recursos"] += [f"- Calibre {f['calibre_id']}" + (f" «{_limpio(f['titulo'])}»" if f["titulo"] else "") + f" ({f['por']})"
                          for f in prop["fuentes"]]
    for r in prop["recursos"]:
        nombre = r.get("nombre") or r.get("titulo") or r.get("modelo") or r.get("ruta") or ""
        s["Recursos"].append(f"- {r.get('tipo', 'recurso')}: {_limpio(nombre)}" + (f" ({_limpio(r['archivo'])})" if r.get("archivo") else ""))
    return s


def _por_obra(fichas: list[dict]) -> list[tuple]:
    """Las fichas agrupadas por su obra (`calibre_id`; las de un curso tomado sin obra, al final), en orden de aparición."""
    grupos: dict = {}
    for f in fichas:
        grupos.setdefault(f["calibre_id"], []).append(f)
    return sorted(grupos.items(), key=lambda kv: kv[0] is None)


def _fichas_de_una_obra(cid, fs: list[dict], prop: dict, max_paginas: int = 6) -> str:
    """«Calibre N «título»: 42 fichas (textual 30, …) en <carpeta>, p. 13, 19…»: de qué obra son y dónde están, sin
    listar cada archivo (con muchas, la lista tapaba lo demás de la propuesta)."""
    titulo = next((x["titulo"] for x in prop.get("fuentes") or [] if x["calibre_id"] == cid and x.get("titulo")), "")
    obra = (f"Calibre {cid}" + (f" «{_limpio(titulo)}»" if titulo else "")) if cid is not None else "del curso tomado, por tema"
    if len(fs) <= 3:
        return obra + ": " + ", ".join(_rel(f["ruta"]) + (f" p. {f['pagina']}" if f["pagina"] else "") for f in fs)
    tipos: dict = {}
    for f in fs:
        tipos[f["tipo"] or "sin tipo"] = tipos.get(f["tipo"] or "sin tipo", 0) + 1
    carpetas = sorted({_rel(str(Path(f["ruta"]).parent)) for f in fs})
    paginas = sorted({f["pagina"] for f in fs if f["pagina"]}, key=lambda x: (len(x), x))
    return (f"{obra}: {len(fs)} fichas (" + ", ".join(f"{k} {v}" for k, v in sorted(tipos.items(), key=lambda kv: -kv[1]))
            + ") en " + ", ".join(carpetas)
            + (f", p. {', '.join(paginas[:max_paginas])}" + ("…" if len(paginas) > max_paginas else "") if paginas else ""))


def _rel(ruta: str) -> str:
    for raiz in (_ruta("DOCS_ROOT", env.DOCS_ROOT),):
        try:
            return str(Path(ruta).relative_to(raiz))
        except ValueError:
            pass
    return ruta


def resumen(prop: dict) -> str:
    partes = [f"objetivos {len(prop['objetivos'])}", f"apuntes {len(prop['apuntes'])}", f"módulos {len(prop['modulos'])}",
              f"fichas {len(prop['fichas'])}", f"fuentes {len(prop['fuentes'])}", f"quiz {len(prop['quiz'])}"]
    return " · ".join(partes)


def markdown(prop: dict) -> str:
    out = [f"# Propuesta para la lección {prop['tema']} de {prop['curso_titulo']}: {prop['titulo']}", "",
           "Estructura, preguntas y fuentes; el texto es del autor. Nada de material ajeno se copia.", ""]
    for sec, ls in lineas(prop).items():
        out += [f"## {sec}", ""] + (ls or ["(nada propio del tema todavía)"]) + [""]
    if prop["quiz"]:
        out += ["```yaml", yaml.safe_dump({"quiz": prop["quiz"]}, allow_unicode=True, sort_keys=False, width=120).rstrip(), "```", ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------- órdenes

def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("proponer", "listar"):
        print(__doc__, file=sys.stderr)
        return 2
    args = list(argv[1:])
    formato = "md"
    if "--formato" in args:
        i = args.index("--formato")
        formato = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    if argv[0] == "proponer":
        if len(args) != 2 or formato not in ("md", "json"):
            print(__doc__, file=sys.stderr)
            return 2
        try:
            prop = proponer(args[0], args[1])
        except KeyError as e:
            print(f"[XX] {e.args[0]}", file=sys.stderr)
            return 1
        print(json.dumps(prop, ensure_ascii=False, indent=2, default=str) if formato == "json" else markdown(prop))
        return 0
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    curso = curso_dir(args[0])
    cy = leer_yaml(curso / "curso.yml")
    con = 0
    for t in temas_de(cy):
        prop = proponer(curso, t["id"])
        con += prop["hay"]
        print(f"  {t['id']:6} {'propuesta' if prop['hay'] else 'vacía    '}  {resumen(prop)}  «{t['titulo']}»")
    print(f"{cy.get('id', curso.name)}: {con} de {len(temas_de(cy))} temas con algo propio que proponer")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
