"""#197 — el aplicador de correcciones del fan-out de `verify-citations`.

Los dos modos de falla que motivan el script están **medidos** sobre una corrida real de 75
correcciones (concepto `ica`, 2026-08-27), y los dos corrompen la nota en silencio:

1. **Colisión** — un ítem de `## Huecos` que cita varias fuentes le toca a *cada* corrector de esas
   fuentes, así que llegan 2 o 3 fixes con el MISMO `viejo`. Aplicados en cadena, el segundo se
   ancla sobre el texto que dejó el primero y el ítem queda con un fragmento del anterior colgando.
2. **Bloque multilínea** — el `viejo` sale del texto **normalizado** de `lib_blocks` (líneas unidas
   con espacio) y en el archivo el bloque vive envuelto: `replace` da 0 ocurrencias. 14 de 75.
"""
import json

import pytest

import apply_fixes as af
import lib_blocks as lb


def _note(tmp_path, body):
    p = tmp_path / "nota.md"
    p.write_text(body, encoding="utf-8")
    return p


def _fixes(tmp_path, *items):
    d = tmp_path / "fix"
    d.mkdir(exist_ok=True)
    for i, (bib, fixes) in enumerate(items):
        (d / f"{i}_{bib}.json").write_text(
            json.dumps({"bibcode": bib, "fixes": fixes}, ensure_ascii=False), encoding="utf-8")
    return d


def test_fila_de_tabla_se_reemplaza_exacta(tmp_path):
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n| a | b |\n|---|---|\n| viejo | x |\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "| viejo | x |", "nuevo": "| nuevo | x |"}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 1 and not r.failed
    assert "| nuevo | x |" in nota.read_text(encoding="utf-8")


def test_dos_filas_identicas_rehusan_nombrando_el_duplicado_no_un_fragmento(tmp_path):
    """#547 — dos filas idénticas comparten ancla y rehusar está bien; el mensaje culpaba a un
    «fragmento sub-línea» cuando son dos bloques enteros. Ahora dice cuántas y dónde."""
    fila = "| | [[2021AJ....161..230B]] | sin pico | r |"
    nota = _note(tmp_path, f"# T\n\n| a | b | c | d |\n|---|---|---|---|\n{fila}\n| x | y | z | w |\n{fila}\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": fila, "nuevo": "| | [[2021AJ....161..230B]] | otro | r |"}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 0 and len(r.failed) == 1
    motivo = r.failed[0][2]
    assert "2 veces idéntico" in motivo and "L5, L7" in motivo and "sub-línea" not in motivo


def test_bloque_multilinea_se_localiza_por_su_forma_normalizada(tmp_path):
    """El `viejo` es una línea; en el archivo el bloque son tres. `replace` da 0 (14 de 75 medidos)."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n- **Hueco.** Una frase larga\n  que sigue en otra línea\n  y termina acá.\n")
    viejo = "- **Hueco.** Una frase larga que sigue en otra línea y termina acá."
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": viejo, "nuevo": "- **Hueco.** Corregido, con su cita."}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 1 and not r.failed
    assert "Corregido, con su cita." in nota.read_text(encoding="utf-8")
    assert "que sigue en otra línea" not in nota.read_text(encoding="utf-8")


def test_dos_fixes_sobre_el_mismo_bloque_NO_se_aplican(tmp_path):
    """La colisión medida: sin esta guarda el segundo pisa al primero y deja el ítem corrupto."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n- **Sigma.** Lo dicen [[A]] y [[B]].\n")
    viejo = "- **Sigma.** Lo dicen [[A]] y [[B]]."
    fix = _fixes(tmp_path,
                 ("A", [{"n": 1, "viejo": viejo, "nuevo": "- **Sigma.** Versión de A."}]),
                 ("B", [{"n": 2, "viejo": viejo, "nuevo": "- **Sigma.** Versión de B."}]))
    r = af.apply(nota, fix, write=True)
    assert r.collisions, "la colisión tiene que reportarse"
    assert r.applied == 0
    assert nota.read_text(encoding="utf-8") == "# T\n\n- **Sigma.** Lo dicen [[A]] y [[B]].\n", \
        "no se escribe NADA mientras haya una colisión sin fusionar"
    # ⚠ Sin esta aserción el test pasa aunque se saque la guarda (visto): sin ella el primer fix
    # aplica, el segundo ya no encuentra su `viejo` y cae en `failed`, que también aborta la
    # escritura. Lo que distingue a la guarda es que la colisión se detecta ANTES de tocar nada,
    # así que no puede haber ningún fallo — el aplicador ni lo intentó.
    assert not r.failed, "la colisión se detecta antes de intentar aplicar, no como efecto de fallar"


def test_la_fusion_explicita_gana_y_saltea_los_originales(tmp_path):
    """Fusionar dos correcciones es juicio, no mecánica: se declara aparte y el script la respeta."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n- **Sigma.** Lo dicen [[A]] y [[B]].\n")
    viejo = "- **Sigma.** Lo dicen [[A]] y [[B]]."
    fix = _fixes(tmp_path,
                 ("A", [{"n": 1, "viejo": viejo, "nuevo": "- **Sigma.** Versión de A."}]),
                 ("B", [{"n": 2, "viejo": viejo, "nuevo": "- **Sigma.** Versión de B."}]),
                 (af.MERGED, [{"n": 9, "viejo": viejo, "nuevo": "- **Sigma.** A y B fusionados."}]))
    r = af.apply(nota, fix, write=True)
    assert not r.collisions and r.applied == 1
    assert "A y B fusionados." in nota.read_text(encoding="utf-8")


def test_un_viejo_que_no_aparece_no_escribe_nada(tmp_path):
    """Un reemplazo que adivina es peor que uno que falla."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\ntexto vigente\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "texto que no está", "nuevo": "x"}]))
    r = af.apply(nota, fix, write=True)
    assert r.failed and r.applied == 0
    assert nota.read_text(encoding="utf-8") == "# T\n\ntexto vigente\n"


def test_si_UN_fix_falla_no_se_escribe_NINGUNO(tmp_path):
    """Todo o nada. Es la mitad que faltaba: con un solo fix fallando no hay nada que perder, así
    que ese caso no distingue si la escritura se aborta o no (mutación sobreviviente, vista). Acá
    uno aplica y otro falla: si el aborto no existe, la nota queda a medio corregir."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n| bueno |\n\notro texto\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "| bueno |", "nuevo": "| corregido |"},
                                  {"n": 2, "viejo": "texto que no está", "nuevo": "x"}]))
    r = af.apply(nota, fix, write=True)
    assert r.failed and r.applied == 0
    assert "| bueno |" in nota.read_text(encoding="utf-8"), \
        "la nota quedó a medio corregir: el fix que sí aplicaba se escribió igual"


def test_un_viejo_ambiguo_no_se_aplica(tmp_path):
    """Dos ocurrencias: elegir una es adivinar."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\nrepetido\n\nrepetido\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "repetido", "nuevo": "x"}]))
    r = af.apply(nota, fix, write=True)
    assert r.failed and r.applied == 0


