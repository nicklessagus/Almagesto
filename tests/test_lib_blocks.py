"""lib_blocks: partición en bloques + los dos hashes del ancla (D-4 / D-20 / INV-78).

Qué protege este archivo, en orden de importancia:

1. **La granularidad elegida es de BLOQUE, no de línea ni de sección.** Las otras dos se
   descartaron midiendo: por **línea**, las notas van hard-wrapped a ~100 columnas y reflowear
   corre todos los cortes → falsos "vencido" en masa; por **sección**, editar una frase invalida
   doce citas. Los dos casos adversarios están sembrados acá.
2. **Sobre-disparar es correcto, sub-disparar no.** Un párrafo con 3 citas da 3 pares con la misma
   ancla: tocás una frase y se re-verifican las tres. El error tiene que caer del lado caro
   (verificar de más), nunca del lado mentiroso (decir "verificado" sobre texto que nadie miró).
3. **La herencia de cita** (fila/ítem sin `[[bibcode]]` propio que lo toma del caption/párrafo que
   la introduce, ya en `CLAUDE.md`) entra en el ancla: editar el caption cambia lo que las filas
   afirman, así que tiene que vencerlas.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import pytest

import lib_blocks as lb     # noqa: E402


# ── normalize_ws ─────────────────────────────────────────────────────────────────────────────────

def test_normalize_ws_colapsa_y_recorta():
    assert lb.normalize_ws("  a   b\n  c \n") == "a b c"


# ── el ancla: qué la mueve y qué no ──────────────────────────────────────────────────────────────

PARRAFO = ("El período de rotación es de 34 días [[2019Autor]], medido con el S-index sobre "
           "diez temporadas de observación.")


def test_reflow_no_mueve_ancla():
    """EL caso adversario de la granularidad elegida: el mismo párrafo hard-wrapped a 80 y a 100
    columnas tiene que dar el MISMO hash. Por línea, reflowear corría todos los cortes y marcaba la
    nota entera como vencida."""
    a80 = ("El período de rotación es de 34 días [[2019Autor]], medido con el\n"
           "S-index sobre diez temporadas de observación.")
    a100 = ("El período de rotación es de 34 días [[2019Autor]], medido con el S-index sobre diez\n"
            "temporadas de observación.")   # @inv INV-78
    assert lb.block_anchor(a80) == lb.block_anchor(a100)


def test_cambiar_numero_mueve_ancla():
    """La dirección que DISCRIMINA, y por eso es la que prueba `block_anchor` (#489): su hermano
    `test_reflow_no_mueve_ancla` afirma una igualdad, que con la función vacía se cumple sola."""
    # @inv INV-78
    assert lb.block_anchor(PARRAFO) != lb.block_anchor(PARRAFO.replace("34 días", "36 días"))


def test_ancla_es_10_hex_estable():
    a = lb.block_anchor(PARRAFO)
    assert len(a) == 10 and all(c in "0123456789abcdef" for c in a)
    assert a == lb.block_anchor(PARRAFO)


# ── partición ────────────────────────────────────────────────────────────────────────────────────

NOTA = """\
# tau Ceti

Un párrafo con una cita [[2019Autor]] y prosa alrededor
que sigue en la línea siguiente.

> ⚠ Un blockquote de disclaimer [[2020Meta]].

Parámetros medidos por [[2021Tabla]]:

| Campo | Valor |
|---|---|
| P_rot | 34 d |
| Teff | 5344 K |

- Un ítem con cita propia [[2022Item]].
- Un ítem sin cita propia.

## Verificación de citas (2026-01-01)

| # | Afirmación | Fuente | Veredicto | Ancla | Hash fuente | Condición |
|---|---|---|---|---|---|---|
| 1 | P_rot 34 d | [[2019Autor]] | soportada | abc0123456 | def0123456 |
"""


def test_split_blocks_tipos():
    kinds = [b.kind for b in lb.split_blocks(NOTA)]
    assert "parrafo" in kinds and "blockquote" in kinds and "fila" in kinds and "item" in kinds


def test_bloque_de_verificacion_no_genera_pares():
    """Sus filas llevan `[[bibcode]]` y NO son afirmaciones: son el registro de auditoría. Si
    entraran, el bloque se hashearía a sí mismo y cada re-verificación lo vencería sola."""
    bibs = [p.bibcode for p in lb.pairs_of(NOTA)]
    assert "2019Autor" in bibs
    assert bibs.count("2019Autor") == 1, "la fila del bloque de verificación entró como par"


def test_separador_y_encabezado_de_tabla_no_son_pares():
    """`|---|---|` y la fila de encabezado no afirman nada; heredarían la cita del caption y
    ensuciarían el bloque de verificación con pares permanentes que nadie puede resolver."""
    textos = [b.text for b in lb.split_blocks(NOTA) if b.kind == "fila"]
    assert not any(set(t) <= set("|-: ") for t in textos)
    assert not any("Campo" in t for t in textos), "la fila de encabezado entró como bloque"


def test_tres_citas_un_bloque_tres_pares_misma_ancla():
    """Sobre-disparo deliberado: tocar la frase re-verifica las tres."""
    body = "Coinciden [[2019A]], [[2020B]] y [[2021C]] en el mismo valor."
    pares = lb.pairs_of(body)
    assert sorted(p.bibcode for p in pares) == ["2019A", "2020B", "2021C"]
    assert len({p.anchor for p in pares}) == 1


def test_editar_un_bloque_no_mueve_los_otros():
    """Adversario de la granularidad por SECCIÓN, que invalidaba doce citas por editar una frase."""
    antes = {(p.bibcode, p.anchor) for p in lb.pairs_of(NOTA)}
    despues = {(p.bibcode, p.anchor) for p in lb.pairs_of(NOTA.replace("34 d", "36 d"))}
    assert antes != despues
    assert len(antes - despues) == 1, "una edición movió más pares que el suyo"


# ── herencia (fila/ítem sin cita propia) ─────────────────────────────────────────────────────────

TABLA = """\
Parámetros medidos por [[2021Tabla]]:

| Campo | Valor |
|---|---|
| P_rot | 34 d |
| Teff | 5344 K |
"""


def test_fila_sin_cita_propia_hereda_del_caption():
    pares = lb.pairs_of(TABLA)
    assert [p.bibcode for p in pares].count("2021Tabla") == 3, (
        "el caption y sus dos filas tienen que dar un par cada uno")


def test_editar_el_caption_vence_las_filas():
    """El caption es lo que dice QUIÉN mide: si cambia, cambia lo que la fila afirma."""
    antes = {p.anchor for p in lb.pairs_of(TABLA)}
    otro = TABLA.replace("Parámetros medidos por", "Parámetros ESTIMADOS por")
    assert antes.isdisjoint({p.anchor for p in lb.pairs_of(otro)})


def test_editar_una_fila_no_vence_las_otras():
    pares = {(p.bibcode, p.anchor) for p in lb.pairs_of(TABLA)}
    otra = {(p.bibcode, p.anchor) for p in lb.pairs_of(TABLA.replace("5344 K", "5350 K"))}
    assert len(pares - otra) == 1


def test_fila_con_cita_propia_no_hereda():
    """Si la fila trae su `[[bibcode]]`, el caption no entra en su ancla: editarlo no la vence."""
    t = "Medido por [[2021Tabla]]:\n\n| Campo | Valor | Fuente |\n|---|---|---|\n| P_rot | 34 d | [[2019Autor]] |\n"
    propio = [p for p in lb.pairs_of(t) if p.bibcode == "2019Autor"]
    assert len(propio) == 1
    otro = t.replace("Medido por", "ESTIMADO por")
    assert [p.anchor for p in lb.pairs_of(otro) if p.bibcode == "2019Autor"] == [propio[0].anchor]


# ── source_hash ──────────────────────────────────────────────────────────────────────────────────

def test_source_hash_estable_y_sensible(tmp_path):
    """Las DOS direcciones: mismo archivo → mismo hash, y un byte distinto → otro hash.

    La segunda es la que prueba la función (#489): un test que sólo afirma la igualdad de dos
    llamadas pasa con la implementación vacía, porque `None == None`.  @inv INV-78"""
    p = tmp_path / "2019Autor.txt"
    p.write_text("El período es de 34 días.\n", encoding="utf-8")
    h = lb.source_hash(p)
    assert h == lb.source_hash(p) and len(h) == 10
    p.write_text("El período es de 36 días.\n", encoding="utf-8")
    assert lb.source_hash(p) != h


def test_source_hash_REHUSA_un_pdf(tmp_path):
    """#403 — el contrato («lee TEXTO; para un PDF hasheá los bytes») vivía en prosa y nada lo hacía
    cumplir: `errors="replace"` hace que leer binario como UTF-8 no falle, así que un PDF pasaba y
    producía un hash que nunca iba a coincidir con el que el lint calcula por bytes. Medido armando
    un `.verif.md` a mano: **117 pares «vencidos por fuente»** sobre PDFs que nadie tocó, con el
    mensaje apuntando al lugar equivocado. El error tiene que saltar donde el hash se ESCRIBE."""
    pdf = tmp_path / "2019Autor.pdf"
    pdf.write_bytes(b"%PDF-1.4\n\x00\xff binario")
    with pytest.raises(ValueError, match="pdf:"):
        lb.source_hash(pdf)
    with pytest.raises(ValueError):
        lb.source_hash(tmp_path / "2019Autor.PDF")     # la extensión no distingue mayúsculas
    assert len(lb.sha10(pdf.read_bytes())) == 10, "el camino correcto para el `pdf:` kind sigue abierto"


def test_sha10_permite_pasar_el_texto_ya_leido(tmp_path):
    """El lint YA lee cada `.txt` para `is_legible` (77% de sus 5,6 s sobre 908 notas): una sola
    lectura tiene que alimentar los dos chequeos. Sin esta puerta, agregar el hash de fuente
    duplicaría la parte más cara del lint."""
    p = tmp_path / "x.txt"
    p.write_text("contenido", encoding="utf-8")
    assert lb.sha10(p.read_text(encoding="utf-8")) == lb.source_hash(p)


# ── frontmatter ──────────────────────────────────────────────────────────────────────────────────

def test_frontmatter_no_genera_pares():
    """`thesis_links`, `stars`, `disputes[].ref` no son afirmaciones en prosa."""
    t = "---\ntags: [star]\ndisputes:\n- field: P_rot\n  posiciones:\n  - ref: 2019Autor\n---\n\nProsa sin citas.\n"
    assert lb.pairs_of(t) == []


def test_code_fence_no_genera_pares():
    """Los bloques ```dataview``` traen wikilinks dentro de la query — no afirman nada."""
    t = 'Prosa.\n\n```dataview\nLIST FROM [[2019Autor]]\n```\n'
    assert lb.pairs_of(t) == []


def test_item_sin_cita_hereda_del_parrafo_que_lo_introduce():
    t = "Los tres indicadores que reporta [[2021Fuente]]:\n\n- S-index.\n- H-alpha.\n"
    assert [p.bibcode for p in lb.pairs_of(t)].count("2021Fuente") == 3


def test_encabezado_de_seccion_tambien_es_ambito():
    """`CLAUDE.md` nombra tres ámbitos —caption, párrafo y **encabezado de sección**—; el tercero
    se perdía cuando la herencia se resolvía en una segunda pasada sobre los bloques citables (un
    encabezado no es un bloque citable, así que no estaba ahí para consultarlo)."""
    t = "## Valores de [[2021Fuente]]\n\n| Campo | Valor |\n|---|---|\n| P_rot | 34 d |\n"
    assert [p.bibcode for p in lb.pairs_of(t)] == ["2021Fuente"]


def test_parrafo_posterior_reemplaza_al_encabezado_como_ambito():
    """El ámbito es el MÁS CERCANO: un caption entre el encabezado y la tabla manda."""
    t = ("## Sección con [[2020Header]]\n\nMedido por [[2021Caption]]:\n\n"
         "| Campo | Valor |\n|---|---|\n| P_rot | 34 d |\n")
    filas = [p for p in lb.pairs_of(t) if p.block.kind == "fila"]
    assert [p.bibcode for p in filas] == ["2021Caption"]


# ── parse_verif_table: la tabla del bloque de verificación (issue 1.2) ───────────────────────────

BLOQUE = """\
Afirmación con cita [[2019Autor]].

## Verificación de citas (2026-01-01)

| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |
|---|---|---|---|---|---|---|
| 1 | P_rot de 34 días | [[2019Autor]] | soportada | a3f9c1e2ab | 7b40d8aa11 | — |
| 2 | Teff 5344 K | [[2020Otro]] | soportada | bbbbbbbbbb | cccccccccc | sólo para la muestra activa |
"""


def test_parse_verif_table_lee_las_filas():
    filas = lb.parse_verif_table(BLOQUE)
    assert [f.bibcode for f in filas] == ["2019Autor", "2020Otro"]
    assert filas[0].anchor == "a3f9c1e2ab" and filas[0].source_hash == "7b40d8aa11"
    assert filas[0].verdict == "soportada"
    assert filas[0].condition == "—" and filas[1].condition == "sólo para la muestra activa", \
        "la condición es un EJE propio desde 1.39.0: se lee y se conserva, no se absorbe en el veredicto"


def test_parse_verif_table_plantilla_vieja_devuelve_none():
    """Detector de plantilla vieja (sin migrador: bóveda nueva). Un bloque sin las columnas de hash
    no es "cero pares vencidos": es un bloque que no se puede evaluar — y leerlo como limpio sería
    el mismo cero inventado que D-43 prohíbe."""
    viejo = BLOQUE.replace("| Ancla | Hash fuente | Condición |", "|").replace(
        "| a3f9c1e2ab | 7b40d8aa11 |", "|").replace("| bbbbbbbbbb | cccccccccc |", "|")
    assert lb.parse_verif_table(viejo) is None


def test_bloque_sin_columna_condicion_es_plantilla_vieja():
    """1.39.0 partió `Veredicto` en dos ejes: respaldo (textual) y condición (régimen). Un bloque
    sin la columna `Condición` es **pre-1.39.0** y no se puede evaluar — registraba el veredicto y
    tiraba lo que la corrida había encontrado sobre el régimen.

    Que sea BLOQUEANTE y no una lectura tolerante es la política del repo: schema nuevo = detector,
    nunca lector permisivo. Y acá hay un motivo extra medido: en el experimento de dos corridas del
    2026-08-25, pares con veredicto idéntico traían condiciones DISTINTAS — leer un bloque viejo
    como si estuviera completo afirmaría que no había nada que declarar."""
    sin_cond = BLOQUE.replace(" | Condición |", " |").replace("|---|---|---|---|---|---|---|",
                                                              "|---|---|---|---|---|---|")
    assert lb.parse_verif_table(sin_cond) is None


def test_parcial_salio_del_vocabulario():
    """`parcial` fusionaba el eje textual con el de grado. Medido: 3 divergencias entre dos corridas
    independientes, las TRES en el borde `soportada`↔`parcial`, ninguna en `contradice`."""
    assert "parcial" not in lb.VERDICTS
    assert set(lb.VERDICTS) == {"soportada", "no-soportada", "contradice",
                                  "no verificable por extracción"}


def test_parse_verif_table_sin_bloque_devuelve_none():
    assert lb.parse_verif_table("Prosa sin bloque [[2019Autor]].\n") is None


def test_parse_verif_table_tabla_vacia_es_lista_vacia():
    """Bloque bien formado y sin filas ≠ bloque no evaluable: devuelve `[]`, y todo par del cuerpo
    queda *sin verificar*."""
    vacia = ("## Verificación de citas (2026-01-01)\n\n"
             "| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n"
             "|---|---|---|---|---|---|---|\n")
    assert lb.parse_verif_table(vacia) == []


def test_parse_lee_por_NOMBRE_de_columna_no_por_posicion():
    """La plantilla vieja tenía **ocho** columnas (con `Score` y `Evidencia`); el parser leía las
    posiciones 4 y 5, que en esa plantilla son justamente esas dos.

    ⚠ AUD-214 — `Score` **se eliminó en 1.42.0** (reintroducía un eje de grado cuyo umbral nunca se
    calibró) y la plantilla vigente no la tiene. La fixture la conserva **a propósito y dicho acá**:
    lo que este test fija no es esa columna sino la propiedad —se lee por NOMBRE— y una columna que
    el parser no conoce es el caso adversario que la prueba. Escrita sin la aclaración, la fixture
    se leía como si `Score` siguiera viva. Resultado medido: `anchor` salía del Score y `source_hash` de la Evidencia,
    **en silencio** —el detector de plantilla vieja no lo agarra porque el encabezado sí contiene
    las palabras «ancla» y «hash»— así que toda nota escrita según la documentación dejaba
    `lint.py --cierre` en **rojo permanente**, que es el cierre de toda operación que toca una nota.

    Se lee por nombre de columna: la posición deja de importar y agregar una columna no rompe nada.
    """
    bloque = (
        "## Verificación de citas (2026-08-24)\n\n"
        "| # | Afirmación (extracto) | Fuente | Veredicto | Score | Evidencia | Ancla | Hash fuente | Condición |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| 1 | P_rot = 34 d | [[2020ApJ...900...1A]] | soportada | 0.9 | \"34 d\" (L12) | abc1234567 | def8901234 | — |\n")
    filas = lb.parse_verif_table(bloque)
    assert filas is not None and len(filas) == 1
    f = filas[0]
    assert f.anchor == "abc1234567", f"leyó {f.anchor!r} — está tomando el Score"
    assert f.source_hash == "def8901234", f"leyó {f.source_hash!r} — está tomando la Evidencia"
    assert f.bibcode == "2020ApJ...900...1A" and f.verdict == "soportada"


def test_parse_sigue_leyendo_la_tabla_de_seis_columnas():
    """Control: la forma corta es la PLANTILLA VIGENTE (`Score` salió en 1.42.0)."""
    bloque = (
        "## Verificación de citas (2026-08-24)\n\n"
        "| # | Afirmación | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n"
        "|---|---|---|---|---|---|---|\n"
        "| 1 | X | [[2020ApJ...900...1A]] | soportada | abc1234567 | def8901234 | — |\n")
    f = lb.parse_verif_table(bloque)[0]
    assert (f.anchor, f.source_hash) == ("abc1234567", "def8901234")


def test_cuerpo_no_confunde_reglas_horizontales_con_frontmatter():
    """`_cuerpo` no replicaba el guard de posición-0 de `cfg.frontmatter_span`: una nota que arranca
    con `---algo` (no un delimitador, la línea tiene más contenido) pasaba el `startswith` y tomaba
    como frontmatter los dos primeros `---` sueltos del cuerpo. El cuerpo quedaba recortado desde el
    segundo y los pares anteriores **desaparecían del fan-out** — sub-dispara, que es justo el error
    que el módulo documenta prohibir."""
    texto = "---nota rara\n\nAfirmación con [[2020A]].\n\n---\n\nmás prosa\n\n---\n\nfinal\n"
    cuerpo, saltadas = lb.body_and_offset(texto)
    assert cuerpo == texto and saltadas == 0, "sin frontmatter en posición 0 no se recorta nada"
    assert "[[2020A]]" in cuerpo


def test_cuerpo_si_recorta_un_frontmatter_de_verdad():
    texto = "---\nbibcode: 2020A\n---\n\nAfirmación.\n"
    cuerpo, saltadas = lb.body_and_offset(texto)
    assert "bibcode" not in cuerpo and "Afirmación." in cuerpo and saltadas == 2


# ── bytes_hash: la evidencia que sale de un PDF (#113/B-2) ───────────────────────────────────────

def test_bytes_hash_de_un_pdf_es_estable_y_sensible(tmp_path):
    """Un PDF no es texto. Cuando el `.txt` de una fuente perdió el cuerpo de sus ecuaciones, la
    evidencia de esos pares es una PÁGINA del PDF, así que el archivo a vigilar es el PDF."""
    p = tmp_path / "paper.pdf"
    p.write_bytes(b"%PDF-1.4\n\x00\x01\x02 binario que no es utf-8: \xff\xfe\n")
    h = lb.bytes_hash(p)
    assert len(h) == 10 and h == lb.bytes_hash(p)
    p.write_bytes(b"%PDF-1.4\n\x00\x01\x03 otro contenido\n")
    assert lb.bytes_hash(p) != h


def test_bytes_hash_no_se_cae_con_bytes_no_utf8(tmp_path):
    """`source_hash` decodifica con errors=replace, así que dos PDFs distintos podrían colisionar
    tras la sustitución. `bytes_hash` mira los bytes crudos."""
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    a.write_bytes(b"\xff\xfe")
    b.write_bytes(b"\xff\xfd")
    assert lb.bytes_hash(a) != lb.bytes_hash(b)


def test_sha10_acepta_bytes_y_texto_en_el_mismo_espacio():
    """Un solo espacio de hashes para los dos tipos de evidencia: una fila no puede confundir el
    hash de un `.txt` con el de un PDF."""
    assert lb.sha10("hola") == lb.sha10(b"hola")


def test_un_veredicto_con_enfasis_markdown_sigue_bloqueando():
    """Issue #168 — `resueltos` comparaba el string LITERAL (`v == mal or v.startswith(mal + " ")`)
    mientras su docstring prometía un criterio semántico (*"lo que bloquea es el veredicto
    pelado"*). Poner el veredicto en **negrita** —cosa que un autor hace sin pensarlo en una tabla
    markdown— lo daba por resuelto, y con eso reabría el agujero exacto que INV-117 existe para
    cerrar: una fila `no-soportada` sentada bajo un encabezado que se lee como garantía.

    El énfasis no es una resolución: no dice qué se hizo con la falla.  @inv INV-117"""
    for celda in ("**no-soportada**", "*no-soportada*", "`contradice`", "__contradice__",
                  "no-soportada.", "**contradice**"):
        assert not lb.resueltos(celda), f"{celda!r} sigue sin resolver: sólo cambia el formato"


def test_la_resolucion_anotada_no_bloquea_lleve_o_no_espacios():
    """Issue #168, el otro lado del mismo bug: `startswith(mal + " ")` daba por SIN RESOLVER a
    `no-soportada → corregida` —la flecha con espacios, que es como se escribe a mano— mientras
    aceptaba la versión pegada. El criterio es *"¿hay una resolución anotada en la celda?"*, y eso
    no depende del espaciado.  @inv INV-117"""
    for celda in ("no-soportada→corregida", "no-soportada → corregida", "no-soportada->corregida",
                  "contradice → disputa tagueada", "no-soportada (corregida)"):
        assert lb.resueltos(celda), f"{celda!r} declara qué se hizo con la falla"


def test_el_veredicto_pelado_bloquea():
    """La otra mitad del contrato de #168: normalizar no puede volverse permisivo. Un veredicto
    solo, sin resolución anotada, sigue bloqueando.  @inv INV-117"""
    assert not lb.resueltos("no-soportada")
    assert not lb.resueltos("contradice")
    assert not lb.resueltos("  NO-SOPORTADA  ")
    assert lb.resueltos("soportada"), "el caso normal no dispara nada"
    assert lb.resueltos("no verificable por extracción"), "propiedad de la fuente, no defecto"


# ── #128 · una fila con `|` sin escapar no puede desaparecer ─────────────────────────────────────

_BLOQUE_PIPE = """\
Afirmación con cita [[2019Autor]].

## Verificación de citas (2026-01-01)

| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | Condición |
|---|---|---|---|---|---|---|---|
| 1 | P_rot de 34 días | [[2019Autor]] | no-soportada | cita: a | b (L12) | a3f9c1e2ab | txt:7b40d8aa11 | — |
"""


def test_una_fila_con_pipe_sin_escapar_no_pierde_el_veredicto():
    """Issue #128 — la fila se descartaba ENTERA (`continue`), así que un veredicto `no-soportada`
    dejaba de disparar el bloqueante de INV-117 y quedaba invisible en la pasada periódica.

    El skill `verify-citations` dice que la barra sin escapar *"es el caso normal, no el raro"* (18
    pares medidos en una ficha real). Descartar la fila es peor que leerla a medias: el veredicto
    vive a la IZQUIERDA del corrimiento y es perfectamente recuperable.  @inv INV-117"""
    filas = lb.parse_verif_table(_BLOQUE_PIPE)
    assert filas is not None and len(filas) == 1, "la fila no desaparece"
    assert filas[0].verdict == "no-soportada", "el veredicto se recupera"
    assert not lb.resueltos(filas[0].verdict), "y sigue exigiendo acción"
    assert filas[0].bibcode == "2019Autor"


def test_una_fila_corrida_no_reporta_un_ancla_ajena():
    """La otra mitad de #128, y la razón por la que el `continue` existía: con un `|` de más, las
    columnas de la DERECHA (ancla, hash, condición) están corridas, e indexarlas por posición leería
    el ancla de otra celda — el par volvería *vencido por edición* sin que nadie editara nada
    (medido: 18 pares, 2026-08-25). No se adivina: se declaran vacías.  @inv INV-99"""
    fila = lb.parse_verif_table(_BLOQUE_PIPE)[0]
    assert fila.anchor == "", "sin ancla, no un ancla ajena"
    assert fila.source_hash == "" and fila.source_kind is None


@pytest.mark.parametrize("fila, verd", [
    ('| 1 | x | [[2020a]] | no-soportada | "y" (p. 3) | aaaa | pdf:bbbb |', "no-soportada"),
    ('| 1 | x | [[2020a]] | contradice |', "contradice"),
])
def test_una_fila_con_MENOS_celdas_no_pierde_su_veredicto(fila, verd):
    """Una fila corta —típico: la `Condición` vacía omitida— se descartaba ENTERA con un `continue`,
    y con ella el `Veredicto`: un `no-soportada` dejaba de disparar el bloqueante de INV-117 y
    quedaba registrado bajo un encabezado que se lee como garantía.

    Es **el mismo defecto que #128 arregló para la dirección opuesta** (celdas de más ⇒ se recupera
    por contenido), con el mismo argumento: descartar la fila es peor que leerla a medias.
    @inv INV-117"""
    enc = ("| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | "
           "Condición |")
    t = (f"# X\n\n## Verificación de citas (2026-01-01)\n\n{enc}\n"
         f"|---|---|---|---|---|---|---|---|\n{fila}\n")
    filas = lb.parse_verif_table(t)
    assert len(filas) == 1 and filas[0].verdict == verd
    assert filas[0].bibcode == "2020a"
    assert filas[0].anchor == "", "sin ancla el par cae en «sin verificar», que es lo correcto"


def test_link_re_es_el_mismo_en_lint_y_en_lib_blocks():
    """Red #2: dos módulos que prometen la misma forma se prueban UNA vez. Los dos `LINK_RE` son
    gemelos —el mismo patrón, copiado— y el defecto del `[[` sin cerrar vivía en los dos. Si alguien
    aprieta uno y no el otro, esto lo dice."""
    import lint
    assert lint.LINK_RE.pattern == lb.LINK_RE.pattern
    t = "Mal [[ y sigo.\nEl radio vive en [[gp-kernels]]."
    assert lint.LINK_RE.findall(t) == lb.LINK_RE.findall(t) == ["gp-kernels"]


@pytest.mark.parametrize("v", ["contradise", "", "no soportada", "NO-SOPORTADA "])
def test_un_veredicto_fuera_del_vocabulario_NO_cuenta_como_resuelto(v):
    """Medido el 2026-08-28: `resueltos('contradise')`, `resueltos('')` y `resueltos('no soportada')`
    devolvían **True**, o sea que el bloqueante que INV-117 sostiene **se apagaba con una letra** —
    y la fila quedaba registrada bajo un encabezado que se lee como garantía.

    Una celda que no se puede leer no certifica nada.  @inv INV-117"""
    if v.strip().lower().rstrip() == "no-soportada":
        return                       # ése sí es válido: sólo mide el vocabulario, no el espaciado
    assert lb.resueltos(v) is False
    assert lb.verdict_valido(v) is False


@pytest.mark.parametrize("v, resuelto", [
    ("soportada", True), ("no-soportada", False), ("contradice", False),
    ("no-soportada→corregida", True), ("no verificable por extracción", True),
])
def test_el_vocabulario_valido_se_comporta_igual_que_antes(v, resuelto):
    """La otra mitad: apretar no puede cambiar el veredicto de lo que sí está en el vocabulario."""
    assert lb.verdict_valido(v) is True
    assert lb.resueltos(v) is resuelto


def test_parse_corta_en_la_seccion_SIGUIENTE():
    """AUD-215 — la rama `if corte > 0` (el bloque de verificación seguido de otra sección) no la
    tocaba ningún test.

    Sin ella el parser se comería todo lo que viene después: una tabla de `## Inventario por eje`
    empieza con `|` igual que una fila de verificación, así que sus filas entrarían como pares
    verificados — pares que nadie verificó, con anclas leídas de columnas ajenas."""
    bloque = (
        "## Verificación de citas (2026-08-24)\n\n"
        "| # | Afirmación | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n"
        "|---|---|---|---|---|---|---|\n"
        "| 1 | X | [[2020ApJ...900...1A]] | soportada | abc1234567 | pdf:def8901234 | — |\n\n"
        "## Inventario por eje\n\n"
        "| Eje | Paper | Dice | Método |\n"
        "|---|---|---|---|\n"
        "| P_rot | [[2019otroB...1..1B]] | 34 d | periodograma |\n")
    filas = lb.parse_verif_table(bloque)
    assert filas is not None and len(filas) == 1, [f.bibcode for f in (filas or [])]
    assert filas[0].bibcode == "2020ApJ...900...1A"


def test_una_seccion_propia_con_nombre_parecido_no_se_saltea():
    """#214 — `pairs_of` cortaba con un `startswith` pelado, o sea la regla VIEJA que INV-98 ya
    había arreglado dentro de `_es_estampada` y que nunca llegó acá: `## Papers relevantes para el
    método` es prosa propia y se saltaba entera, así que sus pares no se verificaban nunca."""
    texto = ("# nota\n\n## Papers relevantes para el método\n"
             "El valor es 3.4 m/s [[2020Autor]].\n")
    pares = lb.pairs_of(texto)
    assert any("2020Autor" in p.bibcode for p in pares), pares


def test_la_traduccion_estampada_sigue_exenta():
    """#214, la otra mitad: la exención que sí corresponde no se pierde al unificar la regla."""
    texto = ("# nota\n\n## Traducción del abstract\n"
             "Presentamos el método de [[2020Autor]].\n")
    assert lb.pairs_of(texto) == []


def test_un_blockquote_hard_wrapped_es_UN_bloque():
    """#224 — las notas van hard-wrapped a ~100 columnas, así que una cita textual larga vive
    partida en varias líneas y **sólo la última lleva el `[[bibcode]]`**. Emitiendo por línea, el
    único par que nacía anclaba la última línea y las demás no las cubría nadie."""
    texto = ("> *«If the hidden signals under investigation follow Gaussian distributions,\n"
             "> uncorrelatedness is equivalent to mutual independence and algorithms such as PCA\n"
             "> are able to separate them»* ([[2019AJ....158..161D]], §2.3, p. 4).\n")
    pares = lb.pairs_of(texto)
    assert len(pares) == 1
    assert "If the hidden signals" in pares[0].block.text, pares[0].block.text
    assert "uncorrelatedness is equivalent" in pares[0].block.text


def test_mutar_el_medio_de_la_cita_vence_el_par():
    """#224, el punto — sub-disparo es la única dirección de error que este módulo prohíbe. Antes,
    invertir el sentido de una línea del medio dejaba el ancla IDÉNTICA: se podía reescribir el
    contenido de una cita textual sin que el par se venciera."""
    # ⚠ La mutación va en una línea que NO lleva el bibcode: si va en la misma, el ancla cambia
    # también con el comportamiento viejo y el test pasaría por el motivo equivocado (#202).
    base = ("> *«If the hidden signals under investigation follow Gaussian distributions,\n"
            "> uncorrelatedness {} equivalent to mutual independence and algorithms such as PCA\n"
            "> are able to separate them»* ([[2019AJ....158..161D]], p. 4).\n")
    a = lb.pairs_of(base.format("is"))[0].anchor
    b = lb.pairs_of(base.format("is NOT"))[0].anchor
    assert a != b, "mutar el medio de la cita tiene que vencer el par"


def test_el_blockquote_no_pasa_a_ser_el_ambito_vigente():
    """#224, el recorte — antes el blockquote se emitía sin pasar por `flush`, así que nunca era
    ámbito de herencia. Al acumularlo como párrafo lo sería, y una fila que sigue a la cabecera
    `> _Estado — …_` empezaría a colgar de ella. El cambio es sobre el ANCLA, no sobre la herencia."""
    texto = ("> _Estado — búsqueda 2026-08-28 ([[2019AJ....158..161D]])._\n\n"
             "| A | B |\n|---|---|\n| uno | dos |\n")
    assert [p.bibcode for p in lb.pairs_of(texto)] == ["2019AJ....158..161D"]


# ── #263 · el cuarto veredicto entra al resumen ──────────────────────────────────────────────────


def _row(veredicto, cond=""):
    return lb.Row(n=1, claim="c", bibcode="2020aaa...1..1A", verdict=veredicto, evidence="e",
                  anchor="a" * 10, source_hash="pdf:" + "b" * 10, condition=cond)


def test_verif_counts_cuenta_los_no_verificables_y_los_cuatro_particionan():
    """#263 — sin el cuarto veredicto los conteos NO PARTICIONAN.

    Medido en una ficha real: 73 + 6 + 5 = 84 sobre 88 pares, y las 4 que faltaban eran
    `no verificable por extracción` **correctas** (#223: la fuente no está en disco). El lector que
    suma queda con filas sin explicar, y las dos lecturas naturales —«la tabla está cortada», «el
    conteo está mal»— son las dos falsas. Es D-43 sin aplicar a la cabecera del propio bloque."""
    filas = [_row("soportada"), _row("no-soportada→corregida"), _row("contradice→corregida"),
             _row("no verificable por extracción"), _row("no verificable por extracción")]
    c = lb.verif_counts(filas)
    assert c["no_verificables"] == 2
    assert (c["soportadas"] + c["no_soportadas"] + c["contradicen"] + c["no_verificables"]
            == c["pares"]), "los cuatro veredictos tienen que particionar las filas"


def test_verif_summary_publica_los_no_verificables_y_separa_el_eje_de_condicion():
    """El `—` separa los dos EJES: los cuatro veredictos particionan; `con_condicion` es ortogonal
    (una fila `soportada` puede tener condición). Juntarlos con `/` es lo que hacía leer el resumen
    como una partición de cinco que no cerraba."""
    linea = lb.verif_summary([_row("soportada", "acota: X"),
                              _row("no verificable por extracción")])
    assert "1 no verificables" in linea, "el cuarto veredicto no se publica"
    assert "— 1 con condición declarada" in linea, "el eje ortogonal no se separa"


def test_verif_summary_distingue_la_no_soportada_resuelta_de_la_pelada():
    """#286 — el número que bloquea el cierre era el peor etiquetado.

    Medido en una ficha real: la cabecera publicaba «9 no-soportadas» con las 9 resueltas y
    `lint --cierre` en 0, así que la lectura natural —«esta ficha tiene 9 afirmaciones que su fuente
    no respalda»— era falsa y grave. ⛔ Sin restarlas del total (#232: el número no se blanquea)."""
    filas = [_row("no-soportada→corregida"), _row("no-soportada"),
             _row("contradice→corregida"), _row("soportada")]
    c = lb.verif_counts(filas)
    assert c["no_soportadas"] == 2, "las resueltas NO se restan del total (#232)"
    assert c["no_soportadas_resueltas"] == 1
    assert c["contradicen"] == 1 and c["contradicen_resueltas"] == 1
    linea = lb.verif_summary(filas)
    assert "2 no-soportadas (1 resueltas)" in linea, linea
    assert "1 contradicen (1 resueltas)" in linea, linea


def test_verif_summary_no_promete_resueltas_donde_no_las_hay():
    """La dirección peligrosa: publicar «(N resueltas)» sobre filas peladas leería como cerrada una
    ficha que el lint bloquea."""
    linea = lb.verif_summary([_row("no-soportada"), _row("contradice")])
    assert "1 no-soportadas (0 resueltas)" in linea, linea
    assert "1 contradicen (0 resueltas)" in linea, linea


# ── #284 · la puerta de escritura, simétrica del des-escape de lectura ───────────────────────────


def _row_completa(**kw):
    base = dict(n="1", claim="Parámetros estelares", bibcode="2009A&A...493..639M",
                verdict="soportada", anchor="abc1234567", source_hash="def8901234",
                condition="contextualiza: HARPS", source_kind="pdf",
                evidence='"1.97 ± 0.11 | 2.47 ± 0.11" (p. 6)')
    base.update(kw)
    return lb.Row(**base)


def test_la_fila_escrita_se_lee_como_se_escribio_aunque_la_evidencia_traiga_barras():
    """#284 — el ciclo roto: se lee una fila (pipes ya des-escapados), se reescribe verbatim, la
    fila queda con más celdas que el encabezado y el `Ancla` se lee de la columna equivocada.

    Medido en la reconstrucción de una ficha real: **73 de 131** filas volvieron con `anchor == ""`,
    todas ellas filas cuya `Evidencia` transcribe una tabla del paper."""
    fila = _row_completa()
    tabla = lb.render_verif_table([fila])
    leidas = lb.parse_verif_table(f"{lb.VERIFY_HEADER}\n\n{tabla}\n")
    assert len(leidas) == 1
    assert leidas[0].anchor == "abc1234567", "el ancla se leyó de la columna equivocada"
    assert leidas[0].source_kind == "pdf" and leidas[0].source_hash == "def8901234"
    assert "|" in leidas[0].evidence, "el des-escape de lectura tiene que devolver la barra"


def test_la_ida_y_vuelta_es_idempotente_sobre_una_fila_ya_leida():
    """La propiedad que el flujo de #282 necesita: leer una fila y volver a escribirla no la degrada
    —si no, cada ronda de re-anclaje rompe un poco más el bloque."""
    tabla = lb.render_verif_table([_row_completa()])
    leidas = lb.parse_verif_table(f"{lb.VERIFY_HEADER}\n\n{tabla}\n")
    assert lb.render_verif_table(leidas) == tabla


def test_render_verif_table_no_publica_un_bloque_que_no_se_lee_como_se_escribio():
    """La red de #222 aplicada a #284: re-parsear lo escrito y **no publicar** si no vuelve igual.
    Sin ella, la fila sigue visible, el lint la sigue contando, y lo que se rompe es el ancla."""
    import lib_config as cfg
    orig = cfg.escape_cell
    try:
        cfg.escape_cell = lambda t: t          # un escritor que se olvida del escape (#240)
        with pytest.raises(ValueError, match="no se lee como se escribió"):
            lb.render_verif_table([_row_completa()])
    finally:
        cfg.escape_cell = orig


def test_verif_roundtrip_errors_nombra_la_fila_y_el_campo():
    """El error tiene que decir QUÉ fila y QUÉ campo, o el escritor no sabe dónde mirar."""
    fila = _row_completa(n="7")
    tabla = lb.render_verif_table([fila]).replace(r"\|", "|")   # se rompe el escape a mano
    errores = lb.verif_roundtrip_errors([fila], tabla)
    assert errores and "fila 7" in errores[0] and "anchor" in errores[0], errores


# ── #283 · la condición se lee normalizada, igual que el veredicto de al lado ────────────────────


def test_condition_kind_lee_la_clase_con_adorno_markdown():
    """#283 — `**contextualiza** — …` declara su clase para cualquier lector humano.

    Medido sobre una ficha real: 74 de 88 celdas escritas así, las 74 reportadas por el lint como
    *condición sin clasificar*, o sea 84 % de falsos positivos en la categoría que separa la
    condición que obliga a editar de la que sólo va al reporte."""
    assert lb.condition_kind("**contextualiza** — la muestra es de 4 estrellas") == "contextualiza"
    assert lb.condition_kind("**acota** — sólo para K < 2 m/s") == "acota"
    assert lb.condition_kind("`acota`: sólo bajo SNR alto") == "acota"
    assert lb.condition_kind("_contextualiza_ - HARPS, 2003-2012") == "contextualiza"
    assert lb.condition_kind("acota: X") == "acota", "el prefijo pelado sigue valiendo"


def test_condition_kind_no_inventa_clase_donde_no_la_hay():
    """La ceguera se arregla en una sola dirección: prosa sin clase sigue siendo un hallazgo, y la
    celda vacía no es una clase. Sobre-reportar acá manda a clasificar; sub-reportar apaga #221."""
    assert lb.condition_kind("promedio pesado de 4 proxies") is None
    assert lb.condition_kind("") is None
    assert lb.condition_kind("—") is None
    assert lb.condition_kind("contextualizado por el instrumento") is None


def test_paridad_de_adorno_entre_las_dos_columnas_de_la_misma_fila():
    """La red de #283: lo que `verdict_valido` tolera de adorno en `Veredicto`, `condition_kind` lo
    tolera en `Condición`. Sin la paridad, la misma fila se lee con dos criterios distintos — que es
    exactamente el estado que el issue midió."""
    for forma in ("{0}", "**{0}**", "`{0}`", "_{0}_", "{0} "):
        assert lb.verdict_valido(forma.format("soportada")), forma
        assert lb.condition_kind(forma.format("acota") + ": X") == "acota", forma
        assert lb.condition_kind(forma.format("acota") + " — X") == "acota", forma


# ── #280 · los conteos de las tres sub-secciones también se generan ──────────────────────────────


def test_verif_counts_particiona_las_condiciones():
    """Las tres clases suman `con_condicion`: es lo que hace chequeable el conteo publicado."""
    filas = [_row("soportada", "acota: X"), _row("soportada", "**contextualiza** — Y"),
             _row("soportada", "prosa sin clase"), _row("soportada", "")]
    c = lb.verif_counts(filas)
    assert c["cond_acota"] + c["cond_contextualiza"] + c["cond_sin_clase"] == c["con_condicion"] == 3


def test_verif_subsection_lines_cuenta_las_inferencias_del_CUERPO():
    """#280 — «cinco inferencias» sobre **seis** marcas en el cuerpo, con un elemento de más y uno
    de menos. El conteo sale del mismo código que después lo chequea."""
    prosa = "una (inferencia de [[2020a]]) y otra (**inferencia** de [[2021b]]) más"
    frags = lb.verif_subsection_lines([_row("soportada")], prosa)
    assert frags["Inferencias declaradas"] == "— 2 marcas en el cuerpo"


def test_verif_subsection_lines_no_inventa_un_numero_para_las_omisiones():
    """⛔ D-43 — la completitud es la mitad de JUICIO del fan-out y no está en la tabla: emitir un
    número ahí sería el cero inventado."""
    assert lb.verif_subsection_lines([_row("soportada")], "")["Omisiones en transcripciones"] is None


def test_condition_resolved_no_confunde_la_prosa_con_la_resolucion():
    """⛔ No reusa `resueltos()`: ahí «cualquier cosa después del separador» significa resuelto, y en
    una condición lo que sigue al separador es **la prosa de la condición** — daría 100 % resueltas.
    Y el token se compara ENTERO (#276: `resueltamente` no es `resuelta`)."""
    assert lb.condition_resolved("acota: sólo para K<2 m/s") is False
    assert lb.condition_resolved("**acota**→resuelta: fila en `## Régimen de validez`") is True
    assert lb.condition_resolved("acota → resuelta: X") is True
    assert lb.condition_resolved("acota→resueltamente distinto") is False


# ── #274 · higiene del bloque: el repr, el corte a media fórmula y la cadena de rondas ───────────


def test_el_corte_del_extracto_no_deja_un_dolar_huerfano():
    """#274b — medido: 10 de 88 filas cortadas a media fórmula, las únicas 10 celdas con `$` impar
    de toda la nota. En Obsidian un `$` sin cerrar se traga texto hasta el próximo `$` de la fila."""
    largo = ("sobre 135 medidas HARPS de 4,5 años, con $\\sigma(O-C) = 0{,}92$ m/s y una cola de "
             "texto que empuja el corte justo adentro de la fórmula")
    corte = lb.truncate_claim(largo, 60)
    assert corte.count("$") % 2 == 0, corte
    assert corte.endswith("…")


def test_el_corte_del_extracto_no_parte_un_wikilink():
    """#257c — un `[[` sin cerrar es **bloqueante** en el lint: el corte tiene que retroceder."""
    largo = "la señal la reporta [[2020aaa...1..1A]] y después sigue un rato largo más de prosa"
    corte = lb.truncate_claim(largo, 30)
    assert corte.count("[[") == corte.count("]]"), corte


def test_el_corte_del_extracto_no_parte_una_cita_textual():
    """#566 — 543 de 2996 extractos de una instancia terminaban con una `«` abierta: el corte
    retrocede al borde anterior a la comilla; la cita que ABRE el extracto no tiene corte seguro y
    vuelve entera (nunca un `»` inventado)."""
    largo = ("El paper dice que " + "x " * 60 + "y luego cita «the principal components are not "
             "necessarily the physically meaningful directions in the data space» [[b]]")
    corte = lb.truncate_claim(largo)
    assert corte.count("«") == corte.count("»") == 0, corte
    assert corte.endswith("y luego cita…"), corte
    cerrada = "«" + "corta» " + "z " * 100
    assert lb.truncate_claim(cerrada, 50).startswith("«corta» z")  # cerrada: corta después
    abre = "*«" + "the results " * 20 + "»"
    assert lb.truncate_claim(abre, 50) == abre


def test_el_extracto_corto_no_se_toca_y_el_impartible_vuelve_entero():
    """Las dos direcciones seguras: no se trunca lo que entra, y si NO hay corte seguro se devuelve
    entero — una celda rota es peor que una celda larga."""
    assert lb.truncate_claim("corto", 180) == "corto"
    impartible = "$" + "x" * 200 + "$"
    assert lb.truncate_claim(impartible, 50) == impartible


def test_render_verif_row_rechaza_un_repr_de_lista():
    """#274a — la salida estructurada del fan-out serializada con `repr()` en vez de convertida a
    prosa. Medido en dos filas de una ficha real; y `\\'` no es escape de markdown, así que la misma
    celda se lee distinto en Python-Markdown que en markdown-it."""
    fila = _row_completa(evidence="['Tabla 1, fila HD 40307', 'y otra cosa']")
    with pytest.raises(ValueError, match="repr"):
        lb.render_verif_row(fila)


def test_la_cadena_de_rondas_se_lee_entera_y_no_rompe_la_particion():
    """#274c — con una sola flecha no se distingue «una ronda lo corrigió» de «tres lo pelearon».
    Medido: una nota de 8 rondas emitió 13 veredictos malos y publicó 11.

    ⛔ La partición sigue siendo por el PRIMER veredicto: contar la fila en dos baldes rompería el
    invariante de #263, que es lo que hace legible la cabecera."""
    assert lb.verdict_chain("no-soportada→contradice→corregida") == ["no-soportada", "contradice"]
    assert lb.verdict_chain("soportada") == ["soportada"]
    assert lb.resueltos("no-soportada→contradice→corregida") is True
    assert lb.verdict_valido("no-soportada→contradice→corregida") is True
    filas = [_row("no-soportada→contradice→corregida"), _row("soportada")]
    c = lb.verif_counts(filas)
    assert c["cadenas"] == 1
    assert (c["soportadas"] + c["no_soportadas"] + c["contradicen"] + c["no_verificables"]
            == c["pares"]), "la cadena no puede romper la partición de #263"
    assert "1 con más de una ronda" in lb.verif_summary(filas)


# ── #282 · re-anclaje: llevar el veredicto en vez de tirarlo ─────────────────────────────────────


def _fila(n, claim, bib, veredicto="soportada", ancla="a" * 10):
    return lb.Row(n=n, claim=claim, bibcode=bib, verdict=veredicto, evidence="e",
                  anchor=ancla, source_hash="pdf:" + "b" * 10, condition="")


def test_claim_tokens_ignora_markup_y_wikilinks():
    """#282 — el emparejamiento no puede depender del énfasis ni de los links.

    Los `[[wikilink]]` se sacan porque **no discriminan**: están en todos los pares de la misma
    fuente. Y el markup se ignora por construcción (sólo entran letras y dígitos), que es la lección
    que #168 y #276 ya pagaron dos veces con detectores ciegos al adorno."""
    a = lb.claim_tokens("El **período** de [[2016A&A...585A.134D]] es 47,9 d")
    b = lb.claim_tokens("El periodo de [[otro]] es 47,9 d")
    assert "47,9" in a and "período" in a
    assert not any("2016" in t for t in a), "el wikilink entró como token"
    assert a & b, "el adorno rompió el emparejamiento"


def test_match_prioriza_el_ancla_intacta_sobre_el_parecido():
    """El par que nadie tocó se queda con SU fila, aunque otra se le parezca más.

    Sin esta prioridad, una fila ajena con más solapamiento podía robarle la suya a un par intacto y
    dejarlo `sin_fila` — o sea inventar trabajo de re-verificación sobre algo que no cambió."""
    body = "El período orbital medido resulta ser 4,3115 días exactos.\n\n[[2020aaa...1..1A]]\n"
    pares = lb.pairs_of("## X\n\nEl período orbital medido resulta ser 4,3115 días "
                        "exactos [[2020aaa...1..1A]].\n")
    assert len(pares) == 1
    suya = _fila("1", "El período orbital medido resulta ser 4,3115 días exactos",
                "2020aaa...1..1A", ancla=pares[0].anchor)
    parecida = _fila("2", "El período orbital medido resulta ser 4,3115 días exactos y algo más",
                    "2020aaa...1..1A", ancla="zzzzzzzzzz")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [parecida, suya])
    assert asign[pares[0]][0] is suya, "no ganó el ancla intacta"
    assert sin_fila == [] and huerf == [parecida]


@pytest.mark.parametrize("veredicto,condicion,ancla,esperado", [
    ("no-soportada", "", "zzzzzzzzzz", True),
    ("soportada→contradice", "", "zzzzzzzzzz", True),
    ("soportada", "acota: SNR > 50", "zzzzzzzzzz", True),
    ("soportada", "acota→resuelta: Régimen · SNR > 50", "zzzzzzzzzz", False),
    ("soportada", "contextualiza: SNR > 50", "zzzzzzzzzz", False),
    ("soportada", "", "zzzzzzzzzz", False),
    ("no-soportada", "acota: SNR > 50", None, False),       # ancla intacta: nada cambió
])
def test_539_carry_needs_reverify(veredicto, condicion, ancla, esperado):
    # @inv INV-82
    """#539 — sólo el emparejamiento POR COBERTURA con una fila que exigía acción va a re-verificar."""
    par = lb.pairs_of("## X\n\nEl período vale 4,3 días [[2020aaa...1..1A]].\n")[0]
    fila = lb.Row(n="1", claim="El período vale 4,3 días", bibcode=par.bibcode, verdict=veredicto,
                  evidence="e", anchor=ancla or par.anchor, source_hash="pdf:" + "b" * 10,
                  condition=condicion)
    assert lb.carry_needs_reverify(par, fila) is esperado
    assert lb.carry_needs_reverify(par, None) is False


def test_match_no_cruza_bibcodes():
    """⛔ Un par es (afirmación, FUENTE). Llevar un veredicto de una fuente a otra sería fabricar
    justamente la atribución que este framework mide como su modo de falla dominante — 7 de 13
    defectos de una operación real."""
    pares = lb.pairs_of("## X\n\nLa amplitud vale 0,50 metros por segundo [[2020aaa...1..1A]].\n")
    ajena = _fila("1", "La amplitud vale 0,50 metros por segundo", "2021bbb...2..2B")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [ajena])
    assert asign == {} and sin_fila == pares and huerf == [ajena], \
        "llevó el veredicto de otra fuente"


