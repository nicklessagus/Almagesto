"""`write_verif_sidecar`: el eslabón que faltaba en la cadena de `verify-citations` (#403)."""
import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest

import lib_config as cfg
import lib_blocks as lb
import lint
import write_verif_sidecar as ws
import check_verify_fanout
from conftest import mk_note


CUERPO = ("# Concepto\n\nEl período es de 34.5 días [[2020Pdf]].\n\n"
          "La amplitud es 2.5 m/s [[2019Txt]].\n")


def _escena(toy_vault, cuerpo=CUERPO):
    """Un concepto con dos citas: una fuente con PDF (kind `pdf:`) y otra sólo con `.txt`."""
    nota = mk_note(cfg.CONCEPTS / "methods", "concepto", {"tags": ["methods"]}, cuerpo)
    for bib in ("2020Pdf", "2019Txt"):
        mk_note(cfg.PAPERS, bib, {"tags": ["paper"], "bibcode": bib})
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "s" / "2020Pdf.pdf").write_bytes(b"%PDF-1.4\n\x00\xffbinario\n")
    (cfg.FULLTEXT / "s").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "s" / "2019Txt.txt").write_text("The amplitude is 2.5 m/s.\n", encoding="utf-8")
    toy_vault.LOG.write_text("# log\n\n- [[concepto]]\n", encoding="utf-8")
    return nota


def _fanout(toy_vault, nota: Path, veredictos: dict, ronda="r1", **extra_par):
    """El directorio del fan-out con un JSON por fuente, anclas REALES del cuerpo (#369)."""
    d = toy_vault.ROOT / "build" / "concepto" / "verif" / ronda
    d.mkdir(parents=True, exist_ok=True)
    pares = lb.pairs_of(nota.read_text(encoding="utf-8"))
    por_bib: dict = {}
    for p in pares:
        v = veredictos.get(p.bibcode, "soportada")
        par = {"ancla": p.anchor, "veredicto": v, "evidencia": f'"cita textual" (p. 4)', **extra_par}
        por_bib.setdefault(p.bibcode, []).append(par)
    for bib, ps in por_bib.items():
        (d / f"{bib}.json").write_text(json.dumps({"bibcode": bib, "pares": ps}), encoding="utf-8")
    # el MANIFIESTO del generador (#369) vive en el mismo directorio y no es salida del fan-out:
    # el escritor lo tiene que saltear, como hace la barrera
    (d / "_esperado.json").write_text(json.dumps(
        {"nota": nota.as_posix(), "fuentes": {b: len(ps) for b, ps in por_bib.items()},
         "pares": len(pares),
         "anclas": {b: [x["ancla"] for x in ps] for b, ps in por_bib.items()}}), encoding="utf-8")
    return d


def _acotar(d: Path, *fuera: str) -> Path:
    """La ronda ACOTADA como la escribe el generador (#407): la fuente de afuera no tiene JSON NI
    entrada en el plan. Borrar sólo el JSON es otra cosa —una fuente que el plan mandó y nadie
    devolvió—, y ésa el escritor la rehúsa (AUD-478)."""
    plan = json.loads((d / "_esperado.json").read_text(encoding="utf-8"))
    for bib in fuera:
        (d / f"{bib}.json").unlink()
        plan["pares"] -= plan["fuentes"].pop(bib)
        plan.get("anclas", {}).pop(bib, None)
    (d / "_esperado.json").write_text(json.dumps(plan), encoding="utf-8")
    return d


def test_escribe_el_hermano_y_la_nota_con_los_hashes_que_el_lint_LEE(toy_vault):
    """#403 — los dos errores medidos del armador escrito a mano: matchear `bibcode` en el nivel
    equivocado (55 falsos «sin veredicto») y hashear un PDF como texto (117 «vencidos por fuente»
    falsos). La prueba de que este escritor no comete ninguno es que el lint, que es quien lee, no
    reporta un solo par vencido ni una fila sin archivo."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    r = ws.write(nota, d, fecha="2026-03-01")
    assert r["filas"] == 2 and r["pares_cuerpo"] == 2 and r["encadenadas"] == 0

    hermano = cfg.verif_sidecar(nota)
    assert hermano.exists()
    filas = lb.verif_rows(nota)
    assert filas is not None and len(filas) == 2
    por_bib = {f.bibcode: f for f in filas}
    assert por_bib["2020Pdf"].source_kind == "pdf"
    assert por_bib["2020Pdf"].source_hash == lb.bytes_hash(cfg.PDFS / "s" / "2020Pdf.pdf"), \
        "el PDF se hashea por BYTES, con la misma función que el lint"
    assert por_bib["2019Txt"].source_kind == "txt"
    assert por_bib["2019Txt"].source_hash == lb.source_hash(cfg.FULLTEXT / "s" / "2019Txt.txt")

    texto = nota.read_text(encoding="utf-8")
    assert "## Verificación de citas (2026-03-01)" in texto
    assert lb.verif_summary(filas) in texto, "la cabecera la GENERA `verif_summary` (INV-81)"
    assert lb.verif_pointer(nota) in texto
    for sub in lb.VERIF_SUBSECCIONES:
        assert sub in texto
    assert ws.PENDIENTE in texto, "el triage de la corrida no se inventa: queda visible como pendiente"

    res = lint.collect()
    for cat in ("stale_pairs", "verif_sin_archivo", "verif_cabecera", "verif_sin_hermano",
                "verif_estructura"):
        assert res.por_clave(cat).items == (), (cat, res.por_clave(cat).items)


def test_la_segunda_ronda_ENCADENA_y_la_misma_ronda_es_no_op(toy_vault):
    """#232/#274c — la segunda ronda anota, no pisa: `no-soportada→corregida`. Y una ronda que
    repite el último veredicto no alarga la cadena, que es lo que hace que correr el escritor dos
    veces sobre el mismo fan-out sea idempotente (red 6)."""
    nota = _escena(toy_vault)
    d1 = _fanout(toy_vault, nota, {"2020Pdf": "no-soportada"}, ronda="r1")
    ws.write(nota, d1, fecha="2026-03-01")
    h1 = (hashlib.sha256(nota.read_bytes()).hexdigest(),
          hashlib.sha256(cfg.verif_sidecar(nota).read_bytes()).hexdigest())
    ws.write(nota, d1, fecha="2026-03-01")
    h2 = (hashlib.sha256(nota.read_bytes()).hexdigest(),
          hashlib.sha256(cfg.verif_sidecar(nota).read_bytes()).hexdigest())
    assert h1 == h2, "IDEMPOTENTE: la misma ronda dos veces no cambia un byte"

    d2 = _fanout(toy_vault, nota, {"2020Pdf": "soportada"}, ronda="r2")
    r = ws.write(nota, d2, fecha="2026-03-02")
    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2020Pdf"].verdict == "no-soportada→corregida", filas["2020Pdf"].verdict
    assert filas["2019Txt"].verdict == "soportada", "la que no cambió no se toca"
    assert r["encadenadas"] == 0, "#522: la anotación `→corregida` no es una ronda más (#274c)"
    assert lint.collect().por_clave("verif_sin_resolver").items == (), \
        "la cadena anota la resolución: ya no es un veredicto pelado (#91)"

    assert ws.append_round_verdict(None, "soportada") == "soportada"
    assert ws.append_round_verdict("no-soportada", "no-soportada") == "no-soportada"
    assert ws.append_round_verdict("a→b", "b") == "a→b" and ws.append_round_verdict("a→b", "c") == "a→b→c"


def test_la_condicion_lleva_su_clase_y_el_no_verificable_no_lleva_archivo(toy_vault):
    """#221/#223 — la celda `Condición` arranca con su CLASE (`acota:`/`contextualiza:`), que es lo
    que separa la que obliga a editar de la que va al reporte; y el veredicto que no puede nombrar
    archivo no lo nombra, en vez de inventar un hash sobre la nada."""
    nota = _escena(toy_vault)
    # #223 — el caso de ese veredicto: la fuente NO tiene archivo en disco (AUD-480: con archivo,
    # la barrera lo rechaza)
    (cfg.FULLTEXT / "s" / "2019Txt.txt").unlink()
    d = _fanout(toy_vault, nota, {"2019Txt": "no verificable por extracción"},
                condicion="sólo para SNR > 50", cond_tipo="acota")
    ws.write(nota, d, fecha="2026-03-01")
    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2020Pdf"].condition == "acota: sólo para SNR > 50"
    assert filas["2019Txt"].source_kind is None and filas["2019Txt"].source_hash == "—", \
        "sin archivo la celda es `—` — lo que el parser lee; `\"\"` no sobrevive al round-trip"
    assert lint.collect().por_clave("verif_sin_archivo").items == (), \
        "#223: la fila sin archivo NO es «no consta»: es la propiedad de ese veredicto"
    assert ws.condition_cell({}) == "—" and ws.condition_cell({"condicion": "x"}) == "x"


def test_preserva_el_triage_que_el_agente_ya_escribio(toy_vault):
    """El texto libre después de los dos puntos es el triage de la corrida y lo escribe quien leyó
    las fuentes: el escritor regenera el FRAGMENTO de conteo (#280) y deja lo demás."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    texto = nota.read_text(encoding="utf-8").replace(
        f"Omisiones en transcripciones: {ws.PENDIENTE}",
        "Omisiones en transcripciones: la tabla 2 omitía la fila c, corregida")
    nota.write_text(texto, encoding="utf-8")
    ws.write(nota, d, fecha="2026-03-01")
    nuevo = nota.read_text(encoding="utf-8")
    assert "la tabla 2 omitía la fila c, corregida" in nuevo
    assert nuevo.count("Omisiones en transcripciones") == 1


def test_REHUSA_el_fanout_que_no_cerro_el_par_que_no_esta_y_la_fuente_que_no_existe(toy_vault):
    # @inv INV-161
    """Tres rechazos, cada uno nombrando qué. La barrera (#259) primero: un hermano armado desde un
    fan-out que no cerró es el trabajo derivado que #199 midió sin que nadie lo mirara. Después el
    par cuya ancla no está en el cuerpo — la nota cambió después de generar los prompts, y una fila
    sin par detrás es exactamente la huérfana que el lint reporta (D-4). Y la fuente que el fan-out
    dice haber leído y no está en disco."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    (d / "2020Pdf.json").write_text('{"bibcode": "2020Pdf", "veredictos": []}', encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="barrera"):
        ws.write(nota, d)
    assert not cfg.verif_sidecar(nota).exists(), "rehusar es no escribir NADA"

    d = _fanout(toy_vault, nota, {}, ronda="r2")
    datos = json.loads((d / "2020Pdf.json").read_text(encoding="utf-8"))
    datos["pares"][0]["ancla"] = "ffffffffff"
    (d / "2020Pdf.json").write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="ffffffffff"):
        ws.write(nota, d)

    d = _fanout(toy_vault, nota, {}, ronda="r3")
    (cfg.FULLTEXT / "s" / "2019Txt.txt").unlink()
    with pytest.raises(ws.SidecarError, match="2019Txt"):
        ws.write(nota, d)


def test_el_cli_dice_que_hizo_y_no_escribe_con_dry_run(toy_vault, capsys):
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    assert ws.main([str(nota), "--from", str(d), "--dry-run", "--fecha", "2026-03-01"]) == 0
    assert "se escribiría" in capsys.readouterr().out
    assert not cfg.verif_sidecar(nota).exists()
    assert ws.main([str(nota), "--from", str(d), "--fecha", "2026-03-01"]) == 0
    assert "escrito" in capsys.readouterr().out and cfg.verif_sidecar(nota).exists()
    assert ws.main([str(cfg.verif_sidecar(nota)), "--from", str(d)]) == 2, "el hermano no es una nota"
    assert ws.main([str(nota), "--from", str(d / "no_existe")]) == 2
    (d / "2020Pdf.json").write_text("roto", encoding="utf-8")
    assert ws.main([str(nota), "--from", str(d)]) == 1
    assert "⛔" in capsys.readouterr().out


def test_las_cuatro_guardas_que_el_barrido_no_distinguia(toy_vault):
    """Las cuatro que `mutar --guardas` encontró sin test, cada una con su caso:

    · el par del cuerpo que el fan-out NO juzgó se deja afuera — el lint lo reporta como «sin
      verificar», que es la verdad — en vez de inventarle una fila;
    · un fan-out que no juzgó NINGÚN par no escribe una tabla vacía: rehúsa y lo dice;
    · una sub-sección escrita sin dos puntos no tiene texto libre, y se re-marca pendiente;
    · el texto libre que trae `: ` adentro se preserva ENTERO — cortarlo en el último `: ` (que es
      lo que hace `rpartition`) se lo comería."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    _acotar(d, "2019Txt")                                 # el fan-out juzgó UNA sola fuente
    r = ws.write(nota, d, fecha="2026-03-01")
    assert r["filas"] == 1 and r["pares_cuerpo"] == 2
    assert [f.bibcode for f in lb.verif_rows(nota)] == ["2020Pdf"]
    assert any("2019Txt" in m for _s, m in lint.collect().por_clave("stale_pairs").items), \
        "el par no juzgado sale como SIN VERIFICAR, no como verificado ni como huérfano"

    # un fan-out VACÍO con hermano previo no es un error: es la ronda de re-anclaje puro que
    # `--solo-nuevos` produce cuando no hay nada nuevo (#407) — 0 juzgadas, todas arrastradas
    vacio = toy_vault.ROOT / "build" / "concepto" / "verif" / "vacia"
    vacio.mkdir(parents=True)
    r = ws.write(nota, vacio, fecha="2026-03-02")
    assert r["juzgadas"] == 0 and r["arrastradas"] == 1
    # …y SIN hermano previo sí es un error: no hay tabla que escribir ni fila que llevar
    cfg.verif_sidecar(nota).unlink()
    with pytest.raises(ws.SidecarError, match="ningún par"):
        ws.write(nota, vacio)

    assert ws.free_text_of("Omisiones en transcripciones sin dos puntos", "Omisiones en transcripciones") == ""
    assert ws.free_text_of("Otra cosa: x", "Omisiones en transcripciones") == ""
    con_colon = "Omisiones en transcripciones: la tabla 2: fila c omitida, corregida"
    assert ws.free_text_of(con_colon, "Omisiones en transcripciones") == \
        "la tabla 2: fila c omitida, corregida"
    largo = ("Condiciones perdidas — 3 con condición: 1 `acota` (1 resueltas) / 2 `contextualiza` "
             "/ 0 sin clasificar: la `acota` era: SNR > 50, resuelta acotando la frase")
    assert ws.free_text_of(largo, "Condiciones perdidas") == \
        "la `acota` era: SNR > 50, resuelta acotando la frase"


