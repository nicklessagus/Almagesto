# Validación en la instancia — qué revisar antes de cerrar cada issue

Para el agente **validador** de una bóveda poblada (`Almagesto-Tesis`): el template implementa y
pushea; la instancia mergea (`docs/migracion-instancia.md` §0), **valida contra su contenido real**,
y **cierra el issue en GitHub con la medición** — o lo devuelve con lo que falló. Acá va, por
issue, qué entró, cómo validarlo y qué cuenta como «devolver».

⛔ **Sin medición no se cierra.** Un issue nació de un caso medido en la instancia; se cierra cuando
ese caso, corrido de nuevo, hace lo que el fix promete. Lo que no se pudo correr se declara.

Una sección por issue **abierto**, nombrando la sección de la guía de migración que corresponde; al
cerrarse, sale (la medición queda en el comentario del issue y en `docs/mediciones.md`).

---

## §#684 — v1.415.81 · `author_surname` con inicial `Y.` y `fold_key` con `Đ` (guía §0)

Tras el merge, en la Tesis: `python scripts/lint.py` y `python scripts/check_sources.py <slug>
--dry-run` sobre los temas con `sources:` (`ica`, `ica-ruido`, `icasso`, …). Esperado: **ningún
cambio** — medido en `5bb3d653`, los 461 autores, 655 títulos y 970 `.txt` pliegan y cortan igual
antes y después. Y `python -c "import sys; sys.path.insert(0,'scripts'); import lib_config as c;
print(c.author_surname('Y. Bengio'), c.fold_key('Đorđević'))"` → `Bengio dordevic`. Devolver si
algún veredicto `autor` aparece o cambia.
## §#687 — tests que no podían fallar y la marca INV-171 (v1.415.82)

Sólo tests y doc: ningún script cambia lo que lee, detecta o escribe. **Qué correr tras el merge:**
`python scripts/lint.py` y `python scripts/contrast.py --validar` — se espera **el mismo rc y el
mismo reporte** que antes del merge (salvo la fecha). `python tools/mutar.py --trazabilidad --solo
INV-171` sobre el template: 3 filas, 0 con atribución falsa. Devolver si el lint o `contrast` cambian.
## §#686 — la ronda parcial y el `no verificable` sin premisa no cierran el par (v1.415.83)

Qué entró: (B-1) la **primera** ronda de verify acotada por `--fuentes`/`--anclas` se declara
`· ronda parcial` (antes fechaba el bloque como completo); (B-2) una fila `no verificable por
extracción` cuya fuente **ya tiene** PDF o `.txt` sale en `lint --cierre` como par **sin verificar**.

Cómo validarlo tras el merge: `python scripts/lint.py --cierre` y comparar la categoría *Pares de
verificación vencidos* contra la corrida previa al merge. Esperado (medido en una copia de `5bb3d653`):
**0 → 0**, reporte idéntico categoría por categoría; las 80 filas `no verificable por extracción`
de la bóveda son de fuentes que siguen sin archivo. Devolver si sube sin que haya llegado un PDF o
`.txt` de una de esas fuentes. B-1 no cambia nada escrito: se ve en la próxima ronda acotada sobre
una nota sin hermano (`verify_fanout --fuentes` + `write_verif_sidecar --from`).
## §#688 — `headerless` se cierra con `--restamp-headers` (v1.415.84)

Guía: §0 (merge). Correr `python scripts/lint.py` y mirar «Cabecera no estampable»: esperado **0 → 0**
(medido en una copia en `5bb3d653`; ninguna nota lleva «Capa LLM» en el frontmatter). Después
`python scripts/make_notes.py --restamp-headers`: esperado «0 de 692 estampadas» y el `git status`
de `vault/` limpio. Devolver si el lint reporta un paper sin aviso que el restamp no cierra.
## §#683 — `build/<slug>/ads.json` roto es negativa, no corpus vacío (v1.415.85)

Guía: §0 (merge). Con el `build/` de la máquina sano, `python scripts/lint.py` y `python
scripts/contrast.py --validar`: esperado **el mismo rc y el mismo reporte** que antes del merge
(medido en una copia de `df989d78`: rc 0 → 0, idéntico salvo la versión). Prueba de la regla en una
copia desechable (nunca en la bóveda): cortar a mano `build/eps_eri/ads.json` (`head -c 5000`) y
escribir `{"slug": "ica-ruido"}` en el de `ica-ruido`. Esperado: lint rc 1 con **2** filas
*⛔ No evaluado*; `triage.py ica-ruido` y `make_notes.py ica-ruido --theme` rc 1 nombrando
`query_ads.py ica-ruido --theme`, con `git status vault/` limpio. Devolver si algún lector lo lee
como corpus vacío o si el concepto pierde su apéndice «Excluidos por el filtro».
## §#685 — la cirugía de listas del frontmatter conserva los comentarios (v1.415.86)