def test_match_lleva_el_veredicto_cuando_el_extracto_sobrevive():
    """El caso que motiva #282: la corrección **agrega** una salvedad que el propio verificador
    aportó, así que el extracto de la fila sigue entero dentro del bloque nuevo. El ancla se movió;
    el veredicto vale."""
    pares = lb.pairs_of("## X\n\nLa amplitud rotacional vale 0,50 metros por segundo, medida "
                        "después de restar las señales planetarias [[2020aaa...1..1A]].\n")
    fila = _fila("1", "La amplitud rotacional vale 0,50 metros por segundo", "2020aaa...1..1A")
    asign, sin_fila, _ = lb.match_rows_to_pairs(pares, [fila])
    assert sin_fila == [] and asign[pares[0]][0] is fila
    assert asign[pares[0]][1] == 1.0, "el extracto sobrevive entero: cobertura 1,0"


def test_match_no_lleva_el_veredicto_cuando_la_afirmacion_cambio():
    """La otra mitad, y es la que protege: si la corrección **cambió lo que la afirmación dice**, el
    veredicto no vale y el par va al subconjunto. Cobertura, no Jaccard: el extracto está truncado
    por contrato (#226), así que el bloque vigente casi siempre tiene MÁS texto."""
    pares = lb.pairs_of("## X\n\nNinguna fuente aplica separación ciega de componentes "
                        "independientes [[2020aaa...1..1A]].\n")
    fila = _fila("1", "La amplitud rotacional vale 0,50 metros por segundo medida sobre diez años",
                "2020aaa...1..1A")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [fila])
    assert asign == {} and sin_fila == pares and huerf == [fila]