def test_la_ronda_ACOTADA_arrastra_los_pares_de_afuera_con_el_ancla_recalculada(toy_vault):
    """#407/#282/#257 — la partición que `reverify_subset` emite, cerrada: los pares del alcance
    reciben su veredicto nuevo; los de AFUERA se llevan el veredicto que tenían con el ancla
    recalculada (match por ancla exacta o por cobertura del extracto, nunca cruzando `bibcode`).
    La prueba de que el ciclo converge es que el lint no reporta un solo par vencido después."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    ancla_vieja = {f.bibcode: f.anchor for f in lb.verif_rows(nota)}["2019Txt"]

    # se edita la frase de 2019Txt SIN cambiar lo que afirma (cobertura alta) y se re-verifica SÓLO
    # 2020Pdf: la ronda acotada de #407
    texto = nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud es 2.5 m/s, en promedio [[2019Txt]].")
    nota.write_text(texto, encoding="utf-8")
    d = _acotar(_fanout(toy_vault, nota, {"2020Pdf": "no-soportada"}, ronda="r2"), "2019Txt")
    r = ws.write(nota, d, fecha="2026-03-02")
    assert r["juzgadas"] == 1 and r["arrastradas"] == 1 and r["filas"] == 2

    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2020Pdf"].verdict == "soportada→no-soportada"
    assert filas["2019Txt"].verdict == "soportada", "fuera del alcance: el veredicto se LLEVA"
    assert filas["2019Txt"].anchor != ancla_vieja, "…y el ancla se RECALCULA sobre el texto nuevo"
    assert lint.collect().por_clave("stale_pairs").items == (), \
        "ni vencido por edición ni huérfano: la partición de #282 cerró"


# ── #480 · re-anclar SIN ronda tiene comando ─────────────────────────────────────────────────────

def test_480_reanclar_lleva_las_filas_con_el_ancla_recalculada_y_conserva_la_fecha(toy_vault, capsys):
    """#480 — corregir UNA letra de una cita vence el ancla del par y `reverify_subset` daba «257
    re-anclables / 0 a re-verificar» sin comando que lo aplicara: la salida era `--from <dir vacío>`,
    que ningún doc declara, más `--fecha` a mano para no re-fechar. `--reanclar` es eso con nombre:
    conserva la fecha del bloque (nada se verificó, #395) y el lint no ve un par vencido después."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "no-soportada"}, ronda="r1"), fecha="2026-03-01")
    hermano_antes = cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    anclas_viejas = {f.bibcode: f.anchor for f in lb.verif_rows(nota)}
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud es 2.5 m/s, en promedio [[2019Txt]]."),
        encoding="utf-8")
    assert lint.collect().por_clave("stale_pairs").items != (), "el fixture: el par venció"
    assert ws.main([str(nota), "--reanclar", "--dry-run"]) == 0
    assert cfg.verif_sidecar(nota).read_text(encoding="utf-8") == hermano_antes, "dry-run no escribe"
    assert ws.main([str(nota), "--reanclar"]) == 0
    out = capsys.readouterr().out
    assert "1 re-anclada(s), 0 juzgada(s)" in out and "2026-03-01" in out, out
    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2019Txt"].anchor != anclas_viejas["2019Txt"] and filas["2019Txt"].verdict == "soportada"
    assert filas["2020Pdf"].anchor == anclas_viejas["2020Pdf"] and filas["2020Pdf"].verdict == "no-soportada", \
        "la fila que no venció queda igual, con su veredicto"
    assert nota.read_text(encoding="utf-8").count("## Verificación de citas (2026-03-01 · re-anclado ") == 1, \
        "la fecha de verificación se CONSERVA y el arrastre se DECLARA al lado (#499)"
    assert cfg.verification_date(nota.read_text(encoding="utf-8"))[1] == "2026-03-01"
    assert lint.collect().por_clave("stale_pairs").items == ()
    assert ws.main([str(nota), "--reanclar"]) == 0
    assert "0 re-anclada(s)" in capsys.readouterr().out, "idempotente"


def test_480_reanclar_REHUSA_el_par_que_hay_que_re_verificar_y_sin_hermano(toy_vault, capsys):
    """La otra mitad de la partición de #257: un par sin fila que llevar es un par a RE-VERIFICAR, y
    re-anclarlo publicaría un ancla sobre un veredicto que no existe. Se rehúsa nombrándolo y no se
    escribe nada; y sin hermano no hay filas que llevar."""
    nota = _escena(toy_vault)
    assert ws.main([str(nota), "--reanclar"]) == 1
    assert "no hay hermano" in capsys.readouterr().out
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    hermano = cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "El bisector no correlaciona con la RV [[2019Txt]]."),
        encoding="utf-8")
    assert ws.main([str(nota), "--reanclar"]) == 1
    out = capsys.readouterr().out
    assert "RE-VERIFICAR" in out and "2019Txt" in out and "reverify_subset.py" in out, out
    assert cfg.verif_sidecar(nota).read_text(encoding="utf-8") == hermano, "no se escribió nada"
    assert ws.main([str(nota) + ".verif.md", "--reanclar"]) == 2, "el hermano no es una nota"
    assert ws.main(["--reanclar"]) == 2


def test_539_la_fila_que_exigia_accion_no_se_lleva_a_la_afirmacion_corregida(toy_vault, capsys):
    # @inv INV-82
    """#539 — la corrección de una `no-soportada` conserva casi todo el texto: la cobertura la daba
    por re-anclable y el escritor le colgaba el veredicto viejo a una afirmación que nadie leyó. Ni
    `--reanclar` ni una ronda acotada que no la juzgó la llevan: queda con SU ancla,
    vencida por edición, que es verdad (AUD-543: borrarla perdía el veredicto que había)."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2019Txt": "no-soportada"}, ronda="r1"), fecha="2026-03-01")
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud es 2.5 m/s, medida en 2019 [[2019Txt]]."),
        encoding="utf-8")
    hermano = cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    assert ws.main([str(nota), "--reanclar"]) == 1
    assert "RE-VERIFICAR" in capsys.readouterr().out
    assert cfg.verif_sidecar(nota).read_text(encoding="utf-8") == hermano, "no se escribió nada"

    ancla_vieja = next(f.anchor for f in lb.verif_rows(nota) if f.bibcode == "2019Txt")
    d = _acotar(_fanout(toy_vault, nota, {}, ronda="r2"), "2019Txt")
    ws.write(nota, d, fecha="2026-03-02")
    nueva = next(p.anchor for p in lb.pairs_of(nota.read_text(encoding="utf-8"))
                 if p.bibcode == "2019Txt")
    assert {f.bibcode: f.anchor for f in lb.verif_rows(nota)}["2019Txt"] == ancla_vieja != nueva, \
        "la fila `no-soportada` no se arrastra a la afirmación corregida: queda con SU ancla (AUD-543)"

    r3 = _acotar(_fanout(toy_vault, nota, {}, ronda="r3"), "2020Pdf")
    ws.write(nota, r3, fecha="2026-03-03")
    assert {f.bibcode: f.verdict for f in lb.verif_rows(nota)}["2019Txt"] == "no-soportada→corregida", \
        "la ronda que la juzga ANOTA sobre la fila que quedó (AUD-543, #232)"


# ── #430 · la prosa del triage se pierde en silencio ────────────────────────────────────────────
# `free_text_of` comparaba el arranque de la sub-sección SIN normalizar el markdown (regla de
# método nº 4, quinta vez: #168, #276, #283, #309). Una sub-sección adornada o con paréntesis
# aclaratorio devolvía `""`, y `note_section` escribía el placeholder ENCIMA del triage de la
# corrida — lo único que registra qué se decidió en esa ronda. Medido en una bóveda real: 10
# sub-secciones en 4 notas perdibles, y 2 con el fragmento de conteo YA duplicado.

def _con_triage(nota: Path, linea_vieja: str, linea_nueva: str) -> None:
    """Reemplaza una línea de sub-sección por la forma que el agente escribió a mano."""
    t = nota.read_text(encoding="utf-8")
    assert linea_vieja in t, linea_vieja
    nota.write_text(t.replace(linea_vieja, linea_nueva), encoding="utf-8")


@pytest.mark.parametrize("linea, esperado", [
    # adorno + paréntesis aclaratorio: la forma que el skill mismo publica en su plantilla
    ("**Inferencias declaradas (sin cita, por diseño)** — 0 marcas en el cuerpo: "
     "las tres del apartado 6", "las tres del apartado 6"),
    # terminador `.` en vez de `: ` — los tres `cierre` literales no lo cubrían
    ("**Inferencias declaradas — 0 marcas en el cuerpo.** Cada una nombra sus premisas",
     "Cada una nombra sus premisas"),
    # sólo adorno
    ("**Inferencias declaradas** — 0 marcas en el cuerpo: la comparación", "la comparación"),
])
def test_la_prosa_del_triage_SOBREVIVE_al_adorno_y_al_parentesis(toy_vault, linea, esperado):
    """#430 — `s.startswith(sub)` sobre la línea CRUDA: con `**` adelante devuelve `""` y el
    placeholder pisa el triage. Sin aviso, sin error."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Inferencias declaradas — 0 marcas en el cuerpo: " + ws.PENDIENTE, linea)
    ws.write(nota, d, fecha="2026-03-01")
    nuevo = nota.read_text(encoding="utf-8")
    assert esperado in nuevo, "el triage de la corrida desapareció"
    assert nuevo.count(ws.PENDIENTE) == 2, "sólo las otras dos sub-secciones siguen pendientes"


def test_el_fragmento_DUPLICADO_se_colapsa_y_la_prosa_es_la_del_ULTIMO(toy_vault):
    """#430 — el síntoma ya materializado en dos notas reales: una corrida anterior no reconoció el
    fragmento viejo y le antepuso uno nuevo, así que la línea publica DOS conteos contradictorios y
    el segundo es todo ceros."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Condiciones perdidas — 0 con condición: 0 `acota` (0 resueltas) / "
                      "0 `contextualiza` / 0 sin clasificar: " + ws.PENDIENTE,
                "Condiciones perdidas — 9 con condición: 1 `acota` (0 resueltas) / "
                "8 `contextualiza` / 0 sin clasificar: 0 con condición: 0 `acota` (0 resueltas) / "
                "0 `contextualiza` / 0 sin clasificar. Las **`acota`** se resolvieron en la 3.")
    ws.write(nota, d, fecha="2026-03-01")
    linea = next(l for l in nota.read_text(encoding="utf-8").split("\n")
                 if l.startswith("Condiciones perdidas"))
    assert linea.count("con condición") == 1, f"fragmento duplicado: {linea}"
    assert linea.endswith("Las **`acota`** se resolvieron en la 3.")


def test_si_la_prosa_ENTRA_y_SALE_vacia_se_ABORTA_en_vez_de_escribir(toy_vault, monkeypatch):
    # @inv INV-162
    """#430/#222 — la red barata: un triage que desaparece no puede pasar en silencio. Si el lector
    no reconoce la prosa que la línea vieja tenía, se rehúsa; no se escribe el placeholder."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Omisiones en transcripciones: " + ws.PENDIENTE,
                "Omisiones en transcripciones: la tabla 2 omitía la fila c")
    monkeypatch.setattr(lb, "subsection_split", lambda linea, sub: (True, ""))
    antes = nota.read_bytes()
    with pytest.raises(ws.SidecarError, match="Omisiones en transcripciones"):
        ws.write(nota, d, fecha="2026-03-01")
    assert nota.read_bytes() == antes, "rehusó y NO escribió"


