# Validación en la instancia — qué revisar antes de cerrar cada issue

Para el agente **validador** de una bóveda poblada (`Almagesto-Tesis`): el template implementa y
pushea; la instancia mergea (`docs/migracion-instancia.md` §0), **valida contra su contenido real**,
y **cierra el issue en GitHub con la medición** — o lo devuelve con lo que falló. Acá va, por
issue, qué entró, cómo validarlo y qué cuenta como «devolver».

⛔ **Sin medición no se cierra.** Un issue nació de un caso medido en la instancia; se cierra cuando
ese caso, corrido de nuevo, hace lo que el fix promete. Lo que no se pudo correr se declara.

Una sección por issue **abierto**, nombrando la sección de la guía de migración que corresponde; al
cerrarse, sale (la medición queda en el comentario del issue y en `docs/mediciones.md`): la borra el
template en su próximo commit, cuando el validador avisa el cierre.

⛔ **La sección abre con la acción, no con la medición:** su primera línea es
`**Acción en la bóveda:** ninguna` o `**Acción en la bóveda:** <qué se edita, en qué notas, con qué
comando>`. Validar y operar son trabajos distintos: un fix puede dejar a la bóveda con algo que
reescribir o re-anclar (#691: 7 notas), y enterrado en la prosa se lee como medición y no se hace.
El validador ejecuta la acción **después** de medir, y la nombra en el comentario de cierre.

---

## #715 · v1.418.0 — capacidades en vez de Claude Code

**Acción en la bóveda:** ninguna.

**Qué entró:** `AGENTS.md` y `.agents/skills` (symlinks), `docs/agentes.md`, y los prompts y skills piden
«ver la página» y «un subagente que pueda escribir archivos» en vez de nombrar herramientas.

**Cómo validarlo:**
1. Con Claude Code: una extracción y una verificación de una fuente, con el prompt nuevo. Tiene que abrir
   el PDF y devolver el JSON como antes.
2. Con OpenCode y un modelo local con visión: que liste los skills una sola vez, y la misma extracción y
   verificación. Anotar modelo, contexto y resultado; actualizar el «probado sólo con» de
   `docs/agentes.md` y del README.

**Devolver si:** Claude Code deja de ver el PDF, o un agente carga los skills duplicados.

## #716 · v1.418.1 — la cadena de verify no pierde contradicciones y el juez recibe contexto

**Acción en la bóveda:** ninguna. Desde ahora la ronda 1 se escribe **antes** de corregir.

**Qué entró:** `write_verif_sidecar --fixes` empareja la fila también contra el texto que el fix reemplazó,
y toda fila que se pierde sale nombrada. El prompt de cada juez lleva lo que introduce la fila, el
encabezado de la tabla y los datos de la fuente (`web`, `alcance`, `unidad_cita`, `eprint`).

**Cómo validarlo:**
1. `verify_fanout.py <nota> --out build/x/verif/prueba` sobre una ficha con tablas y una fuente larga o
   web: abrir un prompt y ver que la fila se entiende sola.
2. En la próxima corrección real que **saque** texto: `contradice→corregida` en el hermano.
3. ¿Hubo contradicciones perdidas antes? `git log -p -- '*.verif.md'`: filas `contradice` que desaparecen
   sin `→corregida`. Es historia: se cuenta, no se reescribe.

**Devolver si:** cambia el ancla de un par que nadie editó, o el número de pares de una nota.

## #717 · v1.418.2 — dos notas con el mismo DOI son el mismo trabajo

**Acción en la bóveda:** ninguna, salvo que el lint encuentre un duplicado: se consolida con el
`--rename-paper` que imprime.

**Qué entró:** comparten identidad dos notas que coinciden en `doi` **o** en `arxiv_id`, normalizados.

**Cómo validarlo:** `python scripts/lint.py`, categoría `identidad_dup`. Cada hallazgo nuevo se abre: o es
un duplicado de verdad, o uno de los dos campos está mal cargado.

**Devolver si:** dos trabajos distintos comparten un DOI legítimo (capítulos bajo el DOI del libro).

## #718 · v1.418.3 — un puntero de git-lfs no es un PDF

**Acción en la bóveda:** ninguna. `docs/consumidores.md` cambió: los repos que lo copian se actualizan.

**Cómo validarlo:** en un clon sin los PDFs (`GIT_LFS_SKIP_SMUDGE=1 git clone …`): `verify_fanout.py <nota>`
y `extraction_prompt.py <slug> <bib>` rehúsan con el comando, y `lint.py` da lo mismo que en el repo con PDFs.

**Devolver si:** rehúsan sobre un PDF bajado, o el lint del clon difiere.

## #719 · v1.418.4 — marcar la cita a un retractado desbloquea

**Acción en la bóveda:** ninguna (no hay papers retractados hoy).

**Cómo validarlo:** en un clon, `retracted: true` en un paper citado: el lint sale 1 y nombra cada cita;
con `⛔retractada` pegado a todas, sale 0 y las lista.

**Devolver si:** una cita sin marcar no aparece, o marcada sigue frenando.

## #720 · v1.418.5 — lo que el lint no miró no sale en verde

**Acción en la bóveda:** ninguna esperada; si aparece un enlace roto con ruta o una nota sin `tags`, se
corrige.

**Cómo validarlo:** `lint.py` antes y después: los conteos no cambian, salvo hallazgos nuevos en `broken`,
`fm_broken` o `schema_incompleto`, que se abren uno por uno. Cambia la población publicada («sobre N …») de
cinco categorías.

**Devolver si:** un hallazgo nuevo bloquea una nota que está bien.

## #721 · v1.418.6 — los pasos de los skills dejan la bóveda bien

**Acción en la bóveda:** mirar si quedó alguna vista cuyo sujeto es la propia clave de la nota
(`vistas: [{sujeto: 2006Smith, tipo: theme}]` en `2006Smith.md`): se saca la entrada y su sección.

**Cómo validarlo:** la próxima vez que archives una query, agregues un PDF a un tema o borres un paper,
seguí el skill al pie de la letra: el lint de cierre tiene que dar 0 sin pasos extra.

**Devolver si:** un paso de un skill falla o deja un bloqueante.