def test_match_el_ancla_intacta_gana_aunque_otra_fila_calce_mejor():
    """Aísla la prioridad del ancla: la fila propia puede tener PEOR cobertura que una ajena —su
    extracto quedó viejo, o trae texto que la corrección sacó— y aun así es la suya. Sin la
    prioridad, una fila con menos texto (y por eso cobertura trivialmente alta) se la roba."""
    pares = lb.pairs_of("## X\n\nLa amplitud rotacional vale cero coma cincuenta "
                        "[[2020aaa...1..1A]].\n")
    suya = _fila("1", "La amplitud rotacional vale cero coma cincuenta pero además la "
                      "excentricidad resulta francamente despreciable",
                 "2020aaa...1..1A", ancla=pares[0].anchor)
    corta = _fila("2", "amplitud rotacional", "2020aaa...1..1A", ancla="zzzzzzzzzz")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [corta, suya])
    assert asign[pares[0]][0] is suya, "una fila ajena con menos texto le robó la suya"
    assert huerf == [corta] and sin_fila == []


def test_match_no_reusa_una_fila_para_dos_pares():
    """Cada fila se consume una vez. Sin la guarda, una sola fila certificaría **dos** afirmaciones
    distintas — que es exactamente la certificación fabricada que el bloque existe para no producir.
    """
    pares = lb.pairs_of("## X\n\nLa amplitud rotacional vale cero coma cincuenta "
                        "[[2020aaa...1..1A]].\n\nLa amplitud rotacional vale cero coma cincuenta "
                        "también acá [[2020aaa...1..1A]].\n")
    assert len(pares) == 2
    una = _fila("1", "La amplitud rotacional vale cero coma cincuenta", "2020aaa...1..1A")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [una])
    assert len(asign) == 1 and len(sin_fila) == 1, "la misma fila cubrió dos pares"
    assert huerf == []