def test_restamp_section_regenera_la_seccion_sin_fanout_y_es_idempotente(toy_vault):
    """#430 — el migrador: re-escribe la sección de la nota desde el hermano que ya existe,
    conservando la fecha del bloque. Es lo que colapsa el fragmento duplicado del corpus heredado."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Inferencias declaradas — 0 marcas en el cuerpo: " + ws.PENDIENTE,
                "**Inferencias declaradas (sin cita, por diseño)** — 4 marcas en el cuerpo: "
                "0 marcas en el cuerpo: las cuatro nombran sus premisas")
    hermano_antes = cfg.verif_sidecar(nota).read_bytes()
    r = ws.restamp_section(nota)
    t1 = nota.read_text(encoding="utf-8")
    linea = next(l for l in t1.split("\n") if l.startswith("Inferencias declaradas"))
    # lo que el migrador ARREGLA: un solo fragmento, con el conteo que la tabla da hoy, y la prosa
    assert linea == "Inferencias declaradas — 0 marcas en el cuerpo: las cuatro nombran sus premisas"
    assert r["cambio"] and r["filas"] == 2 and r["fecha"] == "2026-03-01"
    assert "## Verificación de citas (2026-03-01)" in t1, "la fecha del bloque se conserva"
    assert cfg.verif_sidecar(nota).read_bytes() == hermano_antes, "no toca el hermano"
    assert ws.restamp_section(nota)["cambio"] is False
    assert nota.read_text(encoding="utf-8") == t1, "idempotente"


def test_restamp_section_REHUSA_sin_hermano_y_sin_fecha(toy_vault):
    """#430/D-43 — las dos cosas que no se inventan: la tabla (no hay de dónde leer las filas) y la
    fecha del bloque (re-fechar es re-verificar, y esto no re-verifica nada)."""
    nota = _escena(toy_vault)
    with pytest.raises(ws.SidecarError, match="hermano"):
        ws.restamp_section(nota)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas (2026-03-01)", "## Verificación de citas"), encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="fecha"):
        ws.restamp_section(nota)


def test_el_cli_de_restamp_barre_declarando_su_poblacion_y_no_se_frena_en_la_primera(toy_vault, capsys):
    """#430 — `--restamp-section` sin nota barre la bóveda (#673: sin `--todo`, como `contrast
    --validar [slug]` de #629): declara su población (INV-40) y NO para en la primera rehusada,
    porque la nota cuyo triage el lector no reconoce ES el hallazgo y frenar taparía el resto del
    corpus detrás de ella."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    otra = mk_note(cfg.CONCEPTS / "methods", "otro", {"tags": ["methods"]},
                   "# Otro\n\nDato [[2020Pdf]].\n")
    toy_vault.LOG.write_text("# log\n\n- [[concepto]]\n- [[otro]]\n", encoding="utf-8")
    ws.write(otra, _fanout(toy_vault, otra, {}, ronda="r_otro"), fecha="2026-03-02")
    # una de las dos queda con la fecha borrada: rehúsa, y la otra igual se re-estampa
    otra.write_text(otra.read_text(encoding="utf-8").replace(
        "## Verificación de citas (2026-03-02)", "## Verificación de citas"), encoding="utf-8")
    rc = ws.main(["--restamp-section"])
    salida = capsys.readouterr().out
    assert rc == 1, "una rehusada → exit ≠ 0"
    assert "sobre 2 nota(s) con hermano" in salida, "declara su población"
    assert "otro.md" in salida and "fecha" in salida, "nombra la que rehusó y por qué"


def test_el_cli_de_restamp_toma_UNA_nota_y_RECHAZA_que_le_pasen_el_hermano(toy_vault, capsys):
    """#430 — las dos entradas de un solo archivo: la nota (se re-estampa) y el HERMANO, que es el
    error de tipeo natural de esta modalidad (el nombre difiere en un sufijo) y no es una nota
    (#344): re-estamparlo escribiría una sección de verificación adentro del rastro."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    assert ws.main(["--restamp-section", str(nota)]) == 0
    assert "sobre 1 nota(s) con hermano" in capsys.readouterr().out
    assert ws.main(["--restamp-section", str(cfg.verif_sidecar(nota))]) == 1
    assert "no es una nota" in capsys.readouterr().out


def test_el_cli_de_restamp_nombra_la_nota_QUE_NO_EXISTE_en_vez_de_reventar(toy_vault, capsys):
    """#430 — el hermano huérfano (la nota borrada, que el lint ya bloquea por #344) llega igual a
    esta modalidad porque el universo se enumera POR HERMANOS. Se nombra y se sigue; reventar
    dejaría el resto del corpus sin re-estampar detrás de un caso que el lint ya reporta."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    hermano = cfg.verif_sidecar(nota)
    nota.unlink()
    assert hermano.exists()
    assert ws.main(["--restamp-section"]) == 1
    salida = capsys.readouterr().out
    assert "sobre 1 nota(s) con hermano" in salida and "no es una nota" in salida


def test_el_cli_sin_from_ni_restamp_rehusa(toy_vault, capsys):
    """#430 — `--from` dejó de ser `required` para que exista `--restamp-section`: la combinación
    vacía tiene que seguir rehusando, no caer en un modo por default."""
    nota = _escena(toy_vault)
    assert ws.main([str(nota)]) == 2
    assert "--from" in capsys.readouterr().out


def test_la_prosa_se_preserva_con_el_nombre_en_OTRA_CAPITALIZACION(toy_vault):
    """#430 — el nombre de la sub-sección es vocabulario fijo, así que una mayúscula distinta es un
    tipeo, no otro significado. Sin plegar la caja, `Omisiones en TRANSCRIPCIONES` no matcheaba y la
    prosa se perdía con la guarda mirando: el residual sale del mismo prefijo que el lector."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Omisiones en transcripciones: " + ws.PENDIENTE,
                "Omisiones en TRANSCRIPCIONES: la tabla 2 omitía la fila c, corregida")
    ws.write(nota, d, fecha="2026-03-01")
    assert "la tabla 2 omitía la fila c, corregida" in nota.read_text(encoding="utf-8")


def test_NINGUNA_prosa_de_la_seccion_vieja_desaparece_sin_aviso(toy_vault):
    # @inv INV-162
    """#430/#222 — la red que NO depende del lector, y la razón de que exista: la guarda por
    sub-sección sólo ve lo que el lector reconoce, así que una línea con el nombre mal escrito —o un
    párrafo que el agente agregó y que la plantilla no contempla— se evaporaba con la guarda
    mirando. Ésta compara la sección vieja contra la nueva y rehúsa nombrando lo que se perdería:
    contar antes y después es la red barata de #222, un nivel más arriba."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    t = nota.read_text(encoding="utf-8")
    nota.write_text(t.replace("Omisiones en transcripciones: " + ws.PENDIENTE,
                              "Omisiones en transcripciones: " + ws.PENDIENTE
                              + "\n\nOtra cosa que el agente anotó y la plantilla no contempla."),
                    encoding="utf-8")
    antes = nota.read_bytes()
    with pytest.raises(ws.SidecarError, match="se perdería"):
        ws.write(nota, d, fecha="2026-03-01")
    assert nota.read_bytes() == antes, "rehusó y NO escribió"


def test_el_triage_mas_corto_que_existe_TAMBIEN_esta_protegido(toy_vault):
    """#430 — «ninguna» tiene 7 caracteres y es la respuesta más común de las tres sub-secciones:
    un umbral cómodo para «esto no es prosa» descarta en silencio justo el caso frecuente. Debajo
    del umbral quedan sólo signos sueltos, que sí son residuo de pelar lo estampado."""
    assert ws._lost_prose("Omisiones en transcripciones: ninguna", "Omisiones en transcripciones: "
                          + ws.PENDIENTE) == ["ninguna"]
    assert ws._lost_prose("Omisiones en transcripciones: xy",
                          "Omisiones en transcripciones: " + ws.PENDIENTE) == [], \
        "un residuo de dos caracteres es signo suelto, no triage"


# ── #427 · la celda `Condición` no duplica su clase, y hay quien escribe `acota→resuelta:` ──────

def test_condition_cell_NO_duplica_la_clase_que_el_fanout_ya_escribio(toy_vault):
    """#427 — `condition_cell` anteponía `cond_tipo` sin mirar si `condicion` ya arrancaba con su
    clase, y el prompt no lo prohibía. El resultado, `acota: acota→…`, deja la fila IRRESOLUBLE:
    `condition_resolved` lee el segundo token y ahí encuentra la clase, no la resolución."""
    assert ws.condition_cell({"condicion": "SNR > 50", "cond_tipo": "acota"}) == "acota: SNR > 50"
    assert ws.condition_cell({"condicion": "acota: SNR > 50", "cond_tipo": "acota"}) == \
        "acota: SNR > 50", "la clase ya estaba: no se duplica"
    assert ws.condition_cell({"condicion": "**acota** — SNR > 50", "cond_tipo": "acota"}) == \
        "acota: SNR > 50", "adornada, sigue siendo la misma clase (#283)"
    assert ws.condition_cell({"condicion": "acota: SNR > 50", "cond_tipo": ""}) == "acota: SNR > 50"
    assert ws.condition_cell({"condicion": "", "cond_tipo": "acota"}) == "—"


def test_condition_cell_REHUSA_cuando_el_extractor_se_contradice(toy_vault):
    """#427/D-43 — `cond_tipo: acota` con `condicion: contextualiza: …` es el productor
    contradiciéndose, y elegir uno sería inventar la clase. Se rehúsa nombrando el par: el arreglo
    va en el JSON de la ronda, que es donde está el error."""
    with pytest.raises(ws.SidecarError, match="contextualiza"):
        ws.condition_cell({"condicion": "contextualiza: la muestra es de 12", "cond_tipo": "acota",
                           "ancla": "abc1234567"}, bibcode="2020Pdf")


def test_la_resolucion_de_un_acota_SOBREVIVE_a_la_ronda_siguiente(toy_vault):
    """#427/#232/#451 — una ronda posterior recalcula la celda desde el JSON del fan-out, que no
    sabe nada de la resolución: sin esto, marcar un `acota` como resuelto y volver a correr el
    escritor lo desmarcaba en silencio. Una resolución es una decisión que alguien firmó — **y la
    condición NUEVA tampoco se tira**: se encadena, y la fila vuelve a contar como pendiente."""
    assert ws.chained_condition(None, "acota: SNR > 50") == "acota: SNR > 50"
    assert ws.chained_condition("acota: SNR > 50", "acota: SNR > 50") == "acota: SNR > 50"
    assert ws.chained_condition("contextualiza: x", "acota: SNR > 50") == "acota: SNR > 50"
    # previa NO resuelta: no hay nada firmado que perder, manda el recálculo del fan-out
    assert ws.chained_condition("acota: SNR > 30", "acota: SNR > 50") == "acota: SNR > 50"
    # previa resuelta y la ronda repite LA MISMA condición (normalizada, #168/#276): no-op — es lo
    # que hace seguro re-correr el escritor sobre el mismo fan-out
    assert ws.chained_condition("acota→resuelta: fila en el régimen · SNR > 50",
                                "**acota** — SNR > 50") == \
        "acota→resuelta: fila en el régimen · SNR > 50", "la resolución manda sobre el recálculo"
    # ⛔ #451 — previa resuelta y la ronda trae OTRA condición: se encadena, no se descarta. Medido
    # en la instancia: 55 condiciones de una ronda de 425 pares no llegaron a su fila, una de ellas
    # diciendo que la nota se contradice consigo misma, bajo una celda que publicaba «resuelta».
    assert ws.chained_condition("acota→resuelta: fila en el régimen · SNR > 50",
                                "acota: la fotometría nunca entró al promedio") == \
        "acota→resuelta: fila en el régimen · SNR > 50 ⟂ acota: la fotometría nunca entró al promedio"
    assert not lb.condition_resolved(
        ws.chained_condition("acota→resuelta: x · A", "acota: B")), \
        "encadenada, la fila vuelve a contar como PENDIENTE: rige el último eslabón (#450)"
    assert ws.chained_condition("contextualiza→resuelta: y", "acota: SNR > 50") == \
        "contextualiza→resuelta: y ⟂ acota: SNR > 50", "la clase distinta también encadena"
    # la ronda que NO declara condición no borra la resolución firmada
    assert ws.chained_condition("acota→resuelta: x · A", "—") == "acota→resuelta: x · A"


def test_resolver_escribe_la_notacion_QUE_EL_LECTOR_SABE_LEER(toy_vault):
    """#427 — `condition_resolved` definía el formato y `verif_counts` publicaba el conteo, pero
    NINGÚN script lo escribía: el agente editaba el hermano a mano, contra el banner del propio
    archivo y contra #403. Ahora lo escribe el mismo módulo que arma la tabla, y valida con el
    lector antes de escribir."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota")
    ws.write(nota, d, fecha="2026-03-01")
    filas = lb.verif_rows(nota)
    assert lb.verif_counts(filas)["cond_acota_resueltas"] == 0
    ancla = filas[0].anchor
    r = ws.resolve_conditions(nota, {ancla: "regimen"})
    assert r["resueltas"] == 1
    fila = next(f for f in lb.verif_rows(nota) if f.anchor == ancla)
    assert lb.condition_resolved(fila.condition), fila.condition
    assert "SNR > 50" in fila.condition, "la condición original se conserva detrás del `·`"
    assert "2 `acota` (1 resueltas)" in nota.read_text(encoding="utf-8"), \
        "la cabecera de la sub-sección se re-genera con el conteo nuevo (#280)"
    assert "## Verificación de citas (2026-03-01)" in nota.read_text(encoding="utf-8"), \
        "resolver no es re-verificar: la fecha del bloque no se mueve"
    assert ws.resolve_conditions(nota, {ancla: "regimen"})["resueltas"] == 0


def test_resolver_REHUSA_el_ancla_que_no_esta_la_fila_que_no_es_acota_y_el_texto_DISTINTO(toy_vault):
    """#427/#232 — anotar, nunca pisar. Y las dos formas de pedirlo sobre la fila equivocada: un
    ancla que no existe (¿se editó la nota?) y una `contextualiza`, que por definición no se
    resuelve — va al reporte, no a `## Régimen de validez`."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {}, condicion="la muestra es de 12", cond_tipo="contextualiza")
    ws.write(nota, d, fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    with pytest.raises(ws.SidecarError, match="no está"):
        ws.resolve_conditions(nota, {"0" * 10: "bloque"})
    with pytest.raises(ws.SidecarError, match="contextualiza"):
        ws.resolve_conditions(nota, {ancla: "bloque"})
    d2 = _fanout(toy_vault, nota, {}, ronda="r2", condicion="SNR > 50", cond_tipo="acota")
    ws.write(nota, d2, fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    ws.resolve_conditions(nota, {ancla: "regimen — fila A"})
    with pytest.raises(ws.SidecarError, match="ya declara"):
        ws.resolve_conditions(nota, {ancla: "regimen — fila B"})


# ── #434 · la unidad de resolución es el PAR, no el ancla ────────────────────────────────────────

#: Un bloque que cita DOS fuentes: dos pares, UN ancla (así lo dice el docstring de `Pair`).
_UN_BLOQUE_DOS_FUENTES = ("# Concepto\n\nEl post-procesado se engancha en la etapa de "
                          "extracción [[2020Pdf]] y [[2019Txt]].\n")


def _fanout_condiciones(toy_vault, nota: Path, condiciones: dict, ronda="r1"):
    """Fan-out con una condición DISTINTA por fuente: `{bibcode: (condicion, cond_tipo)}`."""
    d = toy_vault.ROOT / "build" / "concepto" / "verif" / ronda
    d.mkdir(parents=True, exist_ok=True)
    pares = lb.pairs_of(nota.read_text(encoding="utf-8"))
    por_bib: dict = {}
    for par in pares:
        cond, tipo = condiciones[par.bibcode]
        por_bib.setdefault(par.bibcode, []).append(
            {"ancla": par.anchor, "veredicto": "soportada", "evidencia": '"cita textual" (p. 4)',
             "condicion": cond, "cond_tipo": tipo})
    for bib, ps in por_bib.items():
        (d / f"{bib}.json").write_text(json.dumps({"bibcode": bib, "pares": ps}), encoding="utf-8")
    (d / "_esperado.json").write_text(json.dumps(
        {"nota": nota.as_posix(), "fuentes": {b: len(ps) for b, ps in por_bib.items()},
         "pares": len(pares),
         "anclas": {b: [x["ancla"] for x in ps] for b, ps in por_bib.items()}}), encoding="utf-8")
    return d


def test_resolver_alcanza_el_acota_del_bloque_QUE_CITA_DOS_FUENTES(toy_vault):
    """⛔ #434 — un ancla hashea un BLOQUE, así que un bloque que cita N fuentes tiene N filas con el
    mismo ancla. Si sus condiciones son de clases distintas, direccionar por ancla **rehusaba** —y
    hacía bien: no podía saber a cuál—, así que esa `acota` no se podía marcar resuelta por ningún
    medio y su conteo mentía para siempre. Medido cerrando una ronda ciega de 158 pares: **5 de 20
    `acota` irresolubles**, sobre 4 anclas, todas por compartir el ancla con una `contextualiza`."""
    nota = _escena(toy_vault, _UN_BLOQUE_DOS_FUENTES)
    d = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("SNR > 50", "acota"),
                                              "2019Txt": ("la muestra es de 12", "contextualiza")})
    ws.write(nota, d, fecha="2026-03-01")
    filas = lb.verif_rows(nota)
    assert len({f.anchor for f in filas}) == 1 and len(filas) == 2, "un ancla, dos pares"
    ancla = filas[0].anchor
    r = ws.resolve_conditions(nota, {ancla: "regimen"})
    assert r["resueltas"] == 1
    por_bib = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert lb.condition_resolved(por_bib["2020Pdf"].condition), por_bib["2020Pdf"].condition
    assert not lb.condition_resolved(por_bib["2019Txt"].condition), \
        "la `contextualiza` del MISMO ancla no se toca: va al reporte (#221)"


