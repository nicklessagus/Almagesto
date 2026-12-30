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

## #711 — ninguna corrección de Crossref se saltea (v1.416.1)

**Acción en la bóveda:** `python scripts/check_retractions.py` sobre toda la bóveda (red, minutos); por
cada `corrections` nueva, abrir el aviso y revisar los valores que se citan de ese paper (`maintain` §F).

**Cómo validar:** en una copia, `--paper` sobre `2014ApJ...780..124M` y `2020Natur.582..497P` estampa
`corrections` con `type: correction`; las `corrections` que ya había no se duplican ni se pierden; los
retractados son los mismos, salvo que aparezca una `partial-retraction` real.

**Devolver si:** una versión nueva se estampa como corrección, o cambia una entrada ya escrita.

## #712 — lo ya decidido no vuelve como pendiente (v1.416.2)

**Acción en la bóveda:** `n_candidates` de la última búsqueda quedó viejo en tres registros: llevarlo a
lo que dice `triage.py <slug>` (`corot_7` y `61_vir`, 0; `eps_eri`, 3) y correr `make_notes.py <slug>`
en cada uno, que re-estampa la cabecera. De acá en más lo actualiza `triage.py --drop`.

**Cómo validar:** con el `ads.json` actual, `triage.py corot_7` da 0 pendientes y el lint no lo cuenta;
en una copia, un `--drop` baja `n_candidates` y no toca ninguna otra búsqueda del registro.

**Devolver si:** desaparece de la cola un candidato sin decisión, o uno `anulada` no vuelve.
