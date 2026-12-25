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

## #706 — el flujo de selección de un sujeto, estilo PRISMA (v1.415.115–116)

**Acción en la bóveda:** ninguna.

**Qué entró.** `python scripts/prisma.py <slug>` (estrella o tema): imprime identificados → excluidos, con su motivo textual → en la síntesis, y lo pendiente aparte. Cruza bibcodes, no los contadores del registro: cada paper cae en una sola caja. v1.415.116 (observación del validador): el leído para OTRO sujeto tiene su propia caja, tanto en los excluidos como en los pendientes; antes contaba como leído para éste. No escribe nada. `ingest-star`, `ingest-theme` y `maintain` (refrescar) muestran la tabla al cerrar.

**Validar.** Suite verde; `lint.py` idéntico. Correrlo sobre una estrella y un tema: «en la síntesis» coincide con el número de sintetizados del encabezado `## Papers` de la nota recién estampada, y cinco papers tomados de cajas distintas están donde corresponde. **Devolver** si un paper cae en la caja equivocada o si falta declarar algo que no se midió.