def test_resolver_DESAMBIGUA_con_el_bibcode_y_rehusa_si_no_puede(toy_vault):
    """Cuando las DOS filas del ancla son `acota` la ambigüedad es real y la herramienta no elige:
    rehúsa nombrando los bibcodes, y `<ancla>:<bibcode>=<dónde>` la resuelve. Es la clave que
    `Row` ya tenía y la que el fan-out usa para escribir."""
    nota = _escena(toy_vault, _UN_BLOQUE_DOS_FUENTES)
    d = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("SNR > 50", "acota"),
                                              "2019Txt": ("sólo en HARPS", "acota")})
    ws.write(nota, d, fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    with pytest.raises(ws.SidecarError, match="desambiguá"):
        ws.resolve_conditions(nota, {ancla: "regimen — fila A"})
    r = ws.resolve_conditions(nota, {f"{ancla}:2019Txt": "regimen"})
    assert r["resueltas"] == 1
    por_bib = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert lb.condition_resolved(por_bib["2019Txt"].condition)
    assert not lb.condition_resolved(por_bib["2020Pdf"].condition), \
        "la dirección nombra UN par: la otra `acota` del mismo ancla sigue pendiente"
    # y el bibcode que no está en esa fila no resuelve nada por las dudas
    with pytest.raises(ws.SidecarError, match="no está"):
        ws.resolve_conditions(nota, {f"{ancla}:2011Otro": "regimen — fila A"})


def test_row_key_es_el_par_y_la_reescritura_NO_pisa_las_filas_vecinas(toy_vault):
    """El otro lado del mismo bug: `_rewrite_rows` indexaba los cambios por ancla, así que escribir
    una celda la escribía en TODAS las filas del bloque. Una función (`lb.row_key`) para las dos
    mitades, porque la regla duplicada ya divergió tres veces en este repo."""
    nota = _escena(toy_vault, _UN_BLOQUE_DOS_FUENTES)
    d = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("SNR > 50", "acota"),
                                              "2019Txt": ("la muestra es de 12", "contextualiza")})
    ws.write(nota, d, fecha="2026-03-01")
    filas = lb.verif_rows(nota)
    assert {lb.row_key(f) for f in filas} == {(filas[0].anchor, "2020Pdf"),
                                              (filas[0].anchor, "2019Txt")}
    assert lb.rows_addressed(filas, filas[0].anchor) == filas, "sin bibcode, la dirección es ambigua"
    assert [f.bibcode for f in lb.rows_addressed(filas, filas[0].anchor, "2019Txt")] == ["2019Txt"]
    assert lb.rows_addressed(filas, "0" * 10) == []
    # `--resolver` escribe por la misma clave: indexar por ancla le habría escrito la celda
    # resuelta también a la vecina del MISMO ancla
    r = ws.resolve_conditions(nota, {f"{filas[0].anchor}:2020Pdf": "regimen — fila A"})
    assert r["resueltas"] == 1, r
    por_bib = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert lb.condition_resolved(por_bib["2020Pdf"].condition)
    assert por_bib["2019Txt"].condition == "contextualiza: la muestra es de 12", \
        "la fila vecina del MISMO ancla queda como estaba"


def test_el_cli_de_condiciones_toma_una_nota_y_rehusa_el_par_MAL_FORMADO(toy_vault, capsys):
    """#427 — `--resolver <ancla>=<dónde>`: sin el `=` no resolvería nada y esto escribe en el
    artefacto que el lint lee, así que se rehúsa en vez de adivinar. Y no barre la bóveda: resolver
    una condición es una decisión POR PAR."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota")
    ws.write(nota, d, fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    assert ws.main(["--resolver", f"{ancla}=regimen — fila A", str(nota)]) == 0
    assert "1 condición(es)" in capsys.readouterr().out
    assert lb.verif_counts(lb.verif_rows(nota))["cond_acota_resueltas"] == 1
    assert ws.main(["--resolver", "sin-igual", str(nota)]) == 1
    assert "falta el `=`" in capsys.readouterr().out
    assert ws.main(["--resolver", f"{ancla}=bloque"]) == 2
    assert "UNA nota" in capsys.readouterr().out
    assert ws.main(["--resolver", f"{ancla}=bloque", str(cfg.verif_sidecar(nota))]) == 2


# ── #428 · un artefacto ya pagado tiene que poder consumirse ────────────────────────────────────

def test_from_acepta_VARIAS_rondas_y_encadena(toy_vault):
    """#428 — el fan-out es el paso caro (N subagentes leyendo PDFs). Con un solo `--from` había
    que encadenar N invocaciones a mano, y cuando una ronda no se podía pasar sola la única salida
    era re-pagarla o escribir el ensamblador a mano — que es lo que #403 existe para eliminar.
    Encadenar en memoria da byte a byte lo mismo que las N corridas sucesivas."""
    nota = _escena(toy_vault)
    r1 = _fanout(toy_vault, nota, {"2020Pdf": "no-soportada"}, ronda="r1")
    r2 = _fanout(toy_vault, nota, {"2020Pdf": "soportada"}, ronda="r2")
    ws.write(nota, r1, fecha="2026-03-01")
    ws.write(nota, r2, fecha="2026-03-02")
    serial = (nota.read_text(encoding="utf-8"), cfg.verif_sidecar(nota).read_text(encoding="utf-8"))

    cfg.verif_sidecar(nota).unlink()
    nota.write_text("---\ntags:\n- methods\n---\n" + CUERPO, encoding="utf-8")
    r = ws.write(nota, [r1, r2], fecha="2026-03-02")
    assert (nota.read_text(encoding="utf-8"),
            cfg.verif_sidecar(nota).read_text(encoding="utf-8")) == serial, \
        "dos `--from` encadenados == dos corridas sucesivas"
    assert r["rondas"] == 2
    assert "no-soportada→corregida" in serial[1], "la ronda 2 ANOTÓ sobre la 1 (#232)"


def test_from_DECLARA_las_anclas_muertas_en_vez_de_rechazar_la_ronda_entera(toy_vault):
    """#428 — el ancla es de BLOQUE: un par cuya ancla no cambió es demostrablemente sobre texto
    intacto, así que rechazar la ronda ENTERA es una decisión a nivel archivo sobre una propiedad
    que es a nivel par. Medido en una instancia: 3 rondas, 77 pares con veredicto vivo en 72 casos,
    y ninguna forma de escribirlos. ⛔ Es opt-in y DECLARADO (D-43): el descarte silencioso sería un
    lector tolerante; el operador ve qué quedó afuera y decide si re-verificarlo."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    datos = json.loads((d / "2020Pdf.json").read_text(encoding="utf-8"))
    datos["pares"].append({"ancla": "dead0dead0", "veredicto": "soportada",
                           "evidencia": '"otra cita" (p. 9)'})
    (d / "2020Pdf.json").write_text(json.dumps(datos), encoding="utf-8")
    (d / "_esperado.json").write_text(json.dumps(
        {"nota": nota.as_posix(), "fuentes": {"2020Pdf": 2, "2019Txt": 1}, "pares": 3}),
        encoding="utf-8")

    with pytest.raises(ws.SidecarError, match="dead0dead0"):
        ws.write(nota, d, fecha="2026-03-01")              # sin el flag: rehúsa, como hoy
    r = ws.write(nota, d, fecha="2026-03-01", descartar_muertas=True)
    assert r["descartadas"] == [("2020Pdf", "dead0dead0")]
    assert r["filas"] == 2, "los pares vivos SÍ se escriben"


def test_el_cli_de_from_multiple_declara_las_descartadas_y_el_mensaje_ofrece_la_salida(toy_vault, capsys):
    """#428 — sin el flag el mensaje de rehúse tiene que NOMBRAR los dos caminos, o el operador
    queda igual de trabado que antes (le pasó dos veces en una sesión, con el error ya anotado)."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    datos = json.loads((d / "2020Pdf.json").read_text(encoding="utf-8"))
    datos["pares"].append({"ancla": "dead0dead0", "veredicto": "soportada", "evidencia": '"x" (p. 9)'})
    (d / "2020Pdf.json").write_text(json.dumps(datos), encoding="utf-8")
    (d / "_esperado.json").write_text(json.dumps(
        {"nota": nota.as_posix(), "fuentes": {"2020Pdf": 2, "2019Txt": 1}, "pares": 3}),
        encoding="utf-8")
    assert ws.main([str(nota), "--from", str(d), "--fecha", "2026-03-01"]) == 1
    salida = capsys.readouterr().out
    assert "--descartar-anclas-muertas" in salida and "reverify_subset" in salida
    assert ws.main([str(nota), "--from", str(d), "--descartar-anclas-muertas",
                    "--fecha", "2026-03-01"]) == 0
    salida = capsys.readouterr().out
    assert "1 par(es) descartado(s)" in salida and "dead0dead0" in salida


def test_el_flag_con_CERO_muertas_declara_el_cero(toy_vault, capsys):
    """#428/D-43 — «0 descartadas» se declara: lo no evaluado y lo evaluado-en-cero piden acciones
    distintas, y acá el operador pidió explícitamente el descarte."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    assert ws.main([str(nota), "--from", str(d), "--descartar-anclas-muertas",
                    "--fecha", "2026-03-01"]) == 0
    assert "0 par(es) descartado(s)" in capsys.readouterr().out


def test_las_guardas_de__rewrite_rows_son_PRECONDICIONES_del_que_lo_llame(toy_vault):
    """#427 — `_rewrite_rows` es el punto de escritura de las dos modalidades de condición, y sus
    dos guardas son precondiciones para cualquier llamador futuro: sin hermano no hay filas que
    reescribir, y sin fecha en el encabezado re-fechar sería una decisión (D-4: resolver una
    condición no es re-verificar). Hoy ningún camino las alcanza —las dos modalidades salen antes
    si no hay cambios— así que se ejercen desde acá, que es lo que las mantiene medibles."""
    nota = _escena(toy_vault)
    with pytest.raises(ws.SidecarError, match="hermano"):
        ws._rewrite_rows(nota, {"a" * 10: "acota: x"}, None, False)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas (2026-03-01)", "## Verificación de citas"), encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="fecha"):
        ws._rewrite_rows(nota, {ancla: "acota: y"}, None, False)


def test_resolver_NO_escribe_si_el_lector_deja_de_reconocer_lo_que_escribe(toy_vault, monkeypatch):
    """#427 — «valida con el lector antes de escribir» es una guarda, no una frase: si la notación y
    su lector se separan otra vez (que es EXACTAMENTE el defecto que este issue arregla), esto
    rehúsa en vez de escribir una celda que después nadie va a poder contar."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    antes = nota.read_bytes()
    monkeypatch.setattr(lb, "condition_resolved", lambda c: False)
    with pytest.raises(ws.SidecarError, match="no se lee como resuelta"):
        ws.resolve_conditions(nota, {ancla: "regimen — fila A"})
    assert nota.read_bytes() == antes


def test_el_no_op_de_las_dos_modalidades_NO_pasa_por_el_escritor(toy_vault):
    """#427 — sin cambios no se toca el artefacto: la corrida vacía devuelve su conteo y sale, en
    vez de re-renderizar la tabla para escribir lo mismo. Es lo que hace barato encadenar el
    migrador sobre toda la bóveda (y lo que el dict de retorno declara: sin `fecha` no hubo
    escritura)."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    ws.resolve_conditions(nota, {ancla: "regimen — fila A"})
    assert ws.resolve_conditions(nota, {ancla: "regimen — fila A"}) == {"resueltas": 0, "filas": 2}