def test_match_respeta_el_umbral_con_solapamiento_parcial():
    """Aísla el umbral: una fila que solapa **algo** pero no lo suficiente NO lleva su veredicto.
    Es la mitad que protege — sin ella, cualquier parecido remoto arrastraría una certificación."""
    pares = lb.pairs_of("## X\n\nLa amplitud rotacional vale cero coma cincuenta metros "
                        "[[2020aaa...1..1A]].\n")
    parcial = _fila("1", "amplitud rotacional pero además excentricidad francamente despreciable "
                         "sobre diez temporadas consecutivas", "2020aaa...1..1A")
    asign, sin_fila, _ = lb.match_rows_to_pairs(pares, [parcial], umbral=0.60)
    assert asign == {} and sin_fila == pares, "llevó el veredicto por un parecido remoto"
    # y con el umbral bajo, la misma fila sí califica: el corte es el parámetro, no un accidente
    asign2, sin_fila2, _ = lb.match_rows_to_pairs(pares, [parcial], umbral=0.15)
    assert sin_fila2 == [] and asign2[pares[0]][0] is parcial


def test_match_con_umbral_cero_no_inventa_una_fila_donde_no_hay():
    """La guarda `mejor is not None` sólo se distingue en el borde, y el borde es una llamada
    legítima: `umbral=0` significa «aceptá cualquier parecido». Ahí `score >= umbral` es cierto
    **siempre**, así que sin la guarda un par sin ninguna fila candidata se asignaría a `None` — o
    sea una fila inventada, que es peor que ninguna."""
    pares = lb.pairs_of("## X\n\nLa amplitud rotacional vale cero coma cincuenta "
                        "[[2020aaa...1..1A]].\n")
    asign, sin_fila, huerf = lb.match_rows_to_pairs(pares, [], umbral=0.0)
    assert asign == {} and sin_fila == pares and huerf == []


# ── #279 · la marca «segunda mano» de la vista, leída por columna ────────────────────────────────

_VISTA = """# p

## Vista — tau Cet (2026-08-30)

| Qué | Valor | Localizador | Régimen | Segunda mano |
|---|---|---|---|---|
| m_V | 7,15 | p. 3 | — | Koen et al. 2010 |
| P_rot | 34 d | p. 5 | HARPS | — |
"""


def test_second_hand_rows_lee_la_columna_por_nombre():
    """#279/#103 — el número marcado de segunda mano NO es de esa fuente, y es el mecanismo de error
    nº 1 medido. Se lee por NOMBRE de columna: una nota vieja puede traer el encabezado `Línea`
    pre-#195."""
    assert lb.second_hand_rows(_VISTA) == [("m_V", "7,15", "Koen et al. 2010")]
    assert lb.second_hand_rows(_VISTA.replace("Localizador", "Línea")) == \
        [("m_V", "7,15", "Koen et al. 2010")]


def test_second_hand_rows_sobrevive_al_pipe_escapado():
    """La celda puede traer su propia barra escapada (#240/#284): partir por `|` pelado correría las
    columnas y la última celda dejaría de ser «Segunda mano»."""
    con_pipe = _VISTA.replace("| 7,15 |", r"| 7,15 \| 7,17 |")
    assert lb.second_hand_rows(con_pipe) == [("m_V", "7,15 | 7,17", "Koen et al. 2010")]


def test_second_hand_rows_solo_mira_las_secciones_de_vista():
    """Otra tabla con la misma forma en otra sección no es una vista."""
    fuera = _VISTA.replace("## Vista — tau Cet (2026-08-30)", "## Inventario por eje")
    assert lb.second_hand_rows(fuera) == []


# ── #350 · se cruza el VALOR, no el paper ────────────────────────────────────────────────────────

#: Dos valores de la misma fuente, uno marcado de segunda mano y el otro no.
_FILAS = [("m_V", "7,15", "Koen et al. 2010"), ("P_rot", "34,8 d", "")]


def test_second_hand_lifted_cruza_el_valor_no_el_paper():
    """#350 — el aviso se emitía si el paper tenía ALGUNA segunda mano, así que sobre un survey lo
    tenía siempre: 398 de 462 pares, 86 %. La pregunta accionable es si el valor que ESTA línea
    toma es uno de ellos."""
    toma = "La estrella tiene $m_V = 7{,}15$ ([[b]])."
    assert [ev for *_r, ev in lb.second_hand_lifted(toma, _FILAS[:1])] == [["7.15"]]
    # otra cifra de la MISMA fuente, que la vista no marcó: no es hallazgo
    otro = "El período de rotación es de 34,8 d ([[b]])."
    assert lb.second_hand_lifted(otro, _FILAS[:1]) == []


def test_second_hand_lifted_no_cruza_referencias_ni_localizadores():
    """La celda *Valor* está llena de números que no son valores: `[27]` es una referencia de la
    fuente, `(6.18)` un tag de ecuación, `Sect. 2.3` un localizador, `(2013a)` un año. Medido en
    #350: eran la mayor parte de lo que cruzaba, y hacían que el cruce no dijera nada."""
    filas = [("Darmois", "el resultado se prueba en [3.14], ec. (2015) y Sect. 27.2", "Otro 1999")]
    assert lb.second_hand_lifted("La prueba está en Sect. 27.2 y en 2015 ([[b]])", filas) == []
    # y una designación de catálogo es un NOMBRE: `Gl 725` no es una cantidad
    catalogo = [("compañera", "el objeto Gl 725 B está a 3,5 pc", "Otro 1999")]
    assert lb.second_hand_lifted("El comparador es Gl 725 B ([[b]])", catalogo) == []


def test_quantities_deja_afuera_el_entero_corto_y_conserva_el_largo():
    """El corte medido en #350: una cifra de dos o tres dígitos sin decimales es un conteo tan a
    menudo como una medición, y TODOS esos cruces resultaron colisión (`135 RV` contra `135 min`,
    `200 exposiciones` contra un período de 200 d). Un entero de cuatro dígitos —un $T_{eff}$— sí
    identifica un valor, y un decimal también aunque sea corto."""
    assert lb.quantities("hubo 200 exposiciones y 48 noches") == set()
    assert lb.quantities("Teff = 4866 K") == {"4866"}
    assert lb.quantities("una barra de 0,8 m/s") == {"0.8"}


def test_663_quantities_saca_TODO_lugar_estructural_con_la_lista_de_STRUCTURAL_WORDS():
    # @inv INV-155
    """⛔ #663 (AUD-685) — `_LOCATOR_RE` llevaba su propia lista de lugares: sin `§`, sin
    `Sección`/`ecuación` con tilde, sin `App.`/`Remark`/`Definition`/`Corollary`, sin `Sect. A1`.
    Medido en la Tesis: 6492 números de lugar leídos como cantidad afirmada (6357 tras `§`)."""
    for lugar in ("§5.4", "§ 3.5.2", "Sección 6.2", "ecuación 2.16", "Remark 4.2", "App. 3.1",
                  "Definition 2.1", "Corollary 1.1", "Algorithm 1.2", "Sect. A1.3", "Secciones 3.1",
                  "Prop. 3.8", "ref. 12.4", "vol. 1234", "step 3.1"):
        assert lb.quantities(f"el valor está en {lugar}") == set(), lugar
    # el valor pegado al lugar sigue siendo un valor
    assert lb.quantities("$P = 4{,}3115$ d (§3.2, p. 7)") == {"4.3115"}


def test_second_hand_lifted_no_cruza_un_entrecomillado_CORTO():
    """Un fragmento corto no identifica nada: «no» o «es» aparecen en cualquier bloque, y el cruce
    diría que la línea levantó el valor cuando sólo comparte una palabra."""
    filas = [("qué", "el autor lo llama «ruido»", "Otro 1999")]
    assert lb.second_hand_lifted("Acá el ruido es «ruido» y nada más ([[b]])", filas) == []
    # y el control: el fragmento LARGO —el otro canal del cruce, el que alcanza a un valor que no
    # es una cifra— sí cruza, y el hallazgo lo nombra
    largo = "«the noise covariance matrix is also identifiable»"
    filas_l = [("identificabilidad", f"la fuente dice {largo}", "atribuido por la fuente a otro")]
    ev = [ev for *_r, ev in lb.second_hand_lifted(f"La covarianza {largo} ([[b]])", filas_l)]
    assert ev and ev[0][0].startswith("«the noise covariance"), ev


def test_aud477_second_hand_lifted_NO_corta_la_cita_DENTRO_de_las_comillas():
    """⛔ AUD-477 — la evidencia era `«{q[:60]}…»`: una cita truncada ENTRE comillas (lo que
    #314/#226 prohíben) y, encima, con `…` aunque no se cortara nada. La cita va entera, o el corte
    declarado con la `…` FUERA de las «»."""
    largo = "the noise covariance matrix is also identifiable under the stated rank conditions"
    filas = [("identificabilidad", f"la fuente dice «{largo}»", "atribuido por la fuente a otro")]
    ev = [ev for *_r, ev in lb.second_hand_lifted(f"La covarianza «{largo}» ([[b]])", filas)][0]
    assert ev == [f"«{largo[:60]}»…"], ev
    corto = "the noise covariance matrix is identifiable"
    filas = [("identificabilidad", f"la fuente dice «{corto}»", "otro")]
    ev = [ev for *_r, ev in lb.second_hand_lifted(f"La covarianza «{corto}» ([[b]])", filas)][0]
    assert ev == [f"«{corto}»"], ev


def test_second_hand_lifted_ve_el_decimal_CASTELLANO_de_la_matematica():
    """⛔ La bóveda escribe `$P = 4{,}3115$` — las llaves son lo que evita que LaTeX espacie la coma
    como separador de lista. Leído crudo son dos números y NINGÚN valor de una ficha real cruza:
    la cuarta forma de la ceguera al markdown de la regla de método 4."""
    filas = [("P_b", "el período es 4,3115 d", "Mayor et al. 2009")]
    toma = "El período de `b` es $P = 4{,}3115$ d ([[b]])."
    assert [ev for *_r, ev in lb.second_hand_lifted(toma, filas)] == [["4.3115"]]


def test_second_hand_lifted_calla_si_el_bloque_YA_atribuye():
    """El hallazgo pide que la ficha «diga de quién es»: si el bloque nombra al tercero, ya lo dice.
    `atribuido` deja además que el llamador sume los primeros autores de los `[[bibcode]]` que el
    bloque cita — la prosa que dice «reclamadas por [[2013…T]]» nombra a Tuomi sin escribirlo."""
    toma = "La estrella tiene $m_V = 7{,}15$ ([[b]])."
    assert lb.second_hand_lifted(toma + " El valor es de Koen et al. 2010.", _FILAS[:1]) == []
    assert lb.second_hand_lifted(toma, _FILAS[:1], atribuido={"koen"}) == []


# ── #434 · la identidad de una fila es el PAR `(ancla, bibcode)` ─────────────────────────────────

def _row_434(anchor, bibcode, condition=""):
    return lb.Row(n="1", claim="c", bibcode=bibcode, verdict="soportada", anchor=anchor,
                  source_hash="0" * 10, condition=condition)


