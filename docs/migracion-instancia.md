# Guía de migración para una bóveda instanciada

Qué revisar **en tu bóveda** cuando traés una versión nueva del framework. Un fix del template puede
dejar en la instancia tres cosas distintas, y sólo la primera se arregla sola al mergear:

| | qué es | quién lo arregla |
|---|---|---|
| **código** | el script se comporta distinto | el merge |
| **artefacto** | una nota, un registro o el `log` quedaron con el defecto ya escrito adentro | **vos, con esta guía** |
| **hábito** | el comando que venías corriendo ya no es el correcto | vos, leyendo la sección |

⛔ **Esta guía va por versión y sólo lleva lo vigente:** las secciones de versiones viejas salieron
(el estado actual es el único posible; lo histórico vive en git). Corré sólo las secciones
**posteriores** a la versión que tenías. La versión de tu bóveda está en `scripts/lib_config.py`
(`ALMAGESTO_VERSION`) — la del framework que tenés, no la del contenido.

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

**Artefacto.** Nada que migrar. Donde tu `log.md` nombra `--validar-todo`, hoy es `--validar`.

**Chequeo.** `python scripts/contrast.py --validar` → el mismo rc y la misma salida que tu último
`--validar-todo`.

## 2ad · v1.415.74–79 (#673, #678) — flags que salieron

**Hábito.** Salieron siete flags; el viejo muere con `unrecognized arguments`, así que no hay salida
equivocada en silencio, pero tu receta deja de correr:

| salió | reemplazo |
|---|---|
| `reverify_subset.py --umbral` / `--banda` | ninguno: reportaban una partición que `--reanclar`, la ronda acotada y `verify_fanout` no aplican; el umbral es el default de `lib_blocks.match_rows_to_pairs` |
| `discover.py --min-citadores` | ninguno: el corte del anclaje no quedaba en el registro (#210); queda fijo en 2 |
| `extraction_prompt.py --out-dir` | ninguno: la extracción va siempre a `vault/raw/extraccion/<slug>/` (no se regenera, #311) |
| `citation_index.py --out` | ninguno: nadie leía un índice construido en otro lado |
| `write_verif_sidecar.py --restamp-section --todo` | `--restamp-section` sin nota: barre la bóveda |
| `--limit` de `fetch_pdf.py` y `fetch_arxiv.py` | ninguno: la corrida parcial dejaba un residuo que nada registraba (H-05); toda corrida es completa y la cadena es idempotente |

**Artefacto.** Nada que migrar. Una extracción que hayas desviado con `--out-dir` fuera de
`vault/raw/extraccion/<slug>/` no la ve ningún lector: movela ahí.

**Chequeo.** `python scripts/write_verif_sidecar.py --restamp-section --dry-run` → lo mismo que tu
último `--restamp-section --todo --dry-run`.

## 3 · Cierre

```bash
python scripts/lint.py                       # rc 0
python scripts/contrast.py --validar    # rc 0
git add vault/ && git commit
```

Y dejá la entrada en `vault/wiki/log.md` (`## AAAA-MM-DD — migración: v<X> → v<Y>`) con qué
chequeaste y qué encontraste. Si un chequeo **no pudo** correr, escribí eso: un cero que nadie midió
se lee como veredicto.
