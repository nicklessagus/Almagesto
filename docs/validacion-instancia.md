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

## #710 — el juez anota de quién es el dato (v1.416.0)

**Acción en la bóveda:** sacar las 4 firmas `segunda_mano_revisada` que el lint nombra huérfanas
(`gj_163`, `gj_581` ×2, `hd_40307`): enlazar el paper de un autor de apellido compuesto («Suárez
Mascareño», «van Leeuwen») ahora acredita, y ya no hacen falta. No se rehace ninguna ronda: la
columna `Segunda mano` se llena en las verificaciones nuevas.

**Cómo validar:** (1) al mergear, `segunda_mano_revisada` baja de 186 a 181 y `segunda_mano_huerfana`
sube de 0 a 4; ninguna otra categoría cambia y los hermanos viejos se leen igual; (2) en la próxima ronda (`verify_fanout.py`), el hermano trae la columna con `propio` o el
dueño, y los veredictos no dependen de ella; (3) un par con dueño ajeno que el bloque no nombra sale
en `segunda_mano`, y deja de salir al nombrarlo o firmarlo.

**Devolver si:** un hermano viejo deja de leerse, el juez marca como ajeno un resultado propio sobre
datos o método de otro, o el hallazgo no se puede cerrar.