def test_row_key_es_el_PAR_y_rows_addressed_lo_direcciona():
    """⛔ #434 — un ancla hashea un BLOQUE, así que N citas en un bloque son N filas con el MISMO
    ancla. La unidad de resolución es el par, igual que la de verificación: medido cerrando una
    ronda ciega de 158 pares, 5 de 20 `acota` compartían ancla con una `contextualiza` y no había
    manera de marcarlas resueltas."""
    a, b = _row_434("abc1234567", "2020Pdf", "acota: SNR > 50"), _row_434("abc1234567", "2019Txt")
    otra = _row_434("999aaaa000", "2020Pdf")
    assert lb.row_key(a) == ("abc1234567", "2020Pdf") != lb.row_key(b)
    assert lb.row_key(_row_434(None, None)) == ("", ""), "la fila sin clave no revienta: da la vacía"
    filas = [a, b, otra]
    assert lb.rows_addressed(filas, "abc1234567") == [a, b], "el ancla solo es AMBIGUO: devuelve N"
    assert lb.rows_addressed(filas, "abc1234567", "2019Txt") == [b]
    assert lb.rows_addressed(filas, " abc1234567 ", " 2020Pdf ") == [a], "la dirección se normaliza"
    assert lb.rows_addressed(filas, "abc1234567", "2011Otro") == []
    assert lb.rows_addressed(filas, "no-existe") == [] and lb.rows_addressed(None, "x") == []


# ── #433 · el dueño que no es «apellido + año» ───────────────────────────────────────────────────

def test_second_hand_lifted_acredita_al_dueno_que_NO_es_apellido_mas_anio():
    """⛔ #433 — medido cerrando una categoría entera leída caso por caso: **48 de 66 hallazgos
    seguían listados** después de revisarlos. Ocho de ellos porque el dueño del valor no es un
    `apellido + año`, la única forma que `cited_names` acredita: una compilación (`PASTEL`), un
    documento (`… design review (ESO)`), personas citadas sin año (`Dean, Kowalski y Pell`).

    Para los tres, `cited_names` de la celda devuelve el conjunto VACÍO, así que la rama de crédito
    era **inalcanzable por construcción** y el bloque no tenía nada que escribir para cerrarlo."""
    compil = [("Teff", "4866 K", "compilación PASTEL")]
    toma = "La fotosfera está a $T_{eff} = 4866$ K ([[b]])."
    assert [ev for *_r, ev in lb.second_hand_lifted(toma, compil)] == [["4866"]]
    assert lb.second_hand_lifted(toma + " El valor es de la compilación PASTEL.", compil) == []
    # una sigla de tres letras también nombra al dueño, y no hay otra forma de escribirla
    doc = [("ruido de lectura", "3,52 e-", "HARPS detector final design review (ESO)")]
    linea = "El ruido de lectura es de 3,52 e- ([[b]])."
    assert lb.second_hand_lifted(linea, doc) != []
    assert lb.second_hand_lifted(linea + " Lo tabula el design review de ESO.", doc) == []
    # personas SIN año: el apellido repetido en el bloque alcanza
    sin_anio = [("estimador", "0,853", "Dean, Kowalski y Pell")]
    pelada = "El estimador da 0,853 ([[b]])."
    assert lb.second_hand_lifted(pelada, sin_anio) != []
    assert lb.second_hand_lifted(pelada + " Es el de Kowalski.", sin_anio) == []


def test_attribution_terms_NO_acredita_por_una_forma_generica():
    """⛔ La celda que no nombra a nadie no tiene término distintivo que buscar, así que acreditar al
    bloque por la PALABRA («literatura», «promedio») acreditaría al que levanta el valor en silencio
    y habla de la literatura al pasar. Esa clase la cierra la escotilla declarada, no el detector
    (`segunda_mano_revisada`, #433 — misma doctrina que #252)."""
    assert lb.attribution_terms("promedio de siete valores de literatura") == set()
    generica = [("distancia", "6,31 pc", "promedio de siete valores de literatura")]
    toma = "La estrella está a 6,31 pc ([[b]])."
    assert lb.second_hand_lifted(toma, generica) != []
    assert lb.second_hand_lifted(toma + " Es un promedio de literatura.", generica) != []


def test_attribution_terms_acredita_el_BIBCODE_del_original():
    """«adoptado de [[bibcode]]» acredita al original por CLAVE en vez de por nombre, y es la forma
    que usa la bóveda cuando el original tiene nota propia."""
    filas = [("P_b", "4,3115 d", "adoptado de [[2009A&A...507..487M]]")]
    toma = "El período es $P = 4{,}3115$ d, adoptado de [[2009A&A...507..487M]] ([[b]])."
    assert lb.second_hand_lifted(toma, filas) == []
    assert lb.second_hand_lifted("El período es $P = 4{,}3115$ d ([[b]]).", filas) != []


import json as _json
import re

RAIZ = Path(__file__).resolve().parent.parent
SKILL = RAIZ / ".claude" / "skills" / "verify-citations" / "SKILL.md"

# ── #259 · el schema declarado de la salida del fan-out ──────────────────────────────────────
#
# Los tests viven ACÁ y no en un archivo propio para que `mutar.py --dirigida
# scripts/lib_blocks.py` los encuentre: ese modo corre sólo `tests/test_<módulo>.py`, así que
# una función probada en otro archivo queda sin red medible.
SKILL = RAIZ / ".claude" / "skills" / "verify-citations" / "SKILL.md"

#: Un archivo que CUMPLE, del que salen todas las mutaciones de abajo. Se arma desde la constante
#: para que agregar una clave obligatoria al schema no deje este molde silenciosamente viejo.
def _ok(**cambios) -> dict:
    par = {k: "x" for k in lb.VERIF_FANOUT_SCHEMA["par"]}
    par.update({k: "" for k in lb.VERIF_FANOUT_SCHEMA["par_opt"]})
    datos = {"bibcode": "2020ApJ...900....1A", "pares": [par]}
    datos.update(cambios)
    return datos


# ── el fence del skill es el schema, no una copia que se le parece ───────────

def _fence_del_skill() -> dict:
    """El primer bloque ```json del `SKILL.md`, parseado.

    Precedente exacto: `tests/test_docs_ejecutables.py::test_la_plantilla_y_el_parser_hablan_de_las_mismas_columnas`
    hace esto mismo con la plantilla de la tabla de verificación."""
    m = re.search(r"```json\n(.*?)\n```", SKILL.read_text(encoding="utf-8"), re.S)
    assert m, "el SKILL.md no pega ningún fence ```json: el prompt volvió a describir la forma en prosa"
    return _json.loads(m.group(1))


def test_el_bloque_json_del_skill_parsea_y_tiene_las_claves_del_schema():
    """Si el fence del prompt y `VERIF_FANOUT_SCHEMA` divergen, el productor promete una forma y el
    validador exige otra — que es el defecto de #259 con un paso más de indirección.

    Muere con el código viejo por partida doble: no había fence (el skill describía los campos en
    prosa) ni constante contra la cual compararlo."""
    datos = _fence_del_skill()
    assert tuple(datos) == lb.VERIF_FANOUT_SCHEMA["top"], "las claves de la raíz no son las del schema"
    assert isinstance(datos["pares"], list) and datos["pares"], "`pares` no es una lista poblada"
    par = datos["pares"][0]
    declaradas = lb.VERIF_FANOUT_SCHEMA["par"] + lb.VERIF_FANOUT_SCHEMA["par_opt"]
    assert tuple(par) == declaradas, f"el par del fence no declara {declaradas}"
    assert lb.fanout_errors(datos, entry="fence") == [], "el propio fence del skill no valida"


def test_el_fence_del_skill_es_el_que_genera_el_codigo():
    """El fence se **genera** desde la constante (`verify_fanout_json_block`), así que el del skill
    tiene que ser ése y no uno tipeado a mano que se le parezca: el día que la constante cambie,
    quien no regenere el skill deja el prompt pidiendo la forma vieja — y nada avisaría."""
    assert _json.loads(re.search(r"```json\n(.*?)\n```",
                                lb.verify_fanout_json_block(), re.S).group(1)) == _fence_del_skill()


def test_el_fence_dice_que_las_claves_son_CERRADAS():
    """#365 — el fence emitía las siete claves con sus glosas y **no decía en ningún lado que la
    lista sea cerrada**. La regla existía en `CLAUDE.md` («ninguna otra clave entra»), o sea en
    prosa que el subagente no ve: las reglas se caen en el fan-out. Medido: 2 incidentes en 10
    rondas (~70 subagentes), uno rebotado por la barrera DESPUÉS de pagar la lectura completa del
    PDF —107 290 tokens y 13 tool uses para re-emitir el mismo veredicto—.

    La línea la genera la MISMA función que genera el bloque, así que prompt y validador no pueden
    divergir; y va FUERA del ```json, para que el fence siga siendo el JSON que valida."""
    bloque = lb.verify_fanout_json_block()
    assert "NINGUNA OTRA" in bloque and "`nota`" in bloque
    assert bloque.index("```\n", 10) < bloque.index("NINGUNA OTRA"), "la regla va después del fence"
    # ⛔ y la barrera NO se afloja: la clave de más sigue rebotando el archivo
    datos = _json.loads(re.search(r"```json\n(.*?)\n```", bloque, re.S).group(1))
    datos["pares"][0]["_localizador_metodo"] = "x"
    assert any("fuera del schema" in e for e in lb.fanout_errors(datos, entry="x"))


def test_el_fence_del_prompt_lleva_el_bibcode_real_y_el_generico_un_marcador():
    """#548 — el ejemplo `2020ApJ...900....1A` se leía como error de plantilla (3 verificadores en
    una ronda lo dijeron). El prompt de UN verificador conoce su fuente: la inserta."""
    real = _json.loads(re.search(r"```json\n(.*?)\n```",
                                 lb.verify_fanout_json_block("2021AJ....161..230B"), re.S).group(1))
    assert real["bibcode"] == "2021AJ....161..230B"
    generico = _json.loads(re.search(r"```json\n(.*?)\n```",
                                     lb.verify_fanout_json_block(), re.S).group(1))
    assert generico["bibcode"].startswith("<")


def test_el_generador_rehusa_una_clave_del_schema_sin_placeholder(monkeypatch):
    """Un campo que el schema exige y el prompt no explica es un campo que el productor no puede
    llenar: se rehúsa en vez de imprimir un relleno, que sería la prosa vaga otra vez."""
    monkeypatch.setitem(lb.VERIF_FANOUT_SCHEMA, "par_opt",
                        lb.VERIF_FANOUT_SCHEMA["par_opt"] + ("regimen",))
    with pytest.raises(ValueError, match="regimen"):
        lb.verify_fanout_json_block()


# ── `fanout_errors`: nombra el archivo Y la clave ────────────────────────────

#: Las TRES formas MEDIDAS en la corrida de `hd_40307`, más las degradaciones que un LLM produce al
#: escribir JSON a mano. `(id, archivo, clave que el mensaje tiene que nombrar)`.
FORMAS = [
    # ronda 1 · la lista llegó como `veredictos`
    ("veredictos", {"bibcode": "2020X", "veredictos": [{"ancla": "aaaaaaaaaa", "veredicto": "soportada", "evidencia": "«x» (p. 1)"}]}, "veredictos"),
    # ronda 3 · dos archivos la llamaron `resultados`
    ("resultados", {"bibcode": "2020X", "resultados": [{"ancla": "aaaaaaaaaa", "veredicto": "soportada", "evidencia": "«x» (p. 1)"}]}, "resultados"),
    # ronda 7 · cinco archivos identificaron el par por `n` en vez de por `ancla`
    ("n", {"bibcode": "2020X",
           "pares": [{"n": 1, "veredicto": "soportada", "evidencia": "«x» (p. 1)"}]}, "n"),
]


@pytest.mark.parametrize("archivo,clave", [(f, k) for _, f, k in FORMAS],
                         ids=[i for i, _, _ in FORMAS])
def test_fanout_errors_nombra_la_clave_que_falta(archivo, clave):
    """El mensaje tiene que nombrar **el archivo y la clave**: el consumidor tiene ~60 archivos en
    el directorio de la ronda y «salida malformada» no dice cuál re-correr.

    Muere con el código viejo porque no había validador: las tres formas se leían con
    `data.get('pares') or data.get('veredictos') or …` y ninguna producía un solo hallazgo."""
    errores = lb.fanout_errors(archivo, entry="r3/2020X.json")
    assert errores, "una forma medida en producción pasó como válida"
    assert all("r3/2020X.json" in e for e in errores), errores
    assert any(f"`{clave}`" in e for e in errores), (
        f"ningún mensaje nombra `{clave}`:\n  " + "\n  ".join(errores))


def test_fanout_errors_calla_sobre_un_archivo_que_cumple():
    """La otra mitad del contrato: un detector que grita siempre se apaga. Las opcionales vacías
    (`condicion`, `cond_tipo`, `completitud`, `nota`) son el caso NORMAL, no una violación."""
    assert lb.fanout_errors(_ok(), entry="ok.json") == []
    minimo = {"bibcode": "2020X", "pares": [{k: "x" for k in lb.VERIF_FANOUT_SCHEMA["par"]}]}
    assert lb.fanout_errors(minimo, entry="min.json") == [], "las opcionales se volvieron obligatorias"


@pytest.mark.parametrize("dato", [[], "pares", None, 3], ids=["lista", "str", "none", "int"])
def test_fanout_errors_no_revienta_con_una_raiz_que_no_es_un_objeto(dato):
    """El validador es lo que corre ANTES de derivar trabajo: si él mismo levanta una excepción,
    reprodujo el `KeyError` que #259 vino a cerrar, sólo que un paso más arriba."""
    errores = lb.fanout_errors(dato, entry="raro.json")
    assert errores and all("raro.json" in e for e in errores)


def test_fanout_errors_reporta_la_clave_de_mas_en_vez_de_tolerarla():
    """Decisión declarada (docstring de `fanout_errors`): los extras **se reportan**, no hay
    whitelist. Un extra es un productor inventando una forma —el defecto medido— o un schema que
    tiene que crecer; los dos necesitan una persona."""
    errores = lb.fanout_errors(_ok(**{"score": 8}), entry="e.json")
    assert any("`score`" in e for e in errores), errores


def test_un_par_que_no_es_un_objeto_se_nombra_por_su_indice():
    """`"pares": ["soportada", …]` —el juez que devuelve la lista de veredictos pelados— reventaría
    cualquier consumidor con `par['veredicto']`. Se nombra el índice, y los pares siguientes se
    siguen mirando: el archivo malo no puede esconder a los que vienen detrás."""
    errores = lb.fanout_errors({"bibcode": "2020X", "pares": ["soportada", {"n": 1}]},
                               entry="p.json")
    assert any("`pares[1]`" in e and "str" in e for e in errores), errores
    assert any("`pares[2]`" in e for e in errores), ("el par siguiente dejó de mirarse:\n  "
                                                     + "\n  ".join(errores))


def test_pares_que_no_es_una_lista_se_nombra_y_no_se_recorre():
    """`"pares": {...}` —un solo par sin lista, la degradación clásica de un LLM— se leería con
    `for p in data['pares']` iterando sus CLAVES: cero veredictos, sin ruido."""
    errores = lb.fanout_errors({"bibcode": "2020X", "pares": {"ancla": "a"}}, entry="d.json")
    assert any("`pares`" in e and "dict" in e for e in errores), errores


# ── #316 · la cita tiene DUEÑO, y la lista de fuentes no lo tiene ────────────
def test_quote_owner_prefiere_el_bibcode_adyacente():
    """#316 — probar cada cita contra cada bibcode del bloque marca la nota por decir la verdad: un
    párrafo que CONTRASTA dos fuentes es la forma normal de la prosa que el framework pide. La
    convención de la bóveda es `«…» [[bibcode]]`, así que el dueño es la cita que sigue al cierre de
    comillas, y si no hay, la anterior más cercana."""
    t = ('«uno dos tres» [[2013Voss]], mientras que [[2004Davies]] dice «cuatro cinco seis».')
    bibs = ["2013Voss", "2004Davies"]
    assert lb.quote_owner(t, "uno dos tres", bibs) == "2013Voss"
    assert lb.quote_owner(t, "cuatro cinco seis", bibs) == "2004Davies"
    assert lb.quote_owner("[[2013Voss]] dice «algo».", "algo", bibs) == "2013Voss"
    # con UN solo bibcode no hay nada que desambiguar (es el caso de herencia de D-4)
    assert lb.quote_owner("una fila con «cita»", "cita", ["2013Voss"]) == "2013Voss"
    assert lb.quote_owner("sin fuentes «cita»", "cita", []) is None


def test_una_LISTA_de_fuentes_no_es_atribucion():
    """Lo que produjo el defecto: «tomó el bibcode equivocado de la columna *Fuente* de esa fila».
    Dos links pegados por separadores son una LISTA —la cita es de las dos, o de ninguna en
    particular— y eso es un dato faltante, no un hallazgo."""
    bibs = ["2013Voss", "2004Davies"]
    assert lb.quote_owner("| «cita de la fila» | [[2013Voss]], [[2004Davies]] |",
                          "cita de la fila", bibs) is None
    assert lb.quote_owner("Según [[2013Voss]] y [[2004Davies]], vale «la cita esta».",
                          "la cita esta", bibs) is None
    assert lb.quote_owner("«c» [[2013Voss]] · [[2004Davies]]", "c", bibs) is None
    # el control de la rama «antes»: con UNA sola fuente delante, esa fuente es la dueña
    assert lb.quote_owner("[[2013Voss]] lo dice: «la cita esta», y punto.",
                          "la cita esta", bibs) == "2013Voss"


