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

## #721 · v1.418.6 — los pasos de los skills dejan la bóveda bien

**Acción en la bóveda:** mirar si quedó alguna vista cuyo sujeto es la propia clave de la nota
(`vistas: [{sujeto: 2006Smith, tipo: theme}]` en `2006Smith.md`): se saca la entrada y su sección.

**Cómo validarlo:** la próxima vez que archives una query, agregues un PDF a un tema o borres un paper,
seguí el skill al pie de la letra: el lint de cierre tiene que dar 0 sin pasos extra.

**Devolver si:** un paso de un skill falla o deja un bloqueante.

## #728 · v1.420.2 — operaciones que perdían trabajo sin avisar

**Acción en la bóveda:** ninguna; el template buscó daño en una copia de sólo lectura y no encontró.

**Cómo validarlo (en un clon):**
1. `entity.py delete <slug> --yes` sobre una estrella con papers compartidos: la única copia pasa al slug del
   otro sujeto y `pdf:`/`fulltext:` apuntan ahí.
2. `entity.py rename <slug> <otro ya declarado> --yes`: rehúsa.
3. Un comentario a mano entre dos ítems de `vistas:`, y dos corridas de `make_notes.py <slug>`: no se duplica
   nada y el comentario sigue.
4. `extract_fulltext.py <slug> --force` en una máquina sin `tesseract`: los `.txt` por OCR no cambian.

**Devolver si:** una operación que antes terminaba bien ahora rehúsa sobre contenido correcto.