def test_dry_run_no_toca_el_archivo(tmp_path):
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n| viejo |\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "| viejo |", "nuevo": "| nuevo |"}]))
    r = af.apply(nota, fix, write=False)
    assert r.applied == 1
    assert "viejo" in nota.read_text(encoding="utf-8")


def test_el_item_reescrito_conserva_su_sangria(tmp_path):
    """Un ítem re-envuelto sigue siendo ese ítem: sin la sangría, la lista se rompe."""
    #  @inv INV-137
    largo = "corregido " * 40
    nota = _note(tmp_path, "# T\n\n- **X.** una\n  dos\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "- **X.** una dos", "nuevo": f"- **X.** {largo}"}]))
    af.apply(nota, fix, write=True)
    lineas = [l for l in nota.read_text(encoding="utf-8").split("\n") if l.strip()][1:]
    assert lineas[0].startswith("- **X.**")
    assert all(l.startswith("  ") for l in lineas[1:]), "las continuaciones van sangradas"


def test_los_rechazados_del_corrector_se_reportan(tmp_path):
    """Un corrector que abrió la fuente y encontró el reporte equivocado NO corrige: lo declara."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\ntexto\n")
    d = tmp_path / "fix"; d.mkdir()
    (d / "A.json").write_text(json.dumps(
        {"bibcode": "A", "fixes": [], "rechazados": [{"n": 3, "motivo": "el paper no dice eso"}]}),
        encoding="utf-8")
    r = af.apply(nota, d, write=True)
    assert r.rejected == [("A", 3, "el paper no dice eso")]


def test_cli_dry_run_por_default_y_write_explicito(tmp_path, capsys, monkeypatch):
    """El CLI: sin `--write` no toca el archivo. El default deliberado es el que no escribe."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n| viejo |\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "| viejo |", "nuevo": "| nuevo |"}]))
    assert af.main([str(nota), str(fix)]) == 0
    assert "| viejo |" in nota.read_text(encoding="utf-8")
    assert "dry-run" in capsys.readouterr().out

    assert af.main([str(nota), str(fix), "--write"]) == 0
    assert "| nuevo |" in nota.read_text(encoding="utf-8")


def test_cli_devuelve_1_y_nombra_la_colision(tmp_path, capsys):
    """El rc no puede ser 0 con una colisión sin fusionar: es lo que frena la operación."""
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\n- **S.** [[A]] y [[B]].\n")
    viejo = "- **S.** [[A]] y [[B]]."
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": viejo, "nuevo": "- **S.** de A."}]),
                 ("B", [{"n": 2, "viejo": viejo, "nuevo": "- **S.** de B."}]))
    assert af.main([str(nota), str(fix), "--write"]) == 1
    assert af.MERGED in capsys.readouterr().out
    assert nota.read_text(encoding="utf-8") == "# T\n\n- **S.** [[A]] y [[B]].\n"


def test_cli_devuelve_1_cuando_un_viejo_no_resuelve(tmp_path, capsys):
    #  @inv INV-137
    nota = _note(tmp_path, "# T\n\ntexto\n")
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": "no está", "nuevo": "x"}]))
    assert af.main([str(nota), str(fix), "--write"]) == 1
    assert "NO se escribió nada" in capsys.readouterr().out


# ── AUD-141: los dos bloques que el aplicador rompía o no encontraba ─────────

def test_una_fila_de_tabla_no_se_envuelve(tmp_path):
    """AUD-141 — envolver una fila a 100 columnas la parte en varias líneas y la tabla deja de ser
    una tabla.

    Importa especialmente en `## Verificación de citas`, cuyas filas llevan **las anclas**: el paso
    que existe para mantener honesta esa tabla la habría destruido. Una fila aplica como UNA línea,
    por larga que sea."""
    fila = ("| 3 | Una afirmación vieja | [[2020A]] | soportada | «cita» | abc1234567 | "
            "pdf:def4567890 | bajo SNR alto |")
    nota = _note(tmp_path, f"# t\n\n| # | Afirmación |\n|---|---|\n{fila}\n")
    nueva = fila.replace("Una afirmación vieja", "Una afirmación corregida y bastante más larga "
                                                 "que la anterior, para pasar de 100 columnas")
    # el `viejo` llega NORMALIZADO (así lo entrega `lib_blocks`), no idéntico byte a byte
    d = _fixes(tmp_path, ("2020A", [{"n": 3, "viejo": " ".join(fila.split()) + "  ", "nuevo": nueva}]))
    res = af.apply(nota, d, write=True)
    assert res.failed == [] and res.applied == 1
    filas = [l for l in nota.read_text(encoding="utf-8").split("\n") if l.startswith("| 3 |")]
    assert len(filas) == 1, "la fila se partió: la tabla quedó rota"
    # ⚠ #202 — hasta 1.87.0 esto miraba sólo `"corregida" in filas[0]` y `endswith("|")`, y la fila
    # PARTIDA los cumple los dos: la primera mitad arranca con `| 3 |` y termina en `|`, y la
    # continuación no arranca con `| 3 |`, así que ni siquiera entra en `filas`. El test sobrevivía
    # a mutar la guarda que dice proteger. Lo que lo distingue es exigir la fila ENTERA.
    assert filas[0] == nueva, "la fila no quedó completa en una sola línea"


def test_un_blockquote_se_localiza_y_conserva_sus_marcas(tmp_path):
    """AUD-141 — `lib_blocks` le entrega al corrector el bloque SIN los `>`, así que el `viejo` que
    devuelve tampoco los tiene y el matcher, que comparaba las líneas crudas, no lo encontraba
    nunca. Como un solo `failed` aborta la corrida entera, UNA cita en blockquote bloqueaba las
    setenta y cinco correcciones."""
    nota = _note(tmp_path, "# t\n\n> El disco interno muestra un exceso\n> en 24 micrones [[2020A]].\n")
    d = _fixes(tmp_path, ("2020A", [{"n": 1,
                                     "viejo": "El disco interno muestra un exceso en 24 micrones [[2020A]].",
                                     "nuevo": "El disco interno muestra un exceso en 70 micrones [[2020A]]."}]))
    res = af.apply(nota, d, write=True)
    assert res.failed == [] and res.applied == 1
    texto = nota.read_text(encoding="utf-8")
    assert "70 micrones" in texto
    assert all(l.startswith(">") for l in texto.split("\n")
               if l.strip() and not l.startswith("#")), "se perdieron las marcas del blockquote"