def test_dos_fuentes_con_PROSA_en_el_medio_no_son_una_lista():
    """#319 — el criterio es el regex y **no hay tope de largo**: la expresión llevaba un ternario
    cuyas dos ramas daban lo mismo, o sea una regla a medio escribir que ningún test podía matar.
    Lo que separa una lista de una atribución es que haya PROSA entre los dos links."""
    bibs = ["2013Voss", "2004Davies"]
    assert lb.quote_owner("«c» [[2013Voss]] contradice a [[2004Davies]]", "c", bibs) == "2013Voss"
    assert lb.quote_owner("«c» [[2013Voss]] y también, con matices, [[2004Davies]]", "c",
                          bibs) == "2013Voss"
    assert not lb._solo_separadores(" contradice a ")
    assert lb._solo_separadores(", ") and lb._solo_separadores(" y ")


def test_quote_owner_no_inventa_si_la_cita_no_esta_en_el_bloque():
    """Sin la cita en el texto no hay posición desde la cual medir cercanía: se declara `None`, que
    el llamador lee como ambigüedad — nunca se elige la primera fuente por descarte."""
    assert lb.quote_owner("un bloque con [[A]] y [[B]] pero sin esa cita", "otra cosa",
                          ["A", "B"]) is None
    # ⚠ y sin el guard el `find` fallido (-1) se usaría como posición: con un link justo en
    # `len(cita) - 1` la función devolvía una atribución **inventada**.
    assert lb.quote_owner("abcde[[A]] y nada de [[B]]", "zzzzzz", ["A", "B"]) is None


def test_el_bibcode_LEJANO_no_es_dueno_de_la_cita():
    """#325 — la convención `«…» [[bibcode]]` estaba **declarada en el docstring y nunca exigida**:
    tomaba el primer link posterior a cualquier distancia (medido: 131, 247, 436 y 657 caracteres,
    cruzando prosa). 6 de 12 hallazgos bloqueantes de una bóveda real eran notas que atribuyen BIEN,
    marcadas por una MENCIÓN posterior — el defecto que #316 se abrió para arreglar, sobreviviendo
    dentro del mecanismo que lo arregló."""
    bibs = ["2015Voss", "2013Voss"]
    lejos = ("«una cita textual de largo más que suficiente» es lo que se demuestra ahí, y la "
             "discusión sigue por un rato largo hasta que alguien menciona a [[2013Voss]]")
    assert lb.quote_owner(lejos, "una cita textual de largo más que suficiente", bibs) is None
    # pegado, con y sin el paréntesis del localizador: sigue habiendo dueño
    assert lb.quote_owner("«c de largo» [[2015Voss]] y luego [[2013Voss]] dice otra cosa",
                          "c de largo", bibs) == "2015Voss"
    assert lb.quote_owner("*«c de largo»* (p. 4) [[2015Voss]], contra lo de [[2013Voss]]",
                          "c de largo", bibs) == "2015Voss"
    # con UN solo link después, la comprobación de «lista» no tiene con qué comparar: no hay
    # segundo elemento, y el dueño es ése.
    assert lb.quote_owner("[[2013Voss]] decía otra cosa. Después: «c de largo» [[2015Voss]]",
                          "c de largo", bibs) == "2015Voss"


def test_488_el_link_que_ABRE_el_parentesis_tambien_atribuye():
    """#488 — `«…» ([[bib]], p. 4)`: el link DENTRO del paréntesis atribuye igual de bien que
    `«…» (p. 4) [[bib]]`, y el regex de adyacencia no lo aceptaba. Esas citas salían **ambiguas**,
    que es el ruido que #316/#325 abrieron el chequeo para evitar — medido en una bóveda real: 46
    ocurrencias en 4 archivos, 3 de las 11 ambiguas de una sola nota.

    ⛔ Y no afloja #325: con prosa en el medio sigue sin haber dueño (las letras no están en ninguna
    de las dos clases de caracteres)."""
    bibs = ["2015Voss", "2013Voss"]
    assert lb.quote_owner("*«c de largo»* ([[2015Voss]], p. 4), contra [[2013Voss]]",
                          "c de largo", bibs) == "2015Voss"
    assert lb.quote_owner("«c de largo» ([[2015Voss]]) y después [[2013Voss]]",
                          "c de largo", bibs) == "2015Voss"
    # el caso de #325 NO se afloja: prosa en el medio → sin dueño adyacente
    assert lb.quote_owner("«c de largo», y la discusión sigue hasta [[2013Voss]]",
                          "c de largo", bibs) is None
    # un paréntesis CON prosa adentro tampoco abre la puerta
    assert lb.quote_owner("«c de largo» (véase la discusión en [[2013Voss]])",
                          "c de largo", bibs) is None


def test_en_una_FILA_la_columna_Fuente_le_gana_a_la_mencion():
    """#325, el caso claro medido: la celda *Fuente* es `[[2015Voss]]` y la celda de prosa termina
    *«…atribuyendo ese paso a [[2013Voss]]»*. La nota atribuye bien; el dueño es el de la fila.
    Una celda cuyo contenido ENTERO es un `[[bibcode]]` **es** la atribución declarada (D-4)."""
    fila = ("| [[2015Voss]] | **sí, pero al revés** | … *«We demonstrate that quasi-orthogonalization "
            "is unnecessary»* (p. 4), atribuyendo ese paso a [[2013Voss]] |")
    assert lb.quote_owner(fila, "We demonstrate that quasi-orthogonalization is unnecessary",
                          ["2015Voss", "2013Voss"]) == "2015Voss"


def test_la_rama_ANTES_admite_la_clausula_que_introduce_pero_no_cruza_el_limite():
    """#325 — asimetría deliberada: la bóveda escribe `[[bib]] dice: «cita»`, así que exigir sólo
    puntuación antes mataría la forma dominante. Lo que no puede pasar es cruzar un límite —otra
    cita, un fin de línea, un punto y seguido—, que es como «el link de la oración anterior» se
    volvía dueño."""
    bibs = ["2013Voss", "2004Davies"]
    assert lb.quote_owner("[[2013Voss]] lo dice: «la cita esta de largo», y punto.",
                          "la cita esta de largo", bibs) == "2013Voss"
    assert lb.quote_owner("[[2013Voss]] dice cosas. Otra oración distinta: «la cita esta de largo».",
                          "la cita esta de largo", bibs) is None
    assert lb.quote_owner("[[2013Voss]] dice «otra cita larga» y después «la cita esta de largo»",
                          "la cita esta de largo", bibs) is None


def test_dentro_de_una_FILA_atribuye_la_columna_Fuente_y_no_la_celda_de_al_lado():
    """#325 — el borde de celda es un límite: una mención en la celda de prosa no atribuye, ni desde
    adelante ni desde atrás. Dentro de una fila la atribución declarada es la celda que contiene
    SÓLO un `[[bibcode]]` (D-4), y por eso `_cell_source` se resuelve antes que las dos ramas."""
    fila = "| [[2015Voss]] | contradice a [[2013Voss]] en su premisa | «la cita esta de largo» |"
    assert lb.quote_owner(fila, "la cita esta de largo", ["2015Voss", "2013Voss"]) == "2015Voss"
    # y con DOS celdas-fuente no hay dueño: es una lista, la ambigüedad de #316
    dos = "| [[2015Voss]] | [[2013Voss]] | «la cita esta de largo» |"
    assert lb.quote_owner(dos, "la cita esta de largo", ["2015Voss", "2013Voss"]) is None


def test_515_el_localizador_ANTES_del_link_entre_parentesis_atribuye():
    """#515 camino a — `«…» (p. 4) ([[bib]])` y `«…» (p. 4)— ([[bib]])` son #488 con el orden
    invertido. Sin espacio/raya admitidos entre los dos paréntesis, la cita caía a la rama «antes»
    y la ganaba el link de la cláusula anterior (el caso medido: `hd_40307`, a 264 caracteres)."""
    bibs = ["2019A", "2016D"]
    for tail in (" (p. 4) ([[2016D]]).", " (p. 4)— ([[2016D]]).", " (p. 4) [[2016D]]."):
        assert lb.quote_owner(f"Según [[2019A]] algo; «c de largo»{tail}", "c de largo",
                              bibs) == "2016D", tail
    # #325 no se afloja: con prosa entre el localizador y el link, sigue sin dueño
    assert lb.quote_owner("«c de largo» (p. 4), y la discusión sigue hasta [[2016D]]",
                          "c de largo", bibs) is None


def test_515_la_rama_ANTES_tiene_tope_de_distancia():
    """#515 camino b — el link de una cláusula anterior, separado de la cita por una coordinada
    entera, era dueño a cualquier distancia (medido: 264 y 311 caracteres, las 2 equivocadas; las
    correctas, ≤89). Pasado el tope no hay dueño: ambigüedad (`None`), nunca otro bibcode."""
    bibs = ["2016D", "2019C"]
    cerca = "un tercero lo declara ([[2016D]]) y dice «c de largo»"
    assert lb.quote_owner(cerca, "c de largo", bibs) == "2016D"
    lejos = ("un tercero lo declara ([[2016D]]) y un cuarto no la encuentra al re-ajustar con cuatro "
             "keplerianas más un polinomio cúbico para el ciclo magnético, no por la recalibración: "
             "ese mismo trabajo declara que las dos versiones dan valores compatibles —«c de largo» "
             "(p. 15)—, que no es un enunciado sobre la no-detección ([[2019C]]).")
    assert lb.quote_owner(lejos, "c de largo", bibs) is None


def test_515_la_celda_Fuente_no_le_gana_al_introductor_de_la_prosa():
    """#515 camino c — la celda *Fuente* le gana a una MENCIÓN (#325), no al dueño que la propia
    prosa declara. «Lo que [[B]] declara … —«cita»—» en una fila de *Fuente* `[[A]]` dice dos cosas:
    la cita es AMBIGUA (#316), no de A (el caso medido: `ica-ruido`, citas de 2015Voss dadas a
    2024K). Si la prosa nombra a la MISMA fuente de la celda, no hay conflicto."""
    bibs = ["2024K", "2015Voss"]
    fila = ("| alcance | [[2024K]] | resuelto. ⚠ Lo que [[2015Voss]] declara resuelto es el objetivo "
            "—*«c de largo»* (p. 2)— |")
    assert lb.quote_owner(fila, "c de largo", bibs) is None
    igual = "| alcance | [[2024K]] | Lo que [[2024K]] declara —*«c de largo»* (p. 2)— |"
    assert lb.quote_owner(igual, "c de largo", bibs) == "2024K"


def test_la_columna_Fuente_solo_se_lee_en_una_FILA_de_tabla():
    """#325 — la regla de la celda vale dentro de una tabla. En prosa, un `|` suelto (una cita que
    trae la barra de una tabla del paper, un `grep` con alternación) no convierte al párrafo en una
    fila: leerlo así inventaría una columna *Fuente* que no existe."""
    prosa = "El paper dice «la cita esta de largo | con una barra» y lo discute [[2013Voss]] | [[A]] |"
    assert lb.quote_owner(prosa, "la cita esta de largo | con una barra",
                          ["2013Voss", "A"]) is None


# ── #344 · el hermano de auditoría: dónde vive la tabla ──────────────────────────────────────────

_TABLA_344 = ("| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente "
              "| Condición |\n|---|---|---|---|---|---|---|---|\n"
              "| 1 | x | [[2019Autor]] | soportada | «y» (p. 1) | aaaaaaaaaa | pdf:bbbbbbbbbb | — |")


def _par_344(tmp_path, cabecera=None):
    """Nota + hermano, tal como quedan después de la migración."""
    import lib_config as cfg
    nota = tmp_path / "ica.md"
    linea = cabecera if cabecera is not None else "1 pares; 1 soportadas"
    nota.write_text(f"# ica\n\nAfirmación [[2019Autor]].\n\n{lb.VERIFY_HEADER} (2026-08-31)\n\n"
                    f"{linea}\n\n{lb.verif_pointer(nota)}\n", encoding="utf-8")
    cfg.verif_sidecar(nota).write_text(lb.render_verif_sidecar(nota, _TABLA_344), encoding="utf-8")
    return nota


def test_verif_sidecar_es_el_hermano_en_el_mismo_directorio(tmp_path):
    """#344 — `<nota>.verif.md` al lado, NO un `.verif/` con punto: con punto Obsidian lo esconde y
    el par deja de ser obvio."""
    import lib_config as cfg
    assert cfg.verif_sidecar(tmp_path / "a" / "ica.md") == tmp_path / "a" / "ica.verif.md"
    assert cfg.is_verif_sidecar(tmp_path / "ica.verif.md")
    assert not cfg.is_verif_sidecar(tmp_path / "ica.md")


def test_verif_rows_lee_la_tabla_DEL_HERMANO(tmp_path):
    """El resolvedor único: los cuatro consumidores preguntan por la NOTA y la tabla sale del
    hermano. Sin esto cada uno tendría su propia idea de dónde vive, que es la duplicación que este
    repo pagó siete veces en un día.  @inv INV-148"""
    filas = lb.verif_rows(_par_344(tmp_path))
    assert filas is not None and len(filas) == 1
    assert filas[0].bibcode == "2019Autor" and filas[0].anchor == "aaaaaaaaaa"


def test_verif_rows_sin_hermano_no_es_cero_pares(tmp_path):
    """D-43 — sin hermano la tabla no está en ningún lado: eso es NO EVALUABLE (`None`), no una
    lista vacía que se lee como «cero pares vencidos»."""
    nota = tmp_path / "ica.md"
    nota.write_text(f"# ica\n\n{lb.VERIFY_HEADER}\n\n1 pares\n", encoding="utf-8")
    assert lb.verif_rows(nota) is None


def test_inline_verif_rows_detecta_el_schema_viejo_y_solo_en_su_seccion(tmp_path):
    """#344 — detector del schema anterior a 1.165.0, nunca lector tolerante. Y mira SÓLO la
    sección del bloque: una tabla de evidencia en el cuerpo no es la tabla de verificación."""
    viejo = f"# ica\n\n| Paper | Postura |\n|---|---|\n\n{lb.VERIFY_HEADER}\n\n{_TABLA_344}\n"
    assert len(lb.inline_verif_rows(viejo)) == 3
    nuevo = _par_344(tmp_path).read_text(encoding="utf-8")
    assert lb.inline_verif_rows(nuevo) == []


def test_verif_summary_stated_compara_con_el_markdown_NORMALIZADO(tmp_path):
    """INV-148 — INV-81 cruzando archivos: la cabecera de la nota tiene que ser la que da la tabla
    del hermano. ⚠ Con el markdown normalizado (regla de método nº4): un fan-out que pone en negrita
    los números no puede leerse como un desfasaje."""
    filas = lb.verif_rows(_par_344(tmp_path))
    canonica = lb.verif_summary(filas)
    nota = _par_344(tmp_path, cabecera=canonica)
    assert lb.verif_summary_stated(nota.read_text(encoding="utf-8"), filas)
    negrita = _par_344(tmp_path, cabecera=f"**{canonica}**.")
    assert lb.verif_summary_stated(negrita.read_text(encoding="utf-8"), filas)
    desync = _par_344(tmp_path, cabecera="96 pares; 96 soportadas")
    assert not lb.verif_summary_stated(desync.read_text(encoding="utf-8"), filas)


def test_verif_pointer_es_un_link_markdown_y_no_un_wikilink(tmp_path):
    """#344 — el hermano NO es una nota: no está en la tabla de nombres del lint, así que un
    `[[wikilink]]` hacia él se reportaría ROTO (bloqueante) en toda bóveda migrada. Y nombra el
    archivo real, que es lo único que hace navegable el par."""
    nota = tmp_path / "ica.md"
    puntero = lb.verif_pointer(nota)
    assert "ica.verif.md" in puntero
    assert "[[" not in puntero, "un wikilink al hermano se reporta roto"
    assert puntero.lstrip().startswith(">"), "va en blockquote: no lo mira el scan de fuga"


# ── #366 · la cadena de veredictos sobrevive al cambio de ancla (la forma `chained_verdict`;
# el consumidor por JSON `chain_from_reanchor` nunca tuvo llamador y se borró en #480: el
# re-anclaje lo hace `write_verif_sidecar` emparejando filas, #407) ──

def test_un_re_anclaje_de_una_fila_SANA_no_inventa_cadena():
    """El recorte: re-anclar una fila soportada es el caso normal de #282 (la corrección derivada de
    la propia verificación) y no hubo nada que resolver."""
    assert lb.chained_verdict("soportada", "soportada") == "soportada"
    assert lb.chained_verdict("contradice", "no-soportada") == "no-soportada", \
        "si la nueva ronda tampoco respalda, no hay corrección que anotar"