def test_el_cli_resuelve_de_verdad_y_el_dry_run_NO_escribe(toy_vault, capsys):
    """#427 — la modalidad `--resolver` por CLI, con efecto, y su `--dry-run`: dice qué haría sin
    tocar el artefacto, que es como se corre sobre una bóveda ajena."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    herm = cfg.verif_sidecar(nota)
    ancla = lb.verif_rows(nota)[0].anchor
    antes = herm.read_bytes()
    assert ws.main(["--resolver", f"{ancla}=regimen — fila A", "--dry-run", str(nota)]) == 0
    assert "dry-run" in capsys.readouterr().out and herm.read_bytes() == antes
    assert ws.main(["--resolver", f"{ancla}=regimen — fila A", str(nota)]) == 0
    assert lb.verif_counts(lb.verif_rows(nota))["cond_acota_resueltas"] == 1


def test_el_cli_de_condiciones_rehusa_la_nota_QUE_NO_EXISTE(toy_vault, capsys):
    """#427 — la ruta inexistente (un tipeo, o la nota que se renombró) se nombra; sin esto el
    error saldría desde adentro, sobre un archivo que nadie abrió."""
    assert ws.main(["--resolver", "a=bloque", str(cfg.WIKI / "no-existe.md")]) == 2
    assert "no es una nota" in capsys.readouterr().out


def test_450_la_cadena_se_parte_con_el_vocabulario_COMPLETO_de_separadores():
    """#450 — `append_round_verdict` (ex `chained_verdict`, AUD-442) abría la celda a mano sobre `→` y el separador real incluye `->`,
    `—`, `:` y `(` (`lb._RESOLUCION_SEP`): una celda escrita con cualquiera de ésos se extendía
    repitiendo el veredicto que ya tenía. ⚠ Su pregunta NO es «cuál rige» sino «qué se escribió
    último»: una fila resuelta que vuelve a fallar SÍ se extiende, y así queda abierta."""
    assert ws.append_round_verdict("no-soportada→corregida", "no-soportada") == \
        "no-soportada→corregida→no-soportada"
    assert lb.resueltos("no-soportada→corregida→no-soportada") is False, "y queda ABIERTA"
    assert ws.append_round_verdict("contradice", "contradice") == "contradice", "no se repite"
    assert ws.append_round_verdict("soportada -> contradice", "contradice") == "soportada -> contradice"
    assert ws.append_round_verdict(None, "soportada") == "soportada"


def test_451_la_condicion_de_una_ronda_posterior_NO_se_pierde(toy_vault):
    """⛔ #451 — `chained_condition` comparaba por CLASE, así que **cualquier** `acota` que cayera
    sobre una fila cuya `acota` ya estaba resuelta se descartaba; y la fila re-anclada (#407) copiaba
    la condición previa sin mirar la ronda. Medido en una instancia: **55 condiciones `acota` de una
    ronda de 425 pares no llegaron a su fila** —`rv-doppler` 37, `harps-drs` 9, `hd_40307` 4,
    `ica-ruido` 3, `ica` 1—, una de ellas diciendo que la nota se contradice consigo misma, bajo una
    celda que publicaba «resuelta»."""
    # (a) camino 1: la fila tiene una `acota` RESUELTA y la ronda trae OTRA
    nota = _escena(toy_vault)
    d1 = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("sólo con SNR > 50", "acota"),
                                               "2019Txt": ("la muestra es de 12", "contextualiza")})
    ws.write(nota, d1, fecha="2026-03-01")
    ancla = {f.bibcode: f.anchor for f in lb.verif_rows(nota)}["2020Pdf"]
    ws.resolve_conditions(nota, {f"{ancla}:2020Pdf": "regimen"})
    assert lb.condition_resolved({f.bibcode: f for f in lb.verif_rows(nota)}["2020Pdf"].condition)

    d2 = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("la fotometría nunca entró", "acota"),
                                               "2019Txt": ("la muestra es de 12", "contextualiza")},
                             ronda="r2")
    r = ws.write(nota, d2, fecha="2026-03-02")
    fila = {f.bibcode: f for f in lb.verif_rows(nota)}["2020Pdf"]
    assert "la fotometría nunca entró" in fila.condition, "la condición nueva ENTRA"
    assert "acota→resuelta: regimen" in fila.condition, "la resolución firmada se conserva"
    assert not lb.condition_resolved(fila.condition), \
        "rige el último eslabón (#450): la fila vuelve a contar como PENDIENTE"
    assert lb.verif_counts(lb.verif_rows(nota))["cond_acota_resueltas"] == 0

    # re-correr el escritor sobre el MISMO fan-out es un no-op: la cadena no se colapsa
    antes = fila.condition
    ws.write(nota, d2, fecha="2026-03-03")
    assert {f.bibcode: f for f in lb.verif_rows(nota)}["2020Pdf"].condition == antes

    # y la ronda que NO declara condición sobre una fila resuelta se DECLARA, no se supone
    ws.resolve_conditions(nota, {f"{fila.anchor}:2020Pdf": "regimen — otra fila"})
    d3 = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("", ""),
                                               "2019Txt": ("la muestra es de 12", "contextualiza")},
                             ronda="r3")
    r = ws.write(nota, d3, fecha="2026-03-04")
    assert [(b, por) for b, _a, _c, por in r["cond_fuera"]] == \
        [("2020Pdf", "la ronda no declaró condición y la fila tiene una resuelta")]
    assert "la fotometría nunca entró" in \
        {f.bibcode: f for f in lb.verif_rows(nota)}["2020Pdf"].condition
    # `cond_fuera` es opcional: sobre ESTE mismo caso, sin la lista el armador no revienta
    ws.build_rows(nota, nota.read_text(encoding="utf-8"), ws.load_fanout(d3), lb.verif_rows(nota))


def test_451_la_fila_RE_ANCLADA_recibe_la_condicion_de_la_ronda(toy_vault):
    """⛔ #451, camino 2 — el ciclo normal (resolver → editar → re-anclar, #282) mueve el ancla, así
    que el juicio de la ronda quedaba «muerto» y la fila se rearmaba copiando veredicto y condición
    viejos: cada corrección dejaba ciega a la fila para la ronda siguiente. Medido: las 9 de
    `harps-drs`, con `contextualiza` en la fila y `acota` en el JSON. La igualdad es EXACTA (el
    ancla de la fila previa) y nunca cruza `bibcode`: no resucita un ancla muerta cualquiera."""
    nota = _escena(toy_vault)
    d1 = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("la muestra es de 12", "contextualiza"),
                                               "2019Txt": ("la muestra es de 12", "contextualiza")})
    ws.write(nota, d1, fecha="2026-03-01")
    viejo = {f.bibcode: f.anchor for f in lb.verif_rows(nota)}["2020Pdf"]
    # el fan-out de la ronda 2 se arma con el ancla VIEJA, y recién después se edita la prosa
    d2 = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("sólo con SNR > 50", "acota"),
                                               "2019Txt": ("la muestra es de 12", "contextualiza")},
                             ronda="r2")
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "El período es de 34.5 días", "El período es de 34.5 días (HARPS)"), encoding="utf-8")
    assert {f.bibcode: f.anchor for f in lb.verif_rows(nota)}["2020Pdf"] == viejo, \
        "la fila todavía lleva el ancla vieja: es justo lo que #407 re-ancla"
    assert lb.pairs_of(nota.read_text(encoding="utf-8"))[0].anchor != viejo, "el ancla SE MOVIÓ"

    r = ws.write(nota, d2, fecha="2026-03-02")     # sin `--descartar-anclas-muertas`: no rehúsa
    assert r["descartadas"] == [], "no es un ancla muerta: es el mismo par, re-anclado"
    fila = {f.bibcode: f for f in lb.verif_rows(nota)}["2020Pdf"]
    assert fila.condition == "acota: sólo con SNR > 50", "la condición de la ronda ENTRA"
    assert fila.anchor != viejo, "y la fila queda re-anclada al bloque de hoy"


def test_492_la_pagina_de_la_EVIDENCIA_distinta_de_la_del_cuerpo_se_avisa(toy_vault, capsys):
    """#492 — las dos columnas que nadie cruzaba. Medido en una nota real: el hermano decía
    «(p. 1209)» en su *Evidencia* para un par cuyo cuerpo decía «(p. 1210)», a la vista de
    cualquiera. ⛔ Avisa y NO reescribe: cuál de las dos vale lo decide quien abra el PDF, y la que
    el consumidor copia es la del cuerpo."""
    cuerpo = ("# Concepto\n\nEl período es de 34.5 días (p. 1210) [[2020Pdf]].\n\n"
              "La amplitud es 2.5 m/s (p. 7) [[2019Txt]].\n")
    nota = _escena(toy_vault, cuerpo)
    d = _fanout(toy_vault, nota, {})       # la evidencia del fan-out cita siempre «(p. 4)»
    r = ws.write(nota, d, fecha="2026-03-01")
    fuera = {b: (c, e) for b, _a, c, e in r["pag_fuera"]}
    assert fuera == {"2020Pdf": (["1210"], ["4"]), "2019Txt": (["7"], ["4"])}
    assert ws.main([str(nota), "--from", str(d), "--dry-run"]) == 0
    salida = capsys.readouterr().out
    assert "PÁGINA de la evidencia distinta" in salida and "cuerpo p. 1210" in salida


def test_492_sin_localizador_en_un_lado_no_hay_contradiccion(toy_vault):
    """El control: un cuerpo que no cita página no contradice a la evidencia que sí —no dice nada—,
    y una evidencia que cita la misma página tampoco. Un aviso que se imprime siempre se deja de
    leer."""
    nota = _escena(toy_vault)                      # `CUERPO` no lleva localizador
    r = ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    assert r["pag_fuera"] == []
    nota2 = _escena(toy_vault, "# Concepto\n\nEl período es de 34.5 días (p. 4) [[2020Pdf]].\n")
    r2 = ws.write(nota2, _fanout(toy_vault, nota2, {}, ronda="r2"), fecha="2026-03-01")
    assert r2["pag_fuera"] == []
    # …y una EVIDENCIA sin página sobre un cuerpo que sí la cita tampoco contradice: no dice nada
    nota3 = _escena(toy_vault, "# Concepto\n\nEl período es de 34.5 días (p. 9) [[2020Pdf]].\n")
    d3 = _fanout(toy_vault, nota3, {}, ronda="r3", evidencia='"cita textual sin localizador"')
    r3 = ws.write(nota3, d3, fecha="2026-03-01")
    assert r3["pag_fuera"] == []
    # ⛔ y el modo que NO pide la lista (`--reanclar`, #480) no revienta por no pedirla, ni
    # siquiera sobre el par que SÍ discrepa
    nota4 = _escena(toy_vault, "# Concepto\n\nEl período es de 34.5 días (p. 9) [[2020Pdf]].\n")
    d4 = _fanout(toy_vault, nota4, {}, ronda="r4")           # la evidencia cita «(p. 4)»
    ws.write(nota4, d4, fecha="2026-03-01")
    texto = nota4.read_text(encoding="utf-8")
    assert ws.build_rows(nota4, texto, ws.load_fanout(d4), lb.verif_rows(nota4))


# ── #499 · el arrastre se DECLARA en el encabezado ──────────────────────────────────────────────

def test_499_reanclar_DECLARA_el_arrastre_aunque_no_mueva_ninguna_fila(toy_vault, capsys):
    """#499 — el caso medido en la instancia: el hermano YA estaba en sincronía (`0 re-ancladas`,
    las nueve notas) y lo que faltaba era el declarante, así que estampar el sufijo sólo cuando algo
    se mueve dejaría el defecto exactamente donde está. La fecha de verificación no se toca."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    hoy = dt.date.today().isoformat()
    assert ws.main([str(nota), "--reanclar", "--dry-run"]) == 0
    assert cfg.reanchor_date(nota.read_text(encoding="utf-8")) is None, "dry-run no escribe"
    assert ws.main([str(nota), "--reanclar"]) == 0
    out = capsys.readouterr().out
    assert "0 re-anclada(s)" in out and f"re-anclado {hoy}" in out, out
    texto = nota.read_text(encoding="utf-8")
    assert cfg.verification_date(texto) == (True, "2026-03-01"), "la de verificación NO se mueve"
    assert cfg.reanchor_date(texto) == hoy
    assert ws.main([str(nota), "--reanclar"]) == 0
    assert nota.read_text(encoding="utf-8") == texto, "idempotente: el mismo arrastre el mismo día"