def test_la_escritura_pasa_por_el_writer_atomico(tmp_path, monkeypatch):
    """AUD-140 / INV-90 — `note.write_text` escribía en `vault/` esquivando el único writer del
    repo: sin tmp+rename un corte deja la nota a medias, y la fixture `sin_tocar_la_boveda_real`
    —que intercepta a `lib_config`— no lo veía pasar."""
    nota = _note(tmp_path, "# t\n\nviejo [[2020A]].\n")
    d = _fixes(tmp_path, ("2020A", [{"n": 1, "viejo": "viejo [[2020A]].",
                                     "nuevo": "nuevo [[2020A]]."}]))
    visto = []
    real = af.cfg.write_text_atomic
    monkeypatch.setattr(af.cfg, "write_text_atomic",
                        lambda p, t, **k: visto.append(p) or real(p, t, **k))
    af.apply(nota, d, write=True)
    assert visto == [nota], "la escritura no pasó por `lib_config.write_text_atomic`"
    assert "nuevo" in nota.read_text(encoding="utf-8")


def _nota222(tmp_path, cuerpo: str):
    n = tmp_path / "nota.md"
    n.write_text("---\ntags: [concept]\n---\n\n# nota\n\n" + cuerpo, encoding="utf-8")
    return n


def _fixes222(tmp_path, *entradas):
    d = tmp_path / "fx"
    d.mkdir(exist_ok=True)
    (d / "2020aaaa.json").write_text(json.dumps({
        "bibcode": "2020aaaa", "fixes": [{"n": i, "viejo": v, "nuevo": nu}
                                         for i, (v, nu) in enumerate(entradas, 1)]}),
        encoding="utf-8")
    return d


