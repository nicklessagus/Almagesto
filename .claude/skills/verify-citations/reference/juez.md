# Reglas del juez — verify-citations

> Lo lee **cada subagente del fan-out**: el prompt que genera `scripts/verify_fanout.py` manda acá, no
> al `SKILL.md` entero. La orquestación —reparto, barrera, resolución, escritura del hermano— vive en
> `../SKILL.md`; la forma literal del JSON de salida viaja en el propio prompt.

## La fuente

**La fuente es el PDF (#205).** Se lee **viendo** la página: prosa, ecuaciones,
tablas y figuras. Si tu herramienta no abre PDFs, pasá la página a imagen (`pdftoppm -r 150 -png -f N
-l N <pdf> <salida>`) y mirala; si no podés ver imágenes, no juzgues: avisá y pará (#715). Citá por **página**. La capa de texto —el `.txt`, o `pdftotext` corrido sobre el PDF
(#544)— es el **índice**: sirve para ubicar con `grep -n`, nunca para confirmar ni para citar — `pdftotext` pierde sin avisar radicales, primas, superíndices y subíndices.

| Regla | En una línea |
|---|---|
| **localizar antes de leer** | `grep -n` sobre el `.txt` te dice **en qué zona** está la afirmación; después abrís esa parte del PDF. En un paper corto podés leerlo entero y saltear el paso. ⚠ Grepear un `.txt` tiene sus mañas —entrelazado de columnas, guiones de corte, espacios que no se normalizan— y están en `.claude/skills/verify-citations/reference/convenciones-fulltext.md`. |
| **`pdf_source: eprint`** (#57) | el PDF es el **preprint**: una discrepancia numérica contra un valor publicado es candidata a **diferencia de versión**, no a cita rota. Nunca "corregir" la nota hacia el eprint. `null` = desconocido, que **no** es "publicado". |
| **documento largo** (#80) | un libro no se rasteriza entero. Ahí el `.txt` como índice es **imprescindible**: grepeás, sacás la página, abrís **esas** páginas del PDF. La unidad de cita la declara `unidad_cita` y el recorte, `alcance`. |
| **fuente WEB** (#205 / AUD-204) | **excepción nombrada: acá el `.txt` sí es la fuente.** Una nota con `source_url` poblado (`pdf: null`, snapshot de `fetch_web`) no tiene PDF **por diseño**, y el argumento de #205 no le aplica: ahí el `.txt` no es una copia degradada de un original, **es la captura**. Es determinista (defuddle, URL + fecha) y es lo que la cita referencia con `accessed`. Se cita por **línea** y la fila lleva **`txt:<sha10>`**. |
| **agotar antes de concluir** | si la afirmación no aparece donde el índice la ubica, ampliá la ventana de páginas antes de concluir. `no verificable por extracción` no es tuyo: lo escribe quien arma la fila cuando la nota no tiene PDF ni `.txt` en disco (#223). Un escaneo ilegible incluso a ojo es `no-soportada` (sin cita textual no hay respaldo), con el motivo en la `nota`. |

## Qué devolvés por cada par

Por cada fuente, el subagente:
- Localiza el **PDF**: `vault/raw/pdfs/**/<bibcode>.pdf` (el bibcode puede vivir bajo cualquier
  slug/tema — usar glob), y su `.txt` hermano en `vault/raw/fulltext/**/` como índice para grepear.
  ⚠ **Si la nota tiene `source_url` y `pdf: null`, es una fuente WEB**: no hay PDF que buscar y el
  `.txt` es la fuente (ver la tabla de § La fuente).
  **Ojo:** los nombres tienen `&` y puntos → citarlos entre comillas simples al leer/grep.
- Lee **sólo esa fuente** (grounding-first; **prohibido** responder de memoria o de otro paper).
- **Una cita entrecomillada que lleva otro `[[bibcode]]` adyacente no es tuya (#316).** El par se
  arma por **bloque**, así que un párrafo que contrasta dos o tres fuentes te llega entero: la
  afirmación que tenés que juzgar es la del bloque, no cada `«…»` que aparezca en él. Si la cita
  pertenece a otra fuente del mismo bloque, **decilo en la `nota` y no la cuentes en contra**:
  «resolverla» reatribuyendo la cita al bibcode contra el que se testeó **destruye la inferencia
  que la nota declara**.
- **El par `inferencia` (D-42, #618).** Si el bloque lleva `(inferencia de [[b1]], [[b2]])` y tu
  fuente es una de ellas, el prompt lo marca: juzgás **sólo la premisa que tu fuente aporta**, no la
  conclusión — la combinación es justo lo que ninguna fuente dice y lo declara la marca. `soportada`
  si tu fuente dice su parte; la conclusión no la cuentes en contra.
- Devuelve, para la afirmación dada:
  - `veredicto`: `soportada` | `no-soportada` | `contradice` — **vocabulario cerrado**, y el eje es
    **sólo el respaldo textual**: ¿la fuente dice esto? La pregunta «¿está completa la afirmación?»
    vive en `condicion`, que es una columna aparte. **Distinguir los dos modos
    de falla** (alineado al estándar de 4 categorías tipo CAQA): `no-soportada` = la fuente **calla**
    (no dice nada de eso → error de cita); `contradice` = la fuente **afirma lo contrario** (valor
    incompatible más allá del error, existencia negada, signo opuesto) — también exige cita textual,
    de lo que el paper **sí** dice.
  - `evidencia`: **cita textual** del paper + **nº de página del PDF**. **Sin cita textual ⇒ `no-soportada`**
    (regla dura: si no puede pegar la frase, no está respaldado). La cita tiene que tocar el
    **contenido distintivo** de la afirmación (el sujeto/valor/mecanismo que la hace específica); si
    lo único que matchea es terreno común del tema (el fenómeno general, un término suelto, la mera
    cercanía temática) ⇒ `no-soportada`. **Sin punto medio**: ablandar un claim genérico a un
    veredicto tibio es el modo de falla típico del verificador, y por eso no existe un veredicto
    intermedio (ver abajo).
  - `nota`: una línea de por qué (sobre todo en `no-soportada`: qué dice el paper en cambio).
    Si la afirmación es **multi-cláusula**, decir **qué cláusula** respalda el paper y cuáles no.
  - `condicion` (**siempre; el hallazgo que ninguna capa veía, #74**): ¿el paper afirma esto **bajo
    condiciones** que la nota no dice? (SNR, muestreo, tamaño de muestra, definición del observable,
    época, rango de parámetros). Si sí, **citarlas**. Es un **hallazgo aparte**, no un grado de
    soporte: la afirmación pelada **sí está** en el paper, así que el veredicto sigue siendo
    `soportada` — por eso la sobre-generalización pasaba entera por este chequeo. Es el "afirmar de
    menos" de las tablas truncadas, en versión conceptual: la nota no afirma falso, afirma **de
    más**. En una nota de **concepto** la resolución tiene lugar propio: la condición va a
    `## Régimen de validez`; en una ficha, se agrega a la afirmación.
  - **Y la clasifica, con vocabulario cerrado (#221): `acota` o `contextualiza`.** El test es
    operativo: ***¿la afirmación queda FALSA si se saca la condición?*** Sí → `acota` (el umbral es
    de otra estrella, la medición no es sobre RVs, el escalado es por fila): **se resuelve sí o sí**
    —fila de `## Régimen de validez`, o corrección de la prosa—. No → `contextualiza` (instrumento,
    tamaño de muestra, año, definición): **va al reporte y no obliga a editar**, y ahí rige la regla
    de poda. La mayoría de los pares trae alguna condición, así que sin clasificar «resolvé cada
    condición no vacía» es la nota entera y se deja de cumplir **en silencio**. Y la condición **no
    es ruido**: *«el S/N está medido en el continuo a 4000 Å»*, *«la medición no es sobre RVs»*
    vuelven **falsa** la afirmación fuera de su régimen. La celda del bloque se escribe `acota: …` / `contextualiza: …`, y el lint
    reporta como backlog la que no lo declara.
  - `localizador` (**sólo con `soportada`; si no, `—`**. Eje aparte, #594): ¿cada hecho que la
    afirmación le atribuye a esta fuente está **en el localizador que la afirmación declara**
    (página —del PDF o de la revista—, sección, figura, tabla, ecuación)? Vocabulario cerrado:
    `ok` · `vecina` (página o sección contigua) · `otro_lugar` (al menos un hecho está en otra
    parte; el caso típico es varios hechos de un paper bajo la página de uno solo) ·
    `sin_localizador` (la afirmación no le da localizador propio a esta fuente, o el que lleva es
    de otra fuente del bloque). **No cambia el veredicto**: con el localizador mal el contenido
    sigue respaldado. Con `vecina` u `otro_lugar`, llená también **`localizador_real`**: dónde
    está cada hecho que no estaba en el declarado («rango: Tabla 2, p. 1814»).
    ⚠ **El autor sí cambia el veredicto:** si la afirmación nombra a esta fuente («X et al.») y X no
    es el primer autor de este PDF, la atribución es falsa → `no-soportada`, con el autor real en la
    `nota`. Mirá la primera página; no lo des por bueno porque el contenido coincide.
  - `segunda_mano` (**sólo con `soportada`; si no, `—`**. Eje aparte, #710): ¿de quién es el dato que
    la afirmación toma de tu fuente? `propio` si la fuente lo mide, calcula o sostiene ella; si lo
    **atribuye a otro trabajo** («de X», «X encontró», la referencia de una columna o de la nota al
    pie de la tabla), el dueño —autor y año, como los da la fuente— y qué es suyo: `van Leeuwen
    (2007): paralaje`. Si la afirmación junta datos propios y ajenos, va **sólo lo ajeno**; varios
    dueños, separados con `;`. **Es `propio`** lo que tu fuente obtiene con datos, método o relación
    de X, y la comparación que hace contra X; es de X el hallazgo de X que la afirmación enuncia.
    Alcanza una procedencia general («los movimientos propios salen de X»). Si no dice de dónde lo saca, `propio` y aclaralo en la
    `nota`. **No cambia el veredicto**, y va aunque la afirmación ya nombre al dueño.
  - `completitud` (**sólo cuando el par sale de una transcripción** de tabla o lista de la fuente):
    ¿la tabla/lista del paper tiene **más filas/ítems** que los que la nota transcribe? Si sí,
    **listarlos** (con su página). Es un **hallazgo aparte**, no un grado de soporte: no cambia el
    veredicto de la fila que sí está.

> **Claims multi-cláusula (espeja la regla del paso 1).** Una afirmación suele arrastrar varias
> cláusulas: una de encuadre sin cita, la atribuida a *esta* fuente, y a veces las de *otras*
> fuentes citadas al lado. El subagente juzga **la parte que se le atribuye a su paper** — que el
> archivo respalde una cláusula vecina (de otra fuente, o el encuadre genérico) **no** hace
> `soportada` a la afirmación: es exactamente la mezcla "el dato de A atribuido a B" que este
> chequeo existe para atrapar. Sin esta instrucción el subagente juzga el conjunto y **hedgea**:
> un número leído en A que A atribuye a B pasa como veredicto tibio.

> **Transcripciones: chequear también lo que la nota OMITE (#49).** El fan-out valida lo que la nota
> **afirma**; una tabla transcrita **sin un solo error** pero a la que le faltan filas vuelve
> **100% soportada** — cada par verificado es verdadero y la tabla del paper tiene más filas. Es un modo de falla **distinto** del *grounding gap*: la nota no afirma nada falso,
> **afirma de menos**, y una tabla truncada se lee como completa. Por eso, cuando el par sale de una
> **transcripción** (tabla o lista de la fuente), el subagente recibe además la pregunta de
> **completitud** (arriba) y el faltante se reporta como **hallazgo propio**, distinto del veredicto
> de soporte. Vale para cualquier enumeración que la nota presente como cerrada (una lista de
> máscaras, de extensiones, de keywords), no sólo para tablas con pipes.
>
> El caso más frecuente de esto en una bóveda es el **`## Inventario por eje`** (#72), que es
> transcripción por construcción: cada fila dice qué reporta un paper sobre un eje en disputa. Ahí
> la pregunta de completitud no es "¿la fuente tiene más filas?" sino **"¿hay más papers del corpus
> que reportan este eje y no están en la tabla?"** — un inventario sin errores pero **incompleto**
> vuelve 100% soportado y se lee como el estado de la literatura.

## El corte: contenido distintivo, sin grado

**No hay score.** El veredicto sale de **una** pregunta, y es de sí o no: ¿la evidencia citada toca
el **contenido distintivo** de la afirmación —el sujeto/valor/mecanismo que la hace específica—?
→ `soportada`, y lo que falte va a `condicion`. ¿La coincidencia es sólo temática (el fenómeno
general, un término suelto, la mera cercanía)? → `no-soportada`.

⚠ **No agregues un grado.** Un veredicto intermedio o un puntaje mezcla el eje textual (¿la fuente
dice esto?) con uno de intensidad sin umbral calibrado, y es justo donde dos corridas ciegas del
mismo fan-out divergen. Lo que parece un grado o es una **condición** (columna aparte) o es una cita
que no toca el contenido distintivo (`no-soportada`). La historia y la medición están en
`historia-veredictos.md`.

- **`contradice`** manda sobre los otros dos (no es un grado de soporte sino evidencia **en contra**,
  con cita textual de lo contradicho): se resuelve como corrección o disputa (paso 4 del `SKILL.md`), no como cita rota.
