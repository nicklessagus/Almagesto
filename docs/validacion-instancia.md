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

## #700 — cinco copias que todavía decidían distinto (v1.415.104)

**Acción en la bóveda:** ninguna (si el lint reporta un `## Papers` de estrella desactualizado, `make_notes.py <slug>`; medido en la copia de la Tesis: 0).

**Qué entró.** Una función por regla: `cfg.has_destination` (D-23: `entity.delete` y el lint), `cfg.year_of` (lint y `check_sources`; `"2011a"` ahora da 2011), `cfg.no_sintetizado_subjects`/`cola_tema_subjects` (roll-up, lint y propuestas del cosechador: la entrada sin `motivo` no decide en ninguno), `corrections` deduplica por `notice_doi`, `entity rename` reescribe `thesis_links` con otra caja/espaciado, y el `## Papers` de una estrella cuenta el reclamo por alias (`subject_slug`). El de un tema NO cambia: un alias en `methods` no es el tema (#243; medido +104 papers en `deteccion-estadistica` si se lo hiciera).

**Validar.** Suite verde; `lint.py` y `lint.py --cierre` con el mismo reporte (cambio esperado: nada, o `## Papers` de estrella con un paper reclamado por alias); `contrast --validar` igual. **Devolver** si cambia algún roll-up de TEMA o crece «extraído, no sintetizado».

---

## #699 — la nota de paper ya no lleva `relevance` (v1.415.103)

**Acción en la bóveda:** (1) `python scripts/triage.py hd_40307 --drop-core 2009yCat..34930639M --reason "catálogo VizieR: tabla de RV, no paper"` y lo mismo con `2015yCat..35850134D`; (2) borrar la línea `relevance:` del frontmatter de toda nota de paper (`sed -i '/^relevance: /d' vault/wiki/papers/*.md`, y `git diff --stat` debe tocar sólo `papers/`); (3) re-estampar roll-ups e índice (`make_notes.py <slug>` por sujeto, `--restamp-index`).

**Qué entró.** Desde #629 el no-core no deja nota, así que `relevance` repetía que la nota existe (653 `high`, 2 `low`). Sale del stub, del schema, de la tabla `## Papers` (columna y estado `fuera del filtro`), del índice, del lint (`check_paper_role`/`check_paper_coverage`), de `citation_index` y de `lens_diff_offline`, que ahora devuelve `(salen, sin_nota)`.

**Validar.** Antes de la acción: suite verde y `lint.py` sin categorías nuevas. Después: `grep -l '^relevance:' vault/wiki/papers/*.md` vacío; los dos catálogos quedan sin nota o, si `--drop-core` la conserva, como `excluido a mano` en `## Papers` de `hd_40307`; y ninguna ficha publica `fuera del filtro`. **Devolver** si algún roll-up queda desactualizado tras re-estampar o si «Campos incompletos» crece por algo distinto de notas que antes eran `low`.