Guía: §0 (merge). La bóveda no tiene comentarios escritos a mano en el frontmatter (medido en una
copia de `df989d78`), así que **nada cambia en lo escrito**: `python scripts/lint.py` debe dar el
mismo reporte que antes del merge (salvo versión/fecha). Para verlo actuar, en una copia
desechable: agregar `  # prueba` debajo de un ítem de una lista `thesis_links:` en bloque y correr
`python scripts/entity.py rename <tema> <tema>-x --yes`: la nota debe diferir **sólo** en la línea
del ítem. Devolver si el comentario desaparece o el rename rehúsa la nota.
## §#689 — la caché de config por corrida no admite escrituras de config (v1.415.87)

Guía: §0 (merge). Correr `python scripts/lint.py`: esperado **el mismo rc y el mismo reporte** que
antes del merge, salvo fecha/versión (medido en una copia de `df989d78`: idéntico byte a byte, rc 0).
Si sale un `RuntimeError … config write inside config_read_once`, es un defecto real (un chequeo
del lint escribe `vault/config/`): devolverlo con el traceback.
## §#682 — el flag con default y el `--theme` que el modo no lee rehúsan (v1.415.88)

Tras el merge: `python scripts/lint.py` → mismo rc y mismo reporte que antes (medido idéntico en una
copia de `df989d78`). `python scripts/query_ads.py <tema> --theme --dry-run` → **rc 2** nombrando
`--theme`; la receta es `query_ads.py <tema> --dry-run` (misma salida que antes con `--theme`).
`python scripts/triage.py <slug> --via descubrimiento` sin `--accept-source` → rc 2. Devolver si
una receta de un skill o el comando que imprime el lint termina en rc 2.
## §#690 — la segunda mano acreditada por `[[bibcode]]` con `first_author` «Nombre Apellido» (v1.415.89)

Guía: §0 (merge). Correr `python scripts/lint.py` y comparar contra la corrida previa al merge:
esperado **reporte idéntico** salvo la versión (medido en una copia de `df989d78`: la bóveda no tiene
`first_author` en orden natural con nombre de pila). Devolver si cambia alguna categoría.
## §#681 — la línea «No leído desde…» sale con su reconocedor; doc mudada completa (v1.415.90)

Guía: §0 (merge) y §2ad de `migracion-instancia.md` (siete flags que salieron en v1.415.74–79).
Precondición: `grep -rl "No leído desde" vault/wiki/papers` = 0 (cumplida en `199f7ad2`). Correr
`python scripts/lint.py`, `python scripts/lint.py --cierre` y `python scripts/contrast.py --validar`:
esperado **el mismo rc y el mismo reporte** que antes del merge, salvo versión/fecha (medido en una
copia de `199f7ad2`). Devolver si sube *Pares de verificación vencidos* o si el cosechador dice
«ya tiene prosa redactada» sobre una vista que sólo tenía la línea de estado: es una línea
«No leído desde…» que la limpieza no alcanzó.
## §#680 — el roll-up de métodos apunta al skill `query-corpus` (v1.415.91)

Guía: §0 (merge). Correr `python scripts/lint.py`: esperado el mismo rc y el mismo reporte que antes
del merge salvo *Lista de papers desactualizada*, que suma **23** fichas de estrella (medido en una
copia de `027764b1`: 2 → 25), una por ficha cuyo `## Métodos aplicados a esta estrella` dice
«one-liner determinista de `CLAUDE.md`». Se cierra con `python scripts/make_notes.py <slug>` por
ficha (idempotente; el comando lo imprime el lint): en la copia, cada ficha cambió sólo esa línea,
la categoría quedó en 0 (las 2 filas previas de dos temas se re-estamparon de paso) y *Operación
sin entrada en `log.md`* subió 21 → 34 por la `cadena` que cada corrida estampa (se cierra con una
entrada del `log` que nombre cada slug en el ENCABEZADO `## <fecha> — …`: INV-131 lee sólo las líneas
`## `, no los bullets). Devolver si cambia otra categoría o si una ficha difiere en algo más.
## §#691 — la línea de estado estampada de una vista no es prosa (v1.415.92)

Guía: §0 (merge). Con la precondición de #681 aplicada, correr `python scripts/lint.py` y comparar
contra la corrida previa al merge: esperado **«Verificación stale» 36 → 30** y el resto del reporte
idéntico salvo la versión (medido en una copia de `3f43853b`). Siguen 7 notas con «1 bloque(s)
citable(s) desaparecieron»: la versión a la fecha de su bloque tiene la línea vieja
`_No leído desde…_`; se cierran **re-anclándolas** (el cambio lo hizo un estampador: 0 pares movidos,
la fecha se conserva). Medido en la Tesis: 30 → 23. Devolver si sale de la categoría una nota que
cambió un bloque con `[[bibcode]]` o agregó un párrafo sin cita.
## §#696 — el apellido del primer autor en las claves sintéticas y en `--accept-source` (v1.415.95)