def test_un_viejo_que_abarca_DOS_items_se_rehusa(tmp_path):
    """#222 — `find_block` llamaba bloque a «corrida de líneas no vacías» y `lib_blocks` parte una
    lista en un bloque POR ÍTEM. Un `viejo` que abarca dos ítems resolvía igual y `rewrap` los
    reescribía como UN párrafo: medido, los pares de una nota real cayeron de 96 a 89 —siete
    afirmaciones citadas dejaron de existir como par verificable— sin que nada avisara."""
    nota = _nota222(tmp_path, "- primero, dice algo ([[2020aaaa]])\n- segundo, dice otra ([[2020aaaa]])\n")
    d = _fixes222(tmp_path, ("- primero, dice algo ([[2020aaaa]]) - segundo, dice otra ([[2020aaaa]])",
                          "- fundido en uno ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 0 and res.failed, res
    assert "abarca 2 bloques" in res.failed[0][2], res.failed
    assert "- segundo" in nota.read_text(encoding="utf-8"), "no se escribió nada"


def test_la_fila_exacta_y_el_bloque_no_se_pisan_en_cadena(tmp_path):
    """#222 — el paso 1 mutaba `lines` y el paso 2 corría `find_block` sobre el texto YA mutado, así
    que un bloque que contenía una línea tocada por el paso 1 dejaba de localizar y abortaba todo.
    Hoy se localiza TODO contra el texto original y el solape se declara."""
    nota = _nota222(tmp_path, "| a | b ([[2020aaaa]]) |\n\notro párrafo con cita ([[2020aaaa]])\n")
    d = _fixes222(tmp_path, ("| a | b ([[2020aaaa]]) |", "| a | B ([[2020aaaa]]) |"),
               ("otro párrafo con cita ([[2020aaaa]])", "otro párrafo corregido ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 2 and not res.failed, res
    txt = nota.read_text(encoding="utf-8")
    assert "| a | B ([[2020aaaa]]) |" in txt and "párrafo corregido" in txt


def test_dos_fixes_sobre_las_mismas_lineas_se_rehusan(tmp_path):
    """#222 — la colisión vista desde el otro lado: los `viejo` DIFIEREN (así que el chequeo por
    clave no la ve) y las LÍNEAS se pisan. Aplicarlos en cadena haría que el segundo anclara en lo
    que dejó el primero. Los dos resuelven: lo que se rehúsa es el solape, no una localización
    fallida — ése era el motivo equivocado por el que este test pasaba antes (#202)."""
    nota = _nota222(tmp_path, "un párrafo largo con cita ([[2020aaaa]])\ny su continuación ([[2020aaaa]])\n")
    d = _fixes222(tmp_path,
                  ("un párrafo largo con cita ([[2020aaaa]]) y su continuación ([[2020aaaa]])",
                   "todo el párrafo corregido ([[2020aaaa]])"),
                  ("y su continuación ([[2020aaaa]])", "sólo la segunda línea ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 0 and res.failed, res
    assert "se solapa" in res.failed[0][2], res.failed
    assert "y su continuación" in nota.read_text(encoding="utf-8")


def test_si_los_pares_bajan_no_se_escribe(tmp_path):
    """#222 — la red decisiva, y la única que habría cazado los siete pares perdidos sin contarlos a
    mano: una corrección NO puede hacer desaparecer una afirmación citada. Mismo principio que el
    ancla — lo que la nota afirma tiene que seguir siendo contable."""
    nota = _nota222(tmp_path, "un párrafo con dos citas ([[2020aaaa]], [[2021bbbb]])\n")
    d = _fixes222(tmp_path, ("un párrafo con dos citas ([[2020aaaa]], [[2021bbbb]])",
                          "un párrafo con una sola ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 0, res
    assert res.pairs_before == 2 and res.pairs_after == 1, res
    assert "2021bbbb" in nota.read_text(encoding="utf-8"), "no se escribió nada"


def test_622_la_CLI_con_un_fix_que_falla_no_publica_un_conteo_de_pares_inexistente(tmp_path, capsys):
    """#622 — con un fallo no se escribe nada, y la salida decía «pares: 2 → 1» (o «59 → 0» con el
    fix que no localiza su bloque): el conteo de un texto que no existe."""
    nota = _nota222(tmp_path, "un párrafo con dos citas ([[2020aaaa]], [[2021bbbb]])\n")
    d = _fixes222(tmp_path, ("un párrafo con dos citas ([[2020aaaa]], [[2021bbbb]])",
                          "un párrafo con una sola ([[2020aaaa]])"))
    assert af.main([str(nota), str(d), "--write"]) == 1
    out = capsys.readouterr().out
    assert "pares: 2 (sin escribir)" in out and "→" not in out.split("pares:")[1].split("\n")[0]


def test_dos_fixes_disjuntos_en_orden_INVERSO_no_se_solapan(tmp_path):
    """#222 — el detector de solape es `i1 < j2 and i2 < j1`, y hacen falta las DOS cláusulas: con
    los fixes en orden de archivo sólo se ejercita la segunda. Acá el primer fix del JSON está
    DESPUÉS en el archivo, así que es la primera cláusula la que impide el falso positivo."""
    nota = _nota222(tmp_path, "primer párrafo con cita ([[2020aaaa]])\n\n"
                              "segundo párrafo con cita ([[2020aaaa]])\n")
    d = _fixes222(tmp_path, ("segundo párrafo con cita ([[2020aaaa]])", "segundo ok ([[2020aaaa]])"),
                  ("primer párrafo con cita ([[2020aaaa]])", "primero ok ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 2 and not res.failed, res


def test_el_viejo_no_puede_cruzar_una_linea_en_blanco(tmp_path):
    """`block_hits` corta en la línea vacía, y eso es lo que impide que un `viejo` mal armado una
    dos párrafos distintos en uno. Sin ese corte, el matcher los concatena y `rewrap` los funde —
    el mismo daño que #222 mide para los ítems de lista, un separador más arriba."""
    nota = _nota222(tmp_path, "primer párrafo ([[2020aaaa]])\n\nsegundo párrafo ([[2020aaaa]])\n")
    d = _fixes222(tmp_path, ("primer párrafo ([[2020aaaa]]) segundo párrafo ([[2020aaaa]])",
                             "fundido ([[2020aaaa]])"))
    res = af.apply(nota, d, write=True)
    assert res.applied == 0 and res.failed, res
    # ⚠ #202 — el motivo importa: sin el corte, el matcher SÍ resuelve (colapsa la línea vacía) y el
    # fix cae igual en `failed`, pero por la guarda de #222, no por ésta. Un test que sólo mirara
    # `failed` pasaría con el corte roto.
    assert "no se pudo localizar" in res.failed[0][2], res.failed
    assert "segundo párrafo" in nota.read_text(encoding="utf-8")


def test_el_reemplazo_exacto_es_VERBATIM_y_no_pasa_por_rewrap(tmp_path):
    """El camino exacto no está sólo por eficiencia: `rewrap` normaliza y envuelve a 100 columnas,
    así que un `nuevo` largo pasado por ahí vuelve con otro formato. Cuando el `viejo` es la línea
    tal cual está en el archivo, lo que el corrector escribió se escribe VERBATIM."""
    largo = ("una línea de prosa deliberadamente más larga que cien columnas para que envolverla "
             "cambie el archivo ([[2020aaaa]])")
    nota = _nota222(tmp_path, "corregime esta línea ([[2020aaaa]])\n")
    d = _fixes222(tmp_path, ("corregime esta línea ([[2020aaaa]])", largo))
    res = af.apply(nota, d, write=True)
    assert res.applied == 1 and res.exact == 1, res
    assert largo in nota.read_text(encoding="utf-8").split("\n"), "se envolvió: no fue verbatim"


# ── #389 · el contador SIMÉTRICO de #222 ──

def test_un_fix_que_AGREGA_una_cita_al_bloque_AVISA(tmp_path, capsys):
    """#389 — `apply` cuenta `pairs_of` antes y después y rehúsa si BAJARON (#222): una corrección
    no puede hacer desaparecer una afirmación citada. Faltaba la otra mitad, por bloque: los
    defectos que nacen AL CORREGIR llegan con material AGREGADO. Medido sobre 15 defectos de un
    concepto de 22 fuentes, 3 nacieron corrigiendo y los 3 entraron con una cita o una narración
    que el bloque no tenía —una de ellas, una atribución fabricada con cita verbatim y página
    correcta y referente equivocado—. Y el control natural: cuando en vez de arreglar se SACÓ el
    detalle, el defecto desapareció y no volvió.

    No bloquea: a veces agregar una cita ES el arreglo (una `inferencia` que pasa a hecho citado).
    Avisa, nombrando el bloque y la cita que entró."""
    nota = _note(tmp_path, "# T\n\nLa señal es estelar [[2020A]].\n")
    fix = _fixes(tmp_path, ("2020A", [{"n": 1, "viejo": "La señal es estelar [[2020A]].",
                                      "nuevo": "La señal es estelar [[2020A]], como confirma [[2021B]]."}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 1 and r.failed == []
    assert r.added == [("2020A", 1, ["2021B"])], r.added


def test_un_fix_que_SUSTRAE_no_avisa(tmp_path):
    """El control: corregir por sustracción es la dirección que la medición favorece, y no puede
    salir con un aviso — si avisara igual, el aviso no distinguiría nada. ⚠ Lo que se SACA es la
    narración, no una cita: sacar un `[[bibcode]]` lo rehúsa #222, que es la otra mitad."""
    nota = _note(tmp_path, "# T\n\nLa señal es estelar [[2020A]], y el paper la llama probable.\n")
    fix = _fixes(tmp_path, ("2020A", [{"n": 1,
                                      "viejo": "La señal es estelar [[2020A]], y el paper la llama probable.",
                                      "nuevo": "La señal es estelar [[2020A]]."}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 1 and r.added == []


# ── Auditoría 2026-09-04 · tests rojos (xfail estricto) ─────────────────────────────────────────

# AUD-220 — cerrado en la pasada de fix de la auditoría 2026-09-04
def test_AUD220_un_fix_por_BLOQUE_que_agrega_una_cita_tambien_avisa(tmp_path):
    """AUD-220 — en la rama «block» `planned` guarda `new` como `str` y el conteo hace
    `"\\n".join(new)` sobre un str: ningún `[[…]]` sobrevive y el aviso de #389 calla."""
    nota = _note(tmp_path, "# T\n\n- **Hueco.** Una frase larga\n  que sigue acá [[A]].\n")
    viejo = "- **Hueco.** Una frase larga que sigue acá [[A]]."
    fix = _fixes(tmp_path, ("A", [{"n": 1, "viejo": viejo,
                                  "nuevo": "- **Hueco.** Una frase larga que sigue acá [[A]], como dice [[2021B]]."}]))
    r = af.apply(nota, fix, write=True)
    assert r.applied == 1 and r.failed == []
    assert r.added == [("A", 1, ["2021B"])], r.added


def test_el_bloque_que_CRECE_sin_ganar_citas_se_avisa(tmp_path, capsys):
    """#406 — el aviso de #389 sólo veía `[[bibcode]]` agregados, y la regla que la prosa enuncia
    («los defectos nacidos al corregir llegan con material agregado») es más ancha: un empalme que
    agregó ~90 caracteres de prosa y cero citas pasó mudo por `apply_fixes`, por
    `contrast --validar` y por `lint --cierre`. No bloquea: a veces agregar es el arreglo; lo
    que hoy falta es que el operador se entere de que hay que releer el bloque."""
    viejo = "El período es de 34 días y la amplitud de 2.5 m/s [[2020X]]."
    nota = _note(tmp_path, f"# n\n\n{viejo}\n")
    crecido = (viejo[:-1] + ", y la propia Tabla 2 advierte que el valor de HD 154088 no es "
               "significativo por apoyarse en dos puntos.")
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo, "nuevo": crecido}])))
    assert res.grown and res.grown[0][0] == "2020X" and res.grown[0][2] >= af.CRECE_MIN_CHARS
    assert res.added == [], "sin cita nueva el aviso de #389 calla — por eso hacía falta éste"
    assert not res.failed, "avisa, no bloquea"
    af.main([str(nota), str(tmp_path / "fix")])
    assert "CRECE" in capsys.readouterr().out
    # el retoque chico (un número, una palabra) NO dispara: el umbral está declarado y con motivo
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo,
                                                       "nuevo": viejo.replace("34", "36")}])))
    assert res.grown == []
    # y el que gana una cita lo reporta #389, no éste: dos avisos por lo mismo serían ruido
    con_cita = crecido[:-1] + " [[2019Y]]."
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo, "nuevo": con_cita}])))
    assert res.added and res.grown == []


def test_nuevo_como_LISTA_parte_el_bloque_y_los_pares_suben(tmp_path, capsys):
    """#408 — «un bloque, un hecho» es la operación «un bloque → dos», y `apply_fixes` no la
    soportaba: `rewrap` colapsaba un `nuevo` con salto de párrafo en UN bloque. Ahora `nuevo` acepta
    una lista de bloques, cada uno se re-envuelve con línea en blanco entre medio, y el contador de
    #222 lo admite porque una partición SUBE los pares."""
    viejo = ("Los ghosts del ThAr contaminan las líneas de Ca II [[2020X]]. Y la recalibración de "
             "2015 mueve el cero en 0.5 m/s [[2019Y]].")
    nota = _note(tmp_path, f"# n\n\n{viejo}\n\nOtro párrafo [[2018Z]].\n")
    partes = ["Los ghosts del ThAr contaminan las líneas de Ca II [[2020X]].",
              "La recalibración de 2015 mueve el cero en 0.5 m/s [[2019Y]]."]
    fixes = _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo, "nuevo": partes}]))
    af.main([str(nota), str(fixes)])                      # dry-run primero: el aviso se imprime
    assert "se PARTE en 2" in capsys.readouterr().out
    res = af.apply(nota, fixes, write=True)
    assert not res.failed and res.split == [("2020X", 1, 2)]
    assert res.pairs_before == 3 and res.pairs_after == 3, "los pares no bajan: 2 en 1 bloque → 2 en 2"
    cuerpo = nota.read_text(encoding="utf-8")
    assert cuerpo.count("\n\n") >= 3 and "[[2018Z]]" in cuerpo
    bloques = [b.text for b in lb.split_blocks(cuerpo)]
    assert any("[[2020X]]" in b and "[[2019Y]]" not in b for b in bloques), "dos bloques, no uno"
    assert af.rewrap("solo uno", "") == ["solo uno"] and af.rewrap(["a", "b"], "") == ["a", "", "b"]
    # una lista de UN bloque no es una partición: se aplica como bloque y no se cuenta como partido
    # (el bloque conserva sus DOS citas: si perdiera una, #222 rehusaría, y con razón)
    nota2 = _note(tmp_path, f"# n\n\n{viejo}\n")
    res = af.apply(nota2, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo,
                                                       "nuevo": [viejo.replace("2015", "2016")]}])))
    assert not res.failed and res.split == [] and res.by_block == 1


