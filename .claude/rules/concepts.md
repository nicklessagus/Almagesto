---
paths:
  - "vault/wiki/concepts/**"
  - "vault/config/themes.yaml"
---

### concepts/

Las áreas son **abiertas** — cualquiera según el foco de la bóveda; `concept_areas` en
`vault/config/objective.yaml` es sólo referencia para el typo-check, con `methods`/`hypotheses`
reservadas. Ésas son las dos que el framework distingue de verdad; cualquier otra que declares es
**archivado**: ningún chequeo se ramifica por el área (#246).

Campos: `name`, **`aliases`** (sinónimos EN+ES — p. ej. `[chromatic index, índice cromático,
RV-color]` — para que la ficha se encuentre por `grep` desde **cualquier término**, no sólo el
canónico; espeja `aliases` de `stars/`), **`disputes[]`** (mismo schema de posiciones explícitas que
en `stars/`, #71 — acá la disputa es simétrica por definición), `tags`, `confidence`. El cuerpo trae
`## Síntesis`, `## Inventario por eje`, **`## Régimen de validez`**, `## Huecos` y el apéndice
`## Excluidos por el filtro`.

**Régimen de validez (#74) — sólo en conceptos.** En un método, dos papers pueden decir cosas
distintas y **estar los dos bien**, porque valen bajo condiciones distintas (SNR, muestreo, tamaño de
muestra, definición del observable); el modo de falla dominante es **generalizar de más** (el paper
afirma X bajo C y el concepto afirma X pelado). La unidad de síntesis es **`(afirmación, condiciones
bajo las que vale, fuente, rol)`**, y ésa es la tabla. Es el destino de los veredictos **`aparente`**
de `find-contradictions` (acá **son el hallazgo**); el `## Inventario por eje` queda para el
desacuerdo **real bajo las mismas condiciones**. De la tabla sale el hueco **"régimen no cubierto"**.

**Convención hub/radios (tema grande → varias notas).** Cuando un tema no cabe en una sola nota sin
perder foco, se estructura como **hub** (la síntesis del tema completo) + **radios** (notas satélite
del mismo área que profundizan un sub-aspecto; p. ej. hub `procesos-gaussianos`, radio `gp-kernels`).
El hub referencia cada radio explícitamente y el radio abre con su "Para qué" apuntando de vuelta al
hub. Un radio es una nota de concepto normal (mismo frontmatter y estándar de autosuficiencia);
"hub/radio" es sólo la metáfora organizativa.

**El alcance de un tema es su `query` + su `facet` (#127):** se parte en radio cuando cada parte
necesita **su propia query y su propia faceta** (terminología que no se solapa). Un radio es un
**tema propio** (slug, query, faceta, registro y corpus propios) cuya nota apunta al hub. Ejemplo:
*noisy ICA* es radio (su vocabulario no lo trae una query de «independent component»); *PCA* queda en
el hub y *PCA heterocedástico* va al radio — se parte **por régimen**.

**El hub nombra cada radio con `[[wikilink]]`, no con el slug entre backticks** (sin link no hay
grafo ni link entrante). El lint lo reporta como backlog.
