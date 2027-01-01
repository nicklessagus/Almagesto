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
2. Con pi y el modelo local con visión: que liste los skills una sola vez, y la misma extracción y
   verificación, una corrida por prompt. Anotar modelo, contexto y resultado; actualizar el «probado sólo con» de
   `docs/agentes.md` y del README.

**Devolver si:** Claude Code deja de ver el PDF, o un agente carga los skills duplicados.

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

## #722 · v1.418.7 — el benchmark mide el proceso real

**Acción en la bóveda:** ninguna. Los números anteriores no se comparan con los nuevos.

**Cómo validarlo:** `python scripts/bench_verify.py seed --max 10`: cada par de `exam.json` trae `fuente` con un
`.pdf`. Correr el fan-out entero es a pedido (cuesta lecturas) y es lo que después sirve para comparar modelos.

**Devolver si:** un par con PDF en disco sale con el `.txt`.

## #724 · v1.419.0 — el prompt dice lo que el lector iba a buscar afuera

**Acción en la bóveda:** ninguna.

**Cómo validarlo:** generar el prompt de `2026Peroux` (7 páginas: «leelo entero») y el de un libro (sigue por
índice y `alcance`), y repetir la extracción ciega: el agente no tiene que abrir la nota del paper.

**Devolver si:** el agente igual abre la nota, o un libro sale «leelo entero».

## #723 · v1.419.1 — documentación de uso al día

**Acción en la bóveda:** ninguna (sólo documentación).

**Cómo validarlo:** leer `README.md`, `docs/ingesta.md` y `docs/operacion.md` como alguien que llega de cero;
lo que no coincida con lo que hacés todos los días, se devuelve.

## #725 · v1.419.2 — la corrida que no consultó ADS no tapa la truncación

**Acción en la bóveda:** ninguna. Trae también la corrección de #724 para las notas con `sin_abstract_motivo`.

**Cómo validarlo:** sin `build/`, `lint.py` reporta `ica-ruido` truncado con fecha 2026-11-11, igual que con
`build/`. El prompt de `1901Pearson`, `1933Hotelling` y `2012Naik` dice que la fuente no tiene abstract.

**Devolver si:** aparece un «triage pendiente» de una búsqueda vieja que ya se juzgó.
