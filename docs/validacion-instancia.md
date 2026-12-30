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

## #707 — los alias de `versions[]` se leen con una sola función (v1.417.0)

**Acción en la bóveda:** ninguna.

**Cómo validar:** `proposals.py` antes y después (v1.417.1): la celda que nombra dos autores ya no
resuelve a un paper con otro número de autores (Baik y Silverstein 2004, Anderson y Francis 2012,
Redfield y Linsky 2002 salen como faltantes); el lint no cambia por esto.

**Devolver si:** desaparece una propuesta cuyo dueño no está en la bóveda, o una fila pasa a otro dueño.

## #708 — el lint lee «p. N» y la letra del planeta en código (v1.417.0)

**Acción en la bóveda:** ninguna.

**Cómo validar:** `lint.py` antes y después: «Campos incompletos» 13 → 9 (`61_vir`; `hd_20794` b y f;
`kapteyn` c) y ninguna otra categoría cambia; las contradicciones con el ground-truth, iguales.

**Devolver si:** una ficha sin P_rot citado o un planeta que la prosa no discute deja de reportarse.

## #704 — sorteo de citas verificadas para cotejo humano (v1.417.0)

**Acción en la bóveda:** ninguna. El cotejo lo hace el usuario cuando quiera; sin él no hay tasa medida.

**Cómo validar:** `bench_verify.py sample --n 5` deja `outputs/verify-sample-<fecha>.md` con pares de
filas `soportada` vigentes, el PDF existe, y la misma `--semilla` repite el sorteo.

**Devolver si:** sale un par vencido o no `soportada`, o la afirmación no es la de la nota.
