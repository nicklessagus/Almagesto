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

## #701, #702 — el contrato para quien consume, y qué parte de `raw/` es inmutable (v1.415.105–107)

**Acción en la bóveda:** ninguna. Fuera de la bóveda: los repos consumidores (`downstream` de `objective.yaml`) copian `docs/consumidores.md` tal cual en su `CLAUDE.md`; cuando cambia, el template les avisa.

**Qué entró.** Sólo doc. #701: el contrato para el agente de otro repo, en `docs/consumidores.md` para copiar tal cual (v1.415.106–107; en v1.415.105 era una sección del `README`) (sólo lectura, `[[bibcode]]`, confirmar en el PDF y citar el localizador visto —sección, ecuación, figura, tabla o página, v1.415.106—, el `.txt` ubica y no cita, `eprint`, cómo avisar una discrepancia); `CLAUDE.md` apunta ahí. #702: `CLAUDE.md` § Arquitectura ya no dice que toda `raw/` es inmutable: `pdfs/` y `fulltext/` sí; `extraccion/` se corrige sólo contra el PDF, por sus escritores declarados (INV-160) o a mano en `maintain` con su entrada en el `log` (v1.415.107, tras la devolución: la corrección manual de salvedades ya ocurría). v1.415.107 además separa en `docs/consumidores.md` los cuatro casos de discrepancia, cada uno con su conducta.

**Validar.** Suite verde; `lint.py` con el mismo reporte que antes del merge. **Devolver** si `docs/consumidores.md` contradice lo que la bóveda le exige hoy a quien consume.
