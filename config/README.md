---
tipo: readme
estado: activo
---
# config/ — los datos del docente y la paleta espejada

Dos archivos con dueños distintos: uno se edita a mano y el otro **nunca**.

## Uso

```bash
$EDITOR config/course.yml                 # identidad del curso, docente, institución, logo, idioma
```

`palette.tex` se regenera y se verifica desde `estilos-visuales`: las órdenes y el contrato están en
`estilos-visuales/docs/consumidores.md` §2 y §4.

## Estructura

| Archivo | Qué es | Dueño / generador |
|---|---|---|
| `course.yml` | fuente única de la identidad del curso: curso, código, ciclo, docente, institución, `logo`, `tema_beamer` y `aspecto` (los usa el `deck.tex` de `new-session.sh`), idioma. Lo leen los scripts `new-*` al rellenar plantillas | el autor |
| `latex-studio.yml` | lo que LaTeX Studio puede configurar en los documentos de docencia (contrato: `latex-studio/docs/configuracion-de-documentos.md`) y, en `ayuda:`, la ayuda de la IA por parte (§10) | el autor |
| `ayuda-ia.yml` | qué prompt del ecosistema le toca a cada documento en esa ayuda (el deck, la hoja de apuntes, la nota y el material de una sesión; la evaluación, sin ayuda y por qué); lo lee `biblioteca-studio/lib/ayuda_ia.py`. Prueba: `scripts/test_ayuda_ia.py` | el autor |
| `palette.tex` | la paleta Academic: los once nombres `academic*`, de los que `styles/academic-colors.sty` deriva sus siete roles, y `\academicbn` (salida en gris). **GENERADO** desde `estilos-visuales/temas/docencia.yml` y espejado aquí; lleva la marca `GENERADO … no editar` en la línea 1 | `estilos-visuales/generador.py` |

## Límite honesto

- **`course.yml` es YAML plano y así debe quedarse**: los scripts lo parsean con `grep`/`sed`, no con
  un parser de YAML. No anidar estructuras en las claves marcadas `[script]`.
- **`palette.tex` no se edita**: cualquier cambio a mano se pierde en la siguiente generación. El
  color se cambia en `estilos-visuales/temas/docencia.yml`, que es donde vive la decisión.
- Todo parámetro nuevo de compilación o de identidad va a `course.yml`, nunca dentro de
  `scripts/lib/common.sh`.
- La clave `compilador:` apunta al compilador universal de `latex-studio`; qué espera de él este
  repo está en `latex-studio/docs/arquitectura.md` §Consumidores.