def test_una_fila_EXACTA_no_se_parte(tmp_path):
    """#408 — partir vale para PROSA: una fila de tabla partida en dos deja de ser una fila. El
    corrector que quiere dos filas manda dos fixes con dos `viejo`; acá se rehúsa y se dice."""
    fila = "| a | b [[2020X]] |"
    nota = _note(tmp_path, f"| x | y |\n|---|---|\n{fila}\n")
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": fila,
                                                       "nuevo": ["| a | b [[2020X]] |", "| c | d |"]}])))
    assert res.failed and "partir" in res.failed[0][2]


# ── #527 · un escritor que re-emite prosa devuelve la MISMA cantidad de bloques ──

_LARGO = ("Un párrafo que ocupa dos líneas en el archivo porque es bastante largo y sigue un poco "
          "más allá de las cien\ncolumnas de ancho [[2020X]].")
_LARGO_N = " ".join(_LARGO.split())


@pytest.mark.parametrize("cuerpo,viejo", [(_LARGO, _LARGO_N), ("Corto [[2020X]].", "Corto [[2020X]].")],
                         ids=["bloque", "exacto"])
def test_527_nuevo_str_con_parrafo_adentro_se_rehusa(tmp_path, cuerpo, viejo):
    """#527 caso 1 — un `str` con `\\n\\n` salía como UN párrafo: pares 211 → 211, nadie avisaba.
    Se rehúsa en las dos ramas y se manda a la lista (#408)."""
    nota = _note(tmp_path, f"# n\n\n{cuerpo}\n")
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": viejo,
                                                       "nuevo": "Uno [[2020X]].\n\nDos."}])), write=True)
    assert res.applied == 0 and "lista" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == f"# n\n\n{cuerpo}\n"


def test_527_el_corte_no_abre_un_item_que_roba_la_cita(tmp_path):
    """#527 caso 2 — el corte a 100 columnas dejaba `- CS^2 [[bib]].` al inicio de una línea:
    `split_blocks` lo leía como ÍTEM, que se llevaba la cita, y el párrafo quedaba sin ella. Los
    pares no se movían. Caso 3: tampoco se corta dentro de `$…$`."""
    nota = _note(tmp_path, f"# n\n\n{_LARGO}\n")
    for nuevo in ("Texto " + "x" * 90 + " AA - CS^2 [[2020X]].",
                  "Texto " + "x" * 90 + " $A - CS^2$ [[2020X]]."):
        res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": _LARGO_N, "nuevo": nuevo}])))
        assert not res.failed, res.failed
        lineas = af.rewrap(nuevo, "")
        assert [b.kind for b in lb.split_blocks("\n".join(lineas))] == ["parrafo"], lineas
        assert all(ln.count("$") % 2 == 0 for ln in lineas), lineas


def test_527_la_red_cuenta_BLOQUES_por_fix(tmp_path):
    """#527 — la red general: lo re-emitido tiene que tener los bloques pedidos. Un `nuevo` de la
    rama exacta con un salto que abre un ítem no pasa por `rewrap`; lo caza el conteo."""
    nota = _note(tmp_path, "# n\n\nCorto [[2020X]].\n")
    res = af.apply(nota, _fixes(tmp_path, ("2020X", [{"n": 1, "viejo": "Corto [[2020X]].",
                                                       "nuevo": "Corto.\n- ítem [[2020X]]."}])))
    assert res.applied == 0 and "bloque(s)" in res.failed[0][2], res.failed