def test_499_el_arrastre_lo_BORRA_la_ronda_y_lo_CONSERVAN_los_reescritores(toy_vault):
    """Qué modo hace qué con el declarante, y por qué: una ronda de fan-out (`--from`) VERIFICÓ, y
    una verificación nueva supersede el arrastre; `--resolver` y `--restamp-section` no leyeron
    nada, así que el arrastre que alguien firmó sigue vigente y tienen que llevarlo."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {}, ronda="r1", condicion="SNR > 50", cond_tipo="acota")
    ws.write(nota, d, fecha="2026-03-01")
    assert ws.main([str(nota), "--reanclar"]) == 0
    hoy = cfg.reanchor_date(nota.read_text(encoding="utf-8"))
    assert hoy is not None

    ws.restamp_section(nota)
    assert cfg.reanchor_date(nota.read_text(encoding="utf-8")) == hoy, "re-estampar no verifica"
    ancla = lb.verif_rows(nota)[0].anchor
    ws.resolve_conditions(nota, {ancla: "regimen"})
    assert cfg.reanchor_date(nota.read_text(encoding="utf-8")) == hoy, "resolver no verifica"
    assert cfg.verification_date(nota.read_text(encoding="utf-8"))[1] == "2026-03-01"

    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r2"), fecha="2026-03-05")
    texto = nota.read_text(encoding="utf-8")
    assert cfg.reanchor_date(texto) is None, "la ronda nueva BORRA el arrastre: se verificó de nuevo"
    assert cfg.verification_date(texto) == (True, "2026-03-05")


# ── INV-161 · la barrera del fan-out de verificación (AUD-437) ────────────────────────────────────

def test_el_par_que_el_fanout_NO_devolvio_lo_nombra_la_barrera_y_no_cierra(toy_vault):
    # @inv INV-161
    """AUD-437 (D-9): el subagente que no escribió su JSON deja un directorio VÁLIDO en forma. La
    barrera lo nombra contra el plan (#369). Hasta AUD-478 el escritor re-corría sólo la FORMA
    (#259) y armaba 1 fila sobre 2 pares sin quejarse; hoy re-corre también el conteo contra el
    plan y rehúsa."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    (d / "2019Txt.json").unlink()
    pares, errores = check_verify_fanout.check_dir(d)
    assert errores == [], "la forma no lo ve: por eso existe el conteo"
    plan = json.loads((d / check_verify_fanout.MANIFEST).read_text(encoding="utf-8"))
    faltan = check_verify_fanout.manifest_errors(pares, plan, None)
    assert any("2019Txt" in e for e in faltan), faltan
    assert check_verify_fanout.pair_count_errors(pares, plan["pares"]), "el conteo contra el plan tampoco cierra"

    # AUD-478 — el escritor re-corre la MISMA barrera, conteo contra el plan incluido: no arma 1
    # fila sobre 2 pares. Y no escribe nada: ni hermano ni cabecera.
    with pytest.raises(ws.SidecarError, match="2019Txt"):
        ws.write(nota, d, fecha="2026-03-01")
    assert not cfg.verif_sidecar(nota).exists()


# ── INV-82 · la fecha del bloque de verificación (AUD-428, AUD-467) ───────────────────────────────

def test_617_la_ronda_PARCIAL_conserva_la_fecha_y_se_declara_al_lado(toy_vault):
    # @inv INV-82
    """#617 (antes AUD-428): la fecha del bloque dice cuándo se verificó LA NOTA. Una ronda que
    juzga una parte (`verify_fanout --anclas`/`--fuentes`) la CONSERVA y se declara al lado,
    `· ronda parcial AAAA-MM-DD`, como el re-anclaje (#499); lo que no juzgó se arrastra con su
    veredicto y su ancla (D-4). La ronda que juzga todo re-fecha y borra el sufijo."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    antes = {r.bibcode: (r.anchor, r.verdict) for r in lb.verif_rows(nota)}
    d2 = _fanout(toy_vault, nota, {}, ronda="r2")
    _acotar(d2, "2019Txt")                             # la ronda juzga sólo 2020Pdf
    r = ws.write(nota, d2, fecha="2026-03-05")
    assert r["juzgadas"] == 1 and r["arrastradas"] == 1 and r["parcial"], r
    texto = nota.read_text(encoding="utf-8")
    assert cfg.verification_date(texto) == (True, "2026-03-01"), "la fecha de la nota no se mueve"
    assert "(2026-03-01 · ronda parcial 2026-03-05)" in texto
    assert cfg.reanchor_date(texto) == "2026-03-05", "el lint compara contra la mayor"
    despues = {r.bibcode: (r.anchor, r.verdict) for r in lb.verif_rows(nota)}
    assert despues["2019Txt"] == antes["2019Txt"], "la fila arrastrada lleva su ancla y su veredicto"
    # re-estampar no verifica: el sufijo se conserva con su rótulo
    ws.restamp_section(nota)
    assert "· ronda parcial 2026-03-05)" in nota.read_text(encoding="utf-8")
    # la ronda que juzga TODO re-fecha y borra el sufijo
    r = ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r3"), fecha="2026-03-09")
    texto = nota.read_text(encoding="utf-8")
    assert not r["parcial"] and cfg.verification_date(texto) == (True, "2026-03-09")
    assert "ronda parcial" not in texto and cfg.reanchor_date(texto) is None


def test_653_el_par_NUEVO_que_la_ronda_no_juzgo_la_hace_PARCIAL(toy_vault):
    # @inv INV-82
    """AUD-653 — #617 compared the judged set against the ROWS, and a body pair added after the
    last round has no row: a round that skipped it re-dated the block as a full verification over
    a pair nobody ever judged. The set is the body's pairs."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    mk_note(cfg.PAPERS, "2018New", {"tags": ["paper"], "bibcode": "2018New"})
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas", "Una afirmación agregada después [[2018New]].\n\n"
        "## Verificación de citas", 1), encoding="utf-8")
    r = ws.write(nota, _acotar(_fanout(toy_vault, nota, {}, ronda="r2"), "2018New"),
                 fecha="2026-03-05")
    texto = nota.read_text(encoding="utf-8")
    assert r["parcial"] and cfg.verification_date(texto) == (True, "2026-03-01")
    assert "(2026-03-01 · ronda parcial 2026-03-05)" in texto


def test_686_la_PRIMERA_ronda_acotada_se_declara_parcial(toy_vault):
    # @inv INV-82
    """#686 (AUD-695) — `parcial` exigía un hermano previo, así que la PRIMERA ronda de una nota
    acotada por `--fuentes`/`--anclas` fechaba el bloque como verificación completa sobre un
    cuerpo con pares que nadie juzgó. Sin previa no hay fecha vieja que conservar: la cabecera
    lleva la de la ronda y `· ronda parcial`. La primera ronda COMPLETA no lleva la marca."""
    nota = _escena(toy_vault)
    r = ws.write(nota, _acotar(_fanout(toy_vault, nota, {}), "2019Txt"), fecha="2026-03-01")
    texto = nota.read_text(encoding="utf-8")
    assert r["parcial"] and r["filas"] == 1 and r["pares_cuerpo"] == 2, r
    assert "(2026-03-01 · ronda parcial 2026-03-01)" in texto, texto
    assert cfg.reanchor_date(texto) == "2026-03-01"
    # la misma nota, sin hermano otra vez: la primera ronda COMPLETA no lleva la marca
    cfg.verif_sidecar(nota).unlink()
    nota.write_text(texto.split("\n## Verificación de citas")[0] + "\n", encoding="utf-8")
    r = ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r2"), fecha="2026-03-02")
    texto = nota.read_text(encoding="utf-8")
    assert not r["parcial"] and "ronda parcial" not in texto, texto
    assert cfg.verification_date(texto) == (True, "2026-03-02")


def test_661_la_ronda_ACOTADA_con_fixes_no_arrastra_el_par_que_un_fix_reescribio(toy_vault, tmp_path):
    # @inv INV-82
    """#661 · AUD-682 — a round scoped by `--anclas`/`--fuentes` that leaves out a pair a fix
    rewrote carried its row with the OLD verdict and the NEW anchor, and the lint compares against
    the `· ronda parcial` date: the rewritten claim read as verified. Same rule as #646/#653: with
    `--fixes` that row stays as it was —old anchor, the lint reports it expired— until a round
    judges it."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r1"), fecha="2026-03-01")
    vieja = {r.bibcode: r for r in lb.verif_rows(nota)}["2019Txt"]
    viejo, nuevo = "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud medida es 2.5 m/s [[2019Txt]]."
    nota.write_text(nota.read_text(encoding="utf-8").replace(viejo, nuevo), encoding="utf-8")
    fixes = tmp_path / "fixes"
    fixes.mkdir()
    (fixes / "2019Txt.json").write_text(json.dumps(
        {"bibcode": "2019Txt", "fixes": [{"n": 1, "viejo": viejo, "nuevo": nuevo}]}), encoding="utf-8")
    d2 = _acotar(_fanout(toy_vault, nota, {}, ronda="r2"), "2019Txt")   # juzga sólo 2020Pdf
    assert {r.bibcode: r for r in ws.build_rows(nota, nota.read_text(encoding="utf-8"),
                                                ws.load_fanout(d2), lb.verif_rows(nota))
            }["2019Txt"].anchor != vieja.anchor, "control: sin --fixes la cobertura lo re-ancla"
    assert ws.main([str(nota), "--from", str(d2), "--fixes", str(fixes), "--fecha", "2026-03-05"]) == 0
    r = {r.bibcode: r for r in lb.verif_rows(nota)}["2019Txt"]
    assert (r.anchor, r.verdict) == (vieja.anchor, vieja.verdict), "queda tal cual: el lint la da vencida"
    assert "ronda parcial 2026-03-05" in nota.read_text(encoding="utf-8")
    roto = tmp_path / "roto"
    roto.mkdir()
    (roto / "x.json").write_text(json.dumps(
        {"bibcode": "2019Txt", "fixes": [{"n": 1, "viejo": "a", "nuevo": "nada de esto"}]}), encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="#646"):
        ws.write(nota, d2, fecha="2026-03-06", fixes=roto)


def test_re_anclar_el_MISMO_dia_de_la_verificacion_NO_estampa_el_sufijo(toy_vault):
    # @inv INV-82
    """AUD-467 (F-13): `· re-anclado AAAA-MM-DD` declara un arrastre POSTERIOR a la verificación.
    Re-anclar el mismo día no agrega información —la fecha ya es ésa— y el sufijo duplicaría la
    fecha en el encabezado. El mutante `if reanclado` (sin `!= fecha`) sobrevivía la suite."""
    nota = _escena(toy_vault)
    hoy = dt.date.today().isoformat()
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha=hoy)
    r = ws.reanchor(nota)
    texto = nota.read_text(encoding="utf-8")
    assert r["reanclado"] is None
    assert "re-anclado" not in texto and cfg.reanchor_date(texto) is None
    assert cfg.verification_date(texto) == (True, hoy)


def test_510_chained_condition_sin_condicion_sobre_cadena_pendiente_vuelve_al_eslabon_anterior():
    """#510 — el caso medido: tres rondas acotadas seguidas; la segunda encadena y la tercera no
    declara condición. La celda vuelve a la resolución firmada y el lint la lee como tal."""
    b = ws.chained_condition("acota→resuelta: en el bloque · vieja", "acota: nueva")
    assert b == "acota→resuelta: en el bloque · vieja ⟂ acota: nueva"
    for vacio in ("—", ""):
        c = ws.chained_condition(b, vacio)
        assert c == "acota→resuelta: en el bloque · vieja", c
        assert lb.condition_kind(lb.current_condition(c)) == "acota" and lb.condition_resolved(c)


def test_522_la_ronda_que_limpia_ANOTA_la_resolucion_y_el_lint_publica_la_pelada(toy_vault):
    """⛔ #522 — `append_round_verdict` concatenaba `contradice→soportada` pelado: `verif_counts` la
    archiva como soportada y la contradicción sale de la cabecera («0 contradicen»). La ronda que
    limpia anota `→corregida` (`lb.chained_verdict`), y una cadena ya resuelta no se extiende."""
    assert ws.append_round_verdict("contradice", "soportada") == "contradice→corregida"
    assert ws.append_round_verdict("soportada→contradice", "soportada") == \
        "soportada→contradice→corregida"
    assert ws.append_round_verdict("contradice→corregida", "soportada") == "contradice→corregida"
    assert ws.append_round_verdict("no-soportada→la fuente es un contraste", "soportada") == \
        "no-soportada→la fuente es un contraste", "la anotación libre (#316) no se pisa"
    assert ws.append_round_verdict("soportada", "contradice") == "soportada→contradice"
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "contradice"}, ronda="r1"),
             fecha="2026-03-01")
    herm = cfg.verif_sidecar(nota)
    herm.write_text(herm.read_text(encoding="utf-8").replace("| contradice |",
                                                             "| contradice→soportada |", 1),
                    encoding="utf-8")
    ws.restamp_section(nota)
    assert lb.verif_counts(lb.verif_rows(nota))["contradicen"] == 0, "la forma pelada blanquea"
    est = lint.collect().por_clave("verif_estructura").items
    # la forma pelada la sigue publicando el lint, con su salida viva (re-verificar)
    assert any("sin anotar la resolución" in str(x) and "verify-citations" in str(x)
               for x in est), est


def test_refutar_extraccion_ANOTA_add_only_idempotente_y_rehusa_lo_que_no_se_refuto(toy_vault):
    """#526 — el `contradice` que nació en la EXTRACCIÓN se resolvió en la nota, pero el JSON
    inmutable (#311) lo seguía diciendo y `contrast` lo servía pegable. La anotación es ADD-ONLY
    (el texto refutado queda, precedente `_paginacion`, #436), converge en la segunda corrida y
    rehúsa el par que nunca fue refutado o el texto que ninguna extracción lleva."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "contradice"}), fecha="2026-03-01")
    ancla = next(f.anchor for f in lb.verif_rows(nota) if f.bibcode == "2020Pdf")
    otra = next(f.anchor for f in lb.verif_rows(nota) if f.bibcode == "2019Txt")
    (cfg.EXTRACCION / "s").mkdir(parents=True, exist_ok=True)
    jf = cfg.EXTRACCION / "s" / "2020Pdf.json"
    jf.write_text(json.dumps({"bibcode": "2020Pdf", "ejes": {"m": "grilla ALEATORIA fina"},
                              "ground_truth": [{"que": "grilla aleatoria", "valor": "x"}]}),
                  encoding="utf-8")
    r = ws.refute_extraction(nota, f"{ancla}:2020Pdf", "grilla aleatoria", "p. 5 dice adaptativa")
    data = json.loads(jf.read_text(encoding="utf-8"))
    assert data["ground_truth"][0]["que"] == "grilla aleatoria", "add-only: el texto queda"
    [e] = data["_refutado"]
    assert e["por"] == f"concepto.verif#{ancla}" and e["campos"] == ["ejes.m", "ground_truth[0].que"]
    assert len(r["tocadas"]) == 1
    antes = jf.read_bytes()
    assert ws.refute_extraction(nota, ancla, "grilla aleatoria", "otra vez")["ya"] == [jf]
    assert jf.read_bytes() == antes, "anotar dos veces converge"
    with pytest.raises(ws.SidecarError, match="nunca fue"):
        ws.refute_extraction(nota, otra, "grilla aleatoria", "m")
    with pytest.raises(ws.SidecarError, match="ninguna extracción"):
        ws.refute_extraction(nota, ancla, "texto que no está", "m")
    assert ws.main([str(nota), "--refutar-extraccion", ancla, "--texto", "grilla aleatoria"]) == 1
    with pytest.raises(ws.SidecarError, match="nombra 0"):
        ws.refute_extraction(nota, "ffffffffff", "grilla aleatoria", "m")
    with pytest.raises(ws.SidecarError, match="obligatorios"):
        ws.refute_extraction(nota, ancla, "grilla aleatoria", " ")
    with pytest.raises(ws.SidecarError, match="obligatorios"):
        ws.refute_extraction(nota, ancla, " ", "m")
    (cfg.EXTRACCION / "s" / "lista.json").write_text("[1]", encoding="utf-8")
    # la extracción de OTRO paper con el mismo texto, y un JSON roto, no se tocan
    otro = cfg.EXTRACCION / "s" / "2019Txt.json"
    otro.write_text(json.dumps({"bibcode": "2019Txt", "ejes": {"m": "grilla aleatoria"}}),
                    encoding="utf-8")
    (cfg.EXTRACCION / "s" / "roto.json").write_text("{", encoding="utf-8")
    ws.refute_extraction(nota, ancla, "grilla aleatoria", "tercera")
    assert "_refutado" not in json.loads(otro.read_text(encoding="utf-8"))
    assert ws.main(["no-existe.md", "--refutar-extraccion", ancla]) == 2
    assert ws.main(["--refutar-extraccion", ancla]) == 2
    assert ws.main([str(nota.with_suffix("")) + ".verif.md", "--refutar-extraccion", ancla]) == 2



def test_694_refutar_extraccion_con_reason_de_plantilla_o_booleano_rehusa(toy_vault):
    """#694 — `--reason` goes through `cfg.declared_motive` (#545): the template or a bare
    affirmative would land in the immutable extraction as the motive of the refutation.
    @inv INV-167"""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "contradice"}), fecha="2026-03-01")
    ancla = next(f.anchor for f in lb.verif_rows(nota) if f.bibcode == "2020Pdf")
    (cfg.EXTRACCION / "s").mkdir(parents=True, exist_ok=True)
    jf = cfg.EXTRACCION / "s" / "2020Pdf.json"
    jf.write_text(json.dumps({"bibcode": "2020Pdf", "ejes": {"m": "grilla aleatoria"}}),
                  encoding="utf-8")
    for falso in ("<motivo>", "true", "sí"):
        with pytest.raises(ws.SidecarError, match="obligatorios"):
            ws.refute_extraction(nota, ancla, "grilla aleatoria", falso)
    assert "_refutado" not in json.loads(jf.read_text(encoding="utf-8"))

