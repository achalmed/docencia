---
tipo: readme
estado: activo
---
# scripts/ — la automatización del framework: crear, compilar, validar, generar y publicar

Dueña de todo lo que se ejecuta. Patrón fijo: el script de entrada **solo orquesta**; la lógica
compartida está en `lib/common.sh` y los parámetros ajustables, en `config/course.yml`. Los scripts
Bash resuelven el repo desde su propia ubicación (`lib/common.sh`); `temario.py`, `enlazar.py` y
`publicar-web.py` toman la raíz y las carpetas del hub, de `prompts` y de las tareas de `core/env.py`
(`DOCS_ROOT`, `INDEX_DIR`, `PROMPTS_DIR`, `TASKS_DIR`), y la
clave `compilador:` de `config/course.yml` escribe la ruta del compilador universal.

Todos los argumentos `CURSO` y `DICTADO` aceptan **slug o ruta** (`contenido/cursos/<slug>`,
`contenido/dictados/<clave>`).

## Uso

```bash
cd ~/Documents/docencia
./scripts/doctor.sh                       # lo primero ante cualquier duda
./scripts/validate.sh --todos             # el estándar en todos los cursos y dictados
bash -n scripts/<archivo>.sh              # comprobación de sintaxis: UN archivo por invocación
```

## Estructura

