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

## #713 — la cosecha no trae lo excluido del sujeto (v1.416.3)

**Acción en la bóveda:** ninguna si `git status` no muestra `.txt` recreados de papers excluidos.

**Cómo validar:** en una copia, `harvest_views.py 61_vir` no crea ningún `.txt` y nombra como excluidos
`2011ApJ...727..102W` y `2024ApJS..274...35I`; un segundo sujeto sin exclusiones cosecha igual que antes.

**Devolver si:** se saltea un paper que no está excluido, o cambia la nota de uno que sí.

## #714 — lo ya leído para el sujeto no vuelve como candidato (v1.416.4)

**Acción en la bóveda:** ninguna. La próxima búsqueda de `eps_eri` deja a `2021RNAAS...5..155M` adentro.

**Cómo validar:** en una copia, `query_ads.py eps_eri` (red) deja ese paper en `records` y no en
`candidates`; los otros dos de la búsqueda del 2026-12-29 siguen siendo candidatos.

**Devolver si:** entra solo un paper sin lectura fechada desde ese sujeto, o vuelve uno descartado.