# ── G2 · auditoría 2026-09-27 · la cadena de verificación ───────────────────────────────────────

@pytest.mark.parametrize("linea", [
    "> Nota del agente: el par 3 se re-verificó a mano contra la p. 7.",
    "| decisión | la fila 4 queda como disputa |",
    "### Observaciones: el par 2 depende de la tabla 3",
])
def test_AUD493_la_prosa_que_empieza_con_marca_de_bloque_tambien_REHUSA(toy_vault, linea):
    """AUD-493 — `_lost_prose` salteaba toda línea que empezara con `#`, `>` o `|` suponiendo que
    eran el encabezado, el puntero y la tabla; la tabla vive en el hermano (#344) y el puntero es
    una línea conocida, así que un blockquote, una fila o un sub-encabezado escritos a mano se
    borraban sin rehusar (INV-162)."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    _con_triage(nota, "Omisiones en transcripciones: " + ws.PENDIENTE,
                "Omisiones en transcripciones: " + ws.PENDIENTE + "\n\n" + linea)
    antes = nota.read_bytes()
    with pytest.raises(ws.SidecarError, match="se perdería"):
        ws.write(nota, d, fecha="2026-03-01")
    assert nota.read_bytes() == antes, "rehusó y NO escribió"


def test_AUD494_el_ancla_REPETIDA_con_el_conteo_justo_no_pasa_la_barrera(toy_vault):
    """AUD-494 — un JSON que trae la CANTIDAD de pares del plan con un ancla repetida (juzgó un par
    dos veces y otro nunca) pasaba la barrera, y el escritor armaba el hermano sin ese par
    diciendo `juzgadas` = todos. Las anclas se cruzan contra las del plan."""
    nota = _escena(toy_vault, CUERPO + "\nEl período se confirma en 34.4 días [[2020Pdf]].\n")
    d = _fanout(toy_vault, nota, {})
    f = d / "2020Pdf.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    assert len(data["pares"]) == 2
    data["pares"][1]["ancla"] = data["pares"][0]["ancla"]
    f.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="ancla"):
        ws.write(nota, d, fecha="2026-03-01")
    assert not cfg.verif_sidecar(nota).exists()


@pytest.mark.parametrize("contenido", ["{}", "null", "[1]", '{"nota": "x.md"}'])
def test_AUD495_el_manifiesto_VACIO_o_MAL_FORMADO_no_es_un_verde(toy_vault, contenido):
    """AUD-495 — `_esperado.json` = `{}` salía ✅ sin aviso (la rama `if not manifest` lo leía como
    «el plan se cumplió») y `[1]` reventaba con `AttributeError`. Un plan presente que no se deja
    leer como plan no se cumple: se rehúsa nombrándolo."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    (d / "2019Txt.json").unlink()
    (d / check_verify_fanout.MANIFEST).write_text(contenido, encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="_esperado"):
        ws.write(nota, d, fecha="2026-03-01")


def test_AUD506_restamp_dry_run_NO_cuenta_como_cambiada_la_nota_en_sincronia(toy_vault):
    """AUD-506 — `"cambio": dry_run or …` anunciaba «se re-estamparía» sobre toda nota con hermano.
    El preview dice lo que la corrida real haría: nada, sobre una nota ya en sincronía."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    assert ws.restamp_section(nota)["cambio"] is False, "el fixture: ya en sincronía"
    assert ws.restamp_section(nota, dry_run=True)["cambio"] is False
    resumen = lb.verif_summary(lb.verif_rows(nota))
    nota.write_text(nota.read_text(encoding="utf-8").replace(resumen, "0 pares"), encoding="utf-8")
    antes = nota.read_bytes()
    assert ws.restamp_section(nota, dry_run=True)["cambio"] is True, "y el que sí cambia, lo dice"
    assert nota.read_bytes() == antes, "sin escribir"


def test_AUD534_sin_argumentos_el_mensaje_nombra_TODOS_los_modos(capsys):
    """AUD-534 — el mensaje nombraba 2 de los modos."""
    assert ws.main([]) == 2
    out = capsys.readouterr().out
    for modo in ("--from", "--restamp-section", "--reanclar", "--resolver",
                 "--reclasificar", "--refutar-extraccion"):
        assert modo in out, (modo, out)


def test_AUD543_la_ronda_acotada_NO_pierde_el_contradice_y_la_siguiente_ANOTA(toy_vault):
    """AUD-543 — una fila `contradice` sobre un bloque corregido no se lleva a la afirmación nueva
    (#539), pero la ronda acotada que no la juzgó la BORRABA: el hermano decía «0 contradicen» y la
    ronda siguiente escribía `soportada` pelado en vez de `contradice→corregida` (#232). La fila
    queda con SU ancla (vencida por edición, que es verdad) hasta que una ronda la juzgue."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "contradice"}, ronda="r1"), fecha="2026-03-01")
    ancla_vieja = next(f.anchor for f in lb.verif_rows(nota) if f.bibcode == "2020Pdf")
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "El período es de 34.5 días [[2020Pdf]].", "El período es de 34.6 días [[2020Pdf]]."),
        encoding="utf-8")
    ws.write(nota, _acotar(_fanout(toy_vault, nota, {}, ronda="r2"), "2020Pdf"), fecha="2026-03-02")
    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2020Pdf"].verdict == "contradice" and filas["2020Pdf"].anchor == ancla_vieja
    assert any("2020Pdf" in m and "por edición" in m
               for _s, m in lint.collect().por_clave("stale_pairs").items)
    ws.write(nota, _fanout(toy_vault, nota, {}, ronda="r3"), fecha="2026-03-03")
    filas = {f.bibcode: f for f in lb.verif_rows(nota)}
    assert filas["2020Pdf"].verdict == "contradice→corregida", filas["2020Pdf"].verdict
    assert len(lb.verif_rows(nota)) == 2, "la fila vieja se consumió: no quedan dos"


def test_AUD546_el_rehuse_de_resolver_NO_manda_a_editar_a_mano(toy_vault):
    """AUD-546 — el mensaje mandaba «editá el hermano a mano», justo lo que el skill prohíbe (#427)."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    ws.resolve_conditions(nota, {ancla: "regimen — fila A"})
    with pytest.raises(ws.SidecarError) as exc:
        ws.resolve_conditions(nota, {ancla: "regimen — fila B"})
    assert "editá el hermano a mano" not in str(exc.value) and "ya declara" in str(exc.value)


@pytest.mark.parametrize("veredicto", ["no verificable por extracción", "parcial", "soportada?"])
def test_AUD480_la_barrera_RECHAZA_el_veredicto_fuera_del_vocabulario_del_fanout(toy_vault, veredicto):
    """AUD-480 — la barrera validaba la forma y nunca el valor: `no verificable por extracción`
    (que el juez no puede producir, #223) o un typo pasaban y llegaban a la celda."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {"2020Pdf": veredicto})
    errs = check_verify_fanout.check_dir(d)[1]
    assert any("2020Pdf.json" in e and "veredicto" in e for e in errs), errs
    with pytest.raises(ws.SidecarError, match="veredicto"):
        ws.write(nota, d, fecha="2026-03-01")


def test_AUD535_fecha_en_un_modo_que_no_la_honra_REHUSA(toy_vault, capsys):
    """AUD-535 — `--refutar-extraccion` fecha la anotación con hoy: aceptaba `--fecha` y la
    ignoraba en silencio. Un flag aceptado que no hace nada se lee como hecho; el modo que no la
    honra rehúsa (como #507). El otro modo de AUD-535, `--migrate-verdict-chain`, lo borró #624
    (#660 · AUD-672: su caso pasaba por el `unrecognized arguments` de argparse, con `--fecha` en
    la línea de usage), así que el error se lee por su texto, no por el nombre del flag."""
    # @inv INV-169
    with pytest.raises(SystemExit) as e:
        ws.main(["--refutar-extraccion", "abc123:2020X", "--texto", "t", "--reason", "r",
                 "--fecha", "2026-03-01"])
    assert e.value.code == 2
    assert "no aplica a `--refutar-extraccion`" in capsys.readouterr().err


def test_550_el_verify_re_estampa_la_linea_de_estado_con_su_fecha(toy_vault):
    """#550 — la fecha de verificación de `> _Estado — …_` sale de la sección que escribe ESTE paso,
    y se estampaba sólo si alguien corría `make_notes` después: dos fichas cerraron `lint --cierre`
    en 0 con la línea sin la tercera fecha. El escritor re-estampa; un path relativo también vale."""
    _escena(toy_vault)
    cuerpo = ("\n> ⚠ **Capa LLM — revisar antes de citar.**\n"
              f"{cfg.GENERATOR_LINE}9.9.9._\n\n" + CUERPO)
    nota = mk_note(cfg.STARS, "estrella", {"tags": ["star"]}, cuerpo)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    estado = [l for l in nota.read_text(encoding="utf-8").split("\n") if l.startswith("> _Estado")]
    assert len(estado) == 1 and "verificación 2026-03-01" in estado[0], estado


def test_AUD589_el_dry_run_muestra_el_re_estampado_de_la_linea_de_estado(toy_vault):
    """AUD-589 — `emit` re-estampaba `> _Estado — …_` sólo al escribir: el preview decía «sin
    cambio» sobre una nota cuya única diferencia era esa línea, y la corrida real la cambiaba."""
    _escena(toy_vault)
    cuerpo = ("\n> ⚠ **Capa LLM — revisar antes de citar.**\n"
              f"{cfg.GENERATOR_LINE}9.9.9._\n\n" + CUERPO)
    nota = mk_note(cfg.STARS, "estrella", {"tags": ["star"]}, cuerpo)
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    t = nota.read_text(encoding="utf-8")
    nota.write_text(t.replace("verificación 2026-03-01", "verificación 2020-01-01"), encoding="utf-8")
    antes = nota.read_bytes()
    assert ws.restamp_section(nota, dry_run=True)["cambio"] is True
    assert nota.read_bytes() == antes, "sin escribir"
    ws.restamp_section(nota)
    assert nota.read_text(encoding="utf-8") == t


def test_577_el_triage_con_HARD_WRAP_se_conserva_entero_y_converge(toy_vault):
    """#577 — el escritor leía sólo la primera línea de la sub-sección: entre 1.239.0 y 1.249.x
    publicó el triage cortado («— 7 marcas en el cuerpo: la comparación»), y desde #430 rehusaba
    el párrafo como «prosa que se perdería» aunque estaba en su sub-sección. Ahora lo lleva entero,
    con su wrap, y la segunda corrida no cambia nada."""
    nota = _escena(toy_vault)
    d = _fanout(toy_vault, nota, {})
    ws.write(nota, d, fecha="2026-03-01")
    envuelto = ("Inferencias declaradas — 0 marcas en el cuerpo: la comparación\n"
                "HARPS-TERRA↔MVALD que ninguna de las dos fuentes hace; y la cota\n"
                "sobre el salto de los indicadores.")
    _con_triage(nota, "Inferencias declaradas — 0 marcas en el cuerpo: " + ws.PENDIENTE, envuelto)
    ws.write(nota, d, fecha="2026-03-01")
    t1 = nota.read_text(encoding="utf-8")
    assert envuelto in t1, "el párrafo entero, con su wrap"
    ws.restamp_section(nota)
    assert nota.read_text(encoding="utf-8") == t1, "converge"


# ── #580 · la clase de la condición tiene segunda opinión, y su firma la escribe este script ─────

def test_580_reclasificar_ENCADENA_contextualiza_a_acota_sin_mover_la_fecha(toy_vault):
    """#580 — una `acota` clasificada `contextualiza` salía del circuito de resolución. La firma de
    la segunda opinión la vuelve `acota` ENCADENADA (#451: anota, no pisa), así que `--resolver` la
    alcanza después; re-correrla es no-op, y la fecha del bloque no se mueve (D-4)."""
    nota = _escena(toy_vault, _UN_BLOQUE_DOS_FUENTES)
    d = _fanout_condiciones(toy_vault, nota, {"2020Pdf": ("sólo en las estrellas F", "contextualiza"),
                                              "2019Txt": ("la muestra es de 12", "contextualiza")})
    ws.write(nota, d, fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    with pytest.raises(ws.SidecarError, match="desambiguá"):
        ws.reclassify_conditions(nota, [ancla])
    assert ws.reclassify_conditions(nota, [f"{ancla}:2020Pdf"])["reclasificadas"] == 1
    por_bib = {f.bibcode: f for f in lb.verif_rows(nota)}
    celda = por_bib["2020Pdf"].condition
    assert lb.condition_kind(celda) == "acota", celda
    assert celda.startswith("contextualiza: sólo en las estrellas F"), "la clase vieja queda de rastro"
    assert lb.condition_kind(por_bib["2019Txt"].condition) == "contextualiza", "el otro par no se toca"
    assert "## Verificación de citas (2026-03-01)" in nota.read_text(encoding="utf-8")
    assert ws.reclassify_conditions(nota, [f"{ancla}:2020Pdf"]) == {"reclasificadas": 0, "filas": 2}
    assert ws.resolve_conditions(nota, {f"{ancla}:2020Pdf": "regimen"})["resueltas"] == 1


def test_580_reclasificar_REHUSA_la_direccion_ausente_y_la_fila_sin_clase(toy_vault):
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}), fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    with pytest.raises(ws.SidecarError, match="no está"):
        ws.reclassify_conditions(nota, ["0" * 10])
    with pytest.raises(ws.SidecarError, match="no hay clase que cambiar"):
        ws.reclassify_conditions(nota, [ancla])