# ── #430 · productor y lector del fragmento salen de la MISMA plantilla ─────────────────────────

@pytest.mark.parametrize("sub", lb.VERIF_SUBSECCIONES)
def test_subsection_fragment_re_reconoce_lo_que_verif_subsection_lines_ESCRIBE(sub):
    """Regla de método nº 2 — el lector deriva del productor o hay test de paridad. Escritos por
    separado (una plantilla f-string y una lista de tres cierres literales) el lector se quedó
    atrás y dejó de reconocer el fragmento que el productor escribía: medido, dos notas reales
    publican DOS conteos contradictorios en la misma línea."""
    filas = [lb.Row(n="1", claim="c", bibcode="2020A", verdict="soportada", anchor="a" * 10,
                    source_hash="b" * 10, condition=cond, source_kind="pdf")
             for cond in ("acota: x", "acota→resuelta: y", "contextualiza: z", "—")]
    frag = lb.verif_subsection_lines(filas, "texto (inferencia de [[2020A]]) más")[sub]
    regex = lb.subsection_fragment_re(sub)
    if frag is None:
        assert regex is None, "sin fragmento no hay regex que derivar"
        return
    assert regex.search(lb._plain_line(frag)), f"el lector no reconoce «{frag}»"
    linea = f"**{sub} (aclaración)** {frag}: el triage de la corrida"
    assert lb.subsection_split(linea, sub) == (True, "el triage de la corrida")


def test_la_prosa_devuelta_conserva_su_MARKDOWN(toy_vault):
    """#430/#243 — se normaliza al COMPARAR, nunca al escribir: la prosa vuelve a la nota, así que
    devolver la versión normalizada le comería los backticks y las negritas del agente."""
    linea = ("Condiciones perdidas — 3 con condición: 1 `acota` (1 resueltas) / 2 `contextualiza` "
             "/ 0 sin clasificar: la **`acota`** era `SNR > 50`, resuelta acotando la frase")
    assert lb.subsection_split(linea, "Condiciones perdidas") == \
        (True, "la **`acota`** era `SNR > 50`, resuelta acotando la frase")


def test_subsection_residual_ve_la_prosa_que_el_lector_NO_reconocio():
    """#430/#222 — la red barata: contesta «¿esa línea llevaba algo?» sin pasar por el lector, que
    es lo que permite REHUSAR en vez de estampar el placeholder encima del triage."""
    assert lb.subsection_residual("**Inferencias declaradas** — 3 marcas en el cuerpo: la prosa",
                                  "Inferencias declaradas") == "la prosa"
    assert lb.subsection_residual("Inferencias declaradas — 3 marcas en el cuerpo:",
                                  "Inferencias declaradas") == ""
    assert lb.subsection_residual("**Inferencias declaradas (sin cita, por diseño)**",
                                  "Inferencias declaradas") == ""
    assert lb.subsection_residual("Otra sub-sección: x", "Inferencias declaradas") == ""


def test_subsection_split_sin_fragmento_pide_DOS_PUNTOS_y_colapsa_el_espaciado():
    """#430 — las tres decisiones que `_subsection_prose_start` toma y que ningún caso feliz ejerce:

    · la línea que **no es** esta sub-sección no devuelve prosa (ni revienta);
    · sin fragmento de conteo, la prosa es lo que sigue a los dos puntos — y una línea **sin** dos
      puntos no tiene texto libre, que es contrato y no olvido (`Omisiones en transcripciones sin
      dos puntos` es un encabezado con nada atrás);
    · el espaciado se colapsa al COMPARAR (el nombre puede llegar hard-wrapped con dos espacios),
      y la prosa vuelve con su espaciado original."""
    sub = "Omisiones en transcripciones"
    assert lb.subsection_split("Otra sub-sección: x", sub) == (False, "")
    assert lb.subsection_split(f"{sub} sin separador alguno", sub) == (True, "")
    assert lb.subsection_split(f"{sub} — la tabla 2, corregida", sub) == (True, "la tabla 2, corregida")
    assert lb.subsection_split(f"{sub}: la tabla 2: fila c omitida", sub) == \
        (True, "la tabla 2: fila c omitida")
    assert lb.subsection_split(f"  **{sub}**   (aclaración) :  la  tabla   2", sub) == \
        (True, "la  tabla   2")


# ── #427 · una sola función parte la celda `Condición` ───────────────────────────────────────────

def test_condition_split_es_la_UNICA_que_parte_la_celda():
    """#427 — `condition_kind` y `condition_resolved` leían la celda cada una por su lado, y el
    productor (`write_verif_sidecar.condition_cell`) no usaba ninguna de las dos. Ahora las tres
    salen de acá, así que la clase que el escritor antepone es la misma que el lector reconoce."""
    assert lb.condition_split("acota: SNR > 50") == ("acota", "SNR > 50")
    assert lb.condition_split("**contextualiza** — la muestra es de 12") == \
        ("contextualiza", "la muestra es de 12")
    assert lb.condition_split("acota→resuelta: fila en el régimen") == \
        ("acota", "resuelta: fila en el régimen")
    assert lb.condition_split("la muestra es de 12") == (None, "la muestra es de 12")
    assert lb.condition_split("") == (None, "")
    # paridad con los dos lectores que ahora derivan de ella
    for c in ("acota: x", "**contextualiza** — x", "acota→resuelta: y", "z", "", "—"):
        assert lb.condition_kind(c) == lb.condition_split(c)[0]


def test_condition_resolved_NO_se_vuelve_un_lector_tolerante():
    """#427 — la celda con la clase DUPLICADA (`acota: acota→resuelta: …`) se sigue leyendo como NO
    resuelta, a propósito: este repo no lleva capas de compatibilidad. La salida es el migrador
    (`--migrate-condition-prefix`), no un lector que adivine — un lector tolerante deja dos formas
    válidas para lo mismo y el defecto vuelve por la otra."""
    assert lb.condition_resolved("acota→resuelta: fila en el régimen") is True
    assert lb.condition_resolved("acota: acota→resuelta: fila en el régimen") is False
    assert lb.condition_resolved("acota: SNR > 50") is False
    assert lb.condition_resolved("acota→resueltamente: x") is False   # #276: entera, no prefijo
    # sin CLASE no hay resolución: `resuelta` suelta no dice qué se resolvió, y una celda que
    # empieza con la palabra no declara que su `acota` esté cerrada — no la declara `acota` siquiera
    assert lb.condition_resolved("resuelta: fila en el régimen") is False


def test_condition_resolution_lee_la_notacion_QUE_condition_resolved_DEFINE():
    """#427 — la notación vive en un solo lado. Parseada a mano en el llamador volvía con el token
    `resuelta:` pegado adelante, así que el chequeo de idempotencia comparaba contra otra cosa y
    rehusaba una re-corrida que era un no-op."""
    assert lb.condition_resolution("acota→resuelta: fila en el régimen · SNR > 50") == \
        "fila en el régimen"
    assert lb.condition_resolution("acota→resuelta: fila en el régimen") == "fila en el régimen"
    assert lb.condition_resolution("acota: SNR > 50") is None
    assert lb.condition_resolution("acota: acota→resuelta: x") is None, "duplicada: no es resuelta"


def test_576_resolution_split_lee_el_destino_del_vocabulario_cerrado():
    """#576 — `<dónde>` es `bloque` | `regimen`, con detalle opcional tras ` — `; lo demás (el
    texto libre heredado) vuelve entero como detalle con destino `None`, para que el llamador lo
    conserve. Token entero (#276) y normalizado (#283)."""
    assert lb.resolution_split("regimen") == ("regimen", "")
    assert lb.resolution_split("**Bloque** — en la prosa") == ("bloque", "en la prosa")
    assert lb.resolution_split("regimen — fila «X» — y más") == ("regimen", "fila «X» — y más")
    for destino in ("siguiente", "inventario", "huecos"):
        assert lb.resolution_split(f"{destino} — x") == (destino, "x")
    assert lb.resolution_split("bloques") == (None, "bloques")
    assert lb.resolution_split("ronda 6: la fila — x") == (None, "ronda 6: la fila — x")
    assert lb.resolution_split("") == (None, "")
    assert lb.resolution_split(lb.condition_resolution("acota→resuelta: regimen — f · SNR")) == \
        ("regimen", "f"), "se compone con el lector de la celda"


# ── #432 · la sección estampada termina en el próximo `## `, no en cualquier `#` ─────────────────

NOTA_SUB = """---
tags: [x]
---

## Síntesis

Prosa con cita [[2020aaaA...1..1A]].

## Verificación de citas (2026-01-01)

### Con condición `acota` (1)

- la #2, contra [[2020bbbB...2..2B]], acotada a SNR alto.
"""


def test_un_sub_encabezado_no_reactiva_los_bloques_dentro_de_una_seccion_estampada():
    """#432 — `split_blocks` reevaluaba la exclusión en CADA `#`, así que un `###` adentro de
    `## Verificación de citas` le apagaba la exclusión y sus ítems volvían como bloques citables:
    `pairs_of` emitía un par **desde adentro del bloque que lo juzga**, imposible de resolver.
    `cfg.solo_prosa` nunca tuvo el bug (saltea hasta el próximo `## `): dos implementaciones de la
    misma regla con semánticas distintas, la familia de #214."""
    textos = [b.text for b in lb.split_blocks(NOTA_SUB)]
    assert any("Prosa con cita" in t for t in textos)
    assert not any("2020bbbB" in t for t in textos), textos


def test_paridad_split_blocks_solo_prosa_sobre_la_seccion_estampada():
    """Regla de método nº 2: las dos mitades de la regla miran el mismo texto. Ningún `[[bibcode]]`
    que `solo_prosa` sacó del cuerpo puede volver como bloque citable — es el eje que importa,
    porque un bibcode en un bloque es un PAR que alguien va a tener que resolver."""
    import lib_config as cfg
    prosa = cfg.solo_prosa(NOTA_SUB)
    for b in lb.split_blocks(NOTA_SUB):
        for bib in cfg.LINK_RE.findall(b.text):
            assert bib in prosa, (bib, b)


def test_subsection_split_conserva_el_ADORNO_de_apertura_de_la_prosa():
    """⛔ #430, tercera vuelta — con el fix de v1.250.0 adentro, el escritor volvió a comerse el
    backtick de apertura de `ica-ruido.md:665`, dos veces en vivo: el mapa plano→original apunta al
    primer carácter NO adorno de la prosa (`(`), y el adorno que lo precede en el original quedaba
    fuera del corte. La prosa se conserva byte a byte, adorno incluido; la de cierre ya entraba."""
    linea = ("Inferencias declaradas — 3 marcas en el cuerpo: "
             "`(inferencia de [[2004ISPL...11..470D]], [[1998Hyvarinen]])`.")
    es, prosa = lb.subsection_split(linea, "Inferencias declaradas")
    assert es and prosa == "`(inferencia de [[2004ISPL...11..470D]], [[1998Hyvarinen]])`.", prosa
    # negrita de apertura, y el adorno de CIERRE de un token anterior no se arrastra
    es, prosa = lb.subsection_split("**Inferencias declaradas** — 1 marcas en el cuerpo: **ojo** con esto.",
                                    "Inferencias declaradas")
    assert es and prosa == "**ojo** con esto.", prosa
    es, prosa = lb.subsection_split("Omisiones en transcripciones: `nada`", "Omisiones en transcripciones")
    assert es and prosa == "`nada`", prosa



def test_450_el_veredicto_vigente_es_el_ULTIMO_eslabon_de_la_cadena():
    """⛔ #450 — el separador `→` tiene DOS significados: encadena rondas (#232/#274c) y anota la
    resolución. `resueltos` leía *cualquier cosa* tras el separador como resolución, así que
    `soportada→contradice` —una contradicción que la ronda 2 encontró y nadie resolvió— contaba
    como resuelta y apagaba el bloqueante de #91. Medido: 5 filas abiertas en 4 notas, dos de
    sesiones anteriores, con `lint --cierre` en rc 0 y la cabecera diciendo «0 contradicen»."""
    # el veredicto vigente
    assert lb.current_verdict("soportada→contradice") == "contradice"
    assert lb.current_verdict("no-soportada→corregida") == "no-soportada", "la anotación no es ronda"
    assert lb.current_verdict("no-soportada→corregida→no-soportada") == "no-soportada"
    assert lb.current_verdict("contradise") == "", "typo: no hay veredicto legible"
    # resueltos: la resolución va DESPUÉS del veredicto vigente
    assert lb.resueltos("soportada→contradice") is False
    assert lb.resueltos("soportada → contradice") is False, "el espaciado no cambia el veredicto"
    assert lb.resueltos("**soportada**→**contradice**") is False, "#168: el adorno tampoco"
    assert lb.resueltos("no-soportada→corregida") is True
    assert lb.resueltos("soportada→contradice→corregida (r9 con el publicado)") is True
    assert lb.resueltos("no-soportada→corregida→no-soportada") is False
    assert lb.resueltos("soportada") is True and lb.resueltos("contradice") is False
    assert lb.resueltos("no verificable por extracción") is True
    assert lb.resueltos("contradise") is False and lb.resueltos("") is False
    # la anotación es texto LIBRE: declara un estado que el vocabulario cerrado no tiene (#316)
    assert lb.resueltos("no-soportada→la fuente citada es un CONTRASTE, no el origen del dato") is True


def test_450_la_cabecera_particiona_por_el_veredicto_VIGENTE():
    """#450 — «3 contradicen (3 resueltas)» con una abierta es un mapa que atribuye mal (regla de
    método 4). La partición pasa al último eslabón; la cadena canónica de #232
    (`contradice→corregida`) NO se blanquea, porque su último eslabón sigue siendo `contradice`."""
    def _f(v):
        return lb.Row(n=1, claim="c", bibcode="2020A", verdict=v, evidence="e", anchor="a",
                      source_hash="pdf:1234567890", condition="—")
    c = lb.verif_counts([_f("soportada→contradice")])
    assert (c["soportadas"], c["contradicen"], c["contradicen_resueltas"]) == (0, 1, 0)
    assert lb.verif_summary([_f("soportada→contradice")]).startswith(
        "1 pares; 0 soportadas / 0 no-soportadas (0 resueltas) / 1 contradicen (0 resueltas)")
    # #232 intacto: la anotación no mueve el veredicto vigente
    c = lb.verif_counts([_f("contradice→corregida")])
    assert (c["contradicen"], c["contradicen_resueltas"], c["revertidas"]) == (1, 1, 0)
    # lo que la partición por el último eslabón dejaría de mostrar, se DECLARA
    c = lb.verif_counts([_f("contradice→soportada")])
    assert (c["soportadas"], c["contradicen"], c["revertidas"]) == (1, 0, 1)
    assert "1 revertidas en una ronda posterior" in lb.verif_summary([_f("contradice→soportada")])
    # y los cuatro siguen PARTICIONANDO (#263)
    filas = [_f(v) for v in ("soportada", "no-soportada→corregida", "soportada→contradice",
                             "no verificable por extracción", "contradice→soportada")]
    c = lb.verif_counts(filas)
    assert c["soportadas"] + c["no_soportadas"] + c["contradicen"] + c["no_verificables"] == c["pares"]


def test_450_el_re_anclaje_no_blanquea_una_contradiccion_de_la_RONDA_2():
    """#450 en el camino de #366: `chained_verdict` miraba `prev[0]`, así que un
    `soportada→contradice` re-anclado y limpio en la ronda siguiente volvía `soportada` pelada y la
    contradicción desaparecía del bloque — el blanqueo que #232 existe para impedir."""
    assert lb.chained_verdict("soportada→contradice", "soportada") == "soportada→contradice→corregida"
    assert lb.chained_verdict("contradice→corregida", "soportada") == "contradice→corregida"
    assert lb.chained_verdict("soportada", "soportada") == "soportada", "sin falla previa no anota"
    assert lb.chained_verdict("soportada→contradice", "contradice") == "contradice"


def test_451_la_celda_de_condicion_se_ENCADENA_y_rige_el_ultimo_eslabon():
    """⛔ #451 — hermana de `current_verdict` (#450) una columna más allá: una ronda posterior
    ANOTA, no pisa, y lo que rige es el ÚLTIMO eslabón. El separador es PROPIO (`⟂`) a propósito:
    acá el `→` ya separa la clase de su resolución, y darle un segundo significado dentro de la
    misma celda es justo el defecto que #450 cerró."""
    encadenada = "acota→resuelta: fila del régimen · SNR > 50 ⟂ acota: la fotometría nunca entró"
    assert lb.condition_links(encadenada) == ["acota→resuelta: fila del régimen · SNR > 50",
                                              "acota: la fotometría nunca entró"]
    assert lb.condition_links("acota: X") == ["acota: X"] and lb.condition_links("") == []
    assert lb.current_condition(encadenada) == "acota: la fotometría nunca entró"
    assert lb.current_condition("acota: X") == "acota: X" and lb.current_condition("") == ""
    assert lb.condition_kind(encadenada) == "acota", "la clase es la del eslabón VIGENTE"
    assert not lb.condition_resolved(encadenada), \
        "con una condición nueva sin resolver, la fila vuelve a contar como pendiente"
    assert lb.condition_resolved("acota→resuelta: fila del régimen · SNR > 50")