def test_527_sacar_una_clausula_citada_se_DECLARA_con_retira(tmp_path):
    """#527 caso 4 — sacar la cláusula con su cita (la primera opción de #389) bajaba los pares
    213 → 212 y #222 lo rehusaba como «fusión». Con `retira` declarado pasa; sin declarar, o con
    una declaración falsa, se rehúsa."""
    viejo = "- **Hueco.** Lo dice [[2020X]], y además lo afirma [[2021Y]]."
    nuevo = "- **Hueco.** Lo dice [[2020X]]."

    def corre(extra):
        nota = _note(tmp_path, f"# n\n\n{viejo}\n")
        fx = {"n": 1, "viejo": viejo, "nuevo": nuevo, **extra}
        return af.apply(nota, _fixes(tmp_path, ("2020X", [fx])), write=True), nota

    res, nota = corre({})
    assert res.applied == 0 and "retira" in res.failed[0][2], res.failed
    res, nota = corre({"retira": ["2021Y"]})
    assert not res.failed and (res.pairs_before, res.pairs_after) == (2, 1)
    assert res.retired == [("2020X", 1, ["2021Y"])]
    assert nota.read_text(encoding="utf-8") == f"# n\n\n{nuevo}\n"
    res, _ = corre({"retira": ["2020X"]})                  # sigue en `nuevo`: la declaración miente
    assert res.applied == 0 and "retira" in res.failed[0][2], res.failed


def test_537_tabla_y_blockquote_de_una_lista_se_escriben_tal_cual(tmp_path):
    """#537 — `rewrap` re-envolvía como párrafo cada elemento de un `nuevo` lista: la tabla quedaba
    en UNA línea y el blockquote perdía sus `>` interiores. Ninguna guarda lo veía (los pares
    SUBEN). El re-envoltorio es sólo para prosa; tabla, blockquote, fence y `$$` van tal cual."""
    viejo = "- Un hueco citado [[A]] con texto."
    tabla = "| a | b |\n|---|---|\n| 1 [[A]] | 2 |\n| 3 [[B]] | 4 |"
    cita = "> una cita\n> en blockquote [[A]]"
    nota = _note(tmp_path, f"# T\n\n{viejo}\n")
    res = af.apply(nota, _fixes(tmp_path, ("A", [{"n": 1, "viejo": viejo,
                                                  "nuevo": [viejo, tabla, cita]}])), write=True)
    assert not res.failed and res.split == [("A", 1, 3)], res.failed
    cuerpo = nota.read_text(encoding="utf-8")
    assert tabla in cuerpo and cita in cuerpo, cuerpo
    assert af.rewrap("```\na  b\n```", "") == ["```", "a  b", "```"]
    assert af.rewrap("$$\nx = 1\n$$", "") == ["$$", "x = 1", "$$"]


_NOTA568 = ("# C\n\n## Inventario por eje\n\n| Eje | Paper | Dice |\n|---|---|---|\n"
            "| a | [[2000A]] | uno |\n| b | [[2001B]] | dos |\n\n"
            "Primer párrafo [[2002C]].\n\nSegundo párrafo [[2003D]].\n")


@pytest.mark.parametrize("viejo, bib", [
    ("| a | [[2000A]] | uno |", "2000A"),                # fila
    ("Primer párrafo [[2002C]].", "2002C"),              # párrafo
])
@pytest.mark.parametrize("nuevo", ["", [], None])
def test_568_borrar_un_bloque_es_nuevo_null_con_retira(tmp_path, viejo, bib, nuevo):
    """#568 — los cuatro casos del issue (fila/párrafo × `""`/`[]`) más `null`. Sólo `null` con
    `retira` = los bibcodes del bloque borra: pares 4 → 3, sin línea en blanco doble. `""` falla
    por conteo de bloques, `[]` se rehúsa a favor de `null`, y `null` sin `retira` (o con uno
    distinto) se rehúsa."""
    def corre(retira):
        nota = _note(tmp_path, _NOTA568)
        fx = {"n": 1, "viejo": viejo, "nuevo": nuevo, "retira": retira}
        return af.apply(nota, _fixes(tmp_path, (bib, [fx])), write=True), nota

    res, nota = corre([bib])
    if nuevo is not None:
        assert res.applied == 0 and res.failed, res
        assert nota.read_text(encoding="utf-8") == _NOTA568
        return
    assert not res.failed and (res.pairs_before, res.pairs_after) == (4, 3), res.failed
    assert res.deleted == [(bib, 1)] and res.retired == [(bib, 1, [bib])]
    cuerpo = nota.read_text(encoding="utf-8")
    assert viejo not in cuerpo and "\n\n\n" not in cuerpo, cuerpo
    assert cuerpo == _NOTA568.replace(viejo + "\n" + ("" if viejo.startswith("|") else "\n"), "")
    for mal in ([], ["2003D"], [bib, "2003D"]):
        res, nota = corre(mal)
        assert res.applied == 0 and "retira" in res.failed[0][2], res.failed
        assert nota.read_text(encoding="utf-8") == _NOTA568


def test_568_vaciar_la_tabla_y_borrar_el_ultimo_parrafo(tmp_path):
    """#568 — vaciar el inventario (dos filas, dos fixes) y borrar el párrafo final: pares 4 → 1,
    sin blanco doble ni colgando al final."""
    nota = _note(tmp_path, _NOTA568)
    fx = [{"n": 1, "viejo": "| a | [[2000A]] | uno |", "nuevo": None, "retira": ["2000A"]},
          {"n": 2, "viejo": "| b | [[2001B]] | dos |", "nuevo": None, "retira": ["2001B"]},
          {"n": 3, "viejo": "Segundo párrafo [[2003D]].", "nuevo": None, "retira": ["2003D"]}]
    res = af.apply(nota, _fixes(tmp_path, ("X", fx)), write=True)
    assert not res.failed and (res.pairs_before, res.pairs_after) == (4, 1), res.failed
    assert nota.read_text(encoding="utf-8").endswith("|---|---|\n\nPrimer párrafo [[2002C]].\n")


_NOTA572 = ("# C\n\nTabla de valores de [[2000A]]:\n\n| x | y |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n\n"
            "Otro [[2003D]].\n")


def test_572_borrar_el_caption_nombra_las_filas_que_heredan_su_cita(tmp_path):
    """#572 — borrar el caption deja sin fuente a las filas que heredan su `[[bibcode]]`: se
    rehúsa NOMBRANDO el caso (no el mensaje genérico de pares). Borrar caption y filas en el
    mismo lote es la salida y pasa: pares 4 → 1."""
    cap = "Tabla de valores de [[2000A]]:"
    nota = _note(tmp_path, _NOTA572)
    res = af.apply(nota, _fixes(tmp_path, ("2000A", [
        {"n": 1, "viejo": cap, "nuevo": None, "retira": ["2000A"]}])), write=True)
    assert res.applied == 0 and "heredan" in res.failed[0][2] and "L7" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA572
    fx = [{"n": 1, "viejo": cap, "nuevo": None, "retira": ["2000A"]},
          {"n": 2, "viejo": "| 1 | 2 |", "nuevo": None, "retira": ["2000A"]},
          {"n": 3, "viejo": "| 3 | 4 |", "nuevo": None, "retira": ["2000A"]}]
    res = af.apply(nota, _fixes(tmp_path, ("2000A", fx)), write=True)
    assert not res.failed and (res.pairs_before, res.pairs_after) == (4, 1), res.failed