| Script | Qué hace | Uso |
|---|---|---|
| `lib/common.sh` | **la librería**: rutas (`FW_DIR`, `DOCENCIA_DIR`, `CURSOS_DIR`, `DICTADOS_DIR`, `INBOX_DIR`, `REGISTRO_DIR`), `yaml_get`, `config_get`, `slugify`, `latex_engine`, `compile_tex` y los resolutores `is_course`/`course_dir`/`dictado_dir`/`session_dir`/`list_*`/`session_artifact` | se carga con `source`; no se ejecuta |
| `new-course.sh` | crea un curso: solo `curso.yml` y `README.md` desde `scaffolds/curso/` | `./scripts/new-course.sh SLUG "Título" [--tipo asignatura\|herramienta\|nivelacion\|taller] [--area a,b] [--materia-web m]` |
| `alineamiento.py` | estándar §10: matriz de alineamiento verificada (resultado → evaluación → sesión), rúbricas analíticas en el formato común de escritura (`rubrica.schema.yml`, validadas con su `rubrica.py`), bancos de recuperación con repaso espaciado, política de IA, sesión activa, prueba antes y después; `generar` escribe el anexo, las tablas de rúbrica y `01-diseno/politica-ia.tex` (la sección del sílabo); `verificar` lo usa `validate.sh` | `python3 scripts/alineamiento.py verificar\|matriz\|rubrica\|calificar\|banco\|pre-post\|mazo\|generar CURSO …` (`--estudiante`: banco y pre-post sin claves; `mazo CURSO [sNN…] [--formato anki\|csv] [--salida RUTA]`: los bancos como mazo para Anki) |
| `areas.py` | el vocabulario cerrado de áreas (`config/areas.yml`) y el pub que aloja cada curso; `verificar` lo usa `validate.sh` | `python3 scripts/areas.py listar\|verificar [curso.yml…]\|pub CURSO` |
| `new-session.sh` | crea una sesión: `sesion.yml`, `guion.md` y el artefacto que exige el tipo (`clase`: el `deck.tex` autocontenido de `scaffolds/sesion/`, con el tema `tema_beamer` de `config/course.yml`, más la copia del logo) | `./scripts/new-session.sh CURSO NN "Título" [--tipo clase\|laboratorio\|taller\|evaluacion] [--quarto] [--artefacto NOMBRE]` |
| `new-dictado.sh` | crea un dictado: `dictado.yml` + la carpeta hermana en `registro/` | `./scripts/new-dictado.sh AAAA-ciclo INSTITUCION MATERIA "Título" [--web-edicion EDICION]` |
| `new-presentation.sh` | diapositivas `academic-beamer` (8 tipos) en la sesión; declara `artefacto` en `sesion.yml` | `./scripts/new-presentation.sh CURSO NN "Título" [--tipo TIPO]` |
| `new-evaluacion.sh` | evaluación `academic-exam` (12 plantillas) en `04-evaluaciones/<sub>/AAAAMMDD_sig.tex` | `./scripts/new-evaluacion.sh CURSO TIPO "Título" [--fecha AAAAMMDD]` |
| `new-report.sh` | documento de gestión `academic-report` en `01-diseno/` | `./scripts/new-report.sh CURSO silabo\|calendario\|nota-docente\|rubrica "Título"` |
| `build.sh` | compila **cualquier** `.tex` del framework con LuaLaTeX, en el modo pedido; si el documento cita, corre Biber (APA 7) con `BIBINPUTS` = su carpeta y la de `zotero.bib` | `./scripts/build.sh ARCHIVO.tex [--modo examen\|claves\|soluciones\|todos\|estudiante] [--clean]` (`estudiante`: talleres y guías `academic-report` sin `paradocente`, en `X-estudiante.pdf`) |
| `bib-zotero.py` | el `referencias.bib` de un documento, generado desde Zotero (solo lectura; claves de Better BibTeX citadas en el `.tex`); simula por omisión | `python3 scripts/bib-zotero.py ARCHIVO.tex [--aplicar]` |
| `build-session.sh` | compila el artefacto declarado en `sesion.yml` (`.tex` o `.qmd`) | `./scripts/build-session.sh CURSO NN` |
| `build-course.sh` | compila un curso entero | `./scripts/build-course.sh CURSO [--solo-sesiones]` |
| `clean.sh` | borra auxiliares de LaTeX (y los PDF con `--pdf`) | `./scripts/clean.sh [--pdf] [DIR]` |
| `validate.sh` | invariantes del estándar: lista cerrada de carpetas, sin vacías, artefacto por tipo, `guion.md`, núcleo del registro | `./scripts/validate.sh CURSO\|DICTADO\|--todos` |
| `stats.sh` | resumen de un curso por sesión: tipo · estado · artefacto · PDF · guion | `./scripts/stats.sh CURSO` |
| `doctor.sh` | entorno (git, lualatex, quarto, compilador universal) + `validate --todos` + los tres verificadores + binarios > 5 MB + remoto de `registro/` + `core/archivos.py` | `./scripts/doctor.sh` |
| `temario-generar.sh` | fachada Bash de `temario.py` | `./scripts/temario-generar.sh migrar\|generar\|verificar [--aplicar] [--que readme,web,skill,resumen] [contenido/cursos/<slug>…]` (rutas, no slugs) |
| `temario.py` | el generador de vistas del currículo desde `curso.yml`: README del curso, ficha web, temario del learning-skill, checklist de `tareas`; `proponer`, el `curso.yml` en borrador de un curso propio desde un curso tomado (estructura y fuentes por `calibre_id`, estándar §2) | ver `temario-generar.sh`; `python3 scripts/temario.py proponer CURSO_TOMADO [--slug S] [--area a,b] [--destino DIR] [--aplicar]` |
| `test_*.py` | la suite: el ítem del banco y sus exportaciones (`test_alineamiento.py`), los prompts de `prompts/05 docencia` que emiten el esquema (`test_emisores.py`) y `proponer` (`test_temario.py`) | `python3 -m pytest scripts/ -q` |
| `enlazar.py` | enlaza el currículo con lo que ya existe: posts de `web/_pubs`, modelos del laboratorio (`SIMULADORES_DIR`), bancos de `04-evaluaciones/` | `python3 scripts/enlazar.py posts\|simuladores\|examenes\|verificar [--aplicar]` |
| `publish-session.sh` | congela una sesión: tag `dictado/<clave>/<sesion>` + producto en `publicacion/<web>/` (git-ignorado): documentos de la sesión en su versión del estudiante, banco de recuperación sin claves, su mazo para Anki (`mazo.tsv`, en practice), hoja Cornell y `plantilla*.md` (estándar §10.7) | `./scripts/publish-session.sh DICTADO CURSO NN [--simular] [--refrescar]` |
| `publish-web.sh` | fachada de `publicar-web.py` | `./scripts/publish-web.sh DICTADO [--aplicar]` |
| `publicar.py` | **la orden única de publicación** (plan «aprender y enseñar», fase 5.5): comprobar el estándar (`validate.sh`, `alineamiento.py verificar`) → congelar cada sesión (`publish-session.sh`) → enlazar la edición (`publish-web.sh`) → las lecciones con su propuesta y su quiz (`web/scripts/cursos.py`) → el mapa de lecciones → el render del pub → la vitrina del aula (`web/_aula/scripts/publicar.sh`); simula sin `--aplicar` (cada paso, la simulación de su dueño), se detiene en el primer fallo y termina con lo que cambió y lo que falta; no confirma ni empuja; un dictado en borrador pide `--borrador` | `python3 scripts/publicar.py DICTADO [SESION…] [--aplicar] [--refrescar] [--hasta PASO] [--borrador]` |
| `leccion.py` | la propuesta de la lección de un tema (fase 4.3): resultados del alineamiento que trabaja (por las preguntas del banco con ese `tema`), ideas y conceptos de los apuntes que lo declaran en «Curso anfitrión», módulos del curso tomado y fichas propias por `calibre_id`, preguntas abiertas del banco, el `quiz:` de `alineamiento.py exportar` y las fuentes; solo lee, nunca copia texto ajeno; la escribe `web/scripts/cursos.py` | `python3 scripts/leccion.py proponer CURSO TEMA [--formato md\|json]` · `listar CURSO` |
| `test_leccion.py` · `test_publicar.py` | las pruebas de la propuesta (incluida la frontera, con textos centinela) y de la orden única (con --aplicar sobre un ecosistema de juguete en una carpeta temporal) | `python3 -m pytest scripts/ -q` |
| `publicar-web.py` | enlaza el producto de un dictado **por hardlink** en `web/_pubs/<pub>/_ediciones/<dictado>/<web>/`; crea `index.qmd`/`_links.md` solo si faltan | `python3 scripts/publicar-web.py DICTADO [--aplicar]` |
| `normalizar-archivos.py` | normativa de archivos en el framework y el contenido: registros, nombres, cabeceras, frontmatter, artefactos, `vendor/` | `python3 scripts/normalizar-archivos.py todo\|registros\|cursos\|nombres\|cabeceras\|frontmatter\|artefactos\|vendor [--aplicar] [--bitacora DIR]` |
| `normalizar-notas.py` | las notas de `02-contenido/` al régimen del vault: kebab-case y frontmatter, reescribiendo wikilinks y `archivo:` | `python3 scripts/normalizar-notas.py [--aplicar] [--bitacora DIR] [CURSO…]` |
| `new-period.sh` | **retirado** en M5: imprime el sustituto y sale con 2 | `./scripts/new-dictado.sh` en su lugar |

## Límite honesto

- **Nada de esto es un test.** `validate.sh` comprueba forma, no contenido: que la sesión tenga su
  artefacto no significa que el artefacto esté bien.
- **Sin `--aplicar` todo simula** en `temario.py`, `enlazar.py`, `publicar-web.py`, `publicar.py` y los dos
  normalizadores; `leccion.py` solo lee. Los `new-*.sh` y los `build-*.sh` sí escriben directamente.
- **`compile_tex` envía los `academic-*` a `build.sh`** y el resto al compilador universal del workspace;
  si la compilación falla, el compilador sale con 1 y deja el PDF anterior y los auxiliares en su sitio.
- **`bash -n` comprueba un archivo por invocación**: con varios argumentos solo mira el primero.
- **En zsh y con rutas con espacios** (`docencia`) se itera con `while read`, nunca con `for x in $(…)`.
- `__pycache__/` no se versiona; si aparece, se borra.
