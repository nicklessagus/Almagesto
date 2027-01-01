# Las dos ingestas y qué llena la ficha — referencia

> Complementa `docs/operacion.md` (que lista **los scripts** y sus flags) y `CLAUDE.md` (que define
> **el schema**). Acá va lo que ninguno de los dos muestra junto: **el embudo de selección** —de
> cuántos papers se parte y cuántos llegan a la ficha—, **las dos ingestas lado a lado**, y **campo
> por campo quién llena la ficha y de dónde sale cada cosa**.
>
> Describe el estado **vigente**.

## 1. El embudo

Un ingest no procesa todo lo que ADS devuelve. Se angosta por escalones, y casi ninguno
se ve en el stdout de la corrida (`prisma.py <slug>` los cuenta):

```
n_found  (lo que ADS dice que hay)
  └─ rows=2000, sort citation_count desc   ← el corte por citas: SÓLO si n_found > rows
     + 2ª pasada, sort date desc           ← sólo si truncó: rescata la cola reciente (#79)
      └─ classify(): core / no-core        ← regex relevance.facets sobre título+abstract+keywords
         └─ SÓLO los core se bajan         ← fetch_arxiv.main · make_notes.write_paper_notes
            └─ candidatos del chaining     ← no se bajan hasta que los juzgues (triage)
               └─ los que el PDF falló     ← build/<slug>/missing_pdf.json → sin fulltext
                  └─ los que se leyeron    ← la extracción LLM (todos, o un subconjunto declarado)
                     └─ ejes en disputa    ← el contraste cross-paper (#72)
                        └─ lo que llegó a la ficha  ← la síntesis (red: #75)
```

Los **no-core no se bajan ni se extraen**: quedan como puntero en el apéndice *Excluidos por el
filtro* de la nota (top por citas, con link a ADS). La extracción corre sobre **los core con
fulltext**, no sobre todo el universo.

### Quién decide qué, y con qué

