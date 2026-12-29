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

## #709 — el dato que un paper toma de otro (v1.415.117)

**Acción en la bóveda:** `python scripts/make_notes.py --restamp-headers` (agrega el aviso «Dato de
otro trabajo» a fichas, conceptos, queries y notas de paper; las queries reciben además la línea del
generador). Después, atribuir o firmar el hallazgo nuevo de `segunda_mano` en `queries/`.

**Cómo validar:** en una copia, antes y después del re-estampado: (1) los pares `(bibcode, ancla)` y
los «sin verificar» / «vencidos» del lint no cambian; (2) `headerless` pasa de todas las notas a 0;
(3) una segunda corrida estampa 0; (4) el diff sólo agrega líneas de blockquote en la cabecera;
(5) `segunda_mano` sólo suma lo que venga de `queries/`.

**Devolver si:** vence un ancla, cambia la fecha de síntesis de alguna nota, el aviso cae fuera de la
cabecera, o se duplica.
