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

## #703 (paso 2, opción A) — la mecánica de Verify sale de `CLAUDE.md` al skill (v1.415.111)

**Acción en la bóveda:** ninguna.

**Qué entró.** De la sección *Verify* de `CLAUDE.md` salen los párrafos de mecánica (pares, dos ejes D-59, condición `acota`/`contextualiza`, hermano `.verif.md`, dos hashes, salvedades de fuente), que el skill `verify-citations` ya llevaba. Quedan en `CLAUDE.md` las reglas de escritura: cuándo se corre, qué es una `inferencia` y «todo lo apuntable es chequeable». Entran al skill, idénticas, las tres frases que no tenía: la condición de una ronda posterior se encadena y rige el último eslabón (#450/#451), los pelados bloquean (#91) y `no verificable por extracción` sólo sin PDF ni `.txt` (#595).

**Validar.** Suite verde; `lint.py` idéntico. Una verificación de cierre corrida con el skill sigue escribiendo el hermano igual que antes. **Devolver** si alguna sesión necesitó la mecánica de Verify sin invocar el skill (p. ej. editar a mano un `.verif.md`).

---

## #703 (paso 1) — el esquema de `concepts/` pasa a una regla por carpeta (v1.415.108–110)

**Acción en la bóveda:** ninguna.

**Qué entró.** Las 38 líneas de `### concepts/` salen de `CLAUDE.md` y entran **tal cual** en `.claude/rules/concepts.md`, con `paths: vault/wiki/concepts/**`: Claude Code las carga al leer o editar una nota de esa carpeta (`Read`, `Edit`, `Write`, `cat`), y **no** si la nota se toca sólo con `grep`, `sed` o un script (medido; `CLAUDE.md` lo avisa). `.claude/rules/` es framework. Test nuevo: ninguna ancla que `CLAUDE.md` llevaba en v1.415.107 se pierde. v1.415.109 (devolución): la regla se carga también al abrir `vault/config/themes.yaml`, porque partir un tema en radio (#127) se decide en `ingest-theme` 1.c2/1.d antes de abrir ningún concepto; y `setup` apunta a la regla. v1.415.110 (segunda devolución): el criterio de #127 va además en una línea de `ingest-theme` 1.c2, porque en la práctica `themes.yaml` se consulta por Bash (medido en la instancia: 61 accesos por script o `grep` contra 6 `Read`) y ahí la regla no se carga. El issue sigue abierto: es el primero de varios pasos.

**Validar.** Suite verde; `lint.py` idéntico. Y en una sesión **nueva** de la instancia: sin abrir nada, preguntar qué es el «régimen de validez» de un concepto según sus instrucciones (no debería estar cargado); después de leer con `Read` cualquier nota de `vault/wiki/concepts/`, la regla tiene que aparecer en contexto (`/context` la lista). **Devolver** si no se carga al leer un concepto, o si alguna operación sobre conceptos queda sin una regla que antes tenía.