Guía: §0 (merge). Correr `python scripts/lint.py` y comparar contra la corrida previa al merge:
esperado **reporte idéntico** salvo la versión (medido en una copia de `f57b906f`). Lo que cambia
es lo que se escribe de ahora en más: `triage.py <tema> --accept-source <doi>` arma `author:` y
`key:` con el apellido de `author_surname` (con Adalı primera autora, `2014Adal` → `2014Adalı`).
Las claves ya pegadas no se tocan. Devolver si cambia alguna categoría del lint.
## §#693 — las lecturas con lente entran en «Ampliar el `alcance`» (v1.415.96)

Guía: §0 (merge). Correr `python scripts/lint.py` y `python scripts/contrast.py --validar` y
comparar contra la corrida previa al merge: esperado **idéntico** salvo la versión. Correr
`python scripts/proposals.py`: la categoría «Ampliar el `alcance` de una fuente larga» suma las
extracciones `<bibcode>__<lente>.json` de fuentes largas (medido en una copia de `f57b906f`: 133 → 146
filas, 20 → 22 extracciones; las nuevas son de `2001HyvarinenKarhunenOja` y `2010ComonJutten`).
Devolver si cambia el lint, `--validar` o alguna otra categoría de `proposals`.
## §#694 — toda validación de motivo pasa por `declared_motive` (v1.415.97)

Guía: §0 (merge). Correr `python scripts/lint.py`, `python scripts/lint.py --cierre` y
`python scripts/contrast.py --validar`: esperado el mismo rc y el mismo reporte que antes del merge
salvo versión/fecha (el fix toca escritores, no detectores). Comprobar el rehúse: `python
scripts/triage.py <slug> --drop-core <bib> --reason "<motivo>"` sale ≠ 0 sin escribir el registro
(`git status` limpio). Devolver si un `--reason` real (texto) es rechazado, o si `grep -rnE "motivo:
*('?<.*>'?|true|'?sí'?)$" vault/config` encuentra algo: ese motivo se escribió antes y hay que
reescribirlo a mano.
## §#695 — reclamo→sujeto por `subject_slug`; alcance de `extra_core` (v1.415.98)

Guía: §0 (merge). Correr `python scripts/lint.py`, `python scripts/lint.py --cierre` y
`python scripts/contrast.py --validar`: esperado **el mismo rc y el mismo reporte** que antes del
merge salvo versión/fecha (medido en una copia de `f57b906f`). `python scripts/entity.py plan <slug>`
lista los mismos papers que antes para cada sujeto; `lint --cierre nirps` suma
`2023A&A...675A.187O` a su alcance (`methods: [lbl]` es alias de `nirps`). Devolver si
`entity.py plan icasso` lista 0 papers o `plan ica` lista papers de `icasso`: el alias `icasso` de
`ica` le estaría ganando al slug del radio.
## §#697 (parte lint) — copias residuales en `lint` y `bench_verify` (v1.415.99)

Guía: §0 (merge). Correr `python scripts/lint.py`, `python scripts/lint.py --cierre` y
`python scripts/contrast.py --validar` y comparar contra las corridas previas al merge: esperado
**reporte idéntico** salvo la versión (medido en una copia de `f57b906f`). Devolver si cambia alguna
categoría: los candidatos son `vistas[] ↔ cuerpo` (una `### Lente - x` con guion corto o en un
fence deja de contar), `salv_decidible` (sólo bullets del bloque de `in_caveats`) y «sin extraer»
(una nota con `no_vista` de un solo sujeto vuelve a contar para los demás).
## §#697 (parte resto) — una regla, una función fuera del lint (v1.415.100)

Guía: §0 (merge). Correr `python scripts/lint.py`, `python scripts/lint.py --cierre`,
`python scripts/contrast.py --validar` y `python scripts/proposals.py`, y comparar contra la corrida
previa al merge. Esperado: **«El frontmatter y la exportación oficial dicen cosas distintas» 4 → 6**
y el resto idéntico salvo la versión (medido en una copia de `f57b906f`). Las dos nuevas son el
`pages` de `2017SPIE10400E..18W` y `2024SPIE13096E..0CA`: el parser del `bibtex` dejaba de leer la
entrada en el primer umlaut TeX (`{\"a}`) y ahora ve el campo. Se cierran con el `--firmar` que
imprime el lint, o corrigiendo el campo. Devolver si cambia otra categoría.
## §#698 — hallazgos de paso del barrido #692 (v1.415.101)

Guía: §0 (merge). Correr `python scripts/lint.py`, `python scripts/lint.py --cierre` y
`python scripts/contrast.py --validar`: esperado el mismo rc y los mismos conteos que antes del
merge; lo único que cambia es la firma `cita_revisada` lista para pegar, con el `pdf_sha`
entrecomillado (medido en una copia de `f57b906f`: 8 líneas por reporte). Devolver si cambia el
conteo de alguna categoría. Los arreglos de escritura (`triage --drop-core` registra antes de
borrar, `check_retractions` conserva la `corrections` cargada a mano, `pdf_sha` escrito como texto)
no se ejercitan sobre la Tesis sin una entrada que los dispare; no hace falta forzarla.
