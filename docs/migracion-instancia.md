# Guía de migración para una bóveda instanciada

Qué revisar **en tu bóveda** cuando traés una versión nueva del framework. Un fix del template puede
dejar en la instancia tres cosas distintas, y sólo la primera se arregla sola al mergear:

| | qué es | quién lo arregla |
|---|---|---|
| **código** | el script se comporta distinto | el merge |
| **artefacto** | una nota, un registro o el `log` quedaron con el defecto ya escrito adentro | **vos, con esta guía** |
| **hábito** | el comando que venías corriendo ya no es el correcto | vos, leyendo la sección |

⛔ **Esta guía es acumulativa y va por versión.** Corré sólo las secciones **posteriores** a la
versión que tenías. La versión de tu bóveda está en `scripts/lib_config.py`
(`ALMAGESTO_VERSION`) — la del framework que tenés, no la del contenido.

⚠ **Desde v1.412.0 (#624) los migradores de un solo uso no están en HEAD.** Las secciones de
versiones anteriores que los nombran se corren con el template en el tag `v1.411.3`
(`git -C <template> checkout v1.411.3`, el script contra tu bóveda, y de vuelta a `main`); ver §2ab.

⚠ Cada sección declara **qué mide** y **qué NO**: un chequeo que no puede correr sale *no evaluable*
con su motivo, nunca en verde (D-43).

---

## 0 · Cómo traer esta versión (cambió, #390)

```bash
git fetch upstream
git -c merge.ours.driver=true merge upstream/main
```

⛔ **No registres el driver en el clon.** Hasta 1.171.0 el `README` mandaba
`git config merge.ours.driver true` «una vez por clon» y el lint lo **exigía**. Es una regla por
**path**, y git no puede condicionarla por remoto: contra `upstream` protege tus archivos de
instancia, y contra `origin` —tu otra máquina— **descarta en silencio lo que traiga el remoto**, sin
conflicto y sin aviso. Pasándolo por comando tenés la protección donde la querés y el conflicto
—visible, con las dos versiones— donde lo necesitás. Medido en repos sintéticos, los cuatro
escenarios están en `tests/test_merge_ours_driver.py`.

**Chequeo (una vez):**

```bash
git config --get merge.ours.driver        # no debe imprimir nada
git config --unset merge.ours.driver      # si imprimió `true`
```

Desde 1.172.0 el lint **bloquea** el clon que lo tenga registrado y tenga `origin`.

### 0.1 · Auditar si algún merge anterior te comió contenido

Si alguna vez tuviste el driver registrado **y** mergeaste `origin` (trabajo entre dos máquinas),
puede haber pérdida silenciosa en el historial. Esto la encuentra:

```bash
git fetch upstream
git log --merges --format=%H | while read m; do
  p2=$(git rev-parse -q --verify "$m^2") || continue
  git merge-base --is-ancestor "$p2" upstream/main && continue   # merge del TEMPLATE: descartar lo suyo es lo correcto
  mb=$(git merge-base "$m^1" "$p2")
  for f in vault/wiki/log.md vault/STATUS.md vault/wiki/index.md \
           vault/config/objective.yaml vault/config/stars.yaml vault/config/themes.yaml \
           vault/wiki/matrices/method_star.md; do
    git diff --quiet "$mb" "$p2" -- "$f" && continue   # el remoto no lo cambió: no hay nada que descartar
    if git diff --quiet "$m" "$m^1" -- "$f"; then
      echo "⛔ $(git log -1 --format='%h %ad' --date=short $m)  $f"
    fi
  done
done
```

Dice: *el remoto cambió ese archivo respecto del ancestro común y el merge conservó tu versión byte
a byte* — o sea, lo del otro clon se descartó. Dos filtros, y los dos hacen falta:

- **contra `upstream`**: descartar lo del template **es** lo que `merge=ours` promete, así que ahí
  no hay hallazgo;
- **contra el `merge-base`**, no contra tu propio padre: comparar las dos ramas entre sí marca todo
  archivo donde **sólo avanzó tu máquina**, que es el caso normal y no una pérdida. Sin este filtro
  el auditor sobre-reportaba, medido: 2 de 4 hits eran de esa clase.

⛔ **Un hallazgo NO es pérdida por sí solo: depende del artefacto.** Los tres se comportan distinto
y confundirlos hace perder tiempo o, peor, restaurar estado viejo encima del vigente:

| artefacto | contrato | qué significa un hallazgo |
|---|---|---|
| `vault/wiki/log.md` | **append-only** | **pérdida real**: lo appendeado por la otra máquina no está. Recuperar del historial |
| `vault/STATUS.md` | **se reescribe** (#302) | casi seguro **estado superado**: mirá la FECHA del STATUS actual, no las líneas |
| `vault/wiki/index.md` | **se estampa** | **regenerable**: `python scripts/make_notes.py --restamp-index` |
| `vault/config/*.yaml`, `matrices/method_star.md` | curación | **pérdida real**: recuperar del historial |

Para recuperar lo appendeado de un `log` (el único caso donde el diff se lee derecho):

```bash
git diff <merge>^1 <merge>^2 -- vault/wiki/log.md    # lo que traía el remoto
```

y appendear a mano lo que falte, en su fecha. **No** `git checkout` del archivo entero: te llevás
puesto lo tuyo.

> **Medido en una bóveda real** (`Almagesto-Tesis`, 2026-09-03): 58 merges revisados, **1** con
> descarte (2026-09-02, el incidente que produjo #390), sobre **2** archivos —`log.md` y
> `STATUS.md`—. Resultado del triage: el `log` se había recuperado a mano (0 líneas faltantes) y el
> `STATUS.md` era **estado superado por contenido más nuevo** — 0 daño vivo.
>
> ⚠ La primera versión de este auditor reportaba **4**: `index.md` y `themes.yaml` entraban sin que
> el remoto los hubiera tocado, y la tabla de abajo los clasificaba como «regenerable» y «pérdida
> real» — o sea que mandaba a buscar en el historial algo que nunca se perdió. Lo cazó el revisor
> de la instancia; el filtro por `merge-base` es lo que lo cierra.

---

## 1 · v1.173.0 (#386/#387) — el barrido global de citas

**Qué cambió.** `contrast.py --validar` ahora conoce las dos formas en que el `log` se corrige
sin editarse: la marca `⚠ corregido <fecha> → <entrada nueva>` (#238) y la cita dentro de un
**blockquote**, que es *mención* y no afirmación de la bóveda (#387). Antes las ignoraba, así que una
entrada corregida **exactamente como el framework manda** bloqueaba el gate para siempre.

**Y es pasada periódica declarada**, no sólo paso de cierre:

```bash
python scripts/contrast.py --validar        # SIN slug: toda la bóveda
```

⚠ **Sin slug.** El paso de cierre de cada operación lo corre **con** el slug del sujeto, que mira
sólo sus notas: medido, el acotado daba `0` mientras el global daba `1`, con cuatro sujetos cerrados
en verde sobre un gate que nunca lo estuvo. Si nunca corriste el global, corrélo ahora.

**Qué esperar.** Las citas del `log` ya marcadas dejan de contar, declaradas en la línea de
población como *declarada(s) y resuelta(s)*. Medido en `Almagesto-Tesis`: de **70** citas del `log`,
**7** quedan exentas por la marca y **3** por blockquote.

**Qué hacer con lo que quede:**

- Una cita alterada se corrige **copiándola del JSON de extracción**
  (`python scripts/contrast.py <slug> --grep "<re>"`), nunca re-tipeándola (#322) y nunca contra el
  `.txt`, que es índice degradado.
- Una entrada vieja del `log` que quedó refutada: **marcala**, no la edites, y poné la marca
  **pegada a la afirmación** (misma línea o continuación del mismo bullet) — una marca en el
  encabezado `##` exime el encabezado, no un bullet cuatro líneas abajo.
- Una entrada que **cita** una cita defectuosa para explicarla: ponela en **blockquote**.

**Artefacto nuevo, commitealo:** `vault/config/registro/_citas.yaml` — cuándo se miró la coherencia
de citas, igual que `_red.yaml` para la caducidad de red. Sólo lo escribe la pasada **global**.

---

## 2 · v1.174.0 (#363) — cambió un mensaje del lint, no tu bóveda

**Qué cambió.** El backlog *«la nota se apoya en el PREPRINT habiendo versión publicada»* (#298) ya
no arrastra una premisa que el código había retirado en 1.111.0: el `else` de `pdf_source: eprint`
dejó de apagar el chequeo de cita textual y nueve lugares seguían diciendo que sí, uno de ellos el
texto que el lint imprime.

**Qué hacer en tu bóveda: nada.** El hallazgo sigue siendo válido por su otra mitad —la nota lee el
preprint teniendo publicado— y la acción sigue siendo la misma (`fetch_pdf.py <slug> --force`, o
dejar la salvedad). Lo que cambia es el costo/beneficio que venías calculando: **no** hay agujero de
verificación asociado.

**Chequeo, por si la premisa se copió a contenido tuyo:**

```bash
grep -rn "exime del chequeo\|exención que apaga" vault/
```

Sin salida = no se propagó. Si aparece en una nota o en `STATUS.md`, corregí esa frase (en el `log`
se **marca**, no se edita).

> Medido en `Almagesto-Tesis`: 0 hits en `vault/`, sobre 117 notas con `pdf_source: eprint`.

---

## 2b · v1.175.0-v1.177.0 (#374 · #371 · #372) — la cadena de la segunda lente

Los tres arreglan el mismo ciclo: el **archivo** donde escribe una segunda lectura, la **identidad**
con que se la lee, y los **ejes** que su vista declara. Sólo el primero deja algo que revisar en el
contenido, y es el que más importa.

### #374 — el gate ahora VE las citas de las segundas lentes

`contrast` identificaba una extracción por el nombre del archivo y `harvest_views` por el `bibcode`
de adentro. Mientras el nombre **es** el bibcode las dos coinciden; con una segunda lente
(`<bib>__<lente>.json`) divergen, y todas las citas de esa lectura caían en *no evaluable* con el
gate devolviendo `rc 0` — sobre citas que no había mirado.

⛔ **Lo que esto significa para vos: el barrido puede reportar HOY cosas que ayer callaba.** No es
una regresión: es población que entra por primera vez.

```bash
python scripts/contrast.py --validar
```

Si aparecen hallazgos nuevos, se corrigen como siempre: **copiando la cadena del JSON de
extracción** (`python scripts/contrast.py <slug> --grep "<re>"`), nunca re-tipeándola (#322).

> Medido en `Almagesto-Tesis` (2026-09-03): **187** extracciones, **13** con nombre distinto de su
> bibcode. Ésas son las que entran a la población del gate por primera vez.

### #371 — dónde escribe la próxima segunda lectura

`extraction_prompt … --enfasis` mandaba escribir en `<bibcode>.json`, o sea **el archivo de la
primera lente**, que es un artefacto versionado y no regenerable (#311). Ahora deriva el nombre de
la lente.

**Nada que reparar hacia atrás si usaste el workaround** de repuntar los prompts a mano: los
archivos ya tienen el nombre correcto. Lo que cambia es que la próxima corrida no necesita el
workaround, y que el cosechador **avisa** si dos archivos declaran el mismo `(bibcode, sujeto,
lente)`.

### #372 — la lente que declara cada vista

`harvest_views` estampaba los ejes del **tema** en toda vista, así que una segunda lente con
`--ejes` propios quedaba declarando ejes que nunca preguntó (rompe INV-146 y el diff de D-49).

**Chequeo:** una vista con `enfasis` cuya `lente` no sean las claves de `ejes` de **su** JSON.

```bash
python - <<'EOF'
import json, pathlib, sys
sys.path.insert(0, "scripts"); import lib_config as cfg
ejes = {}
for f in sorted(cfg.EXTRACCION.glob("*/*.json")):
    try: d = json.loads(f.read_text(encoding="utf-8"))
    except Exception: continue
    v = d.get("vista") or {}
    if v.get("enfasis"):
        ejes[(str(d.get("bibcode") or "").strip(), v.get("sujeto"), v["enfasis"])] = list(d.get("ejes") or {})
mal = 0
for nota in sorted(cfg.PAPERS.glob("*.md")):
    fm = cfg.split_fm(nota.read_text(encoding="utf-8"))
    for v in (fm.get("vistas") or []):
        k = (fm.get("bibcode"), v.get("sujeto"), v.get("enfasis")) if isinstance(v, dict) else None
        if k and k[2] and k in ejes and list(v.get("lente") or []) != ejes[k]:
            print("⛔", nota.name, k[2]); mal += 1
print(f"vistas con lente desalineada: {mal}")
EOF
```

Se corrige a mano en el frontmatter de la nota (la `lente` de esa vista pasa a ser las claves de
`ejes` de su JSON): el cosechador **no pisa** una vista ya escrita, así que re-correrlo no la
repara.

> Medido en `Almagesto-Tesis`: **16** vistas con `enfasis`, **0** desalineadas — ya se habían
> corregido a mano cuando se abrió el issue.

## 2c · v1.178.0-v1.180.0 (#373 · #364/#388 · #359) — las citas que nadie miraba, y su ruido

### #373 — el barrido ahora entra en `## Vista`

En una nota de paper el bibcode es la nota, no un link, así que sus citas no tenían par para el
fan-out ni candidato para el gate. Ahora el bibcode de la nota se **suma** a los adyacentes.

⛔ **Es la sección con más citas de tu bóveda y entra entera a la superficie de chequeo.** Corré:

⚠ Y esperá que suba mucho **«sólo respaldada por la extracción»** (#341): son las citas que su
propia extracción dice y su `.txt` no. Es el veredicto correcto —el `.txt` es índice degradado— y
**no** es un hallazgo: viaja en la línea de población para que no se lea como verde limpio.

```bash
python scripts/contrast.py --validar
```

> Medido en `Almagesto-Tesis` (2026-09-03): de **3** citas miradas se pasa a **5482**, y los
> hallazgos bloqueantes quedan en **0**. Los 13 que aparecían en el camino eran los dos defectos que
> este mismo cambio destapó, ya corregidos: una mención en la celda vecina que robaba la atribución
> (5) y una asimetría de #326 en la matemática (7).

### #364/#388 — baja el ruido del carril `.txt`

Los avisos «el `.txt` dice otra cosa» sobre-reportaban por tres mecanismos que no rompen ninguna
palabra: empalme de columnas, comillas TeX y ligaduras. **No hay nada que arreglar en tu contenido**:
el reporte se acorta solo.

> Medido en la misma bóveda: **231 → 155** avisos, y `icasso.md` —donde los cuatro casos se habían
> verificado abriendo el PDF— pasa de **4 a 0**. ⚠ Los 155 restantes no están clasificados: que
> bajen no los declara falsos. ⛔ Y esa medición mide **ruido, no sensibilidad**: el verdadero
> positivo de #364 ya estaba corregido en la nota y en el JSON, así que no está en el corpus — quien
> sostiene que el detector sigue cazando lo que debe es su test unitario, no este número.

### #359 — el cosechador avisa sobre la extracción, no sólo sobre la nota

`harvest_views` cruza ahora cada cita del JSON contra el `.txt` del paper. Vas a ver líneas nuevas
al cosechar. **Avisa y no rechaza**: la extracción entra igual.

Qué hacer con una: **abrir el PDF en esa página**. Si el `.txt` tiene razón, se corrige el JSON de
extracción **y** la vista que ya se estampó — el cosechador no pisa prosa escrita, así que
re-correrlo no la repara.

> Medido: **129** avisos potenciales sobre 3117 citas de extracción de toda la bóveda (4 %), que por
> corrida de cosecha son unas pocas. ⚠ El aviso por AUSENCIA no existe a propósito: el 36 % de esas
> citas no está en su `.txt` y casi todo es degradación del índice.

## 2d · v1.181.0-v1.182.0 (#378 · #379 · #380) — la cabecera de las notas de paper

Los tres son **una sola cascada**, y conviene leerla entera antes de tocar nada:

1. **#378** inserta el aviso de capa LLM ENTRE el H1 y la línea de cabecera (orden invertido).
2. Con ese orden, `--restamp-abstracts` mete `## Abstract` **arriba** de la cabecera y la cabecera
   queda **dentro** de esa sección.
3. **#379**: el cosechador reemplaza `## Abstract` entera y **se lleva la cabecera puesta**, sin
   aviso y con el lint en 0.
4. **#380**: el detector que debía verlo callaba sobre justo las notas que tenían link.

⚠ **La precondición del daño es la nota SIN `## Abstract`** (el stub off-ADS de #124/#277), así que
buscá ahí primero: #378 sólo hace daño donde #277 ya había fallado.

**Chequeo (los tres estados, que piden acciones distintas):**

```bash
python - <<'EOF'
import sys; sys.path.insert(0, "scripts")
import lib_config as cfg, make_notes as mn
ok = desp = aus = 0
for f in sorted(cfg.PAPERS.glob("*.md")):
    if f.name.endswith(".verif.md"): continue
    t = f.read_text(encoding="utf-8")
    if mn.find_header_line(t) is not None: ok += 1
    elif mn.header_line_anywhere(t) is not None: desp += 1; print("MOVER      ", f.name)
    else: aus += 1; print("RECONSTRUIR", f.name)
print(f"en contrato: {ok} · desplazadas: {desp} · ausentes: {aus}")
EOF
```

| estado | qué pasó | qué hacer |
|---|---|---|
| **desplazada** | está, en el lugar equivocado | moverla a mano, o `make_notes.py --fix-header-order` en el tag `v1.411.3` |
| **ausente** | ya se perdió | **reconstruir del historial de git** — `--restamp-pdf-links` NO puede: necesita la cabecera que falta |

Y una tercera, sin daño pero con riesgo: la nota con el **orden invertido** que todavía tiene su
`## Abstract`. No se rompe hoy; si alguna vez pierde la sección, el backfill corre encima y la
cascada arranca. Las normalizaba el mismo migrador (en el tag `v1.411.3`), que **no toca** las que
ya están en orden canónico.

> Medido en `Almagesto-Tesis` (2026-09-03): **188 notas de paper, 188 en contrato, 0 y 0** — las 10
> dañadas ya se habían reparado a mano cuando se abrieron los issues. En la instancia donde se
> midieron: 60 de 169 con orden invertido, 10 avanzadas, 6 con la cabecera borrada.

## 2e · v1.184.0-v1.186.0 (T3: #365 · #368 · #366 · #369 · #389 · #370 · #385) — el flujo de verify

**Nada que reparar en el contenido.** Lo que cambia es **cómo se corre** el fan-out y cómo se
escribe prosa citada. Tres hábitos nuevos y un chequeo:

| hábito | antes | ahora |
|---|---|---|
| repartir el fan-out | prompts armados a mano, `--esperados` contado a ojo | `python scripts/verify_fanout.py <nota> --out build/<slug>/verif/<ronda>` escribe un prompt por fuente y el manifiesto; la barrera se corre **sin** `--esperados` y nombra la fuente que falta (#369) |
| copiar una cita a la PROSA | transcribir a mano | `python scripts/contrast.py <slug> --cita --grep "<re>"` emite `«valor» (loc) [[bibcode]]` pegable (#385) |
| reconstruir el bloque tras re-anclar | la cadena se perdía con el ancla | el escritor empareja cada par con su fila previa y encadena (#366/#407); sin ronda, `write_verif_sidecar.py <nota> --reanclar` (#480 — `chain_from_reanchor` se borró: nunca tuvo llamador) |
| corregir | reescribir con más cuidado | **sacar** la parte equivocada primero; `apply_fixes` avisa si un fix agrega citas (#389) |

**Chequeo nuevo del lint (backlog):** un `[[bibcode]]` dentro del blockquote de alcance de
`## Huecos` o de una hipótesis (#368). Es contabilidad del corpus, no una cita, y el fan-out lo toma
como par que ningún PDF puede respaldar. Se reemplaza por el nombre del paper.

> Medido en `Almagesto-Tesis`: el caso que abrió #368 ya estaba corregido a mano (tres links →
> «Meinecke 2002, Remes 2011 y Du 2014»).

## 2f · v1.183.0-v1.188.0 (#359 · #367 · #356 · #355 · #383 · #362) — artefactos y adquisición

**Nada que reparar en el contenido.** Tres cosas que vas a ver, y conviene saber de antemano:

- **El cosechador imprime de golpe muchos avisos (#359, v1.183.0).** Antes el cruce contra el
  `.txt` corría después del estampado, y sobre una bóveda ya cosechada el rechazo de la vista lo
  cortaba antes: **nunca** se veían. Ahora corre antes de tocar la nota, sobre toda extracción
  admisible. No es regresión: es la población que estaba y no se mostraba. Cada aviso pide **abrir
  el PDF** en esa página; si el `.txt` tiene razón, se corrige el JSON **y** la vista estampada.
- **`pdf_sha` sólo aparece en lo que se estampe desde ahora (#383).** `stamp_pdf` guarda el hash
  al escribir `pdf:`, y con él detecta el REEMPLAZO del archivo por otro de distinta procedencia
  (deja `pdf_source`/`eprint_version` en `null` y avisa). Las notas existentes **no** llevan hash y
  no se tocan —registrarlo en todas sería el diff de 169 archivos que #378 evitó—, así que en ellas
  el reemplazo no se detecta. Chequeo que sí corre en todas: el par `pdf_source` de editor +
  `eprint_version` es **bloqueante**.
- **`--rename-paper VIEJO NUEVO --fix-key` para una clave EQUIVOCADA (#355).** Sin el flag, el
  renombre escribe `versions[]`, que es el alias de D-19 y exime de los chequeos de identidad;
  para una clave que no identifica a nada eso es una afirmación falsa blindada. Con el flag no se
  escribe y el comando imprime la entrada del `log` con la marca de #238, lista para pegar. Y el
  renombre re-apunta `pdf:`/`fulltext:` por verdad de disco (#356), que antes quedaban al viejo.

Lo demás no deja rastro visible: cerrar un `pending` off-ADS estampa `pdf:` en la nota que ya
existía (#367), y con la cuota de OpenAlex en cero `refs_of` sigue andando por la entidad única, que
cuesta 0 (#362) — el orden de gasto está en `docs/operacion.md`.

> Medido en `Almagesto-Tesis` (v1.188.0, validado por su instancia): **129** avisos de #359 sobre
> los cinco sujetos, uno a uno los mismos de la medición a mano del 03 · `pdf_sha` en **0** notas ·
> categoría #383 en **0** sobre 188 notas de paper · `refs_of` contra OpenAlex real, 79 referencias
> sobre un DOI. La deuda declarada en su STATUS: esos 129 y los 155 avisos del `.txt`, que piden
> PDFs de a uno y son operación de `maintain` aparte.

## 2g · v1.189.0-v1.190.0 (#361 · #358) — la cascada que nadie miraba, y el PDF que sí había

**Nada que reparar en contenido; dos cosas para correr.**

- **Categoría nueva del lint, backlog: `cascada_sin_correr` (#361).** Sólo mira temas **off-ADS o
  mixtos** (`source:` declarado y distinto de `ads`) y lee `descubrimientos` del registro, con
  tres estados: *nunca corrió* · *corrió y no trajo nada* · *corrió con backends caídos* (nombra
  cuál; un backend caído en una corrida y sano en otra **no** es deuda, y `NO CORRIÓ: …` es
  decisión, no caída). Esperado en `Almagesto-Tesis`: **2** hallazgos — `icasso` (OpenAlex FALLÓ
  en sus dos corridas del 08-31) y `rv-doppler` (sin `descubrimientos`). `ica` e `ica-ruido` corrieron
  con los tres backends y no salen. Se cierra corriendo `python scripts/discover.py --theme <slug>`
  cuando OpenAlex tenga presupuesto (#362: el aviso lo dice). ⚠ `rv-doppler` es corpus declarado
  con `source: local-pdfs` porque #384 todavía no existía; cuando entre #384 y pase a `source: ads`
  + `query: null`, sale solo de esta categoría.
- **El anclaje ya no muere con traceback (#361 a).** Deja fila `anclaje` en la cobertura del
  registro, con los tres estados. Sólo en corridas nuevas: las entradas viejas de `descubrimientos`
  no la tienen y no se tocan.
- **`fetch_pdf` cae al resolver de acceso abierto antes de rendirse (#358).** Cascada completa,
  OpenAlex → Unpaywall → Europe PMC → arXiv por título exacto, **todos** los candidatos. En
  `icasso` los dos «sin conseguir» eran open access: re-corré

  ```bash
  python scripts/fetch_pdf.py icasso          # esperado: 2022PLoSO..1770556W (OpenAlex → PLoS) y
                                              # 2019Bioin..35.4307C (OUP bloqueado → Europe PMC)
  python scripts/extract_fulltext.py icasso   # el .txt de los dos
  python scripts/lint.py
  ```

  `fetch_pdf` estampa `pdf:` en la nota que ya existía (#304) y `extract_fulltext` el `fulltext:`.
  `pdf_source` queda `publisher` para PLoS (`publishedVersion` según OpenAlex) y **desconocido**
  (`null`) para la copia de Europe PMC — es honesto: no se sabe si es la versión del editor. El
  residuo `build/<slug>/missing_pdf.json` trae ahora `estado: sin-copia-libre | bloqueado` y
  `copias_libres`; la referencia `rescate-pdfs.md` dice qué hacer con cada uno.

> Medido en el template (2026-09-04): smoke real con los dos DOI del issue, 874 KB y 750 KB, el
> segundo sólo por Europe PMC. La instancia mide lo suyo y lo deja en el `log`.

## 2h · v1.191.0-v1.197.0 (T5: #354 · #360 · #384 · #382 · #357 · #353 · T6: #377 · #376) — temas de método y config

**Dos cosas para correr, una para decidir, y un hallazgo real que el lint va a bloquear.**

- **`check_sources.py` (#353): correlo sobre cada tema con `sources:` y mirá el bloqueante.**
  Nuevo script; cruza lo que cada item de `sources:` declara (`author`/`year`/`title`) contra
  Crossref por `doi` o, sin registro (los `10.48550/arXiv.*`) o sin `doi`, contra la primera
  página del PDF. Registra el veredicto en `registro/<slug>.yaml` (`fuentes_chequeadas`) y no toca
  `themes.yaml`. Hasta que corra, el lint reporta cada fuente como *nunca cruzada* (backlog):

  ```bash
  for t in ica ica-ruido icasso; do python scripts/check_sources.py $t; done
  python scripts/lint.py
  ```

  Medido en dry-run sobre tus 52 fuentes (2026-09-04): **1 bloqueante** — `2006VanDerBaan` declara
  «VanDerBaan» y Crossref dice **Vrabie** para ese DOI (es la atribución falsa de #353, repetida);
  se corrige la entrada (autor, clave si corresponde vía `--rename-paper … --fix-key`, #355) o el
  DOI. Backlog esperado: 3 títulos con variantes (`2013Waldmann`, `2006Tichavsky`, `2010ComonJutten`),
  `2008Yang` año 2008 vs 2007 (online-first: no bloquea), 6 `no-evaluable` (5 arXiv sin PDF legible
  + `2001LevineDomany` sin registro) y **14 primeras páginas** que no confirman apellido o año
  (capítulos, preprints): ésas se cierran abriendo el PDF; si la declaración es correcta, quedan
  como backlog declarado — el carril PDF nunca bloquea.
- **`fetch_pdf` ya corrió para #358; nada nuevo acá.** `--restamp-alcance` ahora también lee
  `extra_core` (#382): corré `python scripts/make_notes.py --restamp-alcance` (esperado: 0 notas
  si ninguna entrada de `extra_core` declara `unidad_cita`; la tesis `2021PhDT.........6D` de
  `rv-doppler` es la candidata — declarale `unidad_cita: pagina` + `alcance:` en su entrada y
  re-corré; el prompt de extracción va a ramificar).
- **`rv-doppler` deja de mentir en `source:` (#384):** ponele `source: ads` (o borrá `source`) y
  dejá `query: null` + `extra_core:`; sacá `sources: []`. `ingest_theme.py rv-doppler` corre la
  sub-cadena `--extra-only` sin el aviso de tema mixto, y el tema sale de `cascada_sin_correr`
  (#361) porque ya no es off-ADS.
- **Dos categorías de backlog nuevas que van a aparecer:** `tema_ejes_heredados` (#360) para todo
  tema con `facet:` y sin `ejes:` (esperado: `ica`, `ica-ruido`, `icasso` si no los declararon), y
  `vista_ejes_faltantes` pasa a decir *no evaluable* para las vistas de esos temas. Se cierra
  declarando `ejes:` (los del contraste 3b), aunque sea `ejes: []`.
- **Cambia una pantalla, no un artefacto:** el probe y la corrida imprimen SIEMPRE `fq: … (del
  objetivo | del tema | heredado | null — no acota)` (#354), y el probe del tema con
  `fundacional_min_citas` muestra el rango de citas de ADS y avisa si el `fq` no es astro (#357).
  La decisión `fundacional_fuente: openalex` queda abierta en `docs/decisiones-abiertas.md`.
- **Regla de oro (#377):** desde una instancia se abre el issue y se para ahí. Sin efecto en
  contenido.

> Medido en el template (2026-09-04): las 52 fuentes de `Almagesto-Tesis` en dry-run (sin escribir
> nada en la instancia); la instancia mide con el registro escrito y lo deja en el `log`.

## 2i · v1.198.0 (T5b: `--promote-source`) — la fuente declarada que tenía bibcode ADS

**Una operación para correr si `check_sources` (o vos) encontró una fuente de `sources:` con
bibcode ADS.** El caso de #353 (`2011Yang` → `2011PLoSO...627594P`) ya lo migraste a mano y perdió
el `no_vista` en el camino; para las que queden:

```bash
python scripts/triage.py ica --promote-source <key> --bibcode <bibcode ADS>
# pegá el `extra_core` que imprime, sacá el item de `sources:`, pegá la marca ⚠ corregido en log.md
python scripts/ingest_theme.py ica          # idempotente
python scripts/lint.py
```

Mueve nota, hermano `.verif.md`, PDF/`.txt` bajo todos los slugs, extracción y wikilinks; **no**
escribe `versions[]` (la clave era errónea, #355); re-estampa título/autor/año/doi/bibstem/citas/
keywords/abstract desde ADS; y compara la curación de la nota antes y después — si algo se perdió
lo grita con el `git show` para recuperarlo (rc 1). Candidatos en tu bóveda: los items de
`sources:` cuyo DOI resuelva a un bibcode ADS (`2012Waldmann`/`2013Waldmann` son ApJ: casi seguro
lo tienen; verificá con `python scripts/query_ads.py --probe 'doi:"<doi>"'`).

## 2j · v1.199.0 — seguimiento de #353 (los seis hallazgos del validador)

**Una cosa para correr:** `python scripts/make_notes.py --restamp-sources-meta` — desde ahora,
corregir `author`/`title`/`year`/`doi`/`n_authors` en `sources:` llega al stub off-ADS (antes
había que editar la nota a mano; la curación no se toca). Esperado en `Almagesto-Tesis`: 0 notas
si ya arreglaste las cuatro a mano; si alguna difiere de la config, la lista.

Y **re-corré `check_sources.py` sobre `ica`**: cambia el carril PDF —primera página ilegible
(mojibake) sale *no-evaluable*, no «falta el apellido»; `Herrero1` ya no es falso; y un apellido
compuesto (`Le Bihan`, `van der Baan`) ya no bloquea contra Crossref. Esperado: los cuatro
Hyvärinen pasan de `autor` a `no-evaluable (primera página ilegible)`, y `2007GomezHerrero` a
`ok`. Lo demás es cosmético: el `extra_core` de `--promote-source` parsea como YAML y el resumen
de `--fix-key` ya no promete un alias que no escribe.

## 2k · v1.200.0 (#392) — «prohibido de memoria» donde el agente ESCRIBE identidad

**Nada que correr: es una regla.** `CLAUDE.md` la lleva transversal (todo campo que identifica algo
sale de una fuente abierta en ese momento; el `.bib`/`.xlsx` al lado del PDF se lee **antes**), y
los cuatro skills donde se declara metadata llevan el comando concreto (`ingest-theme`,
`append-knowledge`, `ingest-star` para `aliases`, `find-contradictions` para el `value` de una
disputa). Lo que sí conviene: al declarar la próxima fuente, seguir el paso nuevo y correr
`check_sources.py <slug>` antes de cerrar. Los puntos 3 (tercer carril de `check_sources` contra
`.bib`/`.csv`) y 4 (cruce de `url:` contra el `<title>` del snapshot; `aliases` contra SIMBAD, que
el lint ya hace por #82) quedan propuestos en el issue, no implementados.

## 2l · v1.201.0 (#392, puntos 3 y 4) — el `.bib` del usuario y el snapshot web como carriles

`check_sources` suma dos carriles. **`.bib`**: si en la carpeta del `pdf:` declarado (tu
biblioteca, no la copia de la bóveda) hay un `*.bib`, se busca la entrada por DOI, por nombre de
archivo en `file =` o por título, y se compara como Crossref (autor/año bloquean). **Web**: una
`url:` se cruza contra el arranque del snapshot que guardó `fetch_web` (apellido y año; nunca
bloquea). ⚠ El `.bib` es **para el momento de la ingesta**, como el PDF que entregás: se lee en la
carpeta donde está el `pdf:` cuando lo declarás. Si después repuntás `pdf:` a la copia del vault
(#299), el carril ya corrió; no hay campo de config para una biblioteca externa, a propósito. Para verlo: `python scripts/check_sources.py ica` de nuevo; si tu biblioteca tiene un
`.bib` al lado de los PDFs, los `no-evaluable` de arXiv pasan a `[bib]`. `.csv`/`.xlsx` no se
leen (decidido: demasiado específico); ésos los lee el agente antes de declarar (§2k).

## 2m · v1.250.0 (#430) — la prosa del triage que se perdía en silencio

`write_verif_sidecar` re-escribe la sección `## Verificación de citas` de la nota en cada corrida y
**preservaba** el texto libre de las tres sub-secciones —el triage de la corrida— comparando el
arranque de la línea **sin normalizar**. Una sub-sección escrita `**Inferencias declaradas (sin
cita, por diseño)** — …`, o con el fragmento cerrado en `.` en vez de `: `, no se reconocía: el
placeholder `⚠ triage de la corrida pendiente` se estampaba **encima**, sin aviso. Medido en esta
bóveda el 2026-09-09: **10 sub-secciones en 4 notas** perdibles (`ica` 3, `hd_40307` 3, la query
`blanqueo-…` 3, `icasso` 1) y **2 notas** ya publicando dos conteos contradictorios en la misma
línea, el segundo todo ceros.

Qué cambia: la línea se lee normalizada (adorno, paréntesis aclaratorio, espaciado), el fragmento
se reconoce por la **misma plantilla que lo escribe**, el nombre se matchea plegando la caja, y
—la red que no pasa por el lector— **ninguna prosa de la sección vieja desaparece**: el escritor
compara vieja contra nueva y rehúsa nombrando lo que se perdería. El lint compara el fragmento igual de
normalizado, así que la sub-sección en negrita deja de reportarse como deuda incerrable.

**Migración** (una vez, y es idempotente):

```bash
python scripts/write_verif_sidecar.py --restamp-section --todo    # dry-run con --dry-run
python scripts/lint.py                                            # rc 0
```

Colapsa el fragmento duplicado (queda uno, con el conteo que la tabla da hoy) y conserva la prosa
que sigue al último. **No toca el hermano** ni la fecha del bloque. ⚠ Si rehúsa sobre alguna nota,
esa línea lleva algo que el lector no reconoció: mirala a mano antes de re-correr — es el hallazgo,
no un error del comando. **Devolver si** alguna nota pierde prosa igual, o si el lint sigue
reportando *«no publica el conteo»* sobre una sub-sección cuyo número es el correcto.

## 2n · v1.252.0 (#427) — la clase de la condición escrita dos veces, y quién resuelve un `acota`

Dos puntas de la misma pieza. `write_verif_sidecar.condition_cell` es el único productor de la
celda `Condición` y **no usaba** ninguna de las dos funciones que definen su vocabulario, así que
anteponía `cond_tipo` sin mirar si el texto ya arrancaba con su clase — y varios verificadores del
fan-out la escribían también adentro de `condicion`, porque el prompt no lo prohibía. El resultado
es `acota: acota: …`, y ahí `condition_resolved` toma el token que sigue al **primer** separador,
encuentra la clase en vez de la resolución, y la fila queda **irresoluble**: se resuelve, la celda
lo dice, y el conteo la publica como pendiente para siempre. Medido en esta bóveda: **41 de 957**
celdas con condición tenían el prefijo duplicado (22 en `ica`, 12 en `gj_581`, 7 en `hd_40307`) y
**7 de ellas eran `acota`**.

La otra punta: `condition_resolved` definía la notación `acota→resuelta: …` y `verif_counts`
publicaba su conteo, pero **ningún script la escribía** — el agente editaba el hermano a mano,
contra el banner del propio archivo y contra #403.

**Migración y uso** (idempotentes, no mueven la fecha del bloque):

```bash
# write_verif_sidecar.py <nota.md> --migrate-condition-prefix   ← en el tag v1.411.3 (#624)
python scripts/write_verif_sidecar.py <nota.md> --resolver <ancla>[:<bibcode>]=<dónde se resolvió>
python scripts/lint.py                                                      # rc 0
```

El migrador colapsa la clase repetida dejando el texto de adentro **verbatim** (que es la forma
canónica) y no re-escribe la condición. `--resolver` valida con el lector antes de escribir,
conserva la condición original detrás de un `·`, y rehúsa el ancla que no está, la fila que no es
`acota` y el texto **distinto** sobre una fila ya resuelta. ⛔ **Y direcciona por el PAR
`(ancla, bibcode)` (#434):** un bloque que cita dos fuentes tiene dos filas con el mismo ancla, así
que `<ancla>=` resuelve la única `acota` del bloque y, con dos, rehúsa pidiendo el bibcode.
**Devolver si** el lint sigue reportando «clase DOS veces» después del migrador, o si `--resolver`
rehúsa sobre un `acota` legítimo cuyo ancla no comparte con otra `acota`.

## 2ñ · v1.252.0 (#428) — la ronda que no se podía ensamblar

`--from` tomaba **un** directorio y `build_rows` rechazaba la ronda **entera** si un solo par tenía
el ancla muerta. Como el ciclo *corregir → re-verificar* no converge solo (#282), en cuanto una nota
se corrige entre rondas las anteriores quedan con anclas muertas mezcladas con vivas — y ahí no hay
camino de vuelta: `write_verif_sidecar` no puede consumirlas y `reverify_subset` necesita un hermano
que todavía no existe. Medido acá: 3 rondas, 77 pares, **72 con veredicto vivo**, y ninguna forma de
escribirlos; la salida fue partir las rondas por fuente a mano y falsificar los manifiestos.

```bash
python scripts/write_verif_sidecar.py <nota.md> --from …/r1 --from …/r2 --from …/r3
python scripts/write_verif_sidecar.py <nota.md> --from …/r1 --descartar-anclas-muertas
```

Las rondas se encadenan **en orden** y dan byte a byte lo mismo que N corridas sucesivas. El
descarte es **opt-in y declarado** (también el cero): sin el flag sigue rehusando, porque en el
flujo normal un ancla muerta ES el error. ⚠ Lo que **no** arregla: el manifiesto que dice «ronda
completa» sobre una corrida de subconjunto — ése es un manifiesto falso y la barrera tiene razón;
regeneralo con `verify_fanout … --fuentes <lista>`. **Devolver si** encadenar N rondas no da lo
mismo que correrlas de a una, o si el descarte se lleva un par cuya ancla sí está en el cuerpo.
## 2o · v1.253.0 (#431) — `stale_verif` mira la PROSA, no el archivo

**Nada que correr: es el propio lint.** La categoría *Verificación stale* comparaba la fecha del
**archivo** contra la del encabezado del bloque, y `## Verificación de citas` es una sección
estampada: `pairs_of` no la mira, así que editarla no puede cambiar ninguna afirmación ni ningún
ancla — pero cambiaba el archivo y disparaba igual. Medido acá: **4 de 8** hallazgos eran eso, los
cuatro dejados por el mantenimiento que el framework pide (escribir el triage de la corrida, marcar
una `acota` como resuelta, re-anclar).

Desde esta versión la fecha del archivo es sólo el **disparador**: lo que se reporta lo decide
`lint.prose_changed_since`, que compara la prosa fuera de `cfg.SECCIONES_ESTAMPADAS` entre la
versión committeada hasta la fecha del bloque y el **working tree** (así también se exonera la
edición todavía sin commitear, que es el caso medido: los migradores corren antes del commit). El
hallazgo que queda dice además **qué** cambió; y si no hay commit hasta esa fecha, cae al
comportamiento viejo **declarándolo** («no se pudo aislar la prosa: se compara la fecha del
archivo»), que es D-43.

**Efecto esperado en la instancia:** `python scripts/lint.py` con la categoría más chica y cada
hallazgo restante nombrando el bloque. Los que digan *«no se pudo aislar la prosa»* son notas sin
commit anterior a la fecha de su bloque: ésas se miran a mano, como antes.
## 2o · v1.254.0 (#429) — la matriz método × estrella se ESTAMPA

`vault/wiki/matrices/method_star.md` deja de ser curación del agente y pasa a ser el **cuarto
roll-up derivado**. Prometía en su encabezado que «la mantiene el LLM en cada `ingest-star`» y que
espeja `methods_applied.literature`, y eso no era cumplible: ese campo lo cura el agente al
sintetizar la ficha y `methods` lo puebla la extracción con vocabulario abierto — **no hay clave de
join** (medido acá mismo: 23 de 42 métodos declarados sin ningún paper del sujeto que matchee por
`method_key`, y el eje de filas mezclando idiomas entre fichas). Llenarla a mano publicaba **huecos
falsos**, y un `—` falso no lo mira ninguna capa de verificación.

```bash
python scripts/make_notes.py --restamp-matrix    # idempotente; crea la sección si falta
python scripts/lint.py                           # `matriz_vieja` en 0
```

⚠ El archivo sigue en `.gitattributes` como `merge=ours`: su **contenido** depende del corpus de la
instancia, no del template, y regenerarlo es un comando. La prosa de arriba del encabezado
`## Matriz método × estrella` **no se toca** (cirugía), así que si le escribiste algo se queda; lo
que conviene sí es revisar que el encabezado viejo no siga prometiendo la versión curada.

## 2p · v1.256.0 (#433) — el cruce de segunda mano se puede FIRMAR

El detector de #279/#350 no tenía salida: medido cerrando la categoría entera caso por caso, **48 de
66 hallazgos seguían listados** después de revisarlos uno por uno. Dos mitades, nada que migrar:

- el **crédito** ahora acredita al dueño que no es «apellido + año» (una compilación, un documento,
  personas sin año). Efecto esperado: la categoría BAJA sola, sin tocar ninguna nota;
- lo que el detector no puede decidir se **firma** en el frontmatter de la ficha o el concepto:

```yaml
segunda_mano_revisada:
  - ref: 2010ApJ...722..937D        # el bibcode cuya vista marcó el valor
    que: m_V                        # el `qué` de la fila, como lo nombra el hallazgo del lint
    motivo: coincidencia numérica — el bloque no toma ese valor de nadie
```

⚠ El hallazgo del lint **imprime el snippet** con el `ref` y el `que` ya puestos. La identidad es el
par `(ref, que)` —no el ancla, que se vencería en el próximo reflow— y el `que` se compara
**normalizado y por prefijo**, así que pegar lo que el reporte dice alcanza.

```bash
python scripts/lint.py    # `segunda_mano` baja · lo firmado sale en su propia categoría
```

**Devolver si** un cruce REAL deja de reportarse porque el bloque repite una palabra genérica de la
celda *Segunda mano* (el crédito pide un término distintivo: apellido, `[[bibcode]]`, nombre propio o
sigla), o si una declaración correcta cae en *«no corresponde a ningún hallazgo»*.

## 2q · v1.256.0 (#434) — `--resolver` direcciona por el PAR

Un ancla hashea un **bloque**, así que un bloque que cita N fuentes tiene N filas con el mismo ancla.
Con clases distintas —una `acota` y una `contextualiza`— la herramienta rehusaba y esa `acota` no se
podía marcar resuelta por ningún medio (medidas: 5 de 20, sobre 4 anclas).

```bash
python scripts/write_verif_sidecar.py <nota.md> --resolver <ancla>=<dónde se resolvió>
python scripts/write_verif_sidecar.py <nota.md> --resolver <ancla>:<bibcode>=<dónde>   # desambigua
```

Sin migración: `<ancla>=` sigue valiendo y ahora resuelve la única `acota` del bloque. **Devolver
si** rehúsa sobre un ancla con UNA sola `acota`, o si resolver una fila cambia la celda de su vecina
del mismo ancla (el otro lado del mismo bug).

## 2r · v1.256.0 (#435) — las propuestas declaran dónde aterriza su firma

`proposals.py` no consultaba dónde aterriza la decisión que contesta cada propuesta: medido, **60 de
62 eran permanentes** —el productor lee un artefacto versionado y no regenerable (#311) mientras la
firma aterriza en otro lado—.

```bash
python scripts/proposals.py    # cada categoría declara: firma cruzada | no cruzable | se cierra sola
```

**Efecto esperado:** las refutaciones ya firmadas con `triage --drop-core` salen de lo pendiente y
aparecen en su propia línea («ya FIRMADA»); los pedidos de `alcance` siguen pendientes —su firma es
texto libre y **no** se puede cruzar— pero ahora cada fila trae el **alcance vigente** al lado.
**Devolver si** una refutación sin firmar deja de listarse (sería silenciar una propuesta), o si el
alcance vigente que imprime no es el de `themes.yaml`.

## 2s · v1.256.0 (#436) — el reemplazo de PDF tiene comando

La categoría más grande de la bóveda (#298: 161 de 264 notas de paper) se cerraba a mano.

```bash
python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason "<motivo>" --dry-run
python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason "<motivo>"
python scripts/extract_fulltext.py <slug> --bibcode <bibcode> --force   # re-extraer UNO, a mano
python scripts/lint.py    # `extraccion_despaginada` con las extracciones marcadas
```

Copia a **todos** los slugs, re-extrae **sólo ese** `.txt`, escribe `pdf_sha`/`pdf_source`, anula
`eprint_version`, marca la extracción con `_paginacion` (sus localizadores son del documento
anterior: #311 no se reescribe) y **emite el alcance de la re-verificación** listo para
`verify_fanout --fuentes`. ⛔ **No re-verifica y no re-pagina**: 11 reemplazos vencieron **76**
pares, y decidir cuándo pagar eso no es del script.

**Devolver si** acepta un PDF con la marca de arXiv declarado `--source publisher`, si deja una copia
sin reemplazar en otro slug, si re-extrae más `.txt` que el del bibcode pedido, o si el alcance que
imprime no coincide con las filas que citan ese bibcode.

## 2t · v1.257.0 (#437) — `replace_pdf` firma la nota y mira lo que saca

⛔ **Los reemplazos hechos a mano ANTES del comando se backfillean con el comando, no con un
snippet (#440).** Las dos mitades de #437 se disparan por `_paginacion` en la **extracción**; esta
guía mandaba backfillear la nota, que es la mitad que ningún chequeo mira — medido en la instancia:
15 notas con `pdf_source: publisher`, `pdf_reemplazo` en 0, `_paginacion` en 0 de 288, la
categoría en `(0)`. Un `(0)` que nadie midió y se lee como veredicto (D-43).

```bash
python scripts/replace_pdf.py <bibcode> --backfill --source publisher --reason "reemplazado a mano el 2026-09-10"
python scripts/replace_pdf.py <bibcode> --backfill --source publisher --reason "…" --sha-anterior ?   # sólo si git no lo tiene
```

No toca el PDF ni re-extrae: declara que el PDF en disco ES el reemplazo, firma `pdf_reemplazo` y
marca `_paginacion` en cada extracción del bibcode. ⛔ **El `sha_anterior` sale de git (#441):**
`raw/` es inmutable y versionado, así que el reemplazo es un commit que modificó el PDF y el padre
tiene el pointer de git-lfs, cuyo `oid` es el sha256 del contenido (`sha10` es su prefijo) — medido,
15 de 15 recuperados. Si el archivo **no tiene** modificación en la historia, no hubo reemplazo y
el comando lo dice en vez de firmar `?`; si las copias por slug tenían shas distintos, lo declara y
pide elegir. Rehúsa la nota que ya está firmada. Después, `python scripts/lint.py` →
`extraccion_despaginada` con las N, y `contrast --validar` deja de juzgar esas citas con la lectura
del preprint.

Los reemplazos nuevos lo escriben solos, y antes de copiar comparan páginas: `⚠ PÁGINAS: el PDF
entrante tiene N página(s) MENOS…` es aviso, no rehúse. **Devolver si** un reemplazo nuevo deja la
nota sin `pdf_reemplazo`, si el aviso no aparece sobre un entrante más corto, o si rehúsa por
páginas (no debe).

## 2u · v1.260.0 (#446) — la firma del reemplazo gana sobre `build/`

Nada que migrar: es lectura. Pero si entre v1.258.1 y esta versión corriste `extract_fulltext` (o
`replace_pdf`) sobre un slug con notas firmadas, alguna pudo volver a `eprint`. Chequeo:

```bash
python - <<'EOF2'
import sys, glob; sys.path.insert(0, "scripts"); import lib_config as c
for f in sorted(glob.glob("vault/wiki/papers/*.md")):
    fm = c.split_fm(open(f, encoding="utf-8").read()) or {}
    firmas = [x for x in c.as_list(fm.get("pdf_reemplazo")) if isinstance(x, dict)]
    if firmas and fm.get("pdf_source") != firmas[-1].get("source"):
        print(f, fm.get("pdf_source"), "→ firmado:", firmas[-1].get("source"))
EOF2
```

Cada línea es una nota revertida: `python scripts/extract_fulltext.py <slug> --bibcode <bib>` (sin
`--force`: no re-extrae, sólo re-estampa) la devuelve a lo firmado, porque ahora la firma manda.

## 2v · v1.260.1 (#448) — el `.txt` del slug sin PDF también se regenera

Nada que migrar. Si el lint bloquea con *«Mismo bibcode con `.txt` DISTINTO entre slugs»* después
de un reemplazo hecho con una versión anterior, el workaround sigue valiendo (copiar el `.txt` del
slug con PDF al otro), y los reemplazos nuevos lo hacen solos.

## 2w · v1.260.2 (#445) — «stale» por anclas, no por texto

Nada que migrar: `python scripts/lint.py` → la nota que salía *«la prosa cambió (fuera de los
bloques citables)»* deja de salir; la que sí movió una afirmación sigue saliendo con el bloque
nombrado.

## 2x · v1.260.3 (#447) — el delta de un tema con la regla del tema

Nada que migrar. `python scripts/lint.py` → *Lente desincronizada* deja de listar el canon de los
temas de método; si sigue listando algo, es porque la lente cambió de verdad (mirá el `detalle`).
`python scripts/query_ads.py <tema> --theme --dry-run` → los `extra_core` y los fundacionales no
salen.

## 2y · v1.261.0 (#450) — el veredicto vigente es el último eslabón

Nada que migrar en el schema, pero **el lint va a bloquear** lo que antes pasaba: toda fila cuya
cadena termine en `no-soportada`/`contradice` sin resolución después. Enumeralas antes de correr el
cierre:

```bash
python - <<'EOF2'
import sys, glob; sys.path.insert(0, "scripts"); import lib_config as c, lib_blocks as lb
for f in sorted(glob.glob("vault/wiki/**/*.verif.md", recursive=True)):
    for r in (lb.parse_verif_table(open(f, encoding="utf-8").read()) or []):
        if not lb.resueltos(r.verdict):
            print(f, r.n, r.verdict)
EOF2
```

Cada una se resuelve como cualquier `no-soportada`: bajar la afirmación a lo que dice la fuente,
reasignar la cita, marcarla `inferencia` o taguear la disputa — y anotar la resolución **después**
del último veredicto (`soportada→contradice→corregida (…)`). Para el estado que el vocabulario no
tiene (*«la fuente citada es un CONTRASTE, no el origen del dato»*, #316) la anotación es texto
libre y alcanza.

## 2z · v1.262.0 (#449) — la prosa sobre el documento en disco

Nada que migrar; categoría nueva de **backlog**. `python scripts/lint.py` →
*«La prosa afirma QUÉ DOCUMENTO hay en disco y sus testigos la desmienten»* lista las notas; en cada
una, corregí la mitad equivocada conservando el hecho verdadero (*«esta vista se leyó del
preprint …»*). Si la equivocada es el **campo** —prosa que dice «versión publicada» con
`pdf_source: eprint`— el arreglo es `replace_pdf.py <bib> --backfill --source publisher --reason
"…"` (o `extract_fulltext.py <slug> --bibcode <bib>` si el testigo ya está firmado, #446).

## 2aa · v1.381.0 → v1.390.0 (#574–#582) — escotillas, `Rol`, destino de la resolución, alcance

En orden. Los pasos que **escriben** son 1, 2, 4 y 6; los demás son backlog del lint, y se
resuelven con juicio:

1. **Roll-ups (#574).** Re-estampá cada sujeto (`python scripts/make_notes.py <slug>` y, para un
   tema, `--theme`). Aparece el estado `sintetizado sin vista del sujeto`, y una vista fechada
   cuenta como lectura aunque `methods` esté vacío. El lint suma `no_sintetizado_citado`: hay que
   sacar la escotilla o la cita.
2. **Cabecera de temas (#582).** El mismo re-estampado publica «N leídos fuera del registro». El
   lint suma `fuera_del_registro`: para cada paper, `extra_core` con motivo o `triage.py --drop-core`.
   La cobertura es **por sujeto**: la decisión registrada bajo otro sujeto no cuenta. Desde
   v1.393.0 (#583), una clave sintética off-ADS se cierra con `triage.py <slug> --accept-key
   <clave> --reason "<motivo>"` (el lint imprime el comando); `extra_core` queda para bibcodes ADS.
3. **`Rol` de Régimen (#575).** El lint suma `rol_regimen`: la fila o el `role` del paper está mal.
   La tilde no cuenta como discrepancia.
4. **Destino de la `acota` resuelta (#576).** El migrador por grafías conocidas vive en el tag
   `v1.411.3` (#624); desde HEAD, re-declará cada una con `--resolver <ancla>:<bibcode>=<destino>`
   (`bloque|siguiente|regimen|inventario|huecos`, v1.390.0), que conserva el texto viejo como
   detalle. El lint suma `cond_destino`. Lo listado es lo que no dice **qué** bloque («en la
   prosa»): elegir el destino es juicio.
5. **Sub-secciones de verificación (#577).** `verif_estructura` ahora reporta la prosa que no cierra
   como frase. Reescribí esa sub-sección entera desde la tabla del hermano.
6. **Alcance (#579).** Un alcance cuyo corpus real es parte de un slug se declara `slug(N)`; sin
   eso, el lint acusa un falso «quedó corto». La lista partida en dos renglones ya no fabrica
   slugs.
7. **`vista` fechada + `no_vista` del mismo sujeto (#581)** bloquea (`fm_broken`): sacá el
   `no_vista`, porque la lectura existe. El lint suma `no_vista_lectura_ausente`, para el motivo
   que invoca una lectura que no está.
8. **Clase de la condición (#580)**, opcional: `verify_fanout.py <nota> --segunda-clase` propone
   `acota`. ⛔ Cada propuesta se adjudica **contra el PDF** antes de firmar `--reclasificar`
   (medido: 20 de 31 correctas).

`apply_fixes` (#578) inserta filas (`despues_de` + `nuevo`) y mueve bloques (`mover`). No hay nada
que migrar.

## 2ab · v1.412.0 (#624) — los migradores de un solo uso salen de HEAD

**Hábito.** Los migradores `make_notes.py --migrate-*`,
`--fix-header-order`, `--restamp-transcribed-note`, `--restamp-vista-stub`, los tres
`write_verif_sidecar.py --migrate-*` y `triage.py --migrate` ya no existen en HEAD: viven en el tag
`v1.411.3`. Se quedan `--restamp-abstracts` y `--clean-catalog-markup`.

**Artefacto.** Nada que migrar si tu bóveda estaba al día con v1.411.x. El lint junta los diez
detectores de schema retirado en **una** categoría bloqueante, `schema_retirado` (cada hallazgo
nombra su fila y su población); los conteos no cambian salvo esa fusión. Si aparece un hallazgo,
su receta dice el comando y el tag.

**Chequeo.** `python scripts/lint.py` → `## ⛔ Schema retirado … (0)` y el mismo rc que antes del
merge.

## 2ac · v1.415.22 (#629) — flags y scripts que salieron

**Hábito.** Salieron cinco comandos; el viejo muere con `unrecognized arguments` (o el script no
existe), así que no hay salida equivocada en silencio, pero tu receta deja de correr:

| salió | reemplazo |
|---|---|
| `contrast.py --validar-todo` | `contrast.py --validar` sin valor: toda la bóveda, y registra la pasada (#386). Con un slug, el sujeto; con la ruta de una nota, esa nota con su listado por línea |
| `--all` de `fetch_pdf.py`, `fetch_arxiv.py` y `make_notes.py` | ninguno: metía no-core sin decisión registrada. El paper que querés va a `extra_core` con su motivo (`triage.py`) |
| `query_ads.py --no-chain` / `--no-glyph` | ninguno (0 usos). La política del chaining es `relevance.chain_autoaccept` |
| `write_verif_sidecar.py --resoluciones <json>` | `--resolver <ancla>[:<bibcode>]=<dónde>`, repetible |
| `measure_layout.py` (el script entero) | ninguno: nada lo importaba; `CANALETA_MIN` vive en `lib_quotes` |

**Artefacto.** Nada que migrar. Las secciones de arriba que nombran `--validar-todo` ya dicen
`--validar` (las reescribió #629): si venías de antes, lo que corrías era `--validar-todo`.

**Chequeo.** `python scripts/contrast.py --validar` → el mismo rc y la misma salida que tu último
`--validar-todo`.

## 3 · Cierre

```bash
python scripts/lint.py                       # rc 0
python scripts/contrast.py --validar    # rc 0
git add vault/ && git commit
```

Y dejá la entrada en `vault/wiki/log.md` (`## AAAA-MM-DD — migración: v<X> → v<Y>`) con qué
chequeaste y qué encontraste. Si un chequeo **no pudo** correr, escribí eso: un cero que nadie midió
se lee como veredicto.
