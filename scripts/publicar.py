#!/usr/bin/env python3
"""publicar.py — una sola orden para publicar un dictado o algunas de sus sesiones (plan «aprender y enseñar», fase 5.5).

Objetivo: que publicar no pida recordar cinco órdenes en dos repos ni su orden. Esta orden hace el recorrido completo,
  en el orden en que cada paso necesita al anterior, y al final dice qué cambió y qué le falta al autor para publicar.
Recorrido (cada paso llama al dueño de ese trabajo; ninguno se rehace aquí):
  1. comprobar   el estándar de cada curso del dictado: `validate.sh CURSO` y `alineamiento.py verificar CURSO`.
                 Con un error no se escribe nada.
  2. congelar    cada sesión elegida: `publish-session.sh DICTADO CURSO NN` (su versión del estudiante, el banco sin
                 claves de `alineamiento.py banco … --estudiante`, el mazo de `alineamiento.py mazo`, la hoja Cornell y el
                 tag `dictado/<clave>/<sesion>`). Una sesión ya congelada se deja, salvo con --refrescar.
  3. enlazar     la edición en el pub del curso, por hardlink: `publish-web.sh DICTADO` (`_ediciones/<dictado>/`).
  4. lecciones   las lecciones de cada curso con `temario: revisado`: `web/scripts/cursos.py --curso CURSO`, con la
                 propuesta de cada esqueleto y su `quiz:`, que es `alineamiento.py exportar CURSO sNN --formato quiz`.
  5. mapa        el mapa de lecciones toma lo declarado: `contenido/migracion/mapa-lecciones.py`.
  6. render      el render del pub (solo HTML): `web/_pubs/<pub>/scripts/render.sh`.
  7. vitrina     la vitrina del aula: `web/_aula/scripts/publicar.sh <pub>` (construye, prueba rutas y enlaces y copia
                 `dist/<pub>/` a `_pubs/<pub>/_vitrina/`).
Sin --aplicar, simula: cada paso corre la simulación de su dueño (los pasos 6 y 7, que solo construyen, se describen);
  como nada se escribe, un paso simulado no ve lo que haría el anterior (p. ej. `publish-web` dice «SIN MÓDULO»).
  Con --aplicar escribe, en orden, y se detiene en el primer paso que falle.
Límite (no se negocia): no confirma ni empuja. Empujar `web` y sus pubs dispara Netlify, y eso lo decide el autor; la
  orden termina diciendo los commits y el push que faltan. No llama a ningún servicio externo. Un dictado en
  `estado: borrador` (con datos `por_confirmar`) no se publica con --aplicar salvo con --borrador.
Rutas por core/env.py (INDEX_DIR para la web y sus pubs); el contenido es el submódulo `contenido/` del framework.

Uso:
  python3 scripts/publicar.py DICTADO [SESION…] [--aplicar] [--refrescar] [--hasta PASO] [--borrador]
DICTADO: clave o ruta (contenido/dictados/<clave>). SESION: `sNN`, `NN`, el nombre de la carpeta, `curso/sNN` o el `web`
  de la sesión en dictado.yml; sin sesiones, todas las del dictado. --hasta: congelar | enlazar | lecciones | mapa |
  render | vitrina (por omisión, vitrina): lo que queda después se lista como pendiente.
Salida: 0 bien · 1 un paso falló o el estándar no pasa · 2 error de uso.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FW = Path(__file__).resolve().parents[1]
SCRIPTS = FW / "scripts"
CONTENIDO = FW / "contenido"
_d = FW
while _d != _d.parent and not (_d / "core" / "env.py").is_file():
    _d = _d.parent
sys.path.insert(0, str(_d / "core"))
import env  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import areas  # noqa: E402

WEB = Path(env.INDEX_DIR)
PUBS = WEB / "_pubs"
PASOS = ("comprobar", "congelar", "enlazar", "lecciones", "mapa", "render", "vitrina")


# ---------------------------------------------------------------------------------------------------- lectura

def leer(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def dictado_dir(arg: str) -> Path | None:
    for cand in (Path(arg), CONTENIDO / "dictados" / arg):
        if (cand / "dictado.yml").is_file():
            return cand.resolve()
    return None


def curso_dir(slug: str) -> Path:
    return CONTENIDO / "cursos" / slug


def elegir(sesiones: list[dict], pedidas: list[str]) -> list[dict]:
    """Las sesiones del dictado que se piden (todas, si no se pide ninguna). SystemExit si una no existe o es ambigua."""
    if not pedidas:
        return sesiones
    out = []
    for q in pedidas:
        curso, _, ses = q.rpartition("/")
        ses = ses.lstrip("s").zfill(2) if ses.lstrip("s").isdigit() else ses
        cands = [s for s in sesiones if (not curso or s["curso"] == curso) and
                 (s["sesion"] == ses or s.get("web") == ses or s["sesion"][1:3] == ses)]
        if len(cands) != 1:
            raise SystemExit(f"La sesión «{q}» {'no está' if not cands else 'es ambigua'} en el dictado "
                             f"(sesiones: {', '.join(s['curso'] + '/' + s['sesion'] for s in sesiones)})")
        if cands[0] not in out:
            out.append(cands[0])
    return out


def estado_git(repo: Path) -> set[str]:
    """Las líneas de `git status --porcelain` del repo (vacío si no es repo): para decir qué cambió esta orden."""
    if not (repo / ".git").exists():
        return set()
    r = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--ignore-submodules=dirty"],
                       capture_output=True, text=True)
    return set(r.stdout.splitlines()) if r.returncode == 0 else set()


def etiquetas(repo: Path, clave: str) -> set[str]:
    if not (repo / ".git").exists():
        return set()
    r = subprocess.run(["git", "-C", str(repo), "tag", "--list", f"dictado/{clave}/*"], capture_output=True, text=True)
    return set(r.stdout.split())


# ---------------------------------------------------------------------------------------------------- pasos

def corto(x: str) -> str:
    """Una ruta o una orden, legible: relativa a la raíz del ecosistema, y `python3` por el intérprete."""
    raiz = str(Path(env.DOCS_ROOT)) + "/"
    return "python3" if x == sys.executable else x.replace(raiz, "")


@dataclass
class Informe:
    aplicar: bool
    fallos: int = 0
    paso: int = 0                      # el paso en curso
    paso_fallido: int = 0              # el primero que falló
    pendientes: list[str] = field(default_factory=list)

    def correr(self, titulo: str, orden: list[str], cwd: Path | None = None, ok=(0,)) -> bool:
        print(f"  $ {' '.join(corto(x) for x in orden)}")
        r = subprocess.run(orden, capture_output=True, text=True, cwd=cwd)
        for linea in (r.stdout + r.stderr).rstrip("\n").splitlines():
            print(f"    {corto(linea)}")
        if r.returncode not in ok:
            print(f"  ✖ {titulo}: salió con {r.returncode}")
            self.fallos += 1
            self.paso_fallido = self.paso_fallido or self.paso
            return False
        return True


def paso(inf: Informe, n: int, nombre: str, que: str) -> None:
    inf.paso = n
    print(f"\n== {n}. {nombre}: {que}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dictado")
    ap.add_argument("sesiones", nargs="*")
    ap.add_argument("--aplicar", action="store_true", help="escribe (sin él, simula)")
    ap.add_argument("--refrescar", action="store_true", help="vuelve a congelar las sesiones ya publicadas")
    ap.add_argument("--hasta", choices=PASOS[1:], default="vitrina", help="el último paso que se hace")
    ap.add_argument("--borrador", action="store_true", help="publica aunque el dictado siga en borrador")
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 2
    dictado = dictado_dir(a.dictado)
    if dictado is None:
        print(f"No es un dictado (falta dictado.yml): {a.dictado}", file=sys.stderr)
        return 2
    d = leer(dictado / "dictado.yml")
    clave = dictado.name
    if d.get("legado"):
        print(f"{clave}: dictado legado (sus fuentes no están en el framework); no se publica.")
        return 0
    try:
        elegidas = elegir(list(d.get("sesiones") or []), a.sesiones)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    cursos = list(dict.fromkeys(s["curso"] for s in elegidas))
    cursos_dictado = list(d.get("cursos") or []) or cursos
    pub = areas.pub_de(curso_dir(cursos_dictado[0]) / "curso.yml")
    pubs_cursos = {c: areas.pub_de(curso_dir(c) / "curso.yml") for c in cursos}
    hasta = PASOS.index(a.hasta)
    inf = Informe(a.aplicar)
    modo = "APLICAR" if a.aplicar else "SIMULACIÓN"
    print(f"{modo} · {clave} · {len(elegidas)} de {len(d.get('sesiones') or [])} sesiones · pub de la edición: {pub or '—'}")
    if d.get("estado") == "borrador" or d.get("por_confirmar"):
        faltan = "; ".join(str(x) for x in d.get("por_confirmar") or [])
        print("  aviso: el dictado está en borrador" + (f" (por confirmar: {faltan})" if faltan else "")
              + (". Con --aplicar no se publica sin --borrador." if not a.borrador else "; se publica con --borrador."))
        if a.aplicar and not a.borrador:
            return 1
    if not pub or not (PUBS / pub).is_dir():
        print(f"  ✖ el curso {cursos_dictado[0]} no tiene pub (config/areas.yml) o el pub no existe: {pub}")
        return 1

    repos = {"docencia/contenido": CONTENIDO, f"web/_pubs/{pub}": PUBS / pub, "web": WEB}
    for c, p in pubs_cursos.items():
        if p and p != pub:
            repos[f"web/_pubs/{p}"] = PUBS / p
    antes = {k: estado_git(r) for k, r in repos.items()}
    tags_antes = etiquetas(CONTENIDO, clave)

    # 1. comprobar (solo lee: se corre igual al simular)
    paso(inf, 1, "comprobar", "el estándar de cada curso (validate.sh y alineamiento.py verificar)")
    for c in cursos:
        inf.correr(f"validate {c}", ["bash", str(SCRIPTS / "validate.sh"), str(curso_dir(c))])
        inf.correr(f"alineamiento {c}", [sys.executable, str(SCRIPTS / "alineamiento.py"), "verificar", str(curso_dir(c))])
    if inf.fallos:
        if a.aplicar:
            print("\n✖ El estándar no pasa: no se escribe nada. Corrige y vuelve a correr la orden.")
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 0)
        print("  ✖ el estándar no pasa: con --aplicar la orden se detendría aquí, sin escribir nada")

    # 2. congelar
    paso(inf, 2, "congelar", "cada sesión en publicacion/<web>/ con su tag (publish-session.sh)")
    for s in elegidas:
        nn = s["sesion"][1:3]
        modulo = dictado / "publicacion" / str(s.get("web"))
        orden = ["bash", str(SCRIPTS / "publish-session.sh"), str(dictado), s["curso"], nn]
        if a.aplicar and modulo.exists() and not a.refrescar:
            print(f"  = {s['curso']}/{s['sesion']}: ya congelada en publicacion/{modulo.name} (--refrescar la rehace)")
            continue
        if not a.aplicar:
            orden.append("--simular")
        elif a.refrescar:
            orden.append("--refrescar")
        if not inf.correr(f"congelar {s['sesion']}", orden) and a.aplicar:
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 2)
    if hasta < PASOS.index("enlazar"):
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 2)

    # 3. enlazar
    paso(inf, 3, "enlazar", f"la edición en web/_pubs/{pub}/_ediciones/{clave}/ por hardlink (publish-web.sh)")
    orden = ["bash", str(SCRIPTS / "publish-web.sh"), str(dictado)] + (["--aplicar"] if a.aplicar else [])
    # al simular, «sesiones sin módulo» (salida 1) es lo esperable: la congelación no se hizo
    if not inf.correr("enlazar", orden, ok=(0,) if a.aplicar else (0, 1)) and a.aplicar:
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 3)
    if hasta < PASOS.index("lecciones"):
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 3)

    # 4. lecciones
    paso(inf, 4, "lecciones", "una lección por tema, con su propuesta y su quiz del banco (web/scripts/cursos.py)")
    cursos_py = WEB / "scripts" / "cursos.py"
    for c in cursos:
        if leer(curso_dir(c) / "curso.yml").get("temario") != "revisado":
            print(f"  = {c}: su temario no está revisado (`temario: revisado`): sin lecciones generadas")
            continue
        if not cursos_py.is_file():
            print(f"  = no hay {cursos_py}: las lecciones quedan pendientes")
            inf.pendientes.append(f"generar las lecciones de {c}: python3 web/scripts/cursos.py --curso {c} --aplicar")
            continue
        orden = [sys.executable, str(cursos_py), "--curso", c] + (["--aplicar"] if a.aplicar else [])
        if not inf.correr(f"lecciones {c}", orden) and a.aplicar:
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 4)
    if hasta < PASOS.index("mapa"):
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 4)

    # 5. mapa
    paso(inf, 5, "mapa", "el mapa de lecciones toma lo declarado (contenido/migracion/mapa-lecciones.py)")
    mapa = CONTENIDO / "migracion" / "mapa-lecciones.py"
    if mapa.is_file():
        if not inf.correr("mapa", [sys.executable, str(mapa)] + (["--aplicar"] if a.aplicar else [])) and a.aplicar:
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 5)
    else:
        print(f"  = no hay {mapa}: se salta")
    if hasta < PASOS.index("render"):
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 5)

    # 6. render y 7. vitrina: solo construyen; al simular se describen
    sitios = list(dict.fromkeys([pub] + [p for p in pubs_cursos.values() if p]))
    paso(inf, 6, "render", "el pub, solo HTML (scripts/render.sh del pub)")
    for p in sitios:
        render = PUBS / p / "scripts" / "render.sh"
        if not a.aplicar:
            print(f"  renderizaría web/_pubs/{p} con scripts/render.sh" + ("" if render.is_file() else " (que el pub no tiene)"))
            continue
        if not render.is_file():
            print(f"  ✖ web/_pubs/{p} no tiene scripts/render.sh (el tema se propaga con web/scripts/sync-theme-pubs.sh)")
            inf.fallos += 1
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 6)
        if not inf.correr(f"render {p}", ["bash", str(render)], cwd=PUBS / p):
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 6)
    if hasta < PASOS.index("vitrina"):
        return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 6)
    paso(inf, 7, "vitrina", "la vitrina del aula en _pubs/<pub>/_vitrina/ (web/_aula/scripts/publicar.sh)")
    aula = WEB / "_aula" / "scripts" / "publicar.sh"
    for p in sitios:
        if not a.aplicar:
            print(f"  construiría la vitrina de {p}: bash {corto(str(aula))} {p} --aplicar (build de Astro, prueba de rutas y de "
                  "enlaces, rsync a _vitrina/)" + ("" if aula.is_file() else "; el aula no está"))
            continue
        if not aula.is_file():
            print(f"  ✖ no está el aula ({aula})")
            inf.fallos += 1
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 7)
        if not inf.correr(f"vitrina {p}", ["bash", str(aula), p, "--aplicar"]):
            return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 7)
    return terminar(inf, repos, antes, clave, tags_antes, pub, pubs_cursos, d, a, 7)


# ---------------------------------------------------------------------------------------------------- cierre

def terminar(inf: Informe, repos: dict[str, Path], antes: dict[str, set], clave: str, tags_antes: set, pub: str,
             pubs_cursos: dict, d: dict, a, hecho: int) -> int:
    """Qué cambió esta orden (por repo, comparando `git status` antes y después) y qué falta para publicar."""
    print(f"\n== Resumen ({'aplicado' if a.aplicar else 'simulación: nada se escribió'})")
    cambiados = set()
    for nombre, repo in repos.items():
        nuevos = sorted(estado_git(repo) - antes[nombre])
        if nuevos:
            cambiados.add(nombre)
            print(f"  {nombre}: {len(nuevos)} cambio(s)")
            for x in nuevos[:15]:
                print(f"    {x}")
            if len(nuevos) > 15:
                print(f"    … y {len(nuevos) - 15} más")
    nuevos_tags = sorted(etiquetas(CONTENIDO, clave) - tags_antes)
    if nuevos_tags:
        print(f"  tags nuevos en docencia/contenido: {', '.join(nuevos_tags)}")
    if a.aplicar and not cambiados and not nuevos_tags:
        print("  nada cambió en los repos (el producto de publicacion/ está fuera de git)")
    # lo que falta: lo que esta orden no hizo y lo que nunca hace (commits y push)
    falta = list(inf.pendientes)
    if inf.fallos:
        falta.insert(0, f"resolver el fallo del paso {inf.paso_fallido} ({PASOS[inf.paso_fallido - 1]}, arriba) y volver a correr la orden")
    if not a.aplicar:
        falta.insert(0, f"correr la orden con --aplicar (python3 docencia/scripts/publicar.py {clave} … --aplicar)")
    if d.get("estado") == "borrador" or d.get("por_confirmar"):
        falta.insert(0, "confirmar los datos `por_confirmar` del dictado y pasarlo a `estado: activo` (estándar §4)")
    if a.aplicar and hecho < len(PASOS):
        resto = ", ".join(f"{n + 1}. {PASOS[n]}" for n in range(max(hecho, 1), len(PASOS)))
        falta.append(f"los pasos que no se hicieron ({resto}): python3 docencia/scripts/publicar.py {clave} --aplicar "
                     "(lo ya hecho se deja: una sesión congelada no se rehace sin --refrescar)")
    sitios = list(dict.fromkeys([pub] + [p for p in pubs_cursos.values() if p]))
    tras = "" if a.aplicar else " (tras --aplicar)"
    sucios = {n for n, r in repos.items() if estado_git(r)}   # lo que hay sin confirmar ahora, de esta orden o de antes

    def previo(nombre: str) -> str:
        return (" (ojo: ya tenía cambios sin confirmar antes de esta orden; los que no son de ella se revisan aparte)"
                if antes.get(nombre) else "")
    if not a.aplicar or "docencia/contenido" in sucios or nuevos_tags:
        falta.append(f"confirmar en docencia/contenido lo que cambió{tras} (mapa de lecciones, curso.yml o notas movidas) y "
                     "mover el puntero del submódulo en docencia; los tags `dictado/…` viajan con `git push --tags`"
                     + previo("docencia/contenido"))
    for p in sitios:
        if not a.aplicar or f"web/_pubs/{p}" in sucios:
            falta.append(f"confirmar en web/_pubs/{p}{tras} (_ediciones, lecciones, _site, _vitrina, netlify.toml) y mover su "
                         f"puntero en el hub (git -C web add _pubs/{p} && git -C web commit)" + previo(f"web/_pubs/{p}"))
    falta.append("empujar, cuando el autor lo decida (dispara Netlify): "
                 + "; ".join(f"bash web/scripts/publicar.sh --pub {p} --aplicar" for p in sitios)
                 + "; y el hub, bash web/scripts/publicar.sh --hub --aplicar")
    print("\n== Qué falta para publicar")
    for i, x in enumerate(falta, 1):
        print(f"  {i}. {x}")
    return 1 if inf.fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