| Escalón | Decide | Criterio | ¿Usa citas? |
|---|---|---|---|
| Query | `build_query` / query cruda | nombre+alias sobre `title:`/`abs:` | no |
| Corte de `rows` | ADS | `sort: citation_count desc` + 2ª pasada `date desc` | **sí** (sólo al truncar) |
| Core / no-core | `classify()` | regex `relevance.facets` + doctype + `require`/`min_facets` | no |
| Recall extra | chaining, glifo, `--sweep` | grafo de citas anclado al sujeto; full-text | ranking del sweep: **sí** |
| Triage | **vos / el LLM** | título+abstract, pertinencia al sujeto | no |
| Extracción | **vos** | `triage.py --prioridad` ordena; `--extraccion todos\|subconjunto --reason` declara el recorte (#62, D-13) | ordena: no |

Las dos decisiones que importan —qué es core y qué es pertinente— son **ciegas a las citas**. Éstas
sólo ordenan. El chaining corre en **las dos direcciones** (`references()` hacia atrás,
`citations()` hacia adelante), así que un paper reciente que cite a un core entra por el grafo sin
necesitar citas propias.

Donde el orden **sí** decide qué entra es al **truncar**: el `sort` viaja en la request a ADS, y un
corte por citas se queda con lo viejo (las citas se acumulan con la edad). Por eso, si la query
directa trunca, se corre una **segunda pasada con la misma query ordenada por fecha** (#79): lo que
la primera no trajo entra con `via: query:recent`, antes del chaining, así que además siembra el
grafo. El corpus sigue **truncado** —falta el medio— y la marca lo dice con cuántos rescató. Los
órdenes de las listas que se **muestran** (el ranking del `--sweep`) usan **citas/año**, política
única en `lib_config.sort_by_citation_rate`.

### Los dos mundos de fulltext

ADS indexa el **texto completo** de los papers, no sólo el abstract: el campo `full:` busca *adentro*
del paper. Eso es lo que permite encontrar una estrella que aparece **sólo en una tabla** — si la
tabla es texto, es parte del texto indexado. **La búsqueda la hace ADS, no nosotros.**

| | Dónde vive | Para qué | Cuándo |
|---|---|---|---|
| Índice `full:` de ADS | servidor de ADS | **descubrir** qué papers mencionan al sujeto | **antes** de bajar nada |
| `raw/fulltext/<slug>/*.txt` | tu disco | **grepear** — es el *índice de búsqueda* del corpus (retro-tag, `query-corpus`, alcance de hipótesis) y ubica dónde mirar en el PDF. Desde #205 la extracción y `verify-citations` leen el **PDF**, no esto | **después** de bajar el PDF |

Corolario práctico: el corpus local sólo tiene los core bajados, así que **un `grep` local nunca va a
encontrar un paper que ADS no trajo**. Para eso está el `--sweep`, que le pregunta al índice grande.

Qué usa cada camino:

| Camino | Campo | Alcanza tablas |
|---|---|---|
| Query directa | `title:` + `abs:` | **no** |
| Chaining (`references()`/`citations()`) | `full:` como ancla al sujeto | sí, si el paper está en el grafo de citas |
| `--sweep` (paso 2b, **manual**) | `full:` con todas las variantes de grafía | sí, también fuera del grafo |
| Rescate por glifo | superset de la constelación + filtro client-side | — |

⚠ **Cuándo falla igual:** si la tabla es una **imagen** (papers viejos escaneados) no hay texto que
indexar, y si el OCR del escaneo se comió la fila tampoco. Medido: el OCR de ADS perdió **12 de 26**
estrellas en Saar & Brandenburg 1999. Por eso un `full:` que devuelve **0 es inconcluso, no
ausencia** → abrir el PDF/tabla, corroborar por papers que lo citan, o meterlo a mano con
`extra_core`.

### Rescate por glifo

Los nombres **Bayer** (letra griega + constelación) se escriben con varios caracteres Unicode que se
ven iguales, y ADS **no los trata igual**: unifica `ε` (U+03B5) con `epsilon`/`eps`, pero el
tokenizer **descarta** los lookalikes `ϵ` (U+03F5) y `∊` (U+220A — el glifo de ApJ/AJ/MNRAS). Un
paper titulado *"…Orbiting ∊ Eridani"* queda indexado sólo como "Eridani": `title:"epsilon Eridani"`
**no lo matchea nunca**. Medido en ε Eri: **121 core perdidos**, incluido el descubrimiento.

Agregar grafías a `aliases` no sirve —el carácter se descarta, no falta la variante—, así que el
rescate trae el **superset de la constelación** y filtra client-side por el glifo. Corre solo, sólo
para letras con lookalikes conocidos, y marca los papers `via: glyph`.

## 2. Las dos ingestas

> El orden canónico de la cadena vive en el header de `scripts/ingest_star.py` (y en
> `cfg.CADENA_ESTRELLA`): este diagrama es una **vista**, no la fuente de verdad.

```mermaid
flowchart TD
    subgraph S["ingest-star · astro-only"]
        S1[stars.yaml: slug, simbad, ads_object, aliases]
        S2["query_ads --sweep · chaining · rescate por glifo"]
        S3[triage: candidatos del chaining]
        S4["fetch_arxiv → fetch_pdf"]
        S5["fetch_ground_truth · NEA + SIMBAD"]
        S6[make_notes → stars/ + papers/]
        S7["extract_fulltext · PDFs → .txt"]
        S8[check_retractions --slug]
        S9["fetch_bibtex --slug · BibTeX oficial"]
        S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7 --> S8 --> S9
    end

    subgraph T["ingest-theme · despacha por source"]
        T1[themes.yaml: area, concept, query o sources]
        T2{source}
        T3["ads → misma cadena, sin ground-truth"]
        T4["web / local-pdfs → fuentes DECLARADAS<br/>fetch_web (defuddle) o PDF local"]
        T5["mixto: sources + extra_core<br/>(sub-cadena ADS por bibcode)"]
        T6[make_notes → concepts/ + papers/]
        T1 --> T2
        T2 -->|ads| T3 --> T6
        T2 -->|off-ADS| T4 --> T6
        T2 -->|off-ADS| T5 --> T6
    end

    S6 --> L["EXTRACCIÓN LLM · una VISTA por sujeto (#188)<br/>leer el PDF (#205) → harvest_views → poblar papers/ → sintetizar la nota viva"]
    T6 --> L
    L --> V["verify-citations → lint → log → commit"]
```

Diferencias que importan:

| | **ingest-star** | **ingest-theme** |
|---|---|---|
| Sujeto | una estrella | un tema o método |
| Fuente | ADS siempre (astro-only) | ADS **o** fuentes declaradas (off-ADS, opt-in) |
| Ground-truth | **sí** — NEA + SIMBAD | **no existe** |
| Descubrimiento | query + chaining + glifo + sweep | query + chaining (`source: ads`) · con `query:` poblada, **descubrimiento ADS completo** aunque el tema sea off-ADS (#104); + la cascada de tres backends de `discover.py` (paso 0b del skill) |
| Clave de cita | bibcode ADS | bibcode, o sintética `AAAA+Autor` |
| Destino | `wiki/stars/<slug>.md` | `wiki/concepts/<area>/<concept>.md` |
| Retro-linkeo | seeds `stars` add-only | seeds `thesis_links` + retro-tag por grep de aliases |
| Matriz método×estrella | se re-estampa | se re-estampa (`methods` nuevos) |

El **modo off-ADS** existe para métodos de otras disciplinas (estadística, ML) al servicio del foco
astro, cuya bibliografía canónica vive fuera de ADS.

Cómo se descubren sus fuentes (#104):

- Un tema off-ADS **mixto** con `query:` poblada corre el **descubrimiento ADS completo** (misma
  lente, mismas puertas de D-26) y **sí** escribe `busquedas`. Sólo con `extra_core:` y sin
  `query:` la sub-cadena queda acotada a esos bibcodes (`--extra-only`; desde #384 vale igual para
  `source: ads` sin `query:`). ⚠ **La compuerta de triage NO aplica en el carril tema** (brecha
  declarada, INV-49): en `query_ads` el gate es `gate = bool(star_names) or politica == "never"`,
  así que en un tema el core del chaining **entra solo** —la query *es* la definición del tema— y
  un descarte previo se re-propone. La única perilla es `relevance.chain_autoaccept` en
  `objective.yaml` (vocabulario cerrado `titulo | never`, `query_ads.CHAIN_AUTOACCEPT`): con
  `never` el gate aplica también a temas. Fijado en
  `tests/test_query_ads.py::test_main_tema_no_aplica_la_compuerta`.
- Y para la mitad que ADS no indexa está `discover.py` (#104): la cascada **ADS + arXiv + OpenAlex**
  más el **descubrimiento anclado** (las referencias de la mitad astro del propio tema, rankeadas por
  cuántos de esos papers las citan). Es el paso 0b del skill `ingest-theme`, y **propone**: no
  clasifica.

Lo que sí sigue siendo cierto es el costo real del modo: **una fuente que ningún backend encuentra se
declara a mano**, con su `via` y su `motivo` (#111), porque ahí no hay query que la descubra.

## 3. Qué se llena en la ficha de estrella

Tres capas con **estatus epistémico distinto**, y el disclaimer de cabecera existe para separarlas:

```mermaid
flowchart LR
    NEA["NEA + SIMBAD<br/>raw/ground_truth/slug.json"] -->|determinista| FM["FRONTMATTER<br/>auditable"]
    ADS["metadata ADS"] -->|determinista| FM
    PAP["PDF de los papers"] -->|juicio LLM| PROSA["CUERPO<br/>síntesis a revisar"]
    PAP -->|juicio LLM| FML["frontmatter LLM<br/>methods, disputes, indicadores"]
    FML -.-> FM
```

| Dónde | Campo / sección | Lo llena | Sale de |
|---|---|---|---|
| frontmatter | `name`, `slug`, `aliases`, `simbad_id` | script | `stars.yaml` + SIMBAD |
| frontmatter | `spectral_type`, `teff_K`, `dist_pc` | script | SIMBAD / NEA |
| frontmatter | `P_rot_days` | script (NEA `st_rotp`) | **espejo puro**: si NEA no lo tiene queda null; el valor de literatura va al cuerpo, citado |
| frontmatter | `planets[]` (`letter`, `P_days`, `K_ms`, `e`, `mass_earth`, `status`) | script | **NEA — ground-truth** (espejo puro: `K_ms`/`e` faltan seguido y el null se respeta) |
| frontmatter | `disputes[]` (nivel nota) | **LLM** | desacuerdo sobre un eje, con **una posición por fuente**: `{ref, value}` por paper y `{source: ground_truth, value}` si NEA arbitra |
| frontmatter | `activity_indicators_expected` | **LLM** | extracción de los papers |
| frontmatter | `methods_applied.literature` | **LLM** | `methods` de los papers de la estrella |
| frontmatter | `methods_applied.ours`, `data_local` | usuario | rutas locales (no se commitean) |
| frontmatter | `generator`, `tags`, `confidence` | script | provenance |
| cabecera | disclaimer ⚠ + línea de búsqueda (fecha, universo→core, pendientes) | script | `registro/<slug>.yaml` |
| cuerpo | `## Inventario por eje` | **LLM** | el paso de **contraste**: qué dice cada paper sobre cada eje en disputa (sin columna "valor adoptado") |
| cuerpo | `## Resumen` | **LLM** | síntesis de los papers, apoyada en el inventario, con `[[bibcode]]` |
| cuerpo | `## Huecos` | **LLM** | qué falta para que la ficha alcance sola |
| cuerpo | `## Papers`, `## Planetas`, `## Métodos aplicados` | script (tablas **estampadas**) | se re-estampan con `make_notes.py <slug>` (D-10/D-11, INV-81) |
| cuerpo | `## Indicadores de actividad esperados` | script (estampada) | `activity_indicators_expected`, con link al concepto de cada uno (#250) |
| cuerpo | `## Datos públicos` | script (estampada) | `data_availability` de las notas de paper (#424) |
| cuerpo | `## Excluidos por el filtro` | script | snapshot de los no-core, top por citas |
| cuerpo | `## Verificación de citas` | script (`write_verif_sidecar.py`) | el resumen con fecha de `verify-citations`; la tabla par por par vive en el hermano `<nota>.verif.md` (#344) |

En la nota de **concepto** la tabla es más corta porque **no hay ground-truth**: frontmatter
`name` / `aliases` / `tags` / `confidence`, y todo lo demás (`## Síntesis`, `## Inventario por eje`,
`## Régimen de validez`, `## Huecos`) es síntesis LLM citada. La sección propia del concepto es el
**régimen** (#74): acá dos papers pueden decir cosas distintas y **estar los dos bien** porque valen
bajo condiciones distintas, así que el modo de falla no es "no coinciden" sino **generalizar de
más** — y ése `verify-citations` lo devolvía `soportada`, porque la afirmación pelada sí está en el
paper. El roll-up junta la **unión** de `thesis_links` y `methods` (`make_notes.concept_rollup_rows`,
D-24), con la columna *Entró por*; **no ramifica por el área** —ningún chequeo lo hace (#246)—.

En la nota de **paper**: la metadata (bibcode, autores, año, doi, `citation_count`, `pdf`,
`fulltext`, `fulltext_source`, `pdf_source`) la estampan los scripts por **verdad de disco**; el LLM
llena `methods`, `thesis_links`, `role` y —desde #188— **una VISTA por sujeto**: la entrada en
`vistas[]` (`sujeto`/`tipo`, más `fecha`/`txt`/`lente` que estampa `harvest_views.py`) y su
sección `## Vista — <sujeto>`: sin el scope, el silencio de la nota sobre un eje no se distingue
de «se miró y no hay nada». La *postura* respecto de una tesis (D-21) no vive en el paper —depende
de la tesis, y un paper puede tocar varias— sino en la tabla de evidencia de la hipótesis, donde va con cita y `verify-citations` puede chequearla. Lo que **sí**
vive en el paper es **`role`**: **qué tipo de aporte es** — `fundacional` (introduce el método) ·
`aplicacion` (lo instancia en un caso) · `arbitro` (resuelve una tensión previa). El rol es el que define **cómo se contrasta**
un paper contra otro: fundacional↔aplicación no es contraste sino instanciación, y leerlo como
desacuerdo fabrica disputas falsas (#73). Los **bullets** de esa
sección los ramifica el stub por **tipo de sujeto**: para una estrella, el ground-truth (P/K/e por
planeta) más los **ejes de `relevance.facets`** —o sea la lente de *tu* bóveda, no una lista fija—;
para un tema, *aporte al tema* y *régimen de validez*, sin planetas ni actividad. Las dos ramas de
tema (ADS y off-ADS) escriben el mismo bloque.

## 4. Las reglas que gobiernan qué entra

- **Frontera dura (#0).** Todo lo que entra a `vault/wiki/` sale de una fuente citable o es
  conclusión derivada de fuentes citadas. Nada de parámetros de pipeline, nombres de variables ni
  decisiones de implementación.
- **Regla de poda.** Un hecho de un paper tangencial entra a la prosa de la ficha **sólo si cambia
  cómo se lee una señal RV**; el resto vive en su nota de paper.
- **Disputas.** Cuando NEA arbitra sigue siendo el valor de verdad: el paper que discrepa se
  **taguea**, no se sobreescribe. Pero la estructura no asume que haya árbitro: cada disputa lista
  **una posición por fuente**, y `{source: ground_truth}` es lo que distingue "hay autoridad" de "la
  bóveda no sabe" (#71). Eso es lo que permite expresar un desacuerdo **paper↔paper** —el caso normal
  cuando NEA calla— que antes terminaba en prosa suelta. Sólo discrepancias **materiales** (mayores
  que el error).
- **Espejo puro (#70).** Los campos que el script copia del ground-truth valen lo que dice NEA **o
  nada**. Un null de NEA no es un hueco a completar: rellenarlo con literatura vuelve ese número
  indistinguible del auditable, que es justo la distinción que la cabecera promete. El valor de
  literatura vive en el cuerpo, con su `[[bibcode]]`. El lint lo compara campo por campo.
- **Autosuficiencia.** La ficha tiene que alcanzar sola: si para responder algo hay que abrir un
  paper, eso falta en la ficha. Los `[[bibcode]]` son trazabilidad, no lectura obligatoria.
- **Todo lo apuntable es chequeable.** Cada afirmación fáctica va **citada** o marcada
  **`inferencia`**. Excepción: los valores de ground-truth NEA, que no se verifican contra papers.
- **La extracción tiene que llegar (#75).** Un paper con `methods` poblado ya pagó el paso más caro
  de la cadena; si su bibcode no aparece citado en ninguna ficha ni concepto, esa extracción se
  perdió. El lint lo reporta como backlog. Se cierra sintetizándolo, o declarando `no_sintetizado:
  [{sujeto, motivo}]` (por sujeto, #553; el escalar bloquea) en su nota cuando la regla de poda manda dejarlo fuera de la prosa.