def test_451_condition_text_separa_la_condicion_de_su_resolucion():
    """#451 — lo que distingue una ronda que REPITE una condición de otra que trae una NUEVA. Por
    clase no se podía: cualquier `acota` sobre una `acota` resuelta contaba como duplicada, y así se
    perdieron 55 en una ronda de 425 pares."""
    assert lb.condition_text("acota: SNR > 50") == "SNR > 50"
    assert lb.condition_text("acota→resuelta: fila del régimen · SNR > 50") == "SNR > 50"
    assert lb.condition_text("acota→resuelta: fila del régimen") == "", \
        "resuelta sin cola: la condición original no quedó registrada"
    assert lb.condition_text("promedio de 4 proxies") == "promedio de 4 proxies", "sin clase"
    assert lb.condition_text("") == ""


def test_451_condition_same_compara_NORMALIZADO_y_tambien_la_clase():
    """#451 — cuarta regla de método: todo chequeo que mire texto de una nota normaliza el markdown
    primero (#168/#276/#283). Y la clase entra en la comparación: `acota: X` y `contextualiza: X` no
    son el mismo hallazgo."""
    assert lb.condition_same("acota→resuelta: fila · sólo con SNR > 50", "**acota** — sólo con SNR > 50")
    assert lb.condition_same("acota:  SNR  > 50", "acota: SNR > 50"), "el espaciado no es otra condición"
    assert not lb.condition_same("acota: SNR > 50", "acota: SNR > 30")
    assert not lb.condition_same("acota: SNR > 50", "contextualiza: SNR > 50"), "la clase cuenta"


def test_451_replace_current_condition_conserva_la_historia():
    """#451 — resolver una condición encadenada reescribe el ÚLTIMO eslabón; escribir la celda
    entera tiraría la resolución de la ronda anterior, que es una decisión firmada (#427)."""
    assert lb.replace_current_condition("acota→resuelta: x · A ⟂ acota: B",
                                        "acota→resuelta: y · B") == \
        "acota→resuelta: x · A ⟂ acota→resuelta: y · B"
    assert lb.replace_current_condition("acota: B", "acota→resuelta: y · B") == \
        "acota→resuelta: y · B"
    assert lb.replace_current_condition("", "acota: B") == "acota: B"


def test_510_una_ronda_SIN_condicion_sobre_una_cadena_quita_el_eslabon_no_escribe_raya():
    """#510 — `… ⟂ —` publicaba un eslabón vacío que el lint leía como condición sin clasificar
    sobre una fila resuelta (6 de 6 de la categoría #221 en una instancia)."""
    cadena = "acota→resuelta: x · A ⟂ acota: B"
    for vacio in ("—", "", "-", "–", "  "):
        assert lb.replace_current_condition(cadena, vacio) == "acota→resuelta: x · A", vacio
    assert lb.replace_current_condition("acota: B", "—") == "—", "sin cadena: igual que una fila nueva"
    assert lb.replace_current_condition("", "—") == "—"


def test_528_warn_anchor_es_el_BLOQUE_de_split_blocks_no_el_parrafo():
    """#528 — `warn_anchor` caminaba el párrafo, y una lista sin líneas en blanco es UN párrafo:
    la firma de un ítem eximía a todos y editar cualquiera vencía las de todos. Ahora el ancla es
    el bloque de `split_blocks`, el mismo que produce los pares y los hits."""
    lista = ["## Huecos", "- primer hueco [[2020A&A...1A]],", "  que sigue en otra línea.",
             "- segundo hueco [[2021A&A...2B]]."]
    a1, a1_cont, a2 = (lb.warn_anchor(lista, i) for i in (1, 2, 3))
    assert a1 == a1_cont != a2                     # la continuación es del ítem 1; el 2 es otro
    # el ancla vieja (la que migra `--migrate-warn-anchor`) era la de la lista ENTERA
    assert lb.paragraph_anchor(lista, 1) == lb.paragraph_anchor(lista, 3) == lb.sha10(
        lb.normalize_ws(" ".join(lista[1:])))
    editada = lista[:3] + ["- segundo hueco, reescrito [[2021A&A...2B]]."]
    assert lb.warn_anchor(editada, 1) == a1        # editar el ítem 2 no vence la firma del 1
    assert lb.warn_anchor(editada, 3) != a2
    # un párrafo conserva el ancla de antes (#502): no hay firmas que migrar ahí
    parrafo = ["Una línea", "  y su continuación."]
    assert lb.warn_anchor(parrafo, 1) == lb.sha10(lb.normalize_ws("Una línea y su continuación."))
    # fuera de lo que `split_blocks` lee (sección estampada) sigue el párrafo
    estampada = ["## Papers", "texto estampado", "sigue"]
    assert lb.warn_anchor(estampada, 2) == lb.sha10("texto estampado sigue")


def test_554_cambiar_el_objeto_el_autor_o_un_numero_manda_a_re_verificar():
    """#554 — «39 líneas… contra el índice S» corregida a «… en espectros de ε Eri» conservaba
    0,938 del extracto: `reverify_subset` proponía llevar el `soportada` viejo a una afirmación
    falsa. Cobertura de texto no mide DE QUÉ habla la afirmación."""
    viejo = "Las 39 líneas con |τ| ≥ 0,5 se correlacionan contra el índice S"
    assert lb.claim_objects_changed(viejo, viejo + " de ε Eri [[x]].")
    assert lb.claim_objects_changed("coincide con la efeméride de α Cen B b",
                                    "coincide con la efeméride del candidato de Demory et al. 2015")
    assert lb.claim_objects_changed("el período es 4,3 días", "el período es 4,8 días")
    assert lb.claim_objects_changed("en GJ 581 d", "en la señal de 67 d"), "sacar un objeto también"
    # reformular sin tocar objetos ni números, o un extracto TRUNCADO a mitad de número: se lleva
    assert not lb.claim_objects_changed(viejo, viejo.replace("se correlacionan", "correlacionan"))
    assert not lb.claim_objects_changed("baja de 70,2 a 4,8 m/s al corr…",
                                        "baja de 70,2 a 4,8 m/s al corregir esa correlación [[x]].")
    par = lb.pairs_of("## X\n\nLas 39 líneas se miden en ε Eri [[2018AJ....156..180W]].\n")[0]
    fila = lb.Row(n="1", claim="Las 39 líneas se miden en α Cen B", bibcode=par.bibcode,
                  verdict="soportada", evidence="e", anchor="zzzzzzzzzz",
                  source_hash="pdf:" + "b" * 10)
    assert lb.carry_needs_reverify(par, fila), "soportada, pero de otro objeto: no se lleva"


def test_573_una_cola_agregada_despues_de_la_ventana_manda_a_re_verificar():
    """#573 — la corrección agregó «las tablas llegan a 1,51 y 0,92 m/s» DESPUÉS de la ventana del
    extracto truncado: la fila «soportada» se re-ancló sobre números que nadie verificó."""
    extracto = "El límite no está cuantificado; lo más…"
    bloque = ("El límite no está cuantificado; lo más cercano es el RMS de 1,04 m/s "
              "(Table 3, p. 15, §4.1, ec. (2.5)); las tablas llegan a 1,51 m/s [[x]].")
    evidencia = "Table 3, Test set: 1.04 ± 0.03 (p. 15)"
    assert lb.claim_objects_changed(extracto, bloque, evidencia)
    # lo que la fila vio (evidencia) y los localizadores no cuentan
    assert not lb.claim_objects_changed(extracto, bloque.replace("1,51", "1,04"), evidencia)


def test_606_localizador_vs_dato_UNA_definicion_y_ante_la_duda_dato():
    """#606 — AUD-592: «por ejemplo 0,3» y un «(0,3)» suelto en la cola se tomaban por localizador y
    el valor nuevo se re-anclaba como `soportada` sin juez. AUD-564: en la ventana el filtro no se
    aplicaba, así que agregar «(p. 5)» a un extracto entero mandaba a re-verificar."""
    extracto = "El límite no está cuantificado; lo más…"
    base = "El límite no está cuantificado; lo más cercano es el RMS de 1,04 m/s"
    evidencia = "Table 3, Test set: 1.04 ± 0.03 (p. 15)"
    assert lb.claim_objects_changed(extracto, base + ", por ejemplo 0,3 m/s [[x]].", evidencia)
    assert lb.claim_objects_changed(extracto, base + ", for example 0.3 m/s [[x]].", evidencia)
    assert lb.claim_objects_changed(extracto, base + " (0,3) [[x]].", evidencia)
    assert lb.claim_objects_changed(extracto, base + " (0.3) [[x]].", evidencia)
    # el localizador estructural sigue sin contar en la cola
    assert not lb.claim_objects_changed(extracto, base + " (Tabla 2.1, ec. (2.5)) [[x]].", evidencia)
    # AUD-564 — extracto ENTERO (sin `…`): un localizador agregado en la ventana no es dato
    entero = "El período es 4,3 días"
    assert not lb.claim_objects_changed(entero, entero + " (p. 5) [[x]].")
    assert not lb.claim_objects_changed(entero, entero + " (Tabla 2) [[x]].")
    # …pero un número nuevo sí, y cambiar un localizador que el extracto llevaba también (dato)
    assert lb.claim_objects_changed(entero, entero + " y 5,1 días [[x]].")
    assert lb.claim_objects_changed(entero + " (p. 5)", entero + " (p. 6) [[x]].")
    # un año en la ventana es dato (la época de una observación), no localizador
    assert lb.claim_objects_changed("Observado en 2015", "Observado en 2019 [[x]].")


def test_564_locator_kinds_lee_la_pagina_de_actas_con_guion():
    """#564 — la celda `Evidencia` con `(p. V-61)` (actas ISCAS'99) contaba como SIN localizador."""
    assert lb.locator_kinds("(p. V-61)") == {"pdf"}
    assert lb.locator_kinds("(pp. V-61–V-64)") == {"pdf"}
    assert lb.locator_kinds("p. 5-16") == {"pdf"}
    assert lb.locator_kinds("sin nada") == set()


@pytest.mark.parametrize("libre, corte", [
    ("", ""),                                              # ausente: lo reporta #232
    ("ninguna", ""),                                       # una palabra: el skill la permite
    ("⚠ triage de la corrida pendiente", ""),              # pendiente visible, no frase a medias
    ("cada una nombra sus premisas.", ""),
    ("resuelta ([[2020A]], p. 4)", ""),
    ("ver `--resolver`", ""),
    ("[[1996A&AS..119..373B]], [[2010ApJ...722..937D]],", "[[1996A&AS..119..373B]], [[2010ApJ...722..937D]],"),
    ("Las `acota`, una por una:", "Las `acota`, una por una:"),
    ("la comparación", "la comparación"),
    ("no. Los verificadores reportaron omisiones", "no. Los verificadores reportaron omisiones"),
])
def test_577_subsection_cut_mira_el_CIERRE_de_la_prosa(libre, corte):
    """#577 — la forma de un párrafo cortado: termina en `,` `;` `:` o en una palabra pelada."""
    assert lb.subsection_cut(libre) == corte


def test_577_subsection_free_text_lee_el_PARRAFO_no_la_linea():
    """#577 — el triage es prosa con hard-wrap; leído por línea quedaba la primera y nada más."""
    sec = ("## Verificación de citas (2026-03-01)\n\n"
           "Inferencias declaradas — 2 marcas en el cuerpo: la comparación\n"
           "HARPS-TERRA↔MVALD; y la\nlectura final.\n\n"
           "Omisiones en transcripciones:\nninguna.\n"
           "Condiciones perdidas — 0 con condición: 0 `acota` (0 resueltas) / 0 `contextualiza` / "
           "0 sin clasificar: ninguna.\n")
    assert lb.subsection_free_text(sec, "Inferencias declaradas") == \
        "la comparación\nHARPS-TERRA↔MVALD; y la\nlectura final."
    # el texto que arranca en la línea siguiente, y el corte en la sub-sección siguiente sin blanco
    assert lb.subsection_free_text(sec, "Omisiones en transcripciones") == "ninguna."
    assert lb.subsection_free_text(sec, "Condiciones perdidas") == "ninguna."
    assert lb.subsection_free_text("## Verificación de citas\n", "Condiciones perdidas") is None


def test_635_los_pares_de_la_VISTA_de_un_paper_suman_el_bibcode_propio():
    # @inv INV-170
    """#635 — la `## Vista` de una nota de paper es lo que `verify-citations` contrasta, y ahí el
    paper citado es la NOTA, no un `[[bibcode]]`: sin el bibcode propio daba 0 pares. Se SUMA
    (`cfg.with_own_bibcode`, #373/#394), nunca reemplaza, y sólo dentro de la vista."""
    texto = ("---\ntags: [paper]\nbibcode: 2019Own\n---\n\n# p\n\n## Notas\n\nprosa sin cita.\n\n"
             "## Vista — ica\n\n| Qué | Valor |\n|---|---|\n| P | 34 d |\n\n"
             "### Lente — x\n\n- se construye sobre [[2020X]]\n")
    por_bloque = {}
    for p in lb.pairs_of(texto, own="2019Own"):
        por_bloque.setdefault(p.block.text, set()).add(p.bibcode)
    assert por_bloque == {"| P | 34 d |": {"2019Own"},
                          "- se construye sobre [[2020X]]": {"2020X", "2019Own"}}
    # sin bibcode propio (ficha, concepto) nada cambia
    assert {p.bibcode for p in lb.pairs_of(texto)} == {"2020X"}


def test_640_lo_que_la_VISTA_estampa_y_no_afirma_no_es_un_par():
    # @inv INV-170
    """#640 — los rótulos (`**Ejes:**`, las `SALVEDAD_MARCAS`) y el eje vacío (`_(sin datos)_`,
    #270) no afirman nada que una cita respalde; los jueces los juzgaban distinto y bloqueaban."""
    import lib_config as cfg
    import lib_quotes
    texto = ("---\ntags: [paper]\nbibcode: 2019Own\n---\n\n# p\n\n## Vista — ica\n\n**Ejes:**\n\n"
             f"- **ml:** {cfg.SIN_DATOS}\n\n- **gp:** usa un kernel QP\n\n"
             f"{lib_quotes.SALVEDAD_MARCAS[0]}\n\n- el PDF tiene 12 páginas\n\n"
             f"{lib_quotes.SALVEDAD_MARCAS[1]}\n\n**Nota:** P = 34 d\n")
    assert {p.block.text for p in lb.pairs_of(texto, own="2019Own")} == {
        "- **gp:** usa un kernel QP", "- el PDF tiene 12 páginas", "**Nota:** P = 34 d"}


def test_641_lo_que_predica_sobre_la_NOTA_no_es_un_par():
    # @inv INV-170
    """#641 — la línea de estado (#398) y la salvedad ESTRUCTURADA (`⚙ verificada` o no evaluable,
    #213/D-43) hablan del artefacto: el PDF no las respalda y #91 bloqueaba sin salida. La salvedad
    en PROSA sigue siendo par (puede ser un hallazgo sobre la fuente), y la marca fuera del bloque
    de salvedades no exime nada."""
    import lib_config as cfg
    import lib_quotes
    m0, m1 = lib_quotes.SALVEDAD_MARCAS
    for estado in ("_No leído desde `ica` (2026-08-30): leído bajo [[ica-ruido]]._",
                   "_Reclamado por `ica`; sin leer desde este sujeto._"):
        texto = ("---\ntags: [paper]\nbibcode: 2019Own\n---\n\n# p\n\n"
                 f"## Vista — ica\n\n{estado}\n\n## Vista — ica-ruido\n\n"
                 "**Aporte:** ⚙ verificada no es salvedad acá\n\n"
                 f"{m0}\n\n- ⚙ verificada: el `.txt` NO contiene `σ`\n\n"
                 f"{m1}\n\n- las conclusiones afirman de más\n  que el cuerpo\n"
                 f"- el PDF {cfg.NO_EVALUABLE_MARCA} no hay PDF en disco)\n\n"
                 "**Hueco:** no mide el SNR\n")
        assert {p.block.text for p in lb.pairs_of(texto, own="2019Own")} == {
            "**Aporte:** ⚙ verificada no es salvedad acá",
            "- las conclusiones afirman de más que el cuerpo",
            "**Hueco:** no mide el SNR"}