_NOTA578 = ("# C\n\n## Régimen de validez\n\nRégimen según [[2000A]]:\n\n"
            "| Afirmación | Condición | Fuente |\n|---|---|---|\n"
            "| uno | c1 | [[2001B]] |\n| dos | c2 | [[2002C]] |\n\n"
            "## Pipelines\n\nUn bloque sobre stitching [[2003D]].\n\nOtro párrafo [[2004E]].\n\n"
            "## Stitching\n\nIntro del stitching [[2005F]].\n")


def _corre(tmp_path, fixes, body=_NOTA578):
    nota = _note(tmp_path, body)
    return af.apply(nota, _fixes(tmp_path, ("X", fixes)), write=True), nota


@pytest.mark.parametrize("ancla, despues", [
    ("| uno | c1 | [[2001B]] |", "| uno | c1 | [[2001B]] |"),          # tras una fila de datos
    ("| Afirmación | Condición | Fuente |", "|---|---|---|"),          # tras el encabezado
])
def test_578_insertar_filas_suben_los_pares_que_agregan(tmp_path, ancla, despues):
    """#578 — insertar filas: `despues_de` + `nuevo: [filas]`. Las filas entran tal cual, debajo
    del ancla (tras el encabezado: debajo del separador, nunca entre los dos), y los pares suben
    EXACTAMENTE lo que agregan: una con cita propia, una que hereda del caption."""
    filas = ["| tres | c3 | [[2006G]] |", "| cuatro | c4 | — |"]
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": ancla, "nuevo": filas}])
    assert not res.failed, res.failed
    assert (res.pairs_before, res.pairs_after) == (6, 8)
    assert res.inserted == [("X", 1, 2, 2, ["2000A", "2006G"])] and res.applied == 1
    assert not res.added and not res.grown          # lo insertado se reporta en su propia línea
    cuerpo = nota.read_text(encoding="utf-8")
    assert cuerpo == _NOTA578.replace(despues + "\n", despues + "\n" + "\n".join(filas) + "\n")


@pytest.mark.parametrize("filas, motivo", [
    (["| tres | c3 |"], "2 celdas y el encabezado 3"),                  # falta una celda
    (["| a | b | x | y |"], "4 celdas"),                              # un `|` sin escapar de más
    (["| tres | c3 | [[2006G]] |\n| x | y | z |"], "UNA fila"),        # dos filas en un elemento
    (["Prosa suelta [[2006G]]."], "UNA fila"),                         # prosa dentro de la tabla
    (["|---|---|---|"], "UNA fila"),                                   # un separador no es fila
])
def test_578_la_fila_insertada_tiene_la_forma_de_su_tabla(tmp_path, filas, motivo):
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": "| dos | c2 | [[2002C]] |", "nuevo": filas}])
    assert res.applied == 0 and motivo in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_el_pipe_escapado_no_cuenta_como_celda(tmp_path):
    fila = "| a \\| b | c3 | [[2006G]] |"
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": "| dos | c2 | [[2002C]] |", "nuevo": [fila]}])
    assert not res.failed and fila in nota.read_text(encoding="utf-8"), res.failed


def test_578_insertar_prosa_tras_un_parrafo_o_un_encabezado(tmp_path):
    """Después de prosa (o de un encabezado) lo insertado son bloques con su línea en blanco; una
    fila suelta ahí sería una tabla sin encabezado y se rehúsa."""
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": "## Stitching",
                                   "nuevo": ["Nuevo párrafo [[2006G]]."]}])
    assert not res.failed and (res.pairs_before, res.pairs_after) == (6, 7), res.failed
    assert "## Stitching\n\nNuevo párrafo [[2006G]].\n\nIntro" in nota.read_text(encoding="utf-8")
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": "Otro párrafo [[2004E]].",
                                   "nuevo": ["| x | y | z |"]}])
    assert res.applied == 0 and "tabla sin encabezado" in res.failed[0][2], res.failed


def test_578_dos_inserciones_tras_la_misma_ancla_son_una_colision(tmp_path):
    ancla = "| dos | c2 | [[2002C]] |"
    res, nota = _corre(tmp_path, [{"n": 1, "despues_de": ancla, "nuevo": ["| a | b | [[2006G]] |"]},
                                  {"n": 2, "despues_de": ancla, "nuevo": ["| c | d | [[2007H]] |"]}])
    assert res.collisions and res.applied == 0
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_la_insercion_no_tapa_un_par_perdido(tmp_path):
    """El piso de #222 suma los pares insertados: una inserción que sube 1 no compensa una cita
    que otro fix sacó sin declararla."""
    res, nota = _corre(tmp_path, [
        {"n": 1, "despues_de": "| dos | c2 | [[2002C]] |", "nuevo": ["| a | b | [[2006G]] |"]},
        {"n": 2, "viejo": "Otro párrafo [[2004E]].", "nuevo": "Otro párrafo sin cita."}])
    assert res.applied == 0 and res.failed[0][0] == "_pares", res.failed
    assert "1 insertado" in res.failed[0][2]
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_mover_un_bloque_byte_a_byte_y_volver(tmp_path):
    """#578 (F2-08) — mover un párrafo a otra sección: el texto viaja byte a byte, los pares no
    cambian, y moverlo de vuelta reproduce la nota original."""
    bloque = "Un bloque sobre stitching [[2003D]]."
    res, nota = _corre(tmp_path, [{"n": 1, "mover": bloque,
                                   "despues_de": "Intro del stitching [[2005F]]."}])
    assert not res.failed and (res.pairs_before, res.pairs_after) == (6, 6), res.failed
    assert res.applied == 1 and not res.rescoped
    ida = nota.read_text(encoding="utf-8")
    assert ida == _NOTA578.replace(bloque + "\n\n", "") + "\n" + bloque + "\n"
    assert res.moved == [("X", 1, ida.split("\n").index(bloque) + 1)]
    res = af.apply(nota, _fixes(tmp_path, ("X", [{"n": 1, "mover": bloque,
                                                  "despues_de": "## Pipelines"}])), write=True)
    assert not res.failed and nota.read_text(encoding="utf-8") == _NOTA578, res.failed