def test_580_reclasificar_por_la_CLI_con_dry_run_no_escribe(toy_vault):
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="sólo F", cond_tipo="contextualiza"),
             fecha="2026-03-01")
    ancla = lb.verif_rows(nota)[0].anchor
    antes = cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    assert ws.main([str(nota), "--reclasificar", ancla, "--dry-run"]) == 0
    assert cfg.verif_sidecar(nota).read_text(encoding="utf-8") == antes
    assert ws.main([str(nota), "--reclasificar", ancla]) == 0
    assert lb.condition_kind(lb.verif_rows(nota)[0].condition) == "acota"


# ── #576 · el `<dónde>` de `acota→resuelta: <dónde>` es vocabulario cerrado ─────────────────────

def _legacy(toy_vault, *celdas):
    """The scene with each row's `acota: SNR > 50` replaced by a hand-written (legacy) cell."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    herm = cfg.verif_sidecar(nota)
    t = herm.read_text(encoding="utf-8")
    for c in celdas:
        t = t.replace("acota: SNR > 50", c, 1)
    herm.write_text(t, encoding="utf-8")
    return nota, herm


def test_576_resolver_REHUSA_el_destino_fuera_de_vocabulario(toy_vault):
    """`--resolver` acepta el vocabulario (con detalle opcional tras ` — `) y nada más: con
    texto libre el lint no puede cruzar el destino contra la nota."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, condicion="SNR > 50", cond_tipo="acota"),
             fecha="2026-03-01")
    a, b = (f"{f.anchor}:{f.bibcode}" for f in lb.verif_rows(nota))
    for libre in ("su propio bloque", "fila de `## Régimen de validez`", "bloques", ""):
        with pytest.raises(ws.SidecarError, match="#576"):
            ws.resolve_conditions(nota, {a: libre})
    assert ws.resolve_conditions(nota, {a: "bloque", b: "regimen — fila «SNR»"})["resueltas"] == 2
    res = [lb.condition_resolution(f.condition) for f in lb.verif_rows(nota)]
    assert res == ["bloque", "regimen — fila «SNR»"]
    assert ws.resolve_conditions(nota, {a: "bloque", b: "regimen"})["resueltas"] == 0, \
        "el mismo destino sin detalle nuevo es no-op"
    with pytest.raises(ws.SidecarError, match="ya declara"):
        ws.resolve_conditions(nota, {a: "regimen"})


def test_576_resolver_DECLARA_el_destino_de_una_resolucion_en_texto_libre_sin_pisarla(toy_vault):
    """La resolución en texto libre la cierra `--resolver <par>=<destino>`: el destino va adelante y
    el texto firmado queda ENTERO como detalle (#232: anota, no pisa; #613: no se adivina qué parte
    sólo repite el destino). Con detalle propio rehúsa."""
    nota, _ = _legacy(toy_vault, "acota→resuelta: en la prosa del §2 · SNR > 50")
    f = lb.verif_rows(nota)[0]
    with pytest.raises(ws.SidecarError, match="texto libre"):
        ws.resolve_conditions(nota, {f"{f.anchor}:{f.bibcode}": "bloque — otro"})
    assert ws.resolve_conditions(nota, {f"{f.anchor}:{f.bibcode}": "bloque"})["resueltas"] == 1
    cel = lb.verif_rows(nota)[0].condition
    assert cel == "acota→resuelta: bloque — en la prosa del §2 · SNR > 50", cel
    assert ws.resolve_conditions(nota, {f"{f.anchor}:{f.bibcode}": "bloque"})["resueltas"] == 0


def test_613_resolver_NO_adivina_que_parte_del_texto_libre_repite_el_destino(toy_vault):
    """#613 — sin la tabla de grafías conocidas (#624) nada decide que «## Régimen de validez» sea
    sólo el destino: el texto firmado queda entero como detalle, también cuando es la frase sola."""
    nota, _ = _legacy(toy_vault, "acota→resuelta: ## Régimen de validez · SNR > 50")
    f = lb.verif_rows(nota)[0]
    ws.resolve_conditions(nota, {f"{f.anchor}:{f.bibcode}": "regimen"})
    assert lb.verif_rows(nota)[0].condition == \
        "acota→resuelta: regimen — ## Régimen de validez · SNR > 50"


# ── #594 · el eje `Localizador` del juez ─────────────────────────────────────────────────────────

def test_594_la_columna_localizador_va_y_vuelve_y_la_tabla_vieja_se_lee_como_no_evaluada():
    """#594 — el contenido estaba y la página no: el juez lo veía y no tenía dónde decirlo. La
    columna es opcional POR NOMBRE, así que una tabla de ocho columnas se lee con el localizador
    vacío («no evaluado»), nunca como `ok`."""
    fila = lb.Row("1", "820 m/s por píxel", "2018A&A...620A..47D", "soportada", "abc1234567",
                  "1234567890", "—", "pdf", "«820 m s−1» (p. 4)",
                  "otro_lugar: p. 4, no la nota 3 de p. 2")
    tabla = lb.render_verif_table([fila])
    leida, = lb.parse_verif_table(f"{lb.VERIFY_HEADER}\n\n{tabla}\n")
    assert leida.locator == fila.locator
    vieja = "\n".join(ln.rsplit("|", 3)[0] + "|" for ln in tabla.split("\n"))   # sin las dos últimas
    assert "Localizador" not in vieja
    assert lb.parse_verif_table(f"{lb.VERIFY_HEADER}\n\n{vieja}\n")[0].locator == ""
    assert ws.locator_cell({"localizador": "ok", "localizador_real": "x"}) == "ok"
    assert ws.locator_cell({"localizador": "vecina", "localizador_real": "p.  5"}) == "vecina: p. 5"
    assert ws.locator_cell({"localizador": "—"}) == ws.locator_cell({}) == ""


def test_710_el_dueño_que_leyo_el_juez_llega_al_hermano_y_no_se_arrastra_a_un_bloque_cambiado(toy_vault):
    """#710 — `segunda_mano` del JSON a la columna y de vuelta; la tabla sin la columna se lee «no
    evaluado» (vacía), nunca `propio`; y el bloque que cambió no hereda lo juzgado sobre el viejo."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, segunda_mano="van  Leeuwen (2007)"), fecha="2026-03-01")
    assert {r.second_hand for r in lb.verif_rows(nota)} == {"van Leeuwen (2007)"}
    import lint                                         # de punta a punta: el hermano llega al reporte
    assert any("van Leeuwen (2007)" in m for _s, m in lint.collect().por_clave("segunda_mano").items)
    lado = cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    vieja = "\n".join(ln.rsplit("|", 2)[0] + "|" if ln.startswith("|") else ln for ln in lado.split("\n"))
    assert "Segunda mano" not in vieja and {r.second_hand for r in lb.parse_verif_table(vieja)} == {""}
    assert ws.second_hand_cell({"segunda_mano": "—"}) == ws.second_hand_cell({}) == ""
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud medida es 2.5 m/s [[2019Txt]]."),
        encoding="utf-8")
    d2 = _fanout(toy_vault, nota, {}, ronda="r2", segunda_mano="propio")
    _acotar(d2, "2019Txt")
    ws.write(nota, d2, fecha="2026-03-05")
    assert {r.bibcode: r.second_hand for r in lb.verif_rows(nota)} == {"2020Pdf": "propio", "2019Txt": ""}


def test_596_el_par_re_anclado_no_arrastra_el_localizador_del_texto_viejo(toy_vault):
    """#596 — el juez juzgó el localizador del texto VIEJO; re-anclado sobre un bloque cambiado, la
    celda quedaba diciendo `otro_lugar` de un localizador ya corregido (107 pares en la instancia).
    Vacía = no evaluado, que es la verdad. El par cuyo bloque no cambió conserva la suya."""
    nota = _escena(toy_vault)
    ws.write(nota, _fanout(toy_vault, nota, {}, localizador="otro_lugar", localizador_real="p. 9"),
             fecha="2026-03-01")
    assert {r.locator for r in lb.verif_rows(nota)} == {"otro_lugar: p. 9"}
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "La amplitud es 2.5 m/s [[2019Txt]].", "La amplitud medida es 2.5 m/s [[2019Txt]]."),
        encoding="utf-8")
    d2 = _fanout(toy_vault, nota, {}, ronda="r2", localizador="ok")
    _acotar(d2, "2019Txt")                             # la ronda juzga sólo 2020Pdf; 2019Txt se arrastra
    ws.write(nota, d2, fecha="2026-03-05")
    loc = {r.bibcode: r.locator for r in lb.verif_rows(nota)}
    assert loc == {"2020Pdf": "ok", "2019Txt": ""}, loc


@pytest.mark.parametrize("extra", [
    ["--reanclar", "--from", "d"],
    ["--reanclar", "--descartar-anclas-muertas"],
    ["--restamp-section", "--from", "d"],
    ["--reclasificar", "a:b", "--from", "d"],
    ["--resolver", "a=b", "--reanclar"],
    ["--from", "d", "--texto", "x"],
    ["--from", "d", "--reason", "x"],
])
def test_616_flag_que_el_modo_no_honra_se_REHUSA(tmp_path, extra, capsys):
    # @inv INV-169
    """#616 · AUD-571 — dos modos a la vez corrían el primero de la cascada e ignoraban el otro, y
    los modificadores ajenos (`--descartar-anclas-muertas`, `--texto`/`--reason`) se tragaban. Se rehúsa con el `parser.error` de AUD-535 (exit 2)."""
    nota = tmp_path / "n.md"
    nota.write_text("---\n---\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        ws.main([str(nota), *extra])
    assert e.value.code == 2


@pytest.mark.parametrize("con_fixes", [True, False])
def test_716_sacar_la_parte_equivocada_no_borra_la_contradiccion(toy_vault, tmp_path, capsys, con_fixes):
    # @inv INV-82
    """#716 — taking the wrong part OUT (#389) leaves under 0.60 of the row's extract in the block:
    the `contradice` row was an orphan and vanished without a word, and the note published «0
    contradicen». With `--fixes` the old text finds the row; without it, the loss is NAMED."""
    viejo = ("El método convergió en todas las corridas del experimento principal y por eso es "
             "robusto; diverge con pocos datos [[2020Pdf]].")
    nuevo = "Diverge con pocos datos [[2020Pdf]]."
    nota = _escena(toy_vault, f"# Concepto\n\n{viejo}\n\nLa amplitud es 2.5 m/s [[2019Txt]].\n")
    ws.write(nota, _fanout(toy_vault, nota, {"2020Pdf": "contradice"}, ronda="r1"), fecha="2026-03-01")
    nota.write_text(nota.read_text(encoding="utf-8").replace(viejo, nuevo), encoding="utf-8")
    fixes = tmp_path / "fixes"
    fixes.mkdir()
    (fixes / "2020Pdf.json").write_text(json.dumps(
        {"bibcode": "2020Pdf", "fixes": [{"n": 1, "viejo": viejo, "nuevo": nuevo}]}), encoding="utf-8")
    r2 = _acotar(_fanout(toy_vault, nota, {}, ronda="r2"), "2019Txt")
    assert ws.main([str(nota), "--from", str(r2), "--fecha", "2026-03-02"]
                   + (["--fixes", str(fixes)] if con_fixes else [])) == 0
    fila = {r.bibcode: r for r in lb.verif_rows(nota)}["2020Pdf"]
    salida = capsys.readouterr().out
    if con_fixes:
        assert fila.verdict == "contradice→corregida" and "huérfana" not in salida
    else:
        assert fila.verdict == "soportada"
        assert "1 fila(s) huérfana(s)" in salida and "2020Pdf" in salida