def test_578_mover_una_fila_que_cambia_de_ambito_avisa_y_la_que_lo_pierde_falla(tmp_path):
    """Una fila sin cita propia hereda del caption: movida bajo otro caption sigue contando un par
    pero de OTRA fuente (se avisa); a una tabla sin caption citado lo pierde (falla la red)."""
    body = ("# C\n\nTabla de [[2000A]]:\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
            "Tabla de [[2009Z]]:\n\n| a | b |\n|---|---|\n| 3 | 4 |\n\n"
            "## Otra\n\n| a | b |\n|---|---|\n| 5 | 6 |\n")
    res, nota = _corre(tmp_path, [{"n": 1, "mover": "| 1 | 2 |", "despues_de": "| 3 | 4 |"}], body)
    assert not res.failed and (res.pairs_before, res.pairs_after) == (4, 4), res.failed
    assert res.rescoped == [("| 1 | 2 |", ["2000A"])]
    res, nota = _corre(tmp_path, [{"n": 1, "mover": "| 1 | 2 |", "despues_de": "| 5 | 6 |"}], body)
    assert res.applied == 0 and res.failed[0][0] == "_pares", res.failed
    assert nota.read_text(encoding="utf-8") == body


@pytest.mark.parametrize("fx, motivo", [
    ({"mover": "| uno | c1 | [[2001B]] |", "despues_de": "## Stitching"}, "fila se mueve"),
    ({"mover": "Otro párrafo [[2004E]].", "despues_de": "| uno | c1 | [[2001B]] |"}, "fila se mueve"),
    ({"mover": "Otro párrafo [[2004E]].", "despues_de": "## Stitching", "nuevo": "x"}, "byte a byte"),
    ({"mover": "Otro párrafo [[2004E]]."}, "byte a byte"),
    ({"viejo": "Otro párrafo [[2004E]].", "nuevo": "x [[2004E]].", "despues_de": "## Stitching"},
     "juntos"),
    ({"despues_de": "## Stitching", "nuevo": ["P [[2006G]]."], "retira": ["2004E"]}, "sin `retira`"),
    ({"despues_de": "## No existe", "nuevo": ["P [[2006G]]."]}, "`despues_de`"),
    ({"mover": "No existe.", "despues_de": "## Stitching"}, "`mover`"),
    ({"despues_de": "## Stitching", "nuevo": []}, "un bloque o una lista"),
    ({"despues_de": "## Stitching", "nuevo": None}, "un bloque o una lista"),
])
def test_578_formas_mal_declaradas_se_rehusan(tmp_path, fx, motivo):
    res, nota = _corre(tmp_path, [dict(fx, n=1)])
    assert res.applied == 0 and motivo in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_cli_reporta_insercion_y_movimiento(tmp_path, capsys):
    nota = _note(tmp_path, _NOTA578)
    d = _fixes(tmp_path, ("X", [
        {"n": 1, "despues_de": "| dos | c2 | [[2002C]] |", "nuevo": ["| a | b | [[2006G]] |"]},
        {"n": 2, "mover": "Un bloque sobre stitching [[2003D]].", "despues_de": "## Stitching"}]))
    assert af.main([str(nota), str(d)]) == 0
    out = capsys.readouterr().out
    assert "INSERTA 1 bloque(s), +1 par(es) ([[2006G]])" in out and "MUEVE el bloque" in out
    assert "pares: 6 → 7" in out


def test_578_mover_filas_del_medio_y_del_final_no_se_lleva_vecinos(tmp_path):
    """La línea en blanco que se va con un bloque movido es sólo la que lo separaba: una fila del
    medio o del final de su tabla sale sola, sin arrastrar la vecina ni pegar la tabla a lo que sigue."""
    body = ("# C\n\n| a | b |\n|---|---|\n| 1 | [[2000A]] |\n| 2 | [[2001B]] |\n| 3 | [[2002C]] |\n\n"
            "Texto [[2003D]].\n\n| a | b |\n|---|---|\n| 9 | [[2009Z]] |\n")
    for fila in ("| 2 | [[2001B]] |", "| 3 | [[2002C]] |"):
        res, nota = _corre(tmp_path, [{"n": 1, "mover": fila, "despues_de": "| 9 | [[2009Z]] |"}], body)
        assert not res.failed and (res.pairs_before, res.pairs_after) == (5, 5), res.failed
        assert nota.read_text(encoding="utf-8") == body.replace(fila + "\n", "").replace(
            "| 9 | [[2009Z]] |\n", "| 9 | [[2009Z]] |\n" + fila + "\n")


def test_578_dos_inserciones_en_el_mismo_PUNTO_por_anclas_distintas_se_rehusan(tmp_path):
    """Tras el encabezado y tras el separador es el mismo punto: sin orden entre las dos."""
    res, nota = _corre(tmp_path, [
        {"n": 1, "despues_de": "| Afirmación | Condición | Fuente |", "nuevo": ["| a | b | [[2006G]] |"]},
        {"n": 2, "despues_de": "|---|---|---|", "nuevo": ["| c | d | [[2007H]] |"]}])
    assert res.applied == 0 and "se solapa" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_reemplazar_una_fila_heredera_no_es_un_cambio_de_ambito(tmp_path):
    body = "# C\n\nTabla de [[2000A]]:\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    res, _ = _corre(tmp_path, [{"n": 1, "viejo": "| 1 | 2 |", "nuevo": "| 1 | 3 |"}], body)
    assert not res.failed and res.rescoped == [], res


def test_578_un_fix_sin_viejo_ni_despues_de_no_es_una_insercion(tmp_path):
    """#619 · AUD-633 — falla en `res.failed`, nombrado, no con un `KeyError` que tira la tanda."""
    res, nota = _corre(tmp_path, [{"n": 1, "nuevo": "x"}])
    assert res.applied == 0 and "`viejo`" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA578


@pytest.mark.parametrize("viejo", ["## Stitching", "# C"])
def test_619_nuevo_null_borra_SOLO_un_bloque_entero(tmp_path, viejo):
    # @inv INV-137
    """#619 · AUD-576 — por la rama exacta, `nuevo: null` borraba una línea que no es bloque de
    `split_blocks` (un encabezado): la red de pares no lo ve porque no lleva cita."""
    res, nota = _corre(tmp_path, [{"n": 1, "viejo": viejo, "nuevo": None, "retira": []}])
    assert res.applied == 0 and "bloque" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == _NOTA578


def test_578_mover_una_fila_a_una_tabla_de_otro_ancho_se_rehusa(tmp_path):
    body = "# C\n\n| a | b | c |\n|---|---|---|\n| 1 | 2 | [[2000A]] |\n\n| a | b |\n|---|---|\n| 3 | [[2001B]] |\n"
    res, nota = _corre(tmp_path, [{"n": 1, "mover": "| 1 | 2 | [[2000A]] |", "despues_de": "| 3 | [[2001B]] |"}], body)
    assert res.applied == 0 and "3 celdas y el encabezado 2" in res.failed[0][2], res.failed
    assert nota.read_text(encoding="utf-8") == body
