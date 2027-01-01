"""lint: cada categoría detecta su caso sembrado; exit code separa bloqueante/WARN/backlog."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import lib_config as cfg
import entity
import make_notes as mn
import lint
from conftest import ADS_ROTOS, mk_note, write_ads_roto, write_yaml

MOJIBAKE = "ˆÿþ" * 150


def run_lint(capsys):
    rc = lint.main()
    return rc, capsys.readouterr().out


def link_from_log(toy_vault, *stems):
    """Evita huérfanos accidentales: `log.md` linkea las notas del escenario.

    ⚠ Antes era `index.md`, y desde #249 no sirve: el índice se ESTAMPA por verdad de disco, así
    que sus links dejaron de contar como entrantes (si contaran, ninguna nota podría volver a ser
    huérfana y el detector —que bloquea— quedaría en 0 permanente). El `log.md` es prosa
    append-only escrita a mano: ahí el link sí es evidencia de que alguien la enlazó.
    """
    toy_vault.LOG.write_text("# log\n\n" + "".join(f"- [[{s}]]\n" for s in stems),
                             encoding="utf-8")


def gt_planet(letter="b", mass=1.0, flag=None):
    """Planeta de GT consistente por construcción (K,P,e,M*=1 → m·sini ≈ 1 M⊕)."""
    return {"letter": letter, "P_days": 365.25, "K_ms": 0.0895, "e": 0.0,
            "mass_earth": mass, "status": "confirmed", "mass_flag": flag}


def write_gt(toy_vault, planets, mstar=1.0, host=None):
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "test_star", "host": {"mass_msun": mstar, **(host or {})},
                    "planets": planets}),
        encoding="utf-8")


def run_lint_reporte(capsys):
    """Devuelve `(rc, reporte)` leyendo el .md, NO stdout. `run_lint` de más arriba captura
    `capsys.readouterr().out`, que trae el reporte PERO TAMBIÉN la última línea (`→ <ruta>`), y esa
    ruta vive bajo el tmpdir de pytest —cuyo nombre es el del test—: un assert de substring contra
    ese stdout puede pasar por el texto del path en vez de por un hallazgo real del lint. Ya mordió
    dos veces en este repo (ver STATUS.md); los tests que comparan contenido puntual usan este
    helper en vez de `run_lint`."""
    rc = lint.main()
    capsys.readouterr()
    import datetime as dt
    return rc, (cfg.ROOT / "outputs" / f"lint-{dt.date.today().isoformat()}.md").read_text(
        encoding="utf-8")


# ── bóveda vacía / reporte ───────────────────────────────────────────────────

def test_la_cabecera_DESPLAZADA_se_reporta_aunque_tenga_link(toy_vault, capsys):
    """#380 — el reporte de «cabecera fuera del contrato» estaba condicionado a `not has_link`, y
    `has_link` es un `in` sobre el TEXTO ENTERO. Una cabecera desplazada sigue conteniendo su
    `[📄 PDF]`, así que la conjunción apagaba el detector: de 10 notas fuera de contrato el lint
    reportaba 7 —las que no tenían link— y callaba sobre 3, sin ninguna diferencia de fondo entre
    los dos grupos. Las 3 eran los tres LIBROS del corpus, o sea donde perder la cabecera es más
    caro, y estaban a una corrida de `harvest_views` de perderla (#379).

    Es el falso limpio que el lint existe para no producir: hay TRES estados —en contrato,
    desplazada, ausente— y el detector modelaba dos."""
    from conftest import mk_note
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "s" / "2020z....1Z.pdf").write_bytes(b"%PDF-1.4\n")
    mk_note(cfg.PAPERS, "2020z....1Z",
            {"tags": ["paper"], "bibcode": "2020z....1Z", "pdf": "../../raw/pdfs/s/2020z....1Z.pdf"},
            "# P\n\n## Abstract\n_(no disponible)_\n\n**A** (2020)\n"
            "· ADS: `2020z....1Z` · [📄 PDF](../../raw/pdfs/s/2020z....1Z.pdf)\n")
    items = dict(lint.collect().por_clave("pdf_issues").items)
    assert "2020z....1Z" in items, "la cabecera desplazada CON link era invisible"
    assert "movela" in items["2020z....1Z"], "mover no es reconstruir: el mensaje los distingue"


def test_479_pdf_en_disco_sin_procedencia_nombra_el_CARRIL_donde_declararla(toy_vault, monkeypatch):
    """#479 — `pdf_source: null` con PDF en disco es «desconocido», y para el PDF que trajo el
    usuario no se re-deriva: el lint lo lista nombrando el carril de config (`sources[]` o
    `extra_core`), o dice que no hay carril. Con valor, no dispara."""
    from conftest import mk_note
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    for stem in ("2020a....1A", "2020b....1B", "2020c....1C"):
        (cfg.PDFS / "s" / f"{stem}.pdf").write_bytes(b"%PDF-1.4\n")
    base = {"tags": ["paper"], "stars": ["Estrella Test"]}
    mk_note(cfg.PAPERS, "2020a....1A", {**base, "bibcode": "2020a....1A", "pdf": "../../raw/pdfs/s/2020a....1A.pdf"}, "# a\n\n## Abstract\n_(no disponible)_\n")
    mk_note(cfg.PAPERS, "2020b....1B", {**base, "bibcode": "2020b....1B", "pdf": "../../raw/pdfs/s/2020b....1B.pdf"}, "# b\n\n## Abstract\n_(no disponible)_\n")
    mk_note(cfg.PAPERS, "2020c....1C", {**base, "bibcode": "2020c....1C", "pdf": "../../raw/pdfs/s/2020c....1C.pdf", "pdf_source": "publisher"}, "# c\n\n## Abstract\n_(no disponible)_\n")
    monkeypatch.setattr(cfg, "load_stars", lambda: {
        "Estrella Test": {"slug": "test_star", "extra_core": [
            {"bibcode": "2020a....1A", "via": "usuario", "motivo": "m"}]}})
    items = dict(lint.collect().por_clave("pdf_sin_procedencia").items)
    assert set(items) == {"2020a....1A", "2020b....1B"}, items
    assert "extra_core de `test_star` (stars.yaml)" in items["2020a....1A"] and "extract_fulltext" in items["2020a....1A"]
    assert "sin item de config" in items["2020b....1B"]


def test_la_cabecera_AUSENTE_manda_a_reconstruir_no_a_restampar(toy_vault, capsys):
    """El otro de los tres estados, y su mensaje: `--restamp-pdf-links` **no puede** repararlo —
    `stamp_pdf_link` necesita una cabecera que ya no existe, así que se saltea—. Recetarlo es el
    patrón de #69: el comando que el propio mensaje del lint ofrece no-opea en silencio."""
    from conftest import mk_note
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "s" / "2020y....1Y.pdf").write_bytes(b"%PDF-1.4\n")
    mk_note(cfg.PAPERS, "2020y....1Y",
            {"tags": ["paper"], "bibcode": "2020y....1Y", "pdf": "../../raw/pdfs/s/2020y....1Y.pdf"},
            "# P\n\n## Abstract\n_(no disponible)_\n")
    items = dict(lint.collect().por_clave("pdf_issues").items)
    assert "2020y....1Y" in items
    assert "reconstru" in items["2020y....1Y"]
    assert "`--restamp-pdf-links` NO puede" in items["2020y....1Y"], \
        "el mensaje nombra el comando para DESCARTARLO, no para recetarlo (#69)"


def test_pdf_source_de_editor_con_eprint_version_es_una_contradiccion_y_BLOQUEA(toy_vault):
    # @inv INV-157
    """#383 — `pdf_source: publisher` + `eprint_version: v1` es una contradicción INTERNA del
    frontmatter, no un valor viejo: lo detectó el extractor al releer, no el lint. Y no es
    cosmético: la nota manda a re-verificar contra el documento equivocado."""
    from conftest import mk_note
    mk_note(cfg.PAPERS, "2025pub....1P", {"tags": ["paper"], "bibcode": "2025pub....1P",
                                          "pdf_source": "publisher", "eprint_version": "v1"}, "# P\n")
    items = dict(lint.collect().por_clave("pdf_source_contradictorio").items)
    assert "2025pub....1P" in items


def test_boveda_vacia_pasa(toy_vault, capsys):
    rc, out = run_lint(capsys)
    assert rc == 0
    assert (toy_vault.ROOT / "outputs").exists()      # reporte escrito en outputs/


# ── bloqueantes ──────────────────────────────────────────────────────────────

def test_wikilink_roto_bloquea(toy_vault, capsys):
    # @inv INV-02
    mk_note(toy_vault.CONCEPTS / "methods", "nota", {"tags": ["methods"]},
            "Cita a [[pagina-inexistente]].\n")
    link_from_log(toy_vault, "nota")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## Wikilinks rotos (página faltante) (1)" in out
    assert "pagina-inexistente" in out


def test_frontmatter_roto_bloquea(toy_vault, capsys):
    """Regresión (hallazgo 4): YAML roto ya no evade el lint en silencio."""
    toy_vault.PAPERS.mkdir(parents=True, exist_ok=True)
    (toy_vault.PAPERS / "2020rotoX..1..1X.md").write_text(
        "---\ntitle: RETRACTED: sin comillas\ntags:\n- paper\n---\ncuerpo\n", encoding="utf-8")
    (toy_vault.QUERIES / "sin-cierre.md").write_text("---\ntags: [query]\nsin cierre",
                                                     encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## ⛔ Frontmatter no parseable o con forma inválida (la nota evade los chequeos de su tipo) (2)" in out
    assert "YAML inválido" in out and "sin cierre `---`" in out


NOTA_CON_GUIONES = (
    '---\n'
    'bibcode: 2020aaa...1..1A\n'
    'title: "Un titulo con --- adentro"\n'
    'tags:\n'
    '- paper\n'
    '---\n'
    'cuerpo\n'
)


def test_el_lint_no_reporta_yaml_invalido_sobre_yaml_valido():
    """Peor que perderlo: el lint lo reporta como **YAML inválido** —categoría BLOQUEANTE— y manda a
    arreglar un frontmatter que no está roto. Falso positivo que frena un commit."""
    assert lint.fm_error(NOTA_CON_GUIONES) is None, (
        f"falso positivo bloqueante: {lint.fm_error(NOTA_CON_GUIONES)!r}")


def test_paper_sin_tag_paper_evade_los_chequeos_de_su_tipo(toy_vault, capsys):
    """Sin `tags: [paper]` la nota queda invisible para TODOS los chequeos de su tipo —incluida la
    frontera dura de `retracted`— y ni siquiera sale como huérfana si algo la linkea: se pierde del
    todo, en silencio. Este chequeo es la única red para ese modo de falla.  @inv INV-40"""
    mk_note(toy_vault.PAPERS, "2020notg....1N", {}, "cuerpo\n")
    rc, out = run_lint_reporte(capsys)
    assert rc == 1
    assert "nota en `papers/` sin `tags: [paper]`" in out


def test_pdf_no_string_bloquea_el_chequeo_pdf_disco(toy_vault, capsys):
    """Un `pdf: 42` (edición a mano, o un estampador con bug) se comparaba contra el disco como si
    fuera una ruta; sin este chequeo el drift PDF↔disco de esa nota queda silenciado para siempre,
    sin dejar rastro de que dejó de correr."""
    mk_note(toy_vault.PAPERS, "2020pdfN...1N", {"tags": ["paper"], "pdf": 42}, "")
    rc, out = run_lint_reporte(capsys)
    assert rc == 1
    assert "`pdf` no es una ruta (es int)" in out


def test_prosa_plana_sin_frontmatter_es_legitima(toy_vault, capsys):
    toy_vault.INDEX.write_text("# Índice\n\nprosa plana sin frontmatter\n", encoding="utf-8")
    toy_vault.LOG.write_text("# Log\n", encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "## ⛔ Frontmatter no parseable o con forma inválida (la nota evade los chequeos de su tipo) (0)" in out


def test_planets_con_forma_invalida_se_reporta_y_no_voltea_el_lint(toy_vault, capsys):
    """El lint es la compuerta de CI: ante un frontmatter raro reporta, no se muere. Un `planets:`
    con un elemento que no es mapa (lista a medio escribir, edición a mano) volteaba el barrido
    entero con un AttributeError — y el resto de la bóveda quedaba sin chequear."""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["s"],
             "planets": ["b", {"letter": "c"}]}, "**b** (P=1 d) y **c** (P=2 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "Traceback" not in out
    assert "1 entrada(s) de `planets` que no son un mapa" in out
    assert "## Campos incompletos" in out          # el resto de los chequeos siguió corriendo


def test_campo_de_lista_escrito_como_escalar_se_reporta_una_vez(toy_vault, capsys):
    """`thesis_links: shift` (sin corchetes) se iteraba CARÁCTER POR CARÁCTER: cinco `thesis_links`
    colgantes inventados, uno por letra. Ahora es un hallazgo de forma, uno solo.  @inv INV-63"""
    mk_note(toy_vault.PAPERS, "2020strS...1..1S",
            {"tags": ["paper"], "methods": ["x"], "role": ["arbitro"],
             "thesis_links": "shift", "bearing": "supports"}, "")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert out.count("`thesis_links` no es una lista") == 1
    assert "thesis_links sin página destino (0)" in out      # ningún colgante inventado


def test_huerfanas_solo_conceptos_sueltos(toy_vault, capsys):
    # @inv INV-163
    mk_note(toy_vault.CONCEPTS / "methods", "suelta", {"tags": ["methods"]}, "sin links entrantes\n")
    mk_note(toy_vault.PAPERS, "2020papA...1..1A", {"tags": ["paper"]}, "")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"]}, "")
    mk_note(toy_vault.MATRICES, "metodo-estrella", {"tags": ["matrix"]}, "")
    mk_note(toy_vault.RAW / "refs", "diseno", {}, "doc de diseño\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## Notas huérfanas (sin links entrantes) (1)" in out
    assert "- suelta" in out


def test_719_el_paper_retractado_se_lista_y_sin_citas_no_bloquea(toy_vault, capsys):
    # @inv INV-33
    """#719 — it blocked by existing: marking the citation, what the doc orders, unlocked nothing."""
    mk_note(toy_vault.PAPERS, "2020retR...1..1R",
            {"tags": ["paper"], "retracted": True,
             "retraction": {"type": "retraction", "date": "2021-05-01"}}, "")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "RETRACTADOS" in out and "retraction (2021-05-01)" in out


def test_paper_con_correccion_es_backlog_no_bloquea(toy_vault, capsys):
    """#52: erratum/corrigendum/EoC se surface (un corrigendum cambia justo el valor extraído)
    pero NO bloquea — el paper sigue siendo citable, a diferencia de una retracción.  @inv INV-34"""
    mk_note(toy_vault.PAPERS, "2020corC...1..1C",
            {"tags": ["paper"], "corrections": [
                {"type": "corrigendum", "notice_doi": "10.1/corr", "date": "2023-07-01"},
                {"type": "expression-of-concern", "notice_doi": None, "date": None}]}, "")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "corrección publicada (erratum/corrigendum/EoC)" in out
    assert "corrigendum (2023-07-01) → 10.1/corr" in out
    assert "expression-of-concern (s/f) → sin DOI del aviso" in out
    # #667 · INV-40 — sólo corre sobre notas de paper: su denominador es `papers`, no `notas`
    assert lint.collect().por_clave("corrections").poblacion == "papers"


def test_retraction_escalar_no_voltea_el_lint(toy_vault, capsys):
    """El lint es la compuerta de CI: `retraction` mal formado (un string suelto en vez del mapa
    `{type,date,...}`) tiene que reportarse, no tumbar la corrida entera."""
    mk_note(toy_vault.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "retracted": True, "retraction": "retractado en 2021"}, "")
    assert run_lint(capsys)[0] in (0, 1)


def test_contradiccion_gt_ficha(toy_vault, capsys):
    write_gt(toy_vault, [gt_planet("b"), gt_planet("c")])
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["halpha"],
             "planets": [{"letter": "b"}]}, "**b** (P=365 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "el ground-truth trae el planeta `c` y la ficha no lo lista" in out


# ── sin capas de compatibilidad: cada tolerancia sacada deja un detector ─────




def test_concept_areas_sin_declarar_se_reporta_una_vez(toy_vault, capsys):
    """Al sacar el modo tolerante, un objetivo sin `concept_areas` deja el typo-check APAGADO. Se
    reporta esa ausencia (WARN, una línea) en vez de marcar cada carpeta como no declarada — que
    sería ruido sobre un chequeo que ni siquiera está corriendo."""
    obj = dict(cfg.load_objective())
    obj.pop("concept_areas")
    write_yaml(toy_vault.OBJECTIVE_YAML, obj)
    mk_note(toy_vault.CONCEPTS / "activity", "algo", {"tags": ["activity"]}, "texto\n")
    mk_note(toy_vault.CONCEPTS / "zzz", "otro", {"tags": ["zzz"]}, "texto\n")
    link_from_log(toy_vault, "algo", "otro")
    rc, out = run_lint(capsys)
    assert rc == 0                                        # WARN, no bloquea
    assert "no declara `concept_areas`" in out and "está APAGADO" in out
    assert "concepts/zzz/" not in out                     # no se duplica por carpeta


# ── #71: disputas con posiciones explícitas ─────────────────────────────────

def ficha_con_disputas(toy_vault, disputes, planets=None):
    fm = {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
          "planets": planets if planets is not None else [{"letter": "b"}],
          "disputes": disputes}
    return mk_note(toy_vault.STARS, "test_star", fm, "**b** (P=1 d)\n")


def test_disputa_paper_contra_paper_sobre_un_campo_estelar(toy_vault, capsys):
    """El caso que el schema viejo NO podía expresar: NEA calla (no hay `st_rotp`), así que no hay
    contra qué poner un `alt` — y `P_rot` es de la ESTRELLA, ni siquiera tenía dónde colgar."""
    mk_note(toy_vault.PAPERS, "2018autA...1..1A", {"tags": ["paper"]}, "")
    mk_note(toy_vault.PAPERS, "2021autB...1..1B", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [
        {"field": "P_rot", "note": "11.5 d podría ser el armónico",
         "posiciones": [{"ref": "2018autA...1..1A", "value": 33},
                        {"ref": "2021autB...1..1B", "value": 11.5}]}])
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "## disputes mal formadas (posiciones explícitas, #71) (0)" in out
    assert "## disputes: ref de una posición sin paper destino (0)" in out


def test_disputa_con_ground_truth_como_posicion(toy_vault, capsys):
    """`{source: ground_truth}` es lo que distingue "hay autoridad" de "la bóveda no sabe" — la
    diferencia que el consumidor necesita ver."""
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [
        {"field": "b.K", "posiciones": [{"ref": "2020disD...1..1D", "value": 1.4},
                                        {"source": "ground_truth", "value": 0.9}]}])
    rc, out = run_lint(capsys)
    assert rc == 0 and "(posiciones explícitas, #71) (0)" in out


def test_disputa_ref_colgante_en_posicion(toy_vault, capsys):
    ficha_con_disputas(toy_vault, [
        {"field": "P_rot", "posiciones": [{"ref": "2018noExiste...1A", "value": 33},
                                          {"source": "ground_truth"}]}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "disputa `P_rot`: ref `2018noExiste...1A` sin nota de paper" in out


def test_disputa_con_una_sola_posicion_no_es_disputa(toy_vault, capsys):
    """Con un solo lado no hay desacuerdo: es una afirmación, y va a la prosa citada.  @inv INV-12"""
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [
        {"field": "P_rot", "posiciones": [{"ref": "2020disD...1..1D", "value": 33}]}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "con 1 posición(es)" in out and "va a la prosa citada" in out


def test_disputa_sin_field_o_con_posicion_muda(toy_vault, capsys):
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [
        {"posiciones": [{"ref": "2020disD...1..1D"}, {"source": "ground_truth"}]},
        {"field": "b.e", "posiciones": [{"ref": "2020disD...1..1D"}, {"value": 0.3}]},
        {"field": "b.P", "posiciones": [{"ref": "2020disD...1..1D"}, {"source": "wikipedia"}]}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "disputa sin `field`" in out
    assert "posición sin `ref` ni `source`" in out
    # `nea` ENTRÓ al vocabulario con D-2 (la disputa entre autoridades es real desde D-1);
    # el caso adversario del vocabulario cerrado se mantiene con una fuente inventada.
    assert "`source: wikipedia` fuera del vocabulario" in out


def test_disputa_con_formas_basura_no_crashea_el_lint(toy_vault, capsys):
    """El lint corre sobre notas escritas a mano: una disputa que es un string suelto, o una
    posición que no es un mapa, tiene que reportarse (o saltearse) sin voltear el barrido entero."""
    ficha_con_disputas(toy_vault, [
        "esto no es un mapa",                                   # la disputa entera es basura
        {"field": "P_rot", "posiciones": ["2018autA", "2021autB"]}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert out.count("posición que no es un mapa") == 2     # las dos posiciones basura
    # y la disputa que ni siquiera es un mapa se REPORTA: filtrarla en silencio era el mismo modo
    # de falla que #71 vino a cerrar (lo que el lector ignora sin decir nada).
    assert "1 entrada(s) de `disputes` que no son un mapa" in out
    assert "Traceback" not in out


def test_disputes_que_no_es_una_lista_se_reporta(toy_vault, capsys):
    """`disputes: "b.K"` (escrito a mano como escalar): iterarlo daba caracteres, ninguno un mapa,
    y la nota pasaba como si no tuviera disputas. Se reporta una vez, no una por carácter."""
    ficha_con_disputas(toy_vault, "b.K")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert out.count("`disputes` no es una lista") == 1


def test_disputa_en_un_concepto(toy_vault, capsys):
    """Punto 3 del issue: en un concepto la disputa es simétrica por definición — no hay valor de
    frontmatter contra el cual poner un `alt`."""
    mk_note(toy_vault.PAPERS, "2018autA...1..1A", {"tags": ["paper"]}, "")
    mk_note(toy_vault.PAPERS, "2021autB...1..1B", {"tags": ["paper"]}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "gp",
            {"tags": ["methods"], "disputes": [
                {"field": "signo de la correlación",
                 "posiciones": [{"ref": "2018autA...1..1A", "value": "positiva"},
                                {"ref": "2021autB...1..1B", "value": "negativa"}]}]},
            "Síntesis con [[2018autA...1..1A]] y [[2021autB...1..1B]].\n")
    link_from_log(toy_vault, "gp")
    rc, out = run_lint(capsys)
    assert rc == 0 and "(posiciones explícitas, #71) (0)" in out


def test_disputa_mal_formada_en_un_concepto_tambien_bloquea(toy_vault, capsys):
    """Hermano del de arriba, y el que hace que ese valga: el caso feliz de un concepto da 0 hits
    tanto si la disputa se validó como si el chequeo ni la miró. Acá el concepto trae las dos fallas
    —una posición sola (afirmación, no desacuerdo) y una `ref` sin nota de paper— así que un lint que
    saltee los conceptos vuelve limpio y miente."""
    mk_note(toy_vault.PAPERS, "2018autA...1..1A", {"tags": ["paper"]}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "gp",
            {"tags": ["methods"], "disputes": [
                {"field": "signo", "posiciones": [{"ref": "2018autA...1..1A", "value": "positiva"}]},
                {"field": "escala", "posiciones": [{"ref": "2018autA...1..1A", "value": 1},
                                                   {"ref": "2099fantasma..1..1F", "value": 2}]}]},
            "Síntesis con [[2018autA...1..1A]].\n")
    link_from_log(toy_vault, "gp")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "disputa `signo` con 1 posición(es)" in out
    assert "disputa `escala`: ref `2099fantasma..1..1F` sin nota de paper" in out


def test_posiciones_escalar_no_voltea_el_lint(toy_vault, capsys):
    """`posiciones:` escalar es frontmatter editado a mano: se REPORTA, no voltea el barrido — y un
    string se reporta UNA vez, no una por carácter (`normalize_lists` sanea el primer nivel del
    frontmatter y esto está anidado, así que necesita su propia guarda)."""
    ficha_con_disputas(toy_vault, [{"field": "b.K", "posiciones": 5},
                                   {"field": "b.e", "posiciones": "2020disD"}])
    rc, out = run_lint(capsys)
    assert rc == 1 and "Traceback" not in out
    assert out.count("`posiciones` no es una lista") == 2


def test_disputes_escalar_dentro_de_un_planeta_no_voltea_el_lint(toy_vault, capsys):
    """El detector del schema VIEJO mira justamente frontmatter viejo y editado a mano: un
    `planets[].disputes` escalar llegaba a `len()` y lo mataba."""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b", "disputes": 5}]}, "**b** (P=1 d)\n")
    rc, out = run_lint(capsys)
    assert "Traceback" not in out


def test_disputa_con_field_nulo_tambien_bloquea(toy_vault, capsys):
    """`field:` a secas es la forma normal de dejarlo sin llenar. `.get("field", "")` devuelve None
    con la clave presente y nula, y `str(None)` == "None" (truthy): el bloqueante no disparaba y el
    resto de los mensajes la nombraban "disputa None"."""
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [{"field": None, "posiciones": [
        {"ref": "2020disD...1..1D", "value": 1}, {"source": "ground_truth", "value": 2}]}])
    rc, out = run_lint(capsys)
    assert rc == 1 and "disputa sin `field`" in out


def test_posicion_con_ref_y_source_no_esquiva_el_vocabulario(toy_vault, capsys):
    """Con `ref` presente el `elif` nunca miraba `source`: una posición que declara DOS dueños
    distintos pasaba entera y el vocabulario cerrado se salteaba."""
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    ficha_con_disputas(toy_vault, [{"field": "b.K", "posiciones": [
        {"ref": "2020disD...1..1D", "source": "wikipedia", "value": 1},
        {"source": "ground_truth", "value": 2}]}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "`source: wikipedia` fuera del vocabulario" in out
    assert "posición con `ref` Y `source`" in out


# ── #73: el ROL del paper ────────────────────────────────────────────────────

def test_role_fuera_del_vocabulario_es_bloqueante(toy_vault, capsys):
    """Mismo trato que un `thesis_links` que no matchea ninguna nota: un typo deja el campo mudo
    para la operación que existe para consumirlo, sin que nadie se entere.  @inv INV-46"""
    paper_extraido(toy_vault, role=["fundacinal"], no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "`role: fundacinal` no está en el vocabulario" in out


@pytest.mark.parametrize("rol", ["fundacional", "aplicacion", "arbitro"])
def test_role_valido_escalar_o_lista(toy_vault, capsys, rol):
    """El issue admite "uno o varios": un rol solo se puede escribir como escalar o como lista de
    un elemento, y las dos formas valen (`merge_frontmatter_list` deja una, `make_notes` la otra)."""
    paper_extraido(toy_vault, stem="2020esc....1E", role=rol, no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    paper_extraido(toy_vault, stem="2020lis....1L", role=[rol], no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    rc, out = run_lint(capsys)
    assert rc == 0
    # #129: la categoría es el bucket de TODO campo con vocabulario cerrado (INV-46, #669:
    # `vocabulario_cerrado`). Se assertea la clave y el conteo, no el título.
    assert lint.collect().por_clave("vocabulario_cerrado").items == ()


def test_role_multiple_valida_cada_elemento(toy_vault, capsys):
    paper_extraido(toy_vault, role=["fundacional", "arbitro"], no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    rc, out = run_lint(capsys)
    assert rc == 0
    paper_extraido(toy_vault, stem="2021mal....1M", role=["arbitro", "revisión"],
                   no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    rc, out = run_lint(capsys)
    assert rc == 1 and "`role: revisión`" in out


def test_paper_extraido_sin_role_es_backlog(toy_vault, capsys):
    """El campo lo puebla la EXTRACCIÓN (la regex del clasificador clasifica tema, no rol), así que
    sin red nace muerto — el patrón de #87, "se guarda y nunca se usa", en su versión previa."""
    paper_extraido(toy_vault, no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    rc, out = run_lint(capsys)
    assert rc == 0                                       # backlog: no bloquea
    assert "paper extraído sin `role`" in out


def _bajado(toy_vault, stem, slug="slug"):
    """Deja el `.txt` del paper en disco: «bajado y nadie lo leyó», que desde #90 es una cola
    distinta de «nunca se consiguió»."""
    d = toy_vault.FULLTEXT / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{stem}.txt").write_text("texto legible del paper " * 20, encoding="utf-8")


def test_paper_sin_extraer_no_se_le_pide_role(toy_vault, capsys):
    """El rol sale de leer el paper: pedírselo a uno que nadie extrajo sería el mismo hallazgo que
    "paper relevante sin methods", dos veces."""
    mk_note(toy_vault.PAPERS, "2020raw....1R",
            {"tags": ["paper"], "methods": [], "thesis_links": []}, "")
    _bajado(toy_vault, "2020raw....1R")
    rc, out = run_lint(capsys)
    assert "paper relevante sin methods" in out
    assert "sin `role`" not in out


# ── #75: extraído pero no sintetizado ────────────────────────────────────────

def paper_extraido(toy_vault, stem="2020ext....1E", *, body="", **extra):
    """Nota de paper que YA pasó por la extracción cara (`methods` poblado)."""
    fm = {"tags": ["paper"], "methods": ["periodograma"],
          "thesis_links": [], "bearing": None}
    fm.update(extra)
    return mk_note(toy_vault.PAPERS, stem, fm, body)


def test_extraido_sin_llegar_a_ninguna_entidad_es_backlog(toy_vault, capsys):
    """El paso más caro de la cadena era el único sin red, y su modo de falla es OMISIÓN: nada
    quedaba mal escrito, simplemente el paper nunca llegó a la ficha. `verify-citations` tampoco lo
    ve — valida cada afirmación contra su fuente, no la cobertura del conjunto.  @inv INV-45"""
    paper_extraido(toy_vault)
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "P_rot_days": 34.0,
                                           "activity_indicators_expected": ["halpha"]}, "Síntesis.\n")
    rc, out = run_lint(capsys)
    assert rc == 0                                        # backlog: no bloquea
    assert "Extraído pero no sintetizado" in out
    assert "2020ext....1E" in out and "no está citado en ninguna ficha ni concepto" in out


def test_citado_en_la_ficha_no_es_hallazgo(toy_vault, capsys):
    paper_extraido(toy_vault)
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "P_rot_days": 34.0,
                                           "activity_indicators_expected": ["halpha"]},
            "La señal la arbitra [[2020ext....1E]].\n")
    rc, out = run_lint(capsys)
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (0)" in out


def test_citado_en_un_concepto_tambien_cuenta(toy_vault, capsys):
    """"Llegó" es a cualquier nota de ENTIDAD: un paper de método puede aterrizar en el concepto y
    no en la ficha de la estrella, y eso es síntesis igual."""
    paper_extraido(toy_vault)
    mk_note(toy_vault.CONCEPTS / "methods", "periodograma", {"tags": ["methods"]},
            "Definido en [[2020ext....1E]].\n")
    link_from_log(toy_vault, "periodograma")
    rc, out = run_lint(capsys)
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (0)" in out


def test_clave_sintetica_off_ads_citada_cierra_extraido_no_sintetizado(toy_vault, capsys):
    """Una clave de cita off-ADS que NO matchea `BIBCODE_RE` (a diferencia de la convención
    `AAAA+Autor`, que sí matchea) es sólo un target de link más para #75: "citado" se mide contra el
    STEM de la nota de paper, así que se registra TODO target de una nota de entidad, no sólo los
    que parecen bibcode. Sin eso, un paper así queda reportado como "no sintetizado" PARA SIEMPRE
    aunque la ficha lo cite, sin forma de cerrar el hallazgo."""
    paper_extraido(toy_vault, stem="misc-blog-note")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "P_rot_days": 34.0,
                                           "activity_indicators_expected": ["halpha"]},
            "Dato de [[misc-blog-note]].\n")
    rc, out = run_lint(capsys)
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (0)" in out


def test_citado_solo_en_una_query_no_alcanza(toy_vault, capsys):
    """Una query es una respuesta puntual, no la síntesis durable de un sujeto: que el paper aparezca
    ahí no significa que haya llegado a la bóveda.

    El assert va contra el **conteo de la categoría**, no contra el título: los encabezados se
    imprimen con (0) hits igual, y el bibcode aparece además en otras categorías del mismo paper
    (`role` sin llenar), así que "el título está y el bibcode está" pasaba también cuando la
    distinción entre nota de entidad y query no se aplicaba."""
    paper_extraido(toy_vault, role=["arbitro"])
    mk_note(toy_vault.QUERIES, "una-pregunta", {"tags": ["query"]},
            "Respuesta con [[2020ext....1E]].\n")
    link_from_log(toy_vault, "una-pregunta")
    rc, out = run_lint(capsys)
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (1)" in out
    assert "2020ext....1E → extraído" in out


def test_dos_notas_con_el_mismo_stem_no_voltean_el_lint(toy_vault, capsys):
    """Regresión: `sorted(extracted)` comparaba la tupla entera, así que dos notas de paper con el
    mismo stem —una copia de trabajo en otra carpeta— comparaban `no_sintetizado` (str contra None)
    y el lint MORÍA con un TypeError. El lint es la compuerta de CI: ante una bóveda rara reporta,
    no se cae."""
    paper_extraido(toy_vault, role=["arbitro"])
    mk_note(toy_vault.QUERIES, "2020ext....1E",
            {"tags": ["paper"], "methods": ["periodograma"],
             "no_sintetizado": [{"sujeto": "Estrella Test", "motivo": "copia de trabajo"}]}, "")
    link_from_log(toy_vault, "2020ext....1E")
    rc, out = run_lint(capsys)
    assert "Traceback" not in out
    # y reporta: la copia lleva `no_sintetizado` con motivo (se cierra sola), la original no
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (1)" in out


def test_paper_sin_extraer_no_entra_en_esta_categoria(toy_vault, capsys):
    """La población son los YA extraídos. El core sin extraer tiene su propia categoría ("paper
    relevante sin methods"): reportarlo en las dos sería el mismo hallazgo dos veces."""
    mk_note(toy_vault.PAPERS, "2020raw....1R",
            {"tags": ["paper"], "methods": [], "thesis_links": []}, "")
    _bajado(toy_vault, "2020raw....1R")
    rc, out = run_lint(capsys)
    assert "paper relevante sin methods" in out
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (0)" in out






def test_no_sintetizado_con_motivo_cierra_el_hallazgo(toy_vault, capsys):
    """La escotilla que pide el issue: la regla de poda manda dejar lo tangencial fuera de la prosa,
    así que un extraído puede legítimamente no aterrizar — pero se declara, con su motivo."""
    paper_extraido(toy_vault, no_sintetizado=[{"sujeto": "Estrella Test", "motivo": "metodología RV genérica: no cambia cómo se lee ninguna señal"}])
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (0)" in out


def test_no_sintetizado_sin_motivo_sigue_reportando(toy_vault, capsys):
    """Mismo criterio que el `--reason` obligatorio del triage: no curar en silencio. Una marca
    pelada cierra el hallazgo sin dejar el porqué, que es lo único no regenerable."""
    paper_extraido(toy_vault, no_sintetizado=[{"sujeto": "Estrella Test", "motivo": True}])
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "`no_sintetizado` sin `sujeto` o sin motivo" in out and "2020ext....1E" in out


def test_no_sintetizado_no_string_tambien_se_reporta_sin_motivo(toy_vault, capsys):
    """`no_sintetizado: 5` (o una lista, o un mapa) es marca PRESENTE pero sin motivo TEXTUAL. El
    chequeo de tipo tiene que atraparla antes de llegar a `.strip()`, que sólo existe en `str`: sin
    el `isinstance`, un valor no-string cierra el hallazgo #75 en falso (o revienta el barrido, si
    el tipo no tiene `.strip()`) en vez de seguir pidiendo el motivo."""
    paper_extraido(toy_vault, no_sintetizado=[{"sujeto": "Estrella Test", "motivo": 5}])
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "`no_sintetizado` sin `sujeto` o sin motivo" in out and "2020ext....1E" in out


# ── #70: el frontmatter de stars/ es espejo puro de NEA ──────────────────────

def ficha_espejo(toy_vault, front=None, body="**b** (P=365 d)\n"):
    """Ficha que ESPEJA el `gt_planet` por defecto; los tests pisan sólo el campo que prueban.
    Crea también el paper citable, para que un `[[bibcode]]` en el cuerpo no sea link roto."""
    mk_note(toy_vault.PAPERS, "2019A....1A", {"tags": ["paper"]}, "")
    # `mass_msun` espeja el default de `write_gt` (#272: la masa estelar entró al frontmatter, así
    # que la ficha que dice espejar tiene que espejarla — si no, el escenario prueba otra cosa).
    fm = {"tags": ["star"], "activity_indicators_expected": ["halpha"], "mass_msun": 1.0,
          "planets": [{"letter": "b", "P_days": 365.25, "K_ms": 0.0895, "e": 0.0,
                       "mass_earth": 1.0, "status": "confirmed"}]}
    fm.update(front or {})
    return mk_note(toy_vault.STARS, "test_star", fm, body)


def test_espejo_valor_que_nea_no_tiene_es_bloqueante(toy_vault, capsys):
    """El caso de #70: NEA no trae `st_rotp` (pasa seguido) y alguien completó el campo con el
    valor de un paper. Queda con el MISMO aspecto que un valor auditable de NEA y hasta ahora nada
    lo detectaba — el único chequeo comparaba el NÚMERO de planetas, nunca los valores.  @inv INV-06"""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"P_rot_days": 34.0}, "**b** (P=365 d) · P_rot 34 d [[2019A....1A]]\n")
    rc, out = run_lint(capsys)
    assert rc == 1                                       # bloqueante: rompe la capa auditable
    assert "`P_rot_days: 34.0` pero el ground-truth no tiene el valor" in out
    assert "dejalo null y poné el valor de literatura en el cuerpo" in out


def test_espejo_valor_que_contradice_a_nea_manda_a_disputes(toy_vault, capsys):
    """Distinto arreglo, distinto mensaje: acá NEA SÍ tiene el valor y la ficha dice otra cosa —
    si sale de un paper es una `disputes[]`, no una sobreescritura."""
    write_gt(toy_vault, [gt_planet("b")], host={"st_rotp_days": 34.0})
    ficha_espejo(toy_vault, {"P_rot_days": 20.0})
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "contradice el ground-truth (34.0)" in out and "`disputes[]`" in out


def test_espejo_nulls_y_formato_numerico_no_son_hallazgo(toy_vault, capsys):
    """Un null de NEA espejado como null es el estado CORRECTO (no un campo a completar), y 34 vs
    34.0 es formato de YAML/JSON, no discrepancia."""
    write_gt(toy_vault, [gt_planet("b")], host={"st_rotp_days": 34})
    ficha_espejo(toy_vault, {"P_rot_days": 34.0, "teff_K": None, "dist_pc": None})
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "Contradicciones ground-truth ↔ ficha (0)" in out


def test_espejo_cubre_los_parametros_de_cada_planeta(toy_vault, capsys):
    """La evidencia del issue nombra `planets[]`: en NEA `pl_rvamp` (K) y `pl_orbeccen` (e) faltan
    seguido, así que el rellenado con literatura es MÁS probable ahí que en el host."""
    write_gt(toy_vault, [{"letter": "b", "P_days": 365.25, "K_ms": None, "e": 0.0,
                          "mass_earth": 1.0, "status": "confirmed"}])
    ficha_espejo(toy_vault, {"planets": [{"letter": "b", "P_days": 365.25, "K_ms": 2.5,
                                          "e": 0.3, "mass_earth": 1.0, "status": "confirmed"}]})
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "`b.K_ms: 2.5` pero el ground-truth no tiene el valor" in out
    assert "`b.e: 0.3` contradice el ground-truth (0.0)" in out


def test_espejo_no_duplica_el_planeta_que_no_esta_en_nea(toy_vault, capsys):
    """Un planeta de más se reporta ENTERO (una línea); repetirlo campo por campo sería ruido sobre
    el mismo hallazgo."""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "b", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"},
                                         {"letter": "z", "P_days": 9.9, "K_ms": 3.0}]},
                 "**b** (P=365 d) y **z** (P=9.9 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "planeta `z` en la ficha y NO en el ground-truth" in out
    assert "z.P_days" not in out and "z.K_ms" not in out


def test_espejo_compara_que_planetas_no_cuantos(toy_vault, capsys):
    """El agujero que dejaba el `len()`: la ficha lista **b** y **d**, NEA confirma **b** y **c** —
    mismo largo, planetas distintos, lint en verde. Y no es un caso raro: es exactamente cómo una
    señal no confirmada termina en `planets[]` (donde se lee como ground-truth) en vez de en
    `disputes` como `d.existence`. Un planeta entero inventado en la capa auditable era invisible.  @inv INV-09"""
    write_gt(toy_vault, [gt_planet("b"), gt_planet("c")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "b", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"},
                                         {"letter": "d", "P_days": 11.5, "K_ms": 0.6}]},
                 "**b** (P=365 d) y **d** (P=11.5 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "planeta `d` en la ficha y NO en el ground-truth" in out
    assert "el ground-truth trae el planeta `c` y la ficha no lo lista" in out


def test_espejo_reporta_la_letra_repetida(toy_vault, capsys):
    """Lo único que el conteo veía y el conjunto de letras no: `planets[]` con la misma letra dos
    veces (dos fuentes pegadas a mano). Sin esto, el reemplazo perdía un chequeo."""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "b", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"},
                                         {"letter": "b", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]},
                 "**b** (P=365 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "planeta `b` repetido en `planets[]` (2 veces)" in out


def test_ficha_con_planets_mal_formado_no_revienta_el_espejo(toy_vault, capsys):
    """`mirror_issues` recibe la ficha RE-PARSEADA aparte del barrido principal de notas —`fm_ficha`
    es un dict nuevo, no el que ese barrido ya normalizó—: sin volver a normalizar ADENTRO de
    `mirror_issues`, un elemento de `planets` que no es mapa llega crudo a `pl.get("letter")` y
    revienta el espejo #70 con un AttributeError en cuanto la ficha tiene ground-truth."""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"planets": ["b_a_medio_escribir",
                                         {"letter": "b", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]})
    rc, out = run_lint(capsys)
    assert "Traceback" not in out
    assert "en la ficha y NO en el ground-truth" not in out
    assert "el ground-truth trae el planeta" not in out


def test_ficha_sin_ground_truth_se_reporta(toy_vault, capsys):
    """El barrido del espejo lo maneja el JSON, así que una ficha SIN archivo no la miraba nadie:
    se le podían inventar `teff_K`, `P_rot_days` o planetas enteros con el lint en verde. Es
    alcanzable sin salirse de lo documentado (`make_notes.py <slug>` corre solo, y el sub-modo
    borrar de `maintain` saca el JSON). Backlog, no bloqueante: la garantía no corrió acá, que es
    distinto de una violación (mismo criterio que #55 y #56)."""
    ficha_espejo(toy_vault, {"teff_K": 9999.0, "P_rot_days": 34.0, "planets": []},
                 "Prosa con P_rot 34 d [[2019A....1A]]\n")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "ficha sin `raw/ground_truth/<slug>.json`" in out


def test_ground_truth_sin_ficha_se_reporta(toy_vault, capsys):
    """Hermano simétrico de "ficha sin ground-truth". Un `raw/ground_truth/<slug>.json` sin su
    `stars/<slug>.md` es un renombre a medias o una ficha borrada sin limpiar: el espejo #70 no
    compara nada y nadie avisa que ese ground-truth quedó colgado."""
    (toy_vault.GROUND_TRUTH / "huerfana.json").write_text(
        json.dumps({"slug": "huerfana", "host": {"mass_msun": 1.0}, "planets": []}),
        encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert "huerfana" in rep, "un ground-truth sin ficha no aparece en el reporte"


def test_slug_interno_del_ground_truth_que_no_matchea_el_archivo(toy_vault, capsys):
    """El campo `slug` de adentro ganaba sobre el nombre del archivo, así que un renombre a medias
    —el sub-modo C de `maintain` nombra el archivo, la nota y el registro, no el campo— dejaba al
    espejo buscando una ficha inexistente: MUDO en silencio, que es lo que #70 existe para impedir."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "otro_slug", "host": {"teff_K": 5344.0}, "planets": []}),
        encoding="utf-8")
    ficha_espejo(toy_vault, {"teff_K": 9999.0, "planets": []}, "Prosa.\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "declara `slug: otro_slug` y el archivo es test_star.json" in out
    assert "`teff_K: 9999.0` contradice el ground-truth" in out       # y la ficha SÍ se compara


def test_ground_truth_ilegible_se_reporta_y_no_voltea_el_lint(toy_vault, capsys):
    """Un JSON corrupto abortaba la corrida entera con JSONDecodeError. El lint es la compuerta de
    CI: reporta la bóveda rara y sigue con el resto."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text("{no es json", encoding="utf-8")
    mk_note(toy_vault.CONCEPTS / "methods", "suelta", {"tags": ["methods"]}, "sin links\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "Traceback" not in out
    assert "no se pudo leer" in out
    assert "## Notas huérfanas (sin links entrantes) (1)" in out      # el barrido siguió


def test_ground_truth_no_es_objeto_se_reporta(toy_vault, capsys):
    """Distinto del JSON ilegible de arriba: acá el JSON SÍ parsea (`json.loads` no revienta) pero
    no es un objeto (un array pelado, un número, …). Sin este chequeo `gt.get("slug")` tres líneas
    más abajo revienta con AttributeError sobre una lista, y el barrido entero se cae con él."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(json.dumps(["x"]), encoding="utf-8")
    mk_note(toy_vault.CONCEPTS / "methods", "suelta", {"tags": ["methods"]}, "sin links\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "Traceback" not in out
    assert "no es un objeto JSON (es list)" in out
    assert "## Notas huérfanas (sin links entrantes) (1)" in out      # el barrido siguió


def test_ground_truth_planets_no_es_lista_se_reporta(toy_vault, capsys):
    """Hermano del `host` no-mapa: un `planets` de nivel superior que no es lista (edición a mano)
    se itera más abajo (`for x in planetas_gt`) para separar los elementos malformados de los
    válidos — sin reportarlo y sanearlo a `[]` acá, ese `for` revienta iterando un entero."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "test_star", "host": {"mass_msun": 1.0}, "planets": 5}),
        encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "Traceback" not in out
    assert "`planets` del ground-truth no es una lista (es int)" in out


def test_ground_truth_con_planetas_mal_formados_no_voltea_el_lint(toy_vault, capsys):
    """`raw/` lo cura el usuario a mano: un `planets` con un elemento que no es mapa rompía el
    espejo con AttributeError."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "test_star", "host": {"mass_msun": 1.0},
                    "planets": ["b", {"letter": "c", "P_days": 1.0}]}), encoding="utf-8")
    ficha_espejo(toy_vault, {"planets": [{"letter": "c", "P_days": 1.0}]}, "**c** (P=1 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "Traceback" not in out
    assert "1 entrada(s) de `planets` del ground-truth que no son un mapa" in out


def test_host_del_ground_truth_no_mapa_se_reporta(toy_vault, capsys):
    """Con `host` escalar el espejo deja de vigilar los cuatro campos estelares SIN reportar nada,
    mientras el hermano `planets` no-lista sí reporta. Falso limpio asimétrico."""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "test_star", "host": "no-soy-un-mapa", "planets": []}),
        encoding="utf-8")
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": []}, "**b** (P=1 d)\n")
    rc, rep = run_lint_reporte(capsys)
    assert "host" in rep, "el `host` malformado del ground-truth no se reporta"


def test_ground_truth_con_valores_no_numericos_no_voltea_el_lint(toy_vault, capsys):
    """Ground-truth corrupto (K_ms/P_days/e/mass_msun editado a mano como texto) alimentado a
    `msini_earth` revienta comparando un string con 0 — se detecta ANTES de llamarlo y se reporta
    en vez de tumbar el barrido con un TypeError."""
    write_gt(toy_vault, [{"letter": "b", "P_days": 365.0, "K_ms": "no-numérico", "e": 0.0,
                          "mass_earth": 1.0, "status": "confirmed"}])
    assert run_lint(capsys)[0] in (0, 1)


def test_ficha_sin_frontmatter_no_genera_hallazgos_fantasma(toy_vault, capsys):
    """Sin frontmatter legible, comparar campo por campo producía un hallazgo por cada valor de NEA
    ('teff_K: None contradice…') apuntando al síntoma equivocado."""
    write_gt(toy_vault, [gt_planet("b")], host={"teff_K": 5344.0, "spectral_type": "G8V"})
    (toy_vault.STARS / "test_star.md").write_text("# Estrella\n\nprosa sin frontmatter\n",
                                                  encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "no tiene frontmatter legible" in out
    assert "contradice el ground-truth" not in out


def test_el_template_no_satisface_el_proxy_de_planeta(toy_vault, capsys):
    """Regresión de #72: el patrón de negrita usaba `[^*]*`, que cruza saltos de línea, así que
    matcheaba el texto ENTRE dos negritas cualesquiera. El ejemplo que #72 metió en el template
    ("11.5 d es el armónico de 34 d") dejaba al planeta **d** —de las letras más frecuentes del
    corpus— "discutido" en una ficha con CERO líneas de prosa."""
    write_gt(toy_vault, [gt_planet(l) for l in "bcdefg"])
    import make_notes as mn
    mn.write_star_note("test_star", force=False)
    link_from_log(toy_vault, "test_star")
    rc, out = run_lint(capsys)
    faltan = [l for l in "bcdefg" if f"planeta {l} en frontmatter pero no discutido en prosa" not in out]
    assert faltan == [], f"el template ya 'discute' {faltan} sin una sola línea de prosa"




def test_p_rot_documentado_en_la_prosa_no_es_backlog(toy_vault, capsys):
    """#70 punto 4: `P_rot_days` nulo dejó de ser "campo incompleto" (no era accionable: NEA no lo
    tiene y completarlo es justo lo prohibido). Lo accionable es que el P_rot esté DOCUMENTADO en
    la prosa con su cita — si está, no hay nada que reportar."""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"P_rot_days": None},
                 "**b** (P=365 d)\n\nEl período de rotación es 34 d [[2019A....1A]].\n")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "sin P_rot" not in out


def test_p_rot_ni_en_nea_ni_citado_sigue_siendo_backlog(toy_vault, capsys):
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault, {"P_rot_days": None})
    rc, out = run_lint(capsys)
    assert rc == 0                                       # backlog, no bloquea
    assert "sin P_rot: NEA no lo trae y el cuerpo no documenta uno citado" in out


@pytest.mark.parametrize("linea,documentado", [
    ("P_rot = 34 d [[2019A....1A]]", True),
    ("El período de rotación es 34 d [[2019A....1A]]", True),
    ("The rotation period is 34 d [[2019A....1A]]", True),
    # D-42/INV-86: la palabra pelada dejó de ser respaldo — sin premisas no es inferencia.
    ("$P_{rot}$ ≈ 34 d, inferencia a partir del ciclo", False),      # lectura propia, marcada
    # la notación que el propio CLAUDE.md pide en vault/wiki/ ($...$) — sin esto la heurística
    # marcaba "sin P_rot" sobre notas que SÍ lo documentan
    (r"con $P_{\rm rot}$ = 34 d [[2019A....1A]]", True),
    (r"P$_{\rm rot}$ ≈ 34 d [[2019A....1A]]", True),
    (r"$P_\mathrm{rot}$ = 34 d [[2019A....1A]]", True),
    ("P_rot = 34 d", False),                                        # sin respaldo: no cuenta
    ("Nada que ver [[2019A....1A]]", False),                        # cita sin la afirmación
    ("Protostellar disks en [[2019A....1A]]", False),               # "Prot" de otra palabra
    ("la rotación estelar de la muestra [[2019A....1A]]", False),   # sin "período de"
])
def test_prot_citado_regex(linea, documentado):
    assert lint.prot_documentado(linea) is documentado


@pytest.mark.parametrize("texto,documentado", [
    ("El período de rotación es\n34 d [[2019A....1A]].", True),      # prosa envuelta a 100 columnas
    ("[[2019A....1A]] mide un período de rotación de 34 d.", True),  # la cita, antes de la mención
    ("No se conoce el período de rotación [[2019A....1A]].", False), # el hueco, no el dato
    ("El P_rot no está medido [[2019A....1A]].", False),
    ("Falta el P_rot; ver [[2019A....1A]].", False),
    ("El P_rot es 34 d. Otra cosa [[2019A....1A]].", False),         # cita de OTRA oración
    ("$P_{rot} = 32.1$ d (Table 1, p. 5515) [[2019A....1A]]", True),  # #708: «p. N» no corta
    ("P_rot = 32 d (Sec. 2, Fig. 7; pp. 3-4) [[2019A....1A]]", False),  # el «;» sigue cortando
    ("P_rot = 32 d según Yu et al. (Sect. 2) [[2019A....1A]]", True),
])
def test_prot_documentado_por_oracion(texto, documentado):
    """#70: el ámbito es la ORACIÓN (mención + cita en cualquier orden, sin negador), no la línea.
    Los tres modos de falla medidos: prosa envuelta, cita antes de la mención, y el hueco declarado
    —"no se conoce el período de rotación [[ref]]"— que apagaba el backlog que existe para eso."""
    assert lint.prot_documentado(texto) is documentado


@pytest.mark.parametrize("texto,documentado", [
    # el negador niega OTRA cosa en la misma oración: el P_rot SÍ está documentado y citado
    ("El período de rotación es 34 d [[2019abc]] y no hay señal en el bisector.", True),
    ("P_rot = 34 d [[2019abc]], aunque no se conoce la inclinación.", True),
    # el negador sí niega el P_rot: sigue siendo hueco
    ("No se conoce el período de rotación [[2019abc]].", False),
    ("El período de rotación no fue medido [[2019abc]].", False),
])
def test_prot_negador_de_otra_cosa_no_apaga_el_hallazgo(texto, documentado):
    """El negador se busca en toda la oración, así que cualquier "no hay …" que conviva con la
    mención apaga el backlog de `P_rot`. Es el falso NEGATIVO del chequeo: la ficha queda sin el
    hueco marcado justamente cuando el dato SÍ está."""
    assert lint.prot_documentado(texto) is documentado


def test_same_value_tolerancias():
    """Unitario del comparador: los números viajan por YAML y JSON y vuelven con otro tipo."""
    assert lint.same_value(34, 34.0) and lint.same_value(None, None)
    assert lint.same_value("G8V", " G8V ") and lint.same_value(0.0, 0.0)
    assert not lint.same_value(34.0, None) and not lint.same_value(None, 34.0)
    assert not lint.same_value(34.0, 20.0) and not lint.same_value("G8V", "K0V")
    assert lint.same_value(1e6, 1e6 + 0.5)               # tolerancia relativa
    assert not lint.same_value(1.0, 1.1)


def test_mirror_issues_sin_ground_truth_no_inventa():
    """Unitario: con un GT vacío y una ficha vacía no hay nada que reportar (una bóveda recién
    creada no puede empezar en rojo)."""
    assert lint.mirror_issues("x", {}, {}) == []
    assert lint.mirror_issues("x", {"planets": []}, {"host": {}, "planets": []}) == []


def test_masa_inconsistente(toy_vault, capsys):
    # @inv INV-10
    write_gt(toy_vault, [gt_planet("b", mass=300.0),          # 300 M⊕ vs implícita ~1
                         gt_planet("c", flag="best-mass espuria")])
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## Ground-truth: masa inconsistente con m·sini (K,P,e,M*) (2)" in out
    assert "m·sini implícita" in out and "best-mass espuria" in out


def test_masa_consistente_no_flaggea(toy_vault, capsys):
    write_gt(toy_vault, [gt_planet("b", mass=1.05)])
    rc, out = run_lint(capsys)
    assert rc == 0


def test_thesis_link_colgante(toy_vault, capsys):
    mk_note(toy_vault.PAPERS, "2020papA...1..1A",
            {"tags": ["paper"], "thesis_links": ["concepto-inexistente"], "bearing": "supports"}, "")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## thesis_links sin página destino (1)" in out
    mk_note(toy_vault.CONCEPTS / "methods", "concepto-inexistente", {"tags": ["methods"]},
            "ahora existe [[2020papA...1..1A]]\n")
    link_from_log(toy_vault, "concepto-inexistente")
    rc, out = run_lint(capsys)
    assert "## thesis_links sin página destino (0)" in out


def test_dispute_ref_colgante(toy_vault, capsys):
    """El bibcode que sostiene una posición tiene que existir como nota de paper: si no, la disputa
    no es trazable (typo, o paper sin ingestar)."""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b"}],
             "disputes": [{"field": "b.existence",
                           "posiciones": [{"ref": "2020disD...1..1D"},
                                          {"source": "ground_truth", "value": "confirmed"}]}]},
            "**b** (P=1 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "## disputes: ref de una posición sin paper destino (1)" in out
    # la ref existe pero NO es nota de paper → sigue colgante
    mk_note(toy_vault.QUERIES, "2020disD...1..1D", {"tags": ["query"]}, "")
    link_from_log(toy_vault, "2020disD...1..1D")
    rc, out = run_lint(capsys)
    assert "## disputes: ref de una posición sin paper destino (1)" in out


def test_dispute_ref_con_paper_ok(toy_vault, capsys):
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b"}],
             "disputes": [{"field": "b.K", "note": "K distinto",
                           "posiciones": [{"ref": "2020disD...1..1D", "value": 1.4},
                                          {"source": "ground_truth", "value": 0.9}]}]},
            "**b** (P=1 d)\n")
    mk_note(toy_vault.PAPERS, "2020disD...1..1D", {"tags": ["paper"]}, "")
    rc, out = run_lint(capsys)
    assert "## disputes: ref de una posición sin paper destino (0)" in out


def test_disputes_dentro_de_planets_bloquean_en_bad_disputes(toy_vault, capsys):
    """El lint lee sólo `disputes[]` a nivel nota (una sola semántica). Lo que NO puede pasar es
    que una disputa anidada en el planeta quede invisible y la bóveda siga en verde: bloquea en
    `bad_disputes`, con la forma viva en el mensaje (#669: ya no es una fila de schema retirado).
    @inv INV-13"""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b", "disputes": [
                 {"field": "K", "ref": "2020disD...1..1D", "alt": 1.4},
                 {"field": "existence", "ref": "2020disD...1..1D"}]}]},
            "**b** (P=1 d)\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    (item,) = lint.collect().por_clave("bad_disputes").items
    assert item[0] == "test_star" and "`disputes` dentro de `planets[]` (planeta b)" in item[1]
    assert "a nivel nota" in item[1]


def test_disputes_escalar_dentro_de_un_planeta_del_schema_viejo_se_reporta(toy_vault, capsys):
    """`isinstance(d,(list,dict,str))` filtra el escalar: sección "(0)", exit 0. Un crash cambiado
    por SILENCIO es el modo de falla que el docstring de `planet_disputes` dice impedir."""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b", "disputes": 5}]}, "**b** (P=1 d)\n")
    rc, rep = run_lint(capsys)
    assert rc == 1, "una disputa en el schema viejo mal formada no bloquea ni se reporta"


def test_disputes_string_del_schema_viejo_no_cuenta_una_por_caracter(toy_vault, capsys):
    """`len("abcdefg")` = 7 disputas inventadas, una por letra. #687: the message names the planet,
    so the string is ONE item naming `b` once — not one per character (AUD-722)."""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b", "disputes": "abcdefg"}]}, "**b** (P=1 d)\n")
    (item,) = lint.collect().por_clave("bad_disputes").items
    assert item[0] == "test_star" and "(planeta b)" in item[1], item


# ── WARN (no bloquean) ───────────────────────────────────────────────────────

def test_fuga_de_implementacion_warn(toy_vault, capsys):
    # @inv INV-04
    mk_note(toy_vault.CONCEPTS / "methods", "nota",
            {"tags": ["methods"]},
            "La perilla del contraste se ajusta así.\n"
            "> perilla mencionada en blockquote meta: exenta\n")
    link_from_log(toy_vault, "nota")
    rc, out = run_lint(capsys)
    assert rc == 0                                   # WARN no bloquea
    assert "Fuga de implementación (código no bibliográfico) → frontera dura (WARN, revisar a mano) (1)" in out
    assert "perilla" in out


def test_fuga_numera_lineas_como_grep(toy_vault, capsys):
    """#29: la línea reportada es la de `grep -n` (convención fija del corpus) — un form feed
    colado en la nota no corre la numeración (splitlines() lo contaría como salto extra)."""
    mk_note(toy_vault.CONCEPTS / "methods", "nota", {"tags": ["methods"]},
            "línea uno\ncon un form feed \x0c en el medio\nla perilla en la línea 3\n")
    link_from_log(toy_vault, "nota")
    rc, out = run_lint(capsys)
    # AUD-190: la numeración es la del ARCHIVO, no la del cuerpo — es lo que `L{i}` promete por
    # convención (`grep -n`), y en una ficha de estrella el frontmatter tiene decenas de líneas, así
    # que contar desde el cuerpo mandaba al operador a otra parte de la nota. Acá el frontmatter
    # ocupa 4 líneas (`---`, `tags:`, `- methods`, `---`), así que la perilla es la 7.
    # Con splitlines() el \x0c partiría la 6 en dos y la perilla se correría a la 8.
    assert "L7 [perilla" in out


def test_objetivo_default_warn(toy_vault, capsys):
    """Guard de config: objective.yaml sin instanciar (name = default del template) → WARN.  @inv INV-57"""
    import lib_config as cfg
    from conftest import write_yaml
    obj = dict(cfg.load_objective())
    obj["name"] = cfg.DEFAULT_OBJECTIVE_NAME
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    rc, out = run_lint(capsys)
    assert rc == 0                                   # WARN, no bloquea
    assert "objective.name sigue siendo el placeholder del template" in out
    assert "`setup`" in out


def test_objetivo_propio_sin_warn(toy_vault, capsys):
    rc, out = run_lint(capsys)                       # el toy objective ya tiene name propio
    assert "Objetivo sin instanciar (WARN — objective.yaml sigue en el placeholder del template) (0)" in out


def test_objective_yaml_invalido_no_voltea_el_lint(toy_vault, capsys):
    """El skill `setup` hace que el agente escriba REGEX dentro de YAML: un `:` sin comillas es el
    error más probable de toda la config. El lint es la compuerta de CI: reporta, no se muere."""
    cfg.OBJECTIVE_YAML.write_text("name: x\nrelevance:\n  facets:\n    rv: v: mal\n",
                                  encoding="utf-8")
    assert run_lint(capsys)[0] in (0, 1)


def test_area_no_declarada_warn(toy_vault, capsys):
    mk_note(toy_vault.CONCEPTS / "zzz", "nota", {"tags": ["zzz"]}, "área typo\n")
    link_from_log(toy_vault, "nota")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "concepts/zzz/" in out and "¿typo o área nueva sin declarar?" in out


def test_obsidian_en_raiz_warn(toy_vault, capsys):
    """Guard de operación: .obsidian/ en la raíz del repo (vault abierto ahí por error) → WARN.  @inv INV-65"""
    (toy_vault.ROOT / ".obsidian").mkdir()
    rc, out = run_lint(capsys)
    assert rc == 0                                   # WARN, no bloquea
    assert "Obsidian fue abierto en la raíz en vez de `vault/`" in out


def test_sin_obsidian_en_raiz_sin_warn(toy_vault, capsys):
    rc, out = run_lint(capsys)
    assert "Obsidian en la raíz del repo (WARN — la bóveda se abre en vault/) (0)" in out


def test_pdf_drift_ambas_direcciones(toy_vault, capsys):
    # (a) PDF bajado pero frontmatter pdf: null
    pdf_dir = toy_vault.PDFS / "test_star"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    (pdf_dir / "2020drfA...1..1A.pdf").write_bytes(b"%PDF")
    mk_note(toy_vault.PAPERS, "2020drfA...1..1A", {"tags": ["paper"], "pdf": None}, "")
    # (b) frontmatter apunta a un PDF que no existe
    mk_note(toy_vault.PAPERS, "2020drfB...1..1B",
            {"tags": ["paper"], "pdf": "../../raw/pdfs/test_star/no-esta.pdf"}, "")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "PDF en disco sin linkear" in out
    assert "apunta a archivo inexistente" in out


PDF_LABEL = ("PDF ↔ disco / cuerpo (WARN — higiene: frontmatter `pdf` vs PDF bajado vs "
             "link de cabecera)")


def _nota_con_pdf(toy_vault, stem, cuerpo):
    """Nota de paper con el PDF en disco y el frontmatter apuntándolo; el cuerpo lo pone el test."""
    pdf_dir = toy_vault.PDFS / "test_star"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    (pdf_dir / f"{stem}.pdf").write_bytes(b"%PDF")
    rel = f"../../raw/pdfs/test_star/{stem}.pdf"
    mk_note(toy_vault.PAPERS, stem, {"tags": ["paper"], "pdf": rel}, cuerpo.format(rel=rel))
    return rel


def test_pdf_linkeado_correcto_sin_warn(toy_vault, capsys):
    """Nota sana: PDF en disco, frontmatter apuntándolo y cabecera con el link → 0 hallazgos."""
    _nota_con_pdf(toy_vault, "2020okC....1..1C",
                  "# T\n\n**Ana** (2020)\n· ADS: `2020okC....1..1C` · [📄 PDF]({rel})\n")
    rc, out = run_lint(capsys)
    assert f"{PDF_LABEL} (0)" in out


def test_cuerpo_sin_link_pdf_se_marca(toy_vault, capsys):
    """#48: el frontmatter está sano (el chequeo viejo no ve nada) pero la cabecera no tiene el
    link → WARN accionable, apuntando al backfill."""
    _nota_con_pdf(toy_vault, "2020nolD...1..1D",
                  "# T\n\n**Ana** (2020)\n· ADS: `2020nolD...1..1D`\n")
    rc, out = run_lint(capsys)
    assert rc == 0                                    # WARN, no bloquea
    assert "sin `[📄 PDF]` en el cuerpo" in out
    assert "--restamp-pdf-links" in out


def test_cabecera_fuera_del_contrato_se_marca(toy_vault, capsys):
    """#48, el caso que quedaba mudo: sin línea de cabecera reconocible, stamp_pdf_link saltea
    la nota → el lint la distingue del caso anterior (hay que normalizar la cabecera primero).

    ⚠ Desde #380 el mensaje nombra CUÁL de los dos estados es: acá no hay ninguna línea con forma
    de cabecera, así que es **ausente** y la acción es reconstruir, no mover."""
    _nota_con_pdf(toy_vault, "2012ApJ...753..122T",
                  "# T\n\nAna Pérez (2012), escrito a mano sin la línea de cabecera\n")
    rc, out = run_lint(capsys)
    assert "cabecera AUSENTE" in out


def test_link_en_cuerpo_sin_pdf_vigente_se_marca(toy_vault, capsys):
    """Drift inverso: el cuerpo linkea un PDF que el frontmatter ya no tiene."""
    mk_note(toy_vault.PAPERS, "2020invE...1..1E", {"tags": ["paper"], "pdf": None},
            "# T\n\n**Ana** (2020)\n· ADS: `2020invE...1..1E` · "
            "[📄 PDF](../../raw/pdfs/test_star/2020invE...1..1E.pdf)\n")
    rc, out = run_lint(capsys)
    assert "sin PDF vigente en `pdf`" in out


def test_nota_sin_pdf_ni_link_sin_warn(toy_vault, capsys):
    """Paper sin PDF bajado: ni frontmatter ni cuerpo lo mencionan → nada que marcar."""
    mk_note(toy_vault.PAPERS, "2020nadF...1..1F", {"tags": ["paper"], "pdf": None},
            "# T\n\n**Ana** (2020)\n· ADS: `2020nadF...1..1F`\n")
    rc, out = run_lint(capsys)
    assert f"{PDF_LABEL} (0)" in out


def test_fuente_pendiente_listada(toy_vault, capsys):
    mk_note(toy_vault.PAPERS, "1999Paywall",
            {"tags": ["paper"], "pending_source": "paywall", "doi": "10.1/pw"}, "")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "Fuentes pendientes" in out
    assert "paywall — proveer la fuente; puntero: 10.1/pw" in out


def test_fulltext_ilegible(toy_vault, capsys):
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020badB...1..1B.txt").write_text(MOJIBAKE, encoding="utf-8")
    (d / "2020okC....1..1C.txt").write_text("texto perfectamente legible " * 20, encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "fulltext/test_star/2020badB...1..1B.txt" in out
    assert "2020okC....1..1C" not in out.split("Fulltext ilegible")[1].split("##")[0]


# ── copias del mismo .txt entre slugs (#190) ─────────────────────────────────
#
# D-18 copia el `.txt` de un bibcode a cada slug que lo reclama, y `raw/` es inmutable, así que las
# copias no derivan solas (medido en una bóveda real: 672 `.txt` para 639 bibcodes → 30 duplicados,
# los 30 idénticos). Pero `extract_fulltext` reescribe el `.txt` en tres casos —`--force`, upgrade a
# OCR, backfill de marcas— y **ninguno propaga a las otras copias**: la divergencia no es deriva,
# es alguien que re-extrajo bajo un slug y no bajo el otro. El lint hasheaba UNA copia
# (`setdefault` → la primera alfabética) y descartaba el resto, así que un par verificado contra la
# otra se comparaba contra un archivo que nunca leyó — justo el falso limpio que D-20 existe para
# no producir.

FT_DIV = "2020divX...1..1X"


def _sembrar_copias(toy_vault, **por_slug):
    """Escribe `<slug>/<FT_DIV>.txt` con el contenido dado, uno por slug."""
    for slug, contenido in por_slug.items():
        d = toy_vault.FULLTEXT / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{FT_DIV}.txt").write_text(contenido, encoding="utf-8")


def test_mismo_bibcode_con_txt_distinto_entre_slugs_es_hallazgo(toy_vault, capsys):
    """El caso que #190 nombra: dos copias del MISMO bibcode con bytes distintos.

    @inv INV-135"""
    _sembrar_copias(toy_vault,
                    aaa_star="texto legible de la copia vieja " * 20,
                    zzz_tema="texto legible de la copia RE-EXTRAIDA " * 20)
    rc, out = run_lint_reporte(capsys)
    cat = lint.collect().por_clave("divergent_txt")
    assert cat is not None, "el lint no tiene categoría para las copias divergentes"
    assert [it[0] for it in cat.items] == [FT_DIV]
    assert "2 versiones distintas" in cat.items[0][1]
    # nombra TODAS las copias, no sólo la que gana el `setdefault` (si sólo nombrara una, el
    # operador no sabría contra qué comparar).
    assert "fulltext/aaa_star/2020divX...1..1X.txt" in out
    assert "fulltext/zzz_tema/2020divX...1..1X.txt" in out
    assert rc == 1, "la divergencia deja el ancla de fuente sin poder evaluarse: bloquea"


def test_dos_copias_identicas_no_son_hallazgo(toy_vault, capsys):
    """Contra-caso: el estado NORMAL de la bóveda (D-18 copia, nadie re-extrae) no puede hablar.

    @inv INV-135"""
    igual = "texto legible identico en los dos slugs " * 20
    _sembrar_copias(toy_vault, aaa_star=igual, zzz_tema=igual)
    rc, out = run_lint_reporte(capsys)
    cat = lint.collect().por_clave("divergent_txt")
    assert cat is not None, "el lint no tiene categoría para las copias divergentes"
    assert [it[0] for it in cat.items] == []
    assert rc == 0


def test_bibcodes_distintos_con_texto_distinto_no_son_hallazgo(toy_vault, capsys):
    """Contra-caso 2: la categoría compara copias del MISMO bibcode, no `.txt` entre sí."""
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020aaaA...1..1A.txt").write_text("texto legible del paper A " * 20, encoding="utf-8")
    (d / "2020bbbB...1..1B.txt").write_text("texto legible del paper B " * 20, encoding="utf-8")
    rc, out = run_lint_reporte(capsys)
    cat = lint.collect().por_clave("divergent_txt")
    assert cat is not None, "el lint no tiene categoría para las copias divergentes"
    assert [it[0] for it in cat.items] == []
    assert rc == 0


def test_la_divergencia_nombra_las_tres_copias_y_sus_hashes(toy_vault, capsys):
    """Con tres slugs y dos contenidos, el hallazgo agrupa por hash: el operador tiene que poder
    ver cuál es la copia sola y cuáles las dos que coinciden, para decidir cuál re-extraer."""
    import lib_blocks as lb
    viejo, nuevo = "texto legible viejo " * 20, "texto legible NUEVO " * 20
    _sembrar_copias(toy_vault, aaa_star=viejo, mmm_tema=viejo, zzz_tema=nuevo)
    lint.main()
    capsys.readouterr()
    cat = lint.collect().por_clave("divergent_txt")
    assert cat is not None, "el lint no tiene categoría para las copias divergentes"
    assert len(cat.items) == 1
    msg = cat.items[0][1]
    assert "2 versiones distintas" in msg
    assert lb.sha10(viejo) in msg and lb.sha10(nuevo) in msg
    for slug in ("aaa_star", "mmm_tema", "zzz_tema"):
        assert f"fulltext/{slug}/{FT_DIV}.txt" in msg


def test_el_chequeo_de_divergencia_no_agrega_ni_una_lectura(toy_vault, monkeypatch):
    """Requisito explícito de #190: el lint YA lee esos archivos (77 % de su tiempo) y descartaba
    los duplicados con `setdefault`. Acumular y comparar no puede costar una lectura más — si la
    costara, el chequeo dejaría de ser gratis justamente en el archivo más caro del barrido.

    @inv INV-135"""
    _sembrar_copias(toy_vault,
                    aaa_star="texto legible de la copia vieja " * 20,
                    zzz_tema="texto legible de la copia RE-EXTRAIDA " * 20)
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020okC....1..1C.txt").write_text("texto legible suelto " * 20, encoding="utf-8")

    import builtins
    real_open = builtins.open
    leidos = []

    def contar(file, *a, **kw):
        try:
            ruta = Path(file).as_posix()
        except TypeError:
            ruta = ""
        if "/fulltext/" in ruta and ruta.endswith(".txt"):
            leidos.append(ruta)
        return real_open(file, *a, **kw)

    monkeypatch.setattr(builtins, "open", contar)
    lint.collect()
    monkeypatch.undo()
    assert len(leidos) == 3, f"el barrido leyó {len(leidos)} veces 3 archivos: {leidos}"
    assert len(set(leidos)) == 3


def test_la_divergencia_es_bloqueante_y_no_depende_del_flag_cierre(toy_vault):
    """La severidad, declarada una sola vez (10.1). Bloqueante ⇒ cuenta para el exit venga de donde
    venga, igual que `verif_sin_archivo`: no es deuda, es una garantía que no se puede evaluar."""
    _sembrar_copias(toy_vault,
                    aaa_star="texto legible de la copia vieja " * 20,
                    zzz_tema="texto legible de la copia RE-EXTRAIDA " * 20)
    cat = lint.collect().por_clave("divergent_txt")
    assert cat is not None, "el lint no tiene categoría para las copias divergentes"
    assert cat.severidad == lint.SEV_BLOQUEANTE
    assert "divergent_txt" in {c.clave for c in lint.collect().bloquean()}
    assert "divergent_txt" in {c.clave for c in lint.collect(cierre=True).bloquean()}


# ── precondiciones / backlog ─────────────────────────────────────────────────

def test_cita_sin_fulltext_no_verificable(toy_vault, capsys):
    # @inv INV-03
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    mk_note(toy_vault.QUERIES, "mi-query", {"tags": ["query"]},
            "Según [[2020citC...1..1C]] pasa X.\n")
    link_from_log(toy_vault, "mi-query")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "cita 2020citC...1..1C sin fulltext" in out
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020citC...1..1C.txt").write_text("texto legible del paper " * 20, encoding="utf-8")
    rc, out = run_lint(capsys)
    assert "Citas no verificables en ficha/query/concepto/hipótesis (sin fulltext) (0)" in out


def test_con_citas_pero_sin_bloque_verify(toy_vault, capsys):
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020citC...1..1C.txt").write_text("texto legible del paper " * 20, encoding="utf-8")
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "con-citas", {"tags": ["methods"]},
            "Afirmación citada [[2020citC...1..1C]].\n")
    link_from_log(toy_vault, "con-citas")
    rc, out = run_lint(capsys)
    assert "sin bloque de verify-citations" in out
    # con el bloque presente deja de listarse
    mk_note(toy_vault.CONCEPTS / "methods", "con-citas", {"tags": ["methods"]},
            "Afirmación citada [[2020citC...1..1C]].\n\n## Verificación de citas\nok\n")
    rc, out = run_lint(capsys)
    assert "## Sin verificar: nota con citas y sin bloque verify-citations (backlog: pasada periódica; con `--cierre` bloquea) (0)" in out


def test_cobertura_concepto_sin_citas(toy_vault, capsys):
    mk_note(toy_vault.CONCEPTS / "methods", "sin-citas", {"tags": ["methods"]},
            "Afirma sin ninguna fuente.\n")
    link_from_log(toy_vault, "sin-citas")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "- sin-citas → sin citas [[bibcode]]" in out


def test_campos_incompletos(toy_vault, capsys):
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": None, "activity_indicators_expected": [],
             "planets": [{"letter": "b"}, {"letter": "c"}]},
            "Sólo **b** (P=20 d) se discute; c no aparece marcada.\n")
    mk_note(toy_vault.PAPERS, "2020papA...1..1A",
            {"tags": ["paper"], "methods": [],
             "thesis_links": ["algo"], "bearing": None}, "")
    _bajado(toy_vault, "2020papA...1..1A")
    mk_note(toy_vault.CONCEPTS / "methods", "algo", {"tags": ["methods"]}, "destino [[test_star]]\n")
    link_from_log(toy_vault, "algo")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "sin P_rot: NEA no lo trae y el cuerpo no documenta uno citado" in out
    assert "activity_indicators_expected vacío" in out
    assert "planeta c en frontmatter pero no discutido en prosa" in out
    assert "planeta b" not in out                     # b sí está discutida
    assert "paper relevante sin methods" in out
    # D-21 retiró `bearing` del paper, así que el campo incompleto "thesis_links sin
    # bearing" quedó sin población y se eliminó con el schema que lo generaba.
    assert "thesis_links sin bearing" not in out


def test_prosa_reconoce_variantes_de_mencion(toy_vault, capsys):
    body = ("La señal **b** es sólida.\n\n| c | 49.3 |\n\n"
            "El valor $K_d$ es chico.\ne (P=100 d) sigue dudosa.\n")
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": "b"}, {"letter": "c"}, {"letter": "d"}, {"letter": "e"}]},
            body)
    rc, out = run_lint(capsys)
    assert "no discutido en prosa" not in out


def test_registro_versionado_cubre_la_falta_de_build(toy_vault, capsys):
    """#51/#64: sin build/ local (post-clone, otra máquina, scratch limpiado) los chequeos de
    triage y truncamiento reportaban 0 SIN MIRAR NADA — un falso limpio. Ahora caen al registro
    versionado y reportan el snapshot CON su fecha, diciendo que no es el conteo vigente.

    Sostiene los DOS invariantes, y por eso lleva las dos marcas: **INV-25** (borrar el scratch y
    re-correr no pierde nada: el juicio de curación vive en el registro versionado) e **INV-39** (un
    dato de snapshot se reporta como snapshot, con su fecha y aclarando que no es el conteo
    vigente) — los asserts de la fecha literal y de la frase son exactamente el segundo.
    @inv INV-25, INV-39"""
    cfg.save_busqueda("au_mic", {"fecha": "2026-08-21", "query": "title:(x)", "rows": 400,
                                 "n_found": 410, "n_core": 198, "n_candidates": 42,
                                 "truncated": True})
    assert not (toy_vault.ROOT / "build" / "au_mic").exists()
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "42 candidato(s) sin juzgar según el registro del 2026-08-21" in out
    assert "no el conteo vigente" in out
    assert "corpus truncado según el registro del 2026-08-21" in out and "410" in out


def test_build_local_gana_sobre_el_registro(toy_vault, capsys):
    """Con build/ presente manda la verdad viva: el sujeto no se reporta dos veces.

    ⚠ **Sin marca a propósito.** Llevaba `@inv INV-39` y mide lo contrario: acá se assertea que el
    snapshot **no** aparece (`assert "2026-08-01" not in out`), o sea la rama donde INV-39 no se
    ejercita. La atribución falsa es peor que la ausencia — el mapa decía que un P0 estaba medido
    por un test que prueba la precedencia, no el reporte. INV-39 lo mide el test de arriba."""
    cfg.save_busqueda("au_mic", {"fecha": "2026-08-01", "n_candidates": 99, "truncated": False})
    d = toy_vault.ROOT / "build" / "au_mic"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"slug": "au_mic", "records": [],
         "candidates": [{"bibcode": "2020cand0..1..1C"}]}), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "au_mic → 1 candidato(s) del chaining sin juzgar" in out
    assert "99 candidato(s)" not in out and "2026-08-01" not in out


# ── robustez del lint ante el registro malformado (blindaje de load_registro) ─

REGISTRO_ROTO = 'busqueda:\n  motivo: "sin cerrar\n  fecha: 2026-08-01\n'


def test_registro_no_es_un_mapa_no_voltea_el_lint(toy_vault, capsys):
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text("- a\n- b\n", encoding="utf-8")
    assert run_lint(capsys)[0] in (0, 1)




def test_registro_ilegible_se_reporta(toy_vault, capsys):
    """Sin `build/`, el lint cae al registro para saber si hay triage pendiente y corpus truncado.
    Si el archivo no parsea lo saltea MUDO: exit 0 y "Triage pendiente (0)" sobre un registro que
    declara 3 candidatos sin juzgar. Es el "cero inventado" que #64 cerró, por otra puerta — y la
    docstring de `load_registro` afirma justamente que el lint lo reporta."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text(REGISTRO_ROTO, encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert "test_star" in rep and "registro" in rep.lower(), (
        "el registro ilegible no aparece en el reporte del lint")


# (AUD-294 / F-04: acá había un assert sobre el TEXTO FUENTE de `collect` —«usa load_registro»—
# que pasaba con el nombre en un comentario. Lo que importa lo prueban por comportamiento
# `test_registro_ilegible_es_bloqueante_y_nombra_el_dano` y sus hermanos: un registro roto se
# reporta, no se lee crudo.)


def test_lint_no_muere_en_una_consola_no_utf8():
    """El reporte lleva `⛔`/`⚠`/`→` y español. En una consola `cp1252` o `ascii` el `print` final
    tira `UnicodeEncodeError` y el lint sale con exit 1 —indistinguible de "hay bloqueantes"—
    aunque el `.md` en disco haya quedado perfecto. La compuerta de CI tiene que dar su veredicto
    en cualquier consola.

    El `cwd` sale de `__file__`, **no** de `cfg.ROOT`: este test invoca el repo REAL como subproceso,
    y `cfg.ROOT` es una constante de módulo que cualquier fixture re-apunta (es justo el mecanismo de
    `toy_vault`). Con el tier `instancia` corriendo en la misma sesión, `cfg.ROOT` apuntaba a la copia
    de la instancia —que no tiene `scripts/`— y este test rompía; el síntoma sólo aparecía en el modo
    combinado `-m ""`, nunca en un tier corrido solo.

    ⛔ **Y asserta lo que NOMBRA, no el contenido de la bóveda (#469).** Acá había un
    `assert r.returncode == 0`, que afirma *«esta bóveda no tiene bloqueantes»* — y `exit 1` es el
    trabajo del lint, el estado normal a mitad de una operación. Dos daños, los dos medidos: en el
    árbol real el test se ponía rojo por deuda de contenido **sin que `UnicodeEncodeError` apareciera
    por ningún lado** (regla de método 4: quien lo lea concluye que el reporte no sobrevive a una
    consola `ascii`); y dentro de la copia de `tools/mutar.py` —que excluye `vault/raw/pdfs` a
    propósito— fallaba **siempre**, así que `mutar.py <archivo>` devolvía 2 para cualquier archivo y
    **la red #1 quedaba inoperable**. Un solo assert: «1 failed, 3008 passed» adentro de la copia.
    Es la misma lección que `test_rutas_absolutas` ya documenta con su `pytest.skip`.

    Lo que sí se mide, y es independiente del contenido: que el `print` final **llegue** en `ascii`,
    que no haya `UnicodeEncodeError` y que no haya **traceback** —una excepción no atrapada sale con
    el mismo `1` que los bloqueantes, así que el rc no la distingue—. El camino «bóveda limpia» lo
    cubren los tests in-process sobre `toy_vault`, que es población declarada."""
    repo = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, "scripts/lint.py"], cwd=repo, capture_output=True,
                       env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONIOENCODING": "ascii",
                            "HOME": str(Path.home())})
    cola = r.stderr[-400:].decode("utf-8", "replace")
    assert b"UnicodeEncodeError" not in r.stderr, cola
    assert b"Traceback" not in r.stderr, cola
    # El vocabulario CERRADO del lint: 0 limpio · 1 bloqueantes · 2 no evaluado (D-43). Cuál de los
    # tres toca lo decide el contenido de la bóveda, y eso no es lo que este test mide.
    assert r.returncode in (0, 1, 2), f"exit {r.returncode} fuera del vocabulario del lint\n{cola}"
    # Y el reporte tiene que haber LLEGADO: un lint que no imprime nada pasaría los asserts de
    # arriba sin haber ejercido el codificador ni una vez.
    assert b"exit 1" in r.stdout or b"lint-" in r.stdout, r.stdout[-400:].decode("utf-8", "replace")


def test_decision_que_no_es_un_mapa_se_reporta(toy_vault, capsys):
    """`lib_config.py:303` promete que el lint reporta esta forma. No existe: la entrada queda muda
    y el triage vuelve a proponer lo ya descartado SIN el motivo — el bug que #51 cerró."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text(
        "decisiones:\n  2006Rasmussen: descartado\n", encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert "2006Rasmussen" in rep, "la decisión mal formada no se reporta en ninguna categoría"


def test_cabecera_no_estampable_surface_backlog(toy_vault, capsys):
    """#69: una ficha sin la línea del generador deja sin efecto a TODOS los estampadores de
    cabecera, y hasta ahora el no-op era silencioso. Backlog, no bloqueante: la nota es válida."""
    mk_note(toy_vault.STARS, "vieja", {"tags": ["star"], "P_rot_days": 1.0,
                                       "activity_indicators_expected": ["halpha"]},
            "# vieja\n\n> Prosa del LLM, sin la cabecera del template.\n")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "Cabecera no estampable" in out
    assert "vieja" in out and "--restamp-headers" in out


def test_cabecera_con_ancla_no_se_reporta(toy_vault, capsys):
    mk_note(toy_vault.STARS, "nueva", {"tags": ["star"], "P_rot_days": 1.0,
                                       "activity_indicators_expected": ["halpha"]},
            f"# nueva\n\n{cfg.AVISO_DATO_AJENO}\n>\n> _Generado con Almagesto v1.9.0._\n")
    rc, out = run_lint(capsys)
    assert "## Cabecera no estampable" in out
    assert "nueva" not in out.split("## Cabecera no estampable")[1].split("##")[0]


def test_triage_pendiente_surface_backlog(toy_vault, capsys):
    """#55: candidatos del chaining sin juzgar → backlog visible. Antes el único recordatorio era
    el stdout de query_ads: un ingest podía cerrarse con lint en 0 y cientos de pendientes."""
    d = toy_vault.ROOT / "build" / "au_mic"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"kind": "star", "slug": "au_mic", "records": [],
         "candidates": [{"bibcode": f"2020cand{i}..1..1C"} for i in range(4)]}), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0                                     # backlog, no bloqueante
    assert "Triage pendiente" in out
    assert "au_mic → 4 candidato(s) del chaining sin juzgar" in out
    assert "2020cand0..1..1C" in out and "…" in out    # muestra los 3 primeros + elipsis
    assert "python scripts/triage.py au_mic" in out


def test_triage_sin_candidatos_no_reporta(toy_vault, capsys):
    """`candidates: []` (todos juzgados) o ads.json sin la clave (corpus de tema, --no-triage,
    ads.json viejo) → nada que reportar."""
    for slug, payload in (("sin_cands", {"slug": "sin_cands", "records": [], "candidates": []}),
                          ("sin_clave", {"slug": "sin_clave", "records": []})):
        d = toy_vault.ROOT / "build" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "ads.json").write_text(json.dumps(payload), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "## Triage pendiente: candidatos del chaining sin juzgar (backlog) (0)" in out


def test_corpus_truncado_surface_backlog(toy_vault, capsys):
    """build/<slug>/ads.json con `truncated` seteado → el lint lo surface como backlog (no bloquea, #17)."""
    d = toy_vault.ROOT / "build" / "au_mic"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"kind": "star", "slug": "au_mic", "truncated": {"num_found": 410, "rows": 400},
         "records": []}), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0                                     # backlog, no bloqueante
    assert "Corpus truncado" in out and "au_mic" in out and "410" in out
    assert "segunda pasada" not in out                 # ads.json viejo (sin `recent`): no lo afirma


def test_corpus_truncado_reporta_la_segunda_pasada(toy_vault, capsys):
    """#79: con `recent` en la marca, el backlog dice qué parte del universo YA se cubrió — sin
    eso, "corpus truncado" se lee como "falta todo", y lo que falta es el medio, no la cola."""
    d = toy_vault.ROOT / "build" / "au_mic"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"kind": "star", "slug": "au_mic",
         "truncated": {"num_found": 5000, "rows": 2000, "recent": 137}, "records": []}),
        encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "+ 137 de la segunda pasada por fecha" in out and "falta el medio" in out


def test_rescate_glifo_truncado_surface_backlog(toy_vault, capsys):
    """#43: `truncated_glyph` en ads.json (el superset del rescate por glifo se cortó por citas
    ANTES del filtro client-side) → backlog, distinguible del truncamiento de la query directa."""
    d = toy_vault.ROOT / "build" / "eps_eridani"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"kind": "star", "slug": "eps_eridani", "truncated": None,
         "truncated_glyph": [{"letter": "epsilon", "constellations": ["Eri", "Eridani"],
                              "num_found": 2342, "rows": 2000}],
         "records": []}), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0                                     # backlog, no bloqueante
    assert "rescate por glifo incompleto" in out and "eps_eridani" in out
    assert "Eri/Eridani" in out and "2342" in out


def test_constellations_no_lista_no_tumba_el_lint(toy_vault, capsys):
    """`lint.py:1032` — `"/".join(tg.get("constellations") or [])`.

    Las dos líneas de alrededor (1019 `candidates`, 1030 `truncated_glyph`) YA fueron migradas a
    `cfg.as_list` por la 6ª pasada; el `constellations` de adentro quedó sin migrar. Con un
    entero el `join` levanta `TypeError` y **voltea la compuerta de CI**, cuyo contrato
    documentado es "ante una bóveda rara reporta, no se muere". Alcanzabilidad baja (`query_ads`
    siempre escribe `sorted(consts)`), pero es el mismo sitio, el mismo bloque y el mismo helper:
    migrar el vecino y dejar el de adentro es la definición de barrido incompleto."""
    build = cfg.ROOT / "build" / "test_star"
    build.mkdir(parents=True, exist_ok=True)
    (build / "ads.json").write_text(json.dumps(
        {"records": [], "candidates": [],
         "truncated_glyph": [{"letter": "e", "constellations": 5, "num_found": 9, "rows": 2}]}),
        encoding="utf-8")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "planets": []}, "# t\n")
    run_lint(capsys)          # no debe reventar: la compuerta reporta, no se muere


def test_corpus_no_truncado_no_reporta(toy_vault, capsys):
    """ads.json con `truncated: null` (no truncó) o sin la clave (ads.json viejo) → nada que reportar."""
    for slug, payload in (("hd40307", {"slug": "hd40307", "truncated": None, "records": []}),
                          ("tau_ceti", {"slug": "tau_ceti", "records": []})):   # sin la clave (legacy)
        d = toy_vault.ROOT / "build" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "ads.json").write_text(json.dumps(payload), encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "Corpus truncado: la query directa trajo menos de lo que ADS reporta (backlog) (0)" in out


def test_ads_json_no_es_un_objeto_no_voltea_el_lint(toy_vault, capsys):
    """`ads.json` con forma rara (`[]` en vez de un objeto) es un camino documentado — un Ctrl-C a
    mitad de `query_ads` o un archivo a medio escribir— y el lint es la compuerta de CI: reporta,
    no se muere. Y desde #683 reporta ⛔ no evaluado, que cuenta para el exit.  @inv INV-172"""
    d = cfg.ROOT / "build" / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text("[]", encoding="utf-8")
    assert run_lint(capsys)[0] == 1


# ── verificación stale (#56) ─────────────────────────────────────────────────

def test_verify_block_parsea_encabezado():
    """El bloque se reconoce por su encabezado y la fecha sale de ahí (convención del skill)."""
    assert cfg.verification_date("prosa\n") == (False, None)
    assert cfg.verification_date("## Verificación de citas (2026-08-19)\n| a | b |\n") == (True, "2026-08-19")
    assert cfg.verification_date("## Verificacion de citas\nok\n") == (True, None)   # sin tilde, sin fecha
    # una fecha en la prosa no es la del bloque: sólo cuenta la del encabezado
    assert cfg.verification_date("El 2020-01-01 pasó algo.\n## Verificación de citas\nok\n") == (True, None)
    # varios bloques (pasadas sucesivas): vigencia = la más reciente, no la primera
    assert cfg.verification_date("## Verificación de citas (2026-01-05)\na\n"
                             "## Verificación de citas (2026-03-02)\nb\n"
                             "## Verificación de citas (2026-02-01)\nc\n") == (True, "2026-03-02")
    # con fecha en alguno alcanza: no se marca "sin fecha"
    assert cfg.verification_date("## Verificación de citas\na\n"
                             "## Verificación de citas (2026-02-01)\nb\n") == (True, "2026-02-01")


SIN_STALE = "Verificación stale: la nota se editó después de su último verify-citations (backlog) (0)"


def _git(root, *args, fecha=None):
    import os
    import subprocess
    env = dict(os.environ)
    if fecha:                                   # %cs sale del committer date
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = f"{fecha}T12:00:00"
    return subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t",
                           "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True, env=env)


def _hermano(toy_vault, stem="nota-verif"):
    """Dónde vive la tabla desde #344: el hermano `<nota>.verif.md`, no la nota."""
    import lib_config as cfg
    return cfg.verif_sidecar(toy_vault.CONCEPTS / "methods" / f"{stem}.md")


def _editar_tabla(toy_vault, viejo, nuevo, stem="nota-verif"):
    """Cambia una celda de la tabla de verificación, que vive en el hermano (#344)."""
    h = _hermano(toy_vault, stem)
    h.write_text(h.read_text(encoding="utf-8").replace(viejo, nuevo), encoding="utf-8")
    return h


def _al_hermano(nota):
    """#344 — la tabla del bloque se va a `<nota>.verif.md`, que es donde el lint la lee.

    Con las mismas primitivas de `lib_blocks` que usa el escritor (`conftest`, #624): el contrato
    es exactamente «qué queda en la nota y qué se va al hermano»."""
    from conftest import move_verif_table_to_sidecar
    return move_verif_table_to_sidecar(nota)


def _nota_verif(toy_vault, stem, cuerpo):
    """Nota-concepto con bloque de verificación + el paper que cita (para no romper el wikilink).

    El cuerpo se escribe con la tabla inline —es como se lee— y se parte al hermano (#344)."""
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    _al_hermano(mk_note(toy_vault.CONCEPTS / "methods", stem, {"tags": ["methods"]}, cuerpo))
    link_from_log(toy_vault, stem)


def _repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"):
    """Repo git de juguete con la nota ya committeada en `fecha` (para separar la rama
    `git log` de la rama working-tree). False si no hay git → el test se saltea."""
    _nota_verif(toy_vault, "nota-verif", cuerpo)
    if _git(toy_vault.ROOT, "init", "-q").returncode != 0:
        return False
    _git(toy_vault.ROOT, "add", "-A")
    return _git(toy_vault.ROOT, "commit", "-q", "-m", "seed", fecha=fecha).returncode == 0


def _skip_sin_git(ok):
    if not ok:
        import pytest
        pytest.skip("git no disponible")


def test_verificacion_stale_por_edicion_sin_commitear(toy_vault, capsys):
    """El caso que importa: el lint corre ANTES del commit, así que la edición que dejó el bloque
    atrasado todavía no está en `git log` — un archivo sucio se toma como cambiado hoy."""
    cuerpo = "Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas (2020-01-01)\n\n| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n|---|---|---|---|---|---|---|\n"
    _skip_sin_git(_repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"))
    rc, out = run_lint(capsys)
    assert rc == 0                                     # backlog, no bloqueante
    assert SIN_STALE in out                            # verificada el mismo día del commit: al día
    # ahora se amplía la nota sin re-verificar (append-knowledge / maintain A)
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmación", "Afirmación nueva y otra más"),
                 encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "- nota-verif → la nota se editó el" in out
    assert "su último verify es del 2020-01-01" in out


def test_verificacion_stale_por_commit_posterior(toy_vault, capsys):
    """La otra rama: la edición ya está committeada — la fecha sale de `git log -1 --format=%cs`.

    ⚠ Desde #431 el párrafo nuevo se inserta **antes** del bloque, no al final de la nota: el
    `## Verificación de citas` es la última sección, así que appendear al archivo escribía DENTRO
    de una sección estampada — que es exactamente el falso positivo que #431 mide, no una
    ampliación de la prosa.  @inv INV-31"""
    cuerpo = "Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas (2020-01-01)\n\n| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n|---|---|---|---|---|---|---|\n"
    _skip_sin_git(_repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "## Verificación de citas", "Párrafo agregado después.\n\n## Verificación de citas"),
        encoding="utf-8")
    _git(toy_vault.ROOT, "add", "-A")
    _git(toy_vault.ROOT, "commit", "-q", "-m", "amplía", fecha="2020-06-01")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "la nota se editó el 2020-06-01 y su último verify es del 2020-01-01" in out
    assert "Párrafo agregado después" in out, "el hallazgo NOMBRA el bloque que cambió (#431)"


def test_verificacion_al_dia_no_se_marca(toy_vault, capsys):
    """Bloque fechado DESPUÉS del último cambio del archivo: verificada al día → no se marca."""
    cuerpo = "Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas (2020-03-01)\n\n| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n|---|---|---|---|---|---|---|\n"
    _skip_sin_git(_repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"))
    rc, out = run_lint(capsys)
    assert rc == 0
    assert SIN_STALE in out


CUERPO_VERIF = ("Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas (2020-01-01)\n\n"
                "| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n"
                "|---|---|---|---|---|---|---|\n")


def _stale(toy_vault, fecha_bloque="2020-01-01", hoy="2020-06-01"):
    """`check_stale_verif` sobre la nota del repo de juguete, con la fecha de edición ya resuelta.

    Se le pasa la ruta REAL (es lo que `collect` le pasa): `prose_changed_since` la necesita para
    resolverla contra `cfg.ROOT` y para leer el working tree."""
    f = str(toy_vault.CONCEPTS / "methods" / "nota-verif.md")
    return lint.check_stale_verif([(f, fecha_bloque)], {f: hoy})


def test_stale_verif_exonera_la_edicion_de_la_SECCION_ESTAMPADA(toy_vault):
    """#431 — `## Verificación de citas` está en `cfg.SECCIONES_ESTAMPADAS`: `pairs_of` no la mira,
    así que editarla no puede cambiar ninguna afirmación ni ningún ancla. Pero cambia el ARCHIVO, y
    la categoría comparaba la fecha del archivo — medido en una instancia, **4 de 8** hallazgos
    eran eso, y los cuatro los dejó el mantenimiento que el propio framework pide.

    ⚠ La edición va SIN commitear a propósito: es el caso medido (los migradores corren antes del
    commit), y `last_change_dates` la fecha como HOY. La exoneración tiene que venir de comparar la
    versión vieja contra el **working tree**, no de git."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "## Verificación de citas (2020-01-01)",
        "## Verificación de citas (2020-01-01)\n\n### Con condición `acota` (1)\n\n- la #3, resuelta."),
        encoding="utf-8")
    assert _stale(toy_vault) == [], (
        "sólo se tocó la sección estampada: no hay nada que `verify-citations` pueda chequear")


def test_stale_verif_reporta_la_prosa_que_cambio_y_NOMBRA_el_bloque(toy_vault):
    """#431 — la otra mitad: cuando la prosa sí cambió, el hallazgo dice **qué** cambió. Hoy mandaba
    re-verificar sin decir sobre qué, que es lo que el issue pide arreglar aunque el disparo sea
    correcto."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "Afirmación [[2020citC...1..1C]].",
        "Afirmación [[2020citC...1..1C]].\n\nEl período es de 34 días [[2020citC...1..1C]]."),
        encoding="utf-8")
    filas = _stale(toy_vault)
    assert len(filas) == 1
    assert "la prosa cambió" in filas[0][1] and "1 bloque(s) distintos" in filas[0][1]
    assert "El período es de 34 días" in filas[0][1], "el extracto nombra el bloque que cambió"
    assert "verify-citations" in filas[0][1]


def test_stale_verif_NO_cuenta_la_cabecera_estampada_como_prosa(toy_vault):
    """⛔ #444 — `--restamp-headers` estampó la cabecera (aviso de capa LLM + `_Generado con…_`) en
    127 de 271 notas de paper de una instancia, y 4 salieron «stale»: la cabecera la estampa
    `make_notes` pero no es una SECCIÓN, así que `prose_changed_since` la contaba como bloque de
    prosa distinto. Es la forma que #431 cerró para las sub-secciones del triage. Una sola función
    (`cfg.header_block`) para las cirugías de cabecera y para el lint."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    texto = p.read_text(encoding="utf-8")
    lim = cfg.fm_bounds(texto)
    cabecera = ("\n> ⚠ **Capa LLM — revisar antes de citar.** La prosa es síntesis.\n"
                f"{cfg.GENERATOR_LINE}9.9.9._\n")
    p.write_text(texto[:lim[1]] + cabecera + texto[lim[1]:], encoding="utf-8")
    assert _stale(toy_vault) == [], "estampar la cabecera no es cambiar una afirmación"
    # y el control: tocar un párrafo con cita SÍ es stale, con la cabecera puesta
    p.write_text(p.read_text(encoding="utf-8").replace(
        "Afirmación [[2020citC...1..1C]].", "Otra afirmación [[2020citC...1..1C]]."), encoding="utf-8")
    filas = _stale(toy_vault)
    assert len(filas) == 1 and "la prosa cambió" in filas[0][1]
    assert cfg.header_block("sin cabecera") is None


def test_stale_verif_444_la_cabecera_VIEJA_sin_generador_tambien_es_cabecera(toy_vault):
    """⛔ #444, devuelto — la versión a la fecha del bloque tenía el aviso `⚠ Capa LLM` y NO la línea
    del generador (que agregó el backfill del 09-11): `header_block` anclado en `GENERATOR_LINE`
    daba `None` de ese lado, eximía sólo la cabecera nueva, y el diff era el blockquote entero: las
    4 notas seguían «stale» con «fuera de los bloques citables». Es la forma de #440: la marca
    existe después del comando que la estampa y el chequeo la usa sobre una versión anterior."""
    cabecera_vieja = "> ⚠ **Capa LLM — revisar antes de citar.** La prosa es síntesis.\n"
    _skip_sin_git(_repo_con_nota(toy_vault, cabecera_vieja + "\n" + CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        cabecera_vieja, cabecera_vieja + f"{cfg.GENERATOR_LINE}9.9.9._\n"), encoding="utf-8")
    assert _stale(toy_vault) == [], "el backfill de #247 no cambia ninguna afirmación"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "Afirmación [[2020citC...1..1C]].", "Otra afirmación [[2020citC...1..1C]]."), encoding="utf-8")
    assert len(_stale(toy_vault)) == 1, "y el control: la prosa que sí cambió sigue disparando"


def test_stale_verif_sin_commit_hasta_la_fecha_declara_la_salvedad(toy_vault):
    """D-43 — con el bloque fechado ANTES del primer commit de la nota no hay versión contra la cual
    aislar la prosa. Cae al comportamiento de siempre (la fecha del archivo) y **lo dice**: un
    silencio ahí sería un veredicto que nadie midió."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    filas = _stale(toy_vault, fecha_bloque="2019-01-01")
    assert len(filas) == 1 and "no se pudo aislar la prosa" in filas[0][1]
    assert "fecha del archivo" in filas[0][1]


def test_stale_verif_el_cambio_que_NO_cae_en_un_bloque_citable_no_es_stale(toy_vault):
    """`lb.split_blocks` excluye los ```fences``` y los encabezados: un cambio ahí no mueve ninguna
    afirmación ni ningún ancla. Hasta #445 se declaraba «fuera de los bloques citables» y disparaba
    igual; hoy no dispara: la categoría existe para pedir re-verificar lo que cambió, y acá no hay
    par que re-verificar."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "Afirmación [[2020citC...1..1C]].",
        "## Síntesis nueva\n\nAfirmación [[2020citC...1..1C]]."), encoding="utf-8")
    assert _stale(toy_vault) == []


def test_stale_verif_445_la_linea_en_blanco_entre_tabla_y_encabezado_NO_es_prosa_cambiada(toy_vault):
    """⛔ #445 — el lint pedía (*Forma del artefacto*) la línea en blanco entre una fila de tabla y
    el `## ` siguiente; insertarla daba «la prosa cambió (fuera de los bloques citables)» con
    `reverify_subset` diciendo **0 anclas cambian** sobre la misma edición. `prose_changed_since`
    comparaba texto contra texto; hoy decide por el CONJUNTO DE ANCLAS de los bloques citables —lo
    que las filas cuelgan (D-4)—, así que cambiar la forma sin mover una afirmación no es stale."""
    cuerpo = ("| Eje | Dice |\n|---|---|\n| P_rot | 34 d [[2020citC...1..1C]] |\n"
              "## Régimen de validez\n\nVale bajo X [[2020citC...1..1C]].\n\n"
              "## Verificación de citas (2020-01-01)\n\n"
              "| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n"
              "|---|---|---|---|---|---|---|\n")
    _skip_sin_git(_repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "|\n## Régimen de validez", "|\n\n## Régimen de validez"), encoding="utf-8")
    assert _stale(toy_vault) == [], "la forma cambió; ninguna ancla se movió"
    # ídem un encabezado renombrado o un fence: no son bloques citables
    p.write_text(p.read_text(encoding="utf-8").replace("## Régimen de validez",
                                                       "## Régimen de validez (2026)"), encoding="utf-8")
    assert _stale(toy_vault) == []
    # y el control: tocar la fila con cita SÍ es stale, nombrando el bloque
    p.write_text(p.read_text(encoding="utf-8").replace("34 d", "35 d"), encoding="utf-8")
    filas = _stale(toy_vault)
    assert len(filas) == 1 and "1 bloque(s) distintos" in filas[0][1] and "35 d" in filas[0][1]
    # y borrar un bloque citable también: sus filas quedan huérfanas
    p.write_text(p.read_text(encoding="utf-8").replace("35 d", "34 d")
                 .replace("Vale bajo X [[2020citC...1..1C]].\n", ""), encoding="utf-8")
    filas = _stale(toy_vault)
    assert len(filas) == 1 and "desaparecieron" in filas[0][1]


def test_691_la_LINEA_DE_ESTADO_estampada_de_una_vista_no_es_prosa(toy_vault):
    """⛔ #691 — la forma de #444: la línea de estado de una vista sin leer la ESTAMPA
    `make_notes.vista_block` (un reclamo nuevo, un retro-tag), así que `prose_changed_since` la saca
    de la prosa con el reconocedor del estampador (`make_notes.is_view_status_line`). Medido en una
    instancia: 46 líneas re-estampadas llevaron «Verificación stale» de 23 a 36 sin un par que
    juzgar. El párrafo SIN cita agregado sigue disparando (#605): es la red de la prosa sin cita.

    @inv INV-82"""
    import make_notes as mn
    bib = "2020citD...1..1D"
    cuerpo = ("Afirmación [[2020citC...1..1C]].\n\n## Vista — ica\n\nEl período es de 34 días.\n\n"
              + CUERPO_VERIF.split("\n\n", 1)[1])
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    _al_hermano(mk_note(toy_vault.PAPERS, bib, {"tags": ["paper"], "bibcode": bib,
                                                 "thesis_links": ["ica"]}, cuerpo))
    _skip_sin_git(_git(toy_vault.ROOT, "init", "-q").returncode == 0)
    _git(toy_vault.ROOT, "add", "-A")
    _git(toy_vault.ROOT, "commit", "-q", "-m", "seed", fecha="2020-01-01")
    p = toy_vault.PAPERS / f"{bib}.md"
    f = str(p)

    def stale(texto):
        p.write_text(texto, encoding="utf-8")
        return lint.check_stale_verif([(f, "2020-01-01")], {f: "2020-06-01"})

    limpio = p.read_text(encoding="utf-8")
    con_stub = limpio.replace("## Verificación de citas",
                              mn.vista_block("ica-ruido") + "\n## Verificación de citas")
    assert stale(con_stub) == [], "la línea de estado la estampó make_notes: no es prosa"
    # control #605: un párrafo SIN cita agregado sí es prosa nueva sin verificar
    filas = stale(con_stub.replace("## Vista — ica\n", "Un párrafo nuevo.\n\n## Vista — ica\n"))
    assert len(filas) == 1 and "Un párrafo nuevo" in filas[0][1], filas
    # control: la línea de estado editada a mano ya no es la estampada
    filas = stale(con_stub.replace("sin leer desde este sujeto._", "sin leer desde este sujeto._ Ojo."))
    assert len(filas) == 1, filas
    # control: cambiar el bloque citado sigue siendo stale
    filas = stale(con_stub.replace("Afirmación [[", "Afirmación cambiada [["))
    assert len(filas) == 1 and "Afirmación cambiada" in filas[0][1], filas


def test_499_stale_verif_compara_contra_el_ARRASTRE_declarado(toy_vault):
    """#499 — `--reanclar` (#480) lleva las filas con el ancla recalculada y CONSERVA la fecha del
    bloque (#395: nada se verificó), así que comparar la prosa contra esa fecha dejaba la categoría
    encendida para siempre justo sobre el caso que ese comando existe para cerrar: la corrección
    DERIVADA de la propia verificación (#282/#257), que se re-ancla y no se re-pregunta. Medido en
    una bóveda real: 9 de 14 notas de entidad, 1499 pares, y `--reanclar` diciendo `0 re-ancladas`
    en las nueve — el hermano estaba en sincronía y lo que faltaba era el declarante.

    Re-fechar el bloque cambiaba un backlog falso por una FECHA FALSA en el artefacto que viaja
    (D-12), así que la salida es el sufijo: la comparación se mueve a `max(d, re-anclado)` y la
    fecha de verificación no se toca."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    # la corrección derivada: cambia el bloque citable, así que el ancla del par vence
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmación [[", "Afirmacion [["),
                 encoding="utf-8")
    assert len(_stale(toy_vault)) == 1, "el fixture: sin declarante la categoría queda encendida"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "## Verificación de citas (2020-01-01)",
        "## Verificación de citas (2020-01-01 · re-anclado 2020-03-01)"), encoding="utf-8")
    _git(toy_vault.ROOT, "add", "-A")
    _git(toy_vault.ROOT, "commit", "-q", "-m", "re-ancla", fecha="2020-03-01")
    assert _stale(toy_vault) == [], "la prosa se compara contra el arrastre que alguien firmó"
    assert cfg.verification_date(p.read_text(encoding="utf-8"))[1] == "2020-01-01", \
        "y la fecha de verificación NO se movió: no se verificó nada (#395)"
    # la edición POSTERIOR al arrastre sigue disparando, y el mensaje nombra las DOS fechas
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmacion [[", "Afirmación nueva [["),
                 encoding="utf-8")
    filas = _stale(toy_vault)
    assert len(filas) == 1, filas
    assert "su último verify es del 2020-01-01 (re-anclado el 2020-03-01)" in filas[0][1], filas


def test_AUD542_tras_reanclar_SIN_COMMITEAR_la_nota_no_sale_stale(toy_vault):
    """AUD-542 — el flujo documentado corre el lint ANTES del commit. Tras la corrección derivada y
    `--reanclar` (hoy), comparar la prosa contra el commit a la fecha del arrastre compara contra
    HEAD, que no tiene la corrección: la nota salía stale y `--cierre` bloqueaba el caso de #499.
    Lo que el arrastre certificó son las anclas del hermano: si todo par del cuerpo cuelga de una
    fila, no hay nada sin verificar. Una edición POSTERIOR (ancla sin fila) sigue disparando."""
    import datetime as dt
    import lib_blocks as lb
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    hoy = dt.date.today().isoformat()
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmación [[", "Afirmacion [[").replace(
        "## Verificación de citas (2020-01-01)",
        f"## Verificación de citas (2020-01-01 · re-anclado {hoy})"), encoding="utf-8")
    filas = [lb.Row(n=str(i), claim="Afirmacion", bibcode=par.bibcode, verdict="soportada",
                    anchor=par.anchor, source_hash="0123456789", source_kind="pdf",
                    evidence="«x» (p. 1)")
             for i, par in enumerate(lb.pairs_of(p.read_text(encoding="utf-8")), 1)]
    _hermano(toy_vault).write_text(lb.render_verif_sidecar(p, lb.render_verif_table(filas)),
                                   encoding="utf-8")
    assert _stale(toy_vault, hoy=hoy) == [], "el arrastre de hoy cubre la corrección sin commitear"
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmacion [[", "Otra afirmación [["),
                 encoding="utf-8")
    assert len(_stale(toy_vault, hoy=hoy)) == 1, "y la edición posterior al arrastre sigue disparando"


def test_605_tras_el_arrastre_la_edicion_SIN_PAR_nuevo_sigue_disparando(toy_vault):
    """#605 (AUD-588) — el atajo de AUD-542 salteaba la nota re-anclada si cada par colgaba de una
    fila, sin mirar git: un párrafo agregado SIN cita (no crea par) y un bloque citado BORRADO (sus
    filas quedan colgando, `pares ⊆ filas` se cumple) pasaban, aun el MISMO día del arrastre. Las
    filas certifican los bloques citados; el resto de la prosa se compara contra git."""
    import datetime as dt
    import lib_blocks as lb
    cuerpo = ("Afirmación [[2020citC...1..1C]].\n\nOtra cosa [[2020citC...1..1C]].\n\n"
              + CUERPO_VERIF.split("\n\n", 1)[1])
    _skip_sin_git(_repo_con_nota(toy_vault, cuerpo, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    hoy = dt.date.today().isoformat()
    p.write_text(p.read_text(encoding="utf-8").replace("Afirmación [[", "Afirmacion [[").replace(
        "## Verificación de citas (2020-01-01)",
        f"## Verificación de citas (2020-01-01 · re-anclado {hoy})"), encoding="utf-8")
    filas = [lb.Row(n=str(i), claim="x", bibcode=par.bibcode, verdict="soportada",
                    anchor=par.anchor, source_hash="0123456789", source_kind="pdf",
                    evidence="«x» (p. 1)")
             for i, par in enumerate(lb.pairs_of(p.read_text(encoding="utf-8")), 1)]
    _hermano(toy_vault).write_text(lb.render_verif_sidecar(p, lb.render_verif_table(filas)),
                                   encoding="utf-8")
    assert _stale(toy_vault, hoy=hoy) == [], "el fixture: el arrastre de hoy cubre la corrección"
    limpio = p.read_text(encoding="utf-8")
    # (a) párrafo agregado sin cita, el mismo día del arrastre
    p.write_text(limpio.replace("Otra cosa [[", "La estrella tiene tres planetas.\n\nOtra cosa [["),
                 encoding="utf-8")
    filas_a = _stale(toy_vault, hoy=hoy)
    assert len(filas_a) == 1 and "tres planetas" in filas_a[0][1], filas_a
    # (b) bloque citado borrado: su fila queda colgando
    p.write_text(limpio.replace("Otra cosa [[2020citC...1..1C]].\n\n", ""), encoding="utf-8")
    assert len(_stale(toy_vault, hoy=hoy)) == 1, "el bloque citado borrado deja una fila huérfana"
    # (c) y con el arrastre ya commiteado en una fecha anterior, igual
    p.write_text(limpio, encoding="utf-8")
    _git(toy_vault.ROOT, "add", "-A")
    _git(toy_vault.ROOT, "commit", "-q", "-m", "re-ancla", fecha=hoy)
    p.write_text(limpio.replace("Otra cosa [[", "Un párrafo nuevo.\n\nOtra cosa [["),
                 encoding="utf-8")
    assert len(_stale(toy_vault, hoy=hoy)) == 1


def test_prose_changed_since_devuelve_None_si_el_commit_no_TIENE_la_nota(toy_vault):
    """El commit más reciente hasta la fecha puede ser el que BORRÓ la nota (un `entity rename`, una
    nota movida y restaurada): ahí `git show <sha>:<ruta>` no devuelve nada. Sin la guarda se
    compararía `None` contra el working tree — o sea, se afirmaría que la prosa cambió sobre una
    versión que nunca se leyó."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    guardado = p.read_text(encoding="utf-8")
    _git(toy_vault.ROOT, "rm", "-q", str(p.relative_to(toy_vault.ROOT)))
    _git(toy_vault.ROOT, "commit", "-q", "-m", "borra la nota", fecha="2020-02-01")
    p.write_text(guardado, encoding="utf-8")          # restaurada, todavía sin commitear
    assert lint.prose_changed_since(str(p), "2020-03-01") is None
    filas = _stale(toy_vault, fecha_bloque="2020-03-01")
    assert len(filas) == 1 and "no se pudo aislar la prosa" in filas[0][1]


def test_prose_changed_since_devuelve_None_fuera_del_repo(toy_vault):
    """La ruta que no resuelve contra `cfg.ROOT` no se puede preguntar a git: `None`, no `False` —
    es la misma doctrina que el gate sin git (INV-87)."""
    _skip_sin_git(_repo_con_nota(toy_vault, CUERPO_VERIF, fecha="2020-01-01"))
    assert lint.prose_changed_since("/no/existe/afuera.md", "2020-01-01") is None


def test_bloque_sin_fecha_se_marca(toy_vault, capsys):
    """Sin fecha en el encabezado no hay forma de saber si el bloque sigue vigente (no necesita git)."""
    _nota_verif(toy_vault, "sin-fecha",
                "Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas\n\n| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n|---|---|---|---|---|---|---|\n")
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "- sin-fecha → bloque de verificación sin fecha en el encabezado" in out


def test_stale_sin_git_no_rompe(toy_vault, capsys, monkeypatch):
    """Fuera de un repo (o sin git en el PATH) el chequeo no se puede evaluar. El resto del lint
    sigue corriendo —eso no cambió—, pero **desde el issue 0.3 ya no se omite en silencio**: antes
    reportaba `stale (0)`, indistinguible de "todo al día". Hoy cae en *no evaluado* y cuenta para
    el exit (D-43 / INV-87).

    ⚠ Consecuencia asumida: una bóveda legítimamente sin git, con bloques de verificación, no
    puede dar lint limpio. Es el precio de no mentir sobre lo que no se miró; el mensaje dice qué
    falta y cómo."""
    monkeypatch.setattr(lint, "git_out", lambda *a: None)
    _nota_verif(toy_vault, "nota-verif",
                "Afirmación [[2020citC...1..1C]].\n\n## Verificación de citas (2020-01-01)\n\n| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |\n|---|---|---|---|---|---|---|\n")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "No evaluado" in out
    assert SIN_STALE not in out    # su categoría se suprime: no muestra un cero que no midió


# ── in_dir (portabilidad de separador, #33) ──────────────────────────────────

def test_in_dir_componente_no_substring():
    """Regresión #33: el chequeo es por COMPONENTE de directorio (Path.parts, separador nativo),
    no por substring "/x/" — que en Windows no matcheaba nunca. Misma semántica que el literal
    viejo en POSIX: una nota llamada queries.md no es la carpeta queries/."""
    import lint
    assert lint.in_dir("vault/wiki/queries/x.md", "queries") is True
    assert lint.in_dir("vault/wiki/concepts/methods/gp.md", "concepts") is True
    assert lint.in_dir("vault/wiki/queries.md", "queries") is False       # stem ≠ carpeta
    assert lint.in_dir("vault/wiki/stars/x.md", "queries") is False


def test_698_in_dir_mira_la_ruta_DENTRO_de_la_wiki(monkeypatch, tmp_path):
    """#698 — `in_dir` buscaba el componente en la ruta ABSOLUTA: con el repo clonado bajo una
    carpeta `stars` toda nota era «de estrella». Lo que cuenta es la ruta relativa a `wiki/`.

    @inv INV-40"""
    import lint
    wiki = tmp_path / "stars" / "Almagesto" / "vault" / "wiki"
    monkeypatch.setattr(lint.cfg, "WIKI", wiki)
    assert lint.in_dir(str(wiki / "papers" / "x.md"), "stars") is False
    assert lint.in_dir(str(wiki / "stars" / "x.md"), "stars") is True
    assert lint.in_dir(str(wiki / "concepts" / "methods" / "g.md"), "concepts")


def test_in_dir_no_confunde_carpeta_hermana_stars_borradores(toy_vault, capsys):
    """Regresión #33 a nivel CONSUMIDOR (el predicado ya tiene su test de arriba, pero eso no
    protege al que lo LLAMA): comparar rutas como texto (`f.startswith(str(cfg.STARS))`) matchea
    `wiki/stars-borradores/` como si fuera `wiki/stars/`. Una carpeta de trabajo vecina con ese
    prefijo cerraría en falso el backlog de #75 — la cita desde un borrador NO cuenta como que el
    paper llegó a una nota de entidad."""
    paper_extraido(toy_vault)
    mk_note(toy_vault.WIKI / "stars-borradores", "borrador", {"tags": ["draft"]},
            "Mención de [[2020ext....1E]] en un borrador.\n")
    link_from_log(toy_vault, "borrador")
    rc, out = run_lint(capsys)
    assert "Extraído pero no sintetizado: el paper se extrajo y su contenido nunca llegó a una ficha/concepto (backlog) (1)" in out
    assert "2020ext....1E → extraído" in out


# ── issue 0.3 · "no evaluado": un chequeo que no pudo correr NO aporta un cero (D-43 / INV-87) ──

BAD_OBJECTIVE = "name: Prueba\nrelevance:\n  facets:\n    rv: activity: starspot\n"
# ⚠ el caso adversario tiene que ROMPER de verdad: `rv: foo:bar` —lo que proponía el plan—
# **parsea**, porque en YAML un `:` pegado al carácter siguiente es parte del escalar. El que
# rompe es `:` SEGUIDO DE ESPACIO, que es justo lo que produce una regex con una alternación
# y una descripción. Un test sembrado con el caso equivocado habría quedado verde por la
# razón equivocada.


def test_lint_objective_roto_bloquea(toy_vault, capsys):
    """El error más probable de toda la config —un `:` sin comillas dentro de una regex, que el
    skill `setup` hace escribir a mano— dejaba a `load_objective` degradando a `{}` **mudo**
    (`lib_config.py:185-187`): el clasificador seguía corriendo con una regla que nadie escribió, y
    el lint no decía nada. Hoy: categoría *no evaluado*, exit ≠ 0, y el motivo en el REPORTE (no en
    stdout — corolario del protocolo).  @inv INV-80"""
    cfg.OBJECTIVE_YAML.write_text(BAD_OBJECTIVE, encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    assert "No evaluado" in rep
    assert "objective.yaml" in rep


def test_lint_registro_ilegible_bloquea_y_nombra_la_curacion(toy_vault, capsys):
    """AUD-131 — un registro que no parsea deja TODA la curación sin aplicar, y eso bloquea.

    Antes caía en `triage_pending` (backlog) con un mensaje que describía el daño chico: «no se
    puede saber si hay triage pendiente». El daño real es que los `--drop` dejan de aplicarse y los
    descartados vuelven a ser core — el bug de #51 más el de #112. Misma familia que el
    `triage.json` viejo, que ya bloqueaba: un juicio de curación que queda mudo.  @inv INV-139"""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("gj581").write_text("decisiones: [\n", encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    assert "curación" in rep and "gj581" in rep
    assert "Registro del sujeto ilegible" in rep


def test_lint_sin_git_reporta_no_evaluado(toy_vault, capsys, monkeypatch):
    """La otra puerta del mismo cero inventado: sin `git`, `last_change_dates` devuelve `{}` y la
    verificación stale reportaba **0** en silencio — indistinguible de "todo al día".  @inv INV-87, INV-38"""
    mk_note(toy_vault.QUERIES, "q1", {"tags": ["query"]},
            "Afirmación [[2020aaaA...1..1A]].\n\n## Verificación de citas (2020-01-01)\n")
    mk_note(toy_vault.PAPERS, "2020aaaA...1..1A", {"tags": ["paper"], "bibcode": "2020aaaA...1..1A"})
    link_from_log(toy_vault, "q1", "2020aaaA...1..1A")
    monkeypatch.setattr(lint, "git_out", lambda *a: None)
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    assert "No evaluado" in rep
    assert "git" in rep.lower()


def test_no_evaluado_no_contamina_conteos(toy_vault, capsys, monkeypatch):
    """Adversario del cero inventado: el chequeo que no corrió NO puede aparecer como "(0)" en su
    categoría normal, porque ese 0 se lee como veredicto. La categoría stale queda fuera del
    reporte cuando no se pudo evaluar.  @inv INV-32"""
    mk_note(toy_vault.QUERIES, "q1", {"tags": ["query"]},
            "Afirmación [[2020aaaA...1..1A]].\n\n## Verificación de citas (2020-01-01)\n")
    mk_note(toy_vault.PAPERS, "2020aaaA...1..1A", {"tags": ["paper"], "bibcode": "2020aaaA...1..1A"})
    link_from_log(toy_vault, "q1", "2020aaaA...1..1A")
    monkeypatch.setattr(lint, "git_out", lambda *a: None)
    _, rep = run_lint_reporte(capsys)
    assert "Verificación stale" not in rep, (
        "la categoría stale sigue reportando su conteo aunque no se haya podido evaluar")


def test_lint_limpio_sigue_en_cero(toy_vault, capsys):
    """Control de cordura: con git y con `objective.yaml` sano, "no evaluado" está vacío y no
    inventa un bloqueo (si no, la categoría nueva rompería toda bóveda sana)."""
    rc, rep = run_lint_reporte(capsys)
    assert "## ⛔ No evaluado" in rep and rep.split("## ⛔ No evaluado")[1].split("\n")[0].endswith("(0)")


# ── issue 1.2 · pares de verificación vencidos (D-4 / D-20 / INV-78) ────────────────────────────
#
# El bloque `## Verificación de citas` se lee como "esta nota está verificada". El ancla mide eso
# por PAR, no por archivo: qué afirmación exacta se chequeó, contra qué bytes de qué fuente.

import lib_blocks as lb   # noqa: E402


def _con_ancla(toy_vault, cuerpo, txt="El período es de 34 días.\n", bib="2020citC...1..1C",
               anchor=None, source=None, kind="txt", verdict="soportada"):
    """Nota con bloque de verificación bien formado: la fila se calcula del propio cuerpo, así que
    el escenario nace VERIFICADO y cada test rompe una sola cosa (D-5: la ficha nace 100%).

    `kind` es el prefijo `txt:`/`pdf:` de #117 — con qué archivo dice la fila haberse verificado.
    `kind=None` produce la plantilla ANTERIOR a 1.54.0 (celda sin prefijo), que es el caso que el
    detector nuevo tiene que agarrar."""
    (toy_vault.FULLTEXT / "slug").mkdir(parents=True, exist_ok=True)
    ft = toy_vault.FULLTEXT / "slug" / f"{bib}.txt"
    ft.write_text(txt, encoding="utf-8")
    pares = lb.pairs_of(cuerpo)
    filas = ["| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |",
             "|---|---|---|---|---|---|---|"]
    pref = f"{kind}:" if kind else ""
    for i, par in enumerate(pares, 1):
        filas.append(f"| {i} | extracto | [[{par.bibcode}]] | {verdict} | "
                     f"{anchor or par.anchor} | {pref}{source or lb.source_hash(ft)} | — |")
    completo = cuerpo + "\n## Verificación de citas (2026-01-01)\n\n" + "\n".join(filas) + "\n"
    _nota_verif(toy_vault, "nota-verif", completo)
    return ft


CUERPO = "Afirmación con cita [[2020citC...1..1C]] sobre el período.\n"
TITULO = "Pares de verificación vencidos"


def _n_vencidos(rep):
    """El título lleva sufijo de severidad (cambia con --cierre): se lee el conteo."""
    linea = [l for l in rep.splitlines() if l.startswith(f"## {TITULO}")]
    assert linea, "la categoría de pares vencidos no aparece en el reporte"
    return int(linea[0].rsplit("(", 1)[1].rstrip(")"))


def test_nota_verificada_no_marca_nada(toy_vault, capsys):
    """Control de cordura, y D-5: la ficha nace 100% verificada. Sin este test, todos los de abajo
    podrían estar pasando por un escenario roto de base.  @inv INV-79"""
    _con_ancla(toy_vault, CUERPO)
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0


def test_par_nuevo_sin_fila_marca(toy_vault, capsys):
    """Agregar una frase citada a una nota ya verificada: ese par nunca pasó por el fan-out, pero
    queda bajo un encabezado que se lee como vigente."""
    ft = _con_ancla(toy_vault, CUERPO)
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        CUERPO, CUERPO + "\nAfirmación NUEVA [[2020citC...1..1C]].\n"), encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1
    assert "sin verificar" in rep


def test_edicion_marca_solo_sus_pares(toy_vault, capsys):
    """Adversario de la invalidación por SECCIÓN: tres bloques citados, se edita uno."""
    cuerpo = ("Bloque uno [[2020citC...1..1C]].\n\nBloque dos [[2020citC...1..1C]].\n\n"
              "Bloque tres [[2020citC...1..1C]].\n")
    _con_ancla(toy_vault, cuerpo)
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace("Bloque dos", "Bloque DOS editado"),
                 encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1
    assert "por edición" in rep


def test_reflow_no_marca_nada(toy_vault, capsys):
    """Re-wrapear la nota entera no cambia lo que afirma."""
    cuerpo = ("Una afirmación larga con su cita [[2020citC...1..1C]] que ocupa varias palabras "
              "y sigue hasta acá.\n")
    _con_ancla(toy_vault, cuerpo)
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "varias palabras y sigue", "varias palabras\ny sigue"), encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0


def test_reemplazo_del_txt_marca_por_fuente(toy_vault, capsys):
    """La otra mitad de INV-78 (D-20): se re-extrajo el PDF y el `.txt` ya no dice lo mismo. La
    nota no se tocó, así que ninguna medida basada en fechas de la NOTA lo vería.  @inv INV-78"""
    ft = _con_ancla(toy_vault, CUERPO)
    ft.write_text("El período es de 36 días.\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1
    assert "por fuente" in rep


def _fuente_sin_ecuaciones(toy_vault, bib="2020citC...1..1C"):
    """Marca la fuente como #113 (símbolos perdidos) y le pone un PDF: su evidencia pasa a ser una
    PÁGINA del PDF, así que el archivo a vigilar deja de ser el `.txt`."""
    import lib_config as cfg
    nota = toy_vault.PAPERS / f"{bib}.md"
    t = nota.read_text(encoding="utf-8")
    nota.write_text(t.replace("---\n", "---\nsymbols_lost: true\n", 1), encoding="utf-8")
    (toy_vault.PDFS / "slug").mkdir(parents=True, exist_ok=True)
    pdf = toy_vault.PDFS / "slug" / f"{bib}.pdf"
    pdf.write_bytes(b"%PDF-1.4\n contenido binario original \xff\n")
    return pdf


def test_symbols_lost_vigila_el_PDF_y_no_el_txt(toy_vault, capsys):
    """#113/B-2: la evidencia de estos pares es «p. 628», no una línea del `.txt`.

    Re-extraer el `.txt` NO debe marcarlos vencidos —su fuente real no se movió—, y es justo el
    escenario que el propio framework provoca (`--force`, upgrade a OCR, backfill de marcas).

    ⚠ Desde #117 lo que ancla la fila al PDF es la **fila** (`pdf:`), no el `symbols_lost` de la
    nota del paper: el frontmatter no sabe qué leyó el verificador."""
    ft = _con_ancla(toy_vault, CUERPO)
    pdf = _fuente_sin_ecuaciones(toy_vault)
    # la fila tiene que nacer anclada al PDF, que es de donde salió la cita
    _editar_tabla(toy_vault, f"txt:{lb.source_hash(ft)}", f"pdf:{lb.bytes_hash(pdf)}")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0, "nace verificada contra el PDF"

    ft.write_text("otro texto re-extraido, el .txt cambio\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0, "re-extraer el `.txt` no mueve la fuente real de estos pares"


def test_symbols_lost_marca_cuando_cambia_el_PDF(toy_vault, capsys):
    """La otra mitad: si cambia el archivo del que SÍ sale la cita, el par vence."""
    ft = _con_ancla(toy_vault, CUERPO)
    pdf = _fuente_sin_ecuaciones(toy_vault)
    _editar_tabla(toy_vault, f"txt:{lb.source_hash(ft)}", f"pdf:{lb.bytes_hash(pdf)}")
    pdf.write_bytes(b"%PDF-1.4\n un escaneo distinto \xfe\n")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1
    assert "el PDF cambió" in rep, "el mensaje nombra el PDF, no el `.txt`"


def test_fila_huerfana_se_marca(toy_vault, capsys):
    """La afirmación se borró y la fila quedó apuntando a la nada — el bloque afirma haber
    verificado algo que ya no está."""
    _con_ancla(toy_vault, CUERPO)
    p = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    p.write_text(p.read_text(encoding="utf-8").replace(CUERPO, "Prosa sin citas.\n"),
                 encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1
    assert "huérfana" in rep


def test_bloque_sin_columnas_de_hash_detectado(toy_vault, capsys):
    """Plantilla vieja: no hay dónde colgar el ancla. Bloqueante SIEMPRE (no depende de --cierre):
    no es un par vencido, es un bloque que nadie puede evaluar."""
    _nota_verif(toy_vault, "nota-verif", CUERPO +
                "\n## Verificación de citas (2026-01-01)\n\n"
                "| # | Afirmación | Fuente | Veredicto |\n|---|---|---|---|\n"
                "| 1 | extracto | [[2020citC...1..1C]] | soportada |\n")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    (item,) = lint.collect().por_clave("verif_sin_hermano").items
    assert "no tiene las columnas `Ancla` / `Hash fuente`" in item[1], \
        "#669 — el hermano ilegible es un hallazgo del par nota↔hermano (INV-148), bloqueante"


def test_cierre_bloquea_periodica_reporta(toy_vault, capsys, monkeypatch):
    """R-1, decidida por el usuario el 2026-08-24: el MISMO detector, dos severidades según el
    momento. Sin flag es la pasada periódica (backlog, exit 0 — no tiene sentido frenar una bóveda
    con deuda vieja un martes cualquiera); `--cierre` es el paso de cierre de una operación que
    tocó la nota, donde un par sin verificar significa que no terminaste."""
    # el toy_vault no es un repo git y la nota lleva bloque FECHADO → sin esto cae en "no
    # evaluado" (issue 0.3) y el rc de la pasada periódica no mediría lo que este test mide.
    monkeypatch.setattr(lint, "git_out", lambda *a: "")
    ft = _con_ancla(toy_vault, CUERPO)
    ft.write_text("El período es de 36 días.\n", encoding="utf-8")
    rc_periodica, rep = run_lint_reporte(capsys)
    assert rc_periodica == 0
    assert _n_vencidos(rep) == 1
    assert lint.main(["--cierre"]) == 1


def test_stars_yaml_roto_reporta_no_evaluado_en_vez_de_reventar(toy_vault, capsys):
    """@inv INV-80 — *una config que no parsea rehúsa operar y el lint la REPORTA*. D-6 cerró esa
    puerta para `objective.yaml`, pero `stars.yaml`/`themes.yaml` quedaron afuera: `load_stars`
    propaga el `yaml.ScannerError` y `lint.main()` **muere con traceback**, que no es "reportar como
    bloqueante" — es llevarse puestos los otros cuarenta chequeos y no dejar reporte. Es el mismo
    falso limpio de INV-87 por otra puerta: el usuario ve un stacktrace y no sabe qué se miró."""
    cfg.STARS_YAML.write_text("tau Ceti:\n  slug: tau_ceti\n  title: mal: sin comillas\n",
                              encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)     # no debe levantar
    assert rc != 0
    assert "No evaluado" in rep and "stars.yaml" in rep


def test_themes_yaml_roto_tambien_reporta_no_evaluado(toy_vault, capsys):
    """@inv INV-80 — el hermano del anterior. La fila del contrato declaraba "la batería se completó
    con los otros dos YAML" y sólo `stars.yaml` tenía test: el mecanismo cubría los dos
    (`lint.main` llama a `cfg.themes_error()`), pero la garantía **medida** cubría uno. Declarar de
    más una batería es el mismo defecto que mide INV-87, aplicado a la doc en vez de al reporte."""
    cfg.THEMES_YAML.write_text("gp:\n  title: mal: sin comillas\n", encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)     # no debe levantar
    assert rc != 0
    assert "No evaluado" in rep and "themes.yaml" in rep


def test_notas_huerfanas_salen_en_orden_estable(toy_vault, capsys):
    """@inv INV-43 — el reporte tiene que ser **determinista entre corridas**, o dos corridas del
    mismo estado dan diffs distintos y el reporte deja de servir de línea de base. `orphans` salía
    de iterar un `dict` construido sobre un `set` de strings, cuyo orden depende del hash que
    Python randomiza **por proceso**: la sección cambiaba de orden sola. El golden lo tapaba
    ordenando las líneas antes de comparar —o sea que el único no-determinismo medido estaba
    justamente neutralizado en el test que debía verlo—; acá se fija la propiedad observable."""
    for stem in ("zeta", "alfa", "mu", "beta", "omega", "delta", "kappa", "gamma"):
        mk_note(cfg.CONCEPTS / "methods", stem, {"tags": ["concept"], "name": stem})
    _, rep = run_lint_reporte(capsys)
    lineas = []
    dentro = False
    for l in rep.splitlines():
        if l.startswith("## "):
            dentro = "huérfanas" in l
        elif dentro and l.startswith("- "):
            lineas.append(l)
    assert len(lineas) >= 8, f"el escenario tiene que sembrar huérfanas: {lineas}"
    assert lineas == sorted(lineas), f"orden inestable en «Notas huérfanas»: {lineas}"




def test_masa_sin_mass_msun_dice_que_NO_se_pudo_evaluar(toy_vault, capsys):
    """AUD-155 / INV-10 — sin `host.mass_msun` el chequeo de masa no corre y nada lo decía.

    La ficha se leía como vigilada cuando nadie la miró: el cero inventado de D-43, dentro del
    detector de masas espurias de NEA. No bloquea (el dato falta en NEA, no es un error de la
    bóveda) pero se declara, nombrando el campo que falta."""
    cfg.GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps({
        "slug": "test_star", "host": {"teff_K": None},
        "planets": [{"letter": "b", "P_days": 20.0, "K_ms": 2.5, "e": 0.0, "mass_earth": 5.0,
                     "status": "confirmed"}]}), encoding="utf-8")
    _rc, rep = run_lint_reporte(capsys)
    assert "no se pudo calcular" in rep and "host.mass_msun" in rep


def test_retractada_en_seccion_estampada_no_es_un_bloqueante_irresoluble(toy_vault, capsys):
    """AUD-154 / INV-93 — el detector escaneaba el TEXTO CRUDO, secciones estampadas y `log.md`
    incluidas, y las dos hacen el bloqueante **irresoluble**.

    La marca `⛔retractada` puesta en una fila de `## Papers` la borra el próximo `make_notes` (es
    metadata derivada, se regenera), y marcar una entrada de `log.md` sería reescribir la bitácora.
    La cita que hay que revisar es la de la PROSA: ahí la bóveda afirma algo apoyada en esa fuente."""
    bib = "2019retA...1..1A"
    mk_note(toy_vault.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "retracted": True,
                                    "retraction": {"type": "retraction"}}, "")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            f"## Papers\n\n| Bibcode |\n|---|\n| [[{bib}]] |\n")
    cfg.LOG.parent.mkdir(parents=True, exist_ok=True)
    cfg.LOG.write_text(f"## 2026-01-01 — ingest\n\n- se ingestó [[{bib}]]\n", encoding="utf-8")
    _rc, rep = run_lint_reporte(capsys)
    assert f"cita [[{bib}]] (RETRACTADO)" not in rep, \
        "un roll-up estampado y el log no son afirmaciones de la bóveda"

    # y en PROSA sí bloquea, que es lo que el invariante existe para cazar
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            f"## Resumen\n\nEl período es de 34 d [[{bib}]].\n")
    rc2, rep2 = run_lint_reporte(capsys)
    assert rc2 != 0 and f"cita [[{bib}]] (RETRACTADO)" in rep2


def test_una_nota_que_no_decodifica_no_tumba_el_lint(toy_vault, capsys):
    """AUD-153 — un `.md` en otra codificación tumbaba `collect()` entero y `main` salía 2 **sin
    nombrar el archivo y sin escribir el reporte**.

    El operador quedaba con un traceback y sin saber cuál de mil notas es. Una nota ilegible es un
    hallazgo de la bóveda —evade TODOS los chequeos por tipo, igual que un frontmatter no
    parseable— y el resto del lint tiene que seguir corriendo."""
    toy_vault.PAPERS.mkdir(parents=True, exist_ok=True)
    (toy_vault.PAPERS / "2020latin.md").write_bytes(
        "---\nbibcode: 2020latin\ntags: [paper]\ntitle: revisión metodológica\n---\ncuerpo\n"
        .encode("latin-1"))
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    assert "2020latin" in rep and "UTF-8" in rep
    assert "Frontmatter" in rep or "frontmatter" in rep


def test_rescate_por_glifo_incompleto_sobrevive_al_clone(toy_vault, capsys):
    """AUD-148 — `truncated_glyph` vivía SÓLO en `build/`, que es scratch gitignored.

    Post-clone la marca desaparecía y la bóveda se leía como si hubiera visto todo el superset de
    la constelación. Es el mismo argumento de #64 para `truncated`: lo que dice sobre qué universo
    afirma la ficha tiene que VIAJAR."""
    cfg.save_busqueda("test_star", {"fecha": "2026-08-28", "n_found": 900, "rows": 200,
                                    "truncated": False, "truncated_glyph": 2})
    _rc, rep = run_lint_reporte(capsys)
    assert "rescate por glifo incompleto en 2 letra" in rep


def test_cadena_sin_traza_es_no_consta_y_no_verde(toy_vault, capsys):
    """AUD-149 / INV-139 — un registro SIN `cadena` devolvía `None`, el valor de «corrió entera».

    O sea: el sujeto que nunca estampó un paso salía del chequeo por la puerta del verde, que es
    exactamente el cero inventado que D-43 prohíbe. Son tres estados —completa, cortada en X, sin
    traza— y necesitan tres valores."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text("slug: test_star\nbusquedas: []\n", encoding="utf-8")
    assert cfg.cadena_cortada("test_star") == cfg.CADENA_SIN_TRAZA
    _rc, rep = run_lint_reporte(capsys)
    assert "no consta" in rep and "no tiene `cadena`" in rep


def test_cadena_cortada_nombra_el_paso(toy_vault, capsys):
    """INV-91: el registro dice qué pasos corrieron; el lint compara contra el orden canónico y
    **nombra el paso donde se cortó**. Sin esto, una cadena abortada a la mitad deja la bóveda con
    notas a medio hacer y nada que lo diga."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    for paso in ("query_ads", "fetch_arxiv", "fetch_pdf"):
        cfg.save_paso("test_star", paso)
    _, rep = run_lint_reporte(capsys)
    assert "fetch_ground_truth" in rep
    assert "cadena" in rep.lower()


def test_cadena_completa_no_marca(toy_vault, capsys):
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    # La lista sale de la cadena canónica y no de una copia: un paso nuevo (#397 sumó
    # `fetch_bibtex`) no puede dejar este test verde sobre una cadena que ya no está completa.
    for paso in cfg.CADENA_ESTRELLA:
        cfg.save_paso("test_star", paso)
    _, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## Cadena incompleta")]
    assert linea and linea[0].endswith("(0)")


def test_lint_detecta_tabla_de_papers_desactualizada(toy_vault, capsys):
    """D-10: la tabla materializada es un snapshot, y un snapshot que nadie re-estampa miente igual
    que el roll-up Dataview que reemplazó. Backlog (es "re-estampar", no una violación), pero
    nombra el stem que falta — el patrón Censo."""
    import make_notes as mn
    mn.write_star_note("test_star", force=True)
    mk_note(toy_vault.PAPERS, "2020nueA...1..1A",
            {"tags": ["paper"], "bibcode": "2020nueA...1..1A", "stars": ["Estrella Test"]}, "")
    link_from_log(toy_vault, "test_star", "2020nueA...1..1A")
    _, rep = run_lint_reporte(capsys)
    assert "2020nueA...1..1A" in rep
    assert "lista de papers" in rep.lower()


def _n_recorte(rep):
    """El conteo de la categoría. Asertar por SUBSTRING falla acá: el título de la categoría
    ("Recorte de lectura sin declarar") aparece SIEMPRE, con `(0)` incluido — el reporte imprime
    todas las secciones a propósito, para que ninguna desaparezca en silencio."""
    linea = [l for l in rep.splitlines() if l.startswith("## Recorte de lectura")]
    assert linea, "la categoría no aparece en el reporte"
    return int(linea[0].rsplit("(", 1)[1].rstrip(")"))


def test_subconjunto_sin_declarar_reporta(toy_vault, capsys):
    """D-13/D-15 · INV-83: el ingest promete leer TODOS los core. Si quedan core sin extraer y el
    registro no declara por qué, eso tiene MÁS señal que un campo incompleto suelto: la ficha se
    presenta como snapshot del universo y no lo es.  @inv INV-83"""
    mk_note(toy_vault.PAPERS, "2020relA...1..1A",
            {"tags": ["paper"], "bibcode": "2020relA...1..1A", "stars": ["Estrella Test"]}, "")
    link_from_log(toy_vault, "2020relA...1..1A")
    _, rep = run_lint_reporte(capsys)
    assert _n_recorte(rep) == 1
    assert "no declaró" in rep


def test_subconjunto_declarado_baja_a_backlog(toy_vault, capsys):
    """Con el criterio declarado, el pendiente sigue visible (cola de D-15 que `maintain` consume)
    pero deja de ser el hallazgo con señal: el ingest **dijo** qué leyó y por qué."""
    mk_note(toy_vault.PAPERS, "2020relA...1..1A",
            {"tags": ["paper"], "bibcode": "2020relA...1..1A", "stars": ["Estrella Test"]}, "")
    link_from_log(toy_vault, "2020relA...1..1A")
    cfg.save_extraccion("test_star", subconjunto=True,
                        criterio="los 20 más citados + los 3 árbitros de la señal b")
    _, rep = run_lint_reporte(capsys)
    assert _n_recorte(rep) == 0


def test_declarar_TODOS_con_core_sin_extraer_no_silencia(toy_vault, capsys):
    """AUD-157 — `--extraccion todos` apagaba el detector **aunque quedara core sin extraer**.

    La declaración dice «se leyeron todos» y el corpus dice que no: una declaración incumplida es
    peor que ninguna, porque apaga justo el chequeo que la habría desmentido. `subconjunto: true`
    sí silencia — ésa es su función."""
    mk_note(toy_vault.PAPERS, "2020relA...1..1A",
            {"tags": ["paper"], "bibcode": "2020relA...1..1A", "stars": ["Estrella Test"]}, "")
    link_from_log(toy_vault, "2020relA...1..1A")
    cfg.save_extraccion("test_star", subconjunto=False, criterio="todos los core del sujeto")
    _, rep = run_lint_reporte(capsys)
    assert _n_recorte(rep) == 1
    assert "declara `extraccion: todos los core`" in rep


def test_recorte_sin_declarar_de_un_TEMA_tambien_se_reporta(toy_vault, capsys):
    """#346 — el detector recorría estrellas **y** temas y le pedía `slug` al mapa de las dos, pero
    en `themes.yaml` el slug es la CLAVE del YAML: `None` para todo tema, `continue`, y el recorte
    de lectura silencioso que D-13/D-15 existe para cazar quedaba sin vigilar para 2 de los 3
    sujetos de una bóveda real.

    El caso simétrico (con `extraccion` declarada, calla) va en el mismo test a propósito: sin él,
    un detector que reportara SIEMPRE —el falso positivo permanente— pasaría igual.  @inv INV-83"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "independent component analysis"}})
    mk_note(toy_vault.PAPERS, "2020relA...1..1A",
            {"tags": ["paper"], "bibcode": "2020relA...1..1A", "thesis_links": ["ica"]}, "")
    link_from_log(toy_vault, "2020relA...1..1A")
    _, rep = run_lint_reporte(capsys)
    assert _n_recorte(rep) == 1
    assert "ica" in _seccion(rep, "Recorte de lectura") and "no declaró" in rep

    cfg.save_extraccion("ica", subconjunto=True, criterio="los 20 más citados del tema")
    _, rep2 = run_lint_reporte(capsys)
    assert _n_recorte(rep2) == 0


def test_el_recorte_de_lectura_no_depende_de_la_grafia_del_reclamo(toy_vault, capsys):
    """#348 — `sin_extraer_por_sujeto` indexaba por el string CRUDO del reclamo y el consumidor
    buscaba por el nombre crudo del sujeto: sobre el MISMO corpus, con `thesis_links: [PCA]` la
    categoría daba 0 y con `[pca]` daba 1. Es #243 re-implementado por string crudo, bajo un
    comentario que prometía «mismo predicado que `make_notes._papers_del_sujeto`».

    El caso simétrico —una grafía que NO denota al tema— va en el mismo test: sin él, un índice que
    metiera todo en el mismo balde pasaría igual. (Sin marca `@inv`: la fila de INV-83 ya la sostiene
    `test_recorte_sin_declarar_de_un_TEMA_tambien_se_reporta`, y una atribución que el gate de
    `mutar.py --trazabilidad` no verificó es peor que ninguna — regla de método 4.)"""
    write_yaml(cfg.THEMES_YAML, {"pca": {"title": "PCA", "area": "methods", "concept": "pca",
                                         "query": "principal component analysis"}})

    def _recorte(grafia):
        mk_note(toy_vault.PAPERS, "2020relA...1..1A",
                {"tags": ["paper"], "bibcode": "2020relA...1..1A", "thesis_links": [grafia]}, "")
        link_from_log(toy_vault, "2020relA...1..1A")
        return {slug for slug, _ in lint.collect().por_clave("extraccion_no_declarada").items}

    assert _recorte("pca") == {"pca"}, "baseline: con la grafía canónica el recorte se reporta"
    assert _recorte("PCA") == {"pca"}, "la MISMA deuda, escrita como la escribe el extractor"
    assert _recorte("wPCA") == set(), "`wpca` no denota al tema `pca`: no hay recorte que declarar"


def test_sujeto_sintetizado_sin_sintesis_declarada_se_reporta(toy_vault):
    """#523 — la fecha de síntesis es la tercera de la cabecera `_Estado_` (D-12/INV-82) y sólo se
    declara. Sin `sintesis:` en el registro `estado_line` la omite en silencio y `estado_desfasado`
    compara contra esa misma línea: ningún gate lo veía (3 de 10 sujetos de una bóveda real).

    Los dos lados simétricos van en el mismo test: sin paper `sintetizado` no hay nada que declarar,
    y declarada, calla — sin ellos un detector que reportara SIEMPRE pasaría igual.  @inv INV-82"""
    bib = "2020relA...1..1A"
    mk_note(toy_vault.PAPERS, bib,
            {"tags": ["paper"], "bibcode": bib, "stars": ["Estrella Test"], "methods": ["gls"]}, "")
    link_from_log(toy_vault, bib)

    def _slugs():
        fms = {f.stem: cfg.split_fm(f.read_text(encoding="utf-8")) for f in cfg.note_paths(cfg.PAPERS)}
        filas, no_eval = lint.check_sintesis_no_declarada(fms)
        assert not no_eval, no_eval
        return {slug for slug, _ in filas}

    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"}, "## Síntesis\n\nSin citas.\n")
    assert _slugs() == set(), "extraído pero no sintetizado: todavía no hay síntesis que fechar"
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"},
            f"## Síntesis\n\nLa señal b [[{bib}]].\n")
    assert _slugs() == {"test_star"}
    cfg.save_sintesis("test_star", n_papers=1)
    assert _slugs() == set(), "declarada, calla"


def test_disputa_entre_autoridades_es_expresable(toy_vault, capsys):
    """D-2 / INV-77: con `DISPUTE_SOURCES = ("ground_truth",)` las dos posiciones de una disputa
    nea↔simbad decían lo mismo — el desacuerdo entre autoridades no tenía forma. Desde D-1 es un
    caso real: las dos pueden traer `spectral_type` distinto, y el que no gana no se tira.
    @inv INV-77"""
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "name": "Estrella Test", "slug": "test_star",
             "disputes": [{"field": "spectral_type",
                           "posiciones": [{"source": "simbad", "value": "K0V"},
                                          {"source": "nea", "value": "G8V"}]}]}, "")
    link_from_log(toy_vault, "test_star")
    rc, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## disputes mal formadas")][0]
    assert linea.endswith("(0)")


def test_source_inventado_sigue_bloqueando(toy_vault, capsys):
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "name": "Estrella Test", "slug": "test_star",
             "disputes": [{"field": "spectral_type",
                           "posiciones": [{"source": "wikipedia", "value": "K0V"},
                                          {"source": "nea", "value": "G8V"}]}]}, "")
    link_from_log(toy_vault, "test_star")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1 and "wikipedia" in rep


# ── Tanda 5 · D-19 / INV-84: un trabajo, UNA nota canónica ──────────────────────────────────────

def test_dos_notas_mismo_arxiv_id_bloquean(toy_vault, capsys):
    """Medido en la instancia real: 2 trabajos con dos notas cada uno (mismo `arxiv_id`, dos
    bibcodes — el preprint y el publicado). Para todo lo que cuenta papers eso es doble conteo, y
    para el consumidor son dos fuentes donde hay una."""
    mk_note(toy_vault.PAPERS, "2020preX...1..1X",
            {"tags": ["paper"], "bibcode": "2020preX...1..1X", "arxiv_id": "2001.12345"}, "")
    mk_note(toy_vault.PAPERS, "2021pubY...1..1Y",
            {"tags": ["paper"], "bibcode": "2021pubY...1..1Y", "arxiv_id": "2001.12345"}, "")
    link_from_log(toy_vault, "2020preX...1..1X", "2021pubY...1..1Y")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    assert "2001.12345" in rep and "--rename-paper" in rep


def test_identidad_por_doi_tambien(toy_vault, capsys):
    mk_note(toy_vault.PAPERS, "2020aX....1..1X",
            {"tags": ["paper"], "bibcode": "2020aX....1..1X", "doi": "10.1/mismo"}, "")
    mk_note(toy_vault.PAPERS, "2021bY....1..1Y",
            {"tags": ["paper"], "bibcode": "2021bY....1..1Y", "doi": "10.1/mismo"}, "")
    link_from_log(toy_vault, "2020aX....1..1X", "2021bY....1..1Y")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1 and "10.1/mismo" in rep


def test_LIST_FIELDS_cubre_los_campos_lista_del_schema(toy_vault, capsys):
    """AUD-167 / INV-63 — era un subconjunto A MANO, y un campo que no está no se normaliza **ni se
    reporta**: un escalar ahí evade en silencio los chequeos por elemento de su tipo.

    O sea el defecto que esta función existe para cerrar, con la lista de campos como único punto de
    fuga. Faltaban `keywords` (D-17, el insumo del diff de lente offline), `versions` (D-19),
    `vistas` y `no_vista` (#188)."""
    for campo in ("keywords", "versions", "vistas", "no_vista"):
        assert campo in lint.LIST_FIELDS, campo
    mk_note(toy_vault.PAPERS, "2020escA...1..1A",
            {"tags": ["paper"], "bibcode": "2020escA...1..1A", "keywords": "una-sola",
             "versions": "2019viejo"}, "")
    link_from_log(toy_vault, "2020escA...1..1A")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    assert "`keywords` no es una lista" in rep and "`versions` no es una lista" in rep


def test_versions_no_cuenta_como_duplicado(toy_vault, capsys):
    """El alias vive en `versions[]` de la nota canónica: eso NO es un duplicado, es el registro de
    que el mismo trabajo tuvo otro bibcode."""
    mk_note(toy_vault.PAPERS, "2021pubY...1..1Y",
            {"tags": ["paper"], "bibcode": "2021pubY...1..1Y", "arxiv_id": "2001.12345",
             "versions": [{"bibcode": "2020preX...1..1X", "pdf_source": "eprint"}]}, "")
    link_from_log(toy_vault, "2021pubY...1..1Y")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0


# ── Tanda 6 · D-47: la prosa que cita un retractado se MARCA, no se borra ───────────────────────

RETRACTADO = {"tags": ["paper"], "bibcode": "2019retR...1..1R", "retracted": True,
              "retraction": {"type": "retraction", "date": "2021-05-03"}}


def test_cita_a_retractado_sin_marca_bloquea(toy_vault, capsys):
    """Hoy el lint bloquea la NOTA del paper retractado, pero no localiza **qué afirmación** lo
    cita — que es lo que hay que revisar. La cita sin marcar sigue leyéndose como respaldo válido."""
    mk_note(toy_vault.PAPERS, "2019retR...1..1R", RETRACTADO, "")
    mk_note(toy_vault.CONCEPTS / "methods", "c1", {"tags": ["methods"]},
            "El período es de 34 d [[2019retR...1..1R]].\n")
    link_from_log(toy_vault, "c1", "2019retR...1..1R")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    assert "c1" in rep and "⛔retractada" in rep       # el mensaje trae la marca a usar


def test_cita_marcada_no_bloquea_y_se_lista(toy_vault, capsys):
    # @inv INV-93
    """Marcada, la afirmación queda **visible y no destruida**: el consumidor ve que el respaldo es
    una fuente retractada y decide. Baja a informativa."""
    mk_note(toy_vault.PAPERS, "2019retR...1..1R", RETRACTADO, "")
    mk_note(toy_vault.CONCEPTS / "methods", "c1", {"tags": ["methods"]},
            "El período es de 34 d [[2019retR...1..1R]] ⛔retractada, aunque nadie lo re-midió.\n")
    link_from_log(toy_vault, "c1", "2019retR...1..1R")
    rc, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## Prosa sostenida por fuente retractada")]
    assert linea and linea[0].endswith("(1)")
    assert rc == 0, "#719: la marca que la doc manda usar tiene que desbloquear"


def test_719_la_cita_desde_OTRA_nota_de_paper_y_con_seccion_tambien_bloquea(toy_vault, capsys):
    # @inv INV-93
    """#719 — before, the note's existence blocked and hid these two: a paper note that leans on the
    retracted one, and `[[bib#sección]]`. The retracted paper's own note is not a citation."""
    mk_note(toy_vault.PAPERS, "2019retR...1..1R", RETRACTADO, "Ver [[2019retR...1..1R]].\n")
    mk_note(toy_vault.PAPERS, "2020otrO...1..1O", {"tags": ["paper"], "bibcode": "2020otrO...1..1O"},
            "Toma el período de [[2019retR...1..1R#Tabla 2]].\n")
    hall = lint.collect().por_clave("prosa_retractada")
    assert [s for s, _m in hall.items] == ["2020otrO...1..1O"]


def test_marca_no_se_confunde_con_prosa(toy_vault, capsys):
    """Adversario: la palabra "retractada" suelta en una oración NO es la marca. Por eso lleva el
    símbolo — un `(retractada)` pelado daría falsos positivos con cualquier mención del hecho."""
    mk_note(toy_vault.PAPERS, "2019retR...1..1R", RETRACTADO, "")
    mk_note(toy_vault.CONCEPTS / "methods", "c1", {"tags": ["methods"]},
            "La señal fue retractada más tarde [[2019retR...1..1R]].\n")
    link_from_log(toy_vault, "c1", "2019retR...1..1R")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1


def test_config_ilegible_suprime_las_categorias_que_dependen_de_ella(toy_vault, capsys):
    """@inv INV-87 — «la categoría normal **se suprime** del reporte» estaba implementado sólo para
    *Verificación stale*. Medido con `stars.yaml` roto: cinco categorías que se calculan a partir
    de él seguían imprimiendo `(0)` — cinco ceros inventados, exactamente lo que la categoría *No
    evaluado* existe para no producir. Peor todavía con `objective.yaml` roto: *Áreas de concepts/*
    afirmaba «no declara `concept_areas`» sobre un archivo que **sí** la declara y que el lint no
    pudo leer."""
    cfg.STARS_YAML.write_text("tau Ceti:\n  title: mal: sin comillas\n", encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "No evaluado" in rep
    for cat in ("Triage pendiente", "Recorte de lectura sin declarar",
                "Lista de papers desactualizada", "Cadena incompleta", "Corpus truncado"):
        assert cat not in rep, f"«{cat}» imprimió su cero sobre una config que nadie pudo leer"


# ── Tanda 8 · issue 8.3 (D-42 / INV-86): la inferencia nombra sus premisas ─────────────────────

def _seccion(rep: str, titulo: str) -> str:
    """El cuerpo de una sección `## …<titulo>…` del reporte (para no confundirse con otras).

    ⚠ La línea `> sobre N …` que sigue al encabezado (INV-40) es el DENOMINADOR del chequeo, no un
    hallazgo: se descuenta acá para que «sección vacía» siga significando «cero hallazgos».

    #687 — the title must head some section of `rep`. `render` writes one `## <titulo> (N)` per
    category `collect()` emits, so a title no header carries names a category nobody produces, and
    the old empty return made every `not in _seccion(...)` pass forever (AUD-701/702)."""
    assert any(l.startswith("## ") and titulo in l for l in rep.split("\n")), \
        f"no section of the report is titled {titulo!r}: no lint category produces it"
    dentro, out = False, []
    for l in rep.split("\n"):
        if l.startswith("## "):
            dentro = titulo in l
        elif dentro and not l.startswith(("> sobre ", "> ⚠ población")):
            out.append(l)
    return "\n".join(out)


def test_inferencia_pelada_bloquea(toy_vault, capsys):
    """@inv INV-86 — *toda `inferencia` nombra sus premisas (≥1 bibcode); sin premisas no es
    inferencia: es afirmación sin respaldo y no entra*.

    Cierra el sumidero de `verify-citations`: una afirmación que vuelve `no-soportada` podía
    sobrevivir **cambiándole la etiqueta** a `(inferencia)`, y ahí ya no la miraba nadie — ni el
    verify (no tiene bibcode que chequear) ni el lint (`PROT_CITE` aceptaba la palabra pelada como
    respaldo del P_rot)."""
    mk_note(cfg.CONCEPTS / "methods", "infer", {"tags": ["concept"], "name": "infer"},
            "El período es de 34 d (inferencia).\n")
    link_from_log(toy_vault, "infer")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    assert "infer" in _seccion(rep, "`inferencia` sin premisas")


def test_inferencia_con_premisas_pasa(toy_vault, capsys):
    mk_note(cfg.PAPERS, "2020Fuente", {"tags": ["paper"], "bibcode": "2020Fuente"})
    mk_note(cfg.CONCEPTS / "methods", "infer2", {"tags": ["concept"], "name": "infer2"},
            "El período es de 34 d (inferencia de [[2020Fuente]]).\n")
    link_from_log(toy_vault, "infer2", "2020Fuente")
    _, rep = run_lint_reporte(capsys)
    assert "infer2" not in _seccion(rep, "`inferencia` sin premisas")


@pytest.mark.parametrize("marca", ["(inferencia)", "(`inferencia`)", "(**inferencia**)",
                                   "(_inferencia_)", "(~~inferencia~~)"])
def test_la_marca_bloquea_con_cualquier_adorno_markdown(toy_vault, capsys, marca):
    """#276 — el bloqueante era ciego al énfasis: veía `(inferencia)` y no `` (`inferencia`) ``.

    Medido sobre una ficha real, de sus 5 marcas de prosa 3 llevaban backticks: el ⛔ que existe
    para que ninguna afirmación sin respaldo se disfrace de inferencia miraba **2 de 5**. Y no era
    un descuido del autor de la nota: `CLAUDE.md` escribe las dos formas —`(inferencia de [[b1]])`
    en la sección de las cinco marcas y ``marcado **`inferencia`**`` en la cascada de ingest—, o sea
    que el contrato **inducía** la forma invisible.

    Es #168 otra vez: `lib_blocks._ADORNO` existe exactamente por esto y la comprensión no había
    llegado hasta acá."""
    stem = "infer_" + "".join(c for c in marca if c.isalnum())[:12]
    mk_note(cfg.CONCEPTS / "methods", stem, {"tags": ["concept"], "name": stem},
            f"El período es de 34 d {marca}.\n")
    link_from_log(toy_vault, stem)
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1, f"la marca {marca} no bloqueó"
    assert stem in _seccion(rep, "`inferencia` sin premisas")


def test_inferencial_no_es_la_marca(toy_vault, capsys):
    """El borde que el `\b` original protegía y que el arreglo de #276 tiene que conservar: la
    marca es la palabra `inferencia`, no cualquier palabra que empiece así."""
    mk_note(cfg.CONCEPTS / "methods", "infer_al", {"tags": ["concept"], "name": "infer_al"},
            "El resultado es robusto (inferencial en el sentido clásico).\n")
    link_from_log(toy_vault, "infer_al")
    _, rep = run_lint_reporte(capsys)
    assert "infer_al" not in _seccion(rep, "`inferencia` sin premisas")


def test_la_palabra_inferencia_en_prosa_no_es_una_marca(toy_vault, capsys):
    """El falso positivo obvio: la palabra usada como sustantivo común. La marca es la que va
    **entre paréntesis** al cierre de una afirmación; «la inferencia bayesiana permite…» no lo es."""
    mk_note(cfg.CONCEPTS / "methods", "infer3", {"tags": ["concept"], "name": "infer3"},
            "La inferencia bayesiana permite estimar el período sin asumir una forma.\n")
    link_from_log(toy_vault, "infer3")
    _, rep = run_lint_reporte(capsys)
    assert "infer3" not in _seccion(rep, "`inferencia` sin premisas")


def test_prot_documentado_ya_no_acepta_inferencia_pelada(toy_vault, capsys):
    """Regresión dirigida sobre `PROT_CITE`: aceptaba la palabra suelta como respaldo del P_rot, así
    que una ficha podía declarar un período «documentado» sin una sola fuente."""
    assert "inferencia" not in lint.PROT_CITE.pattern or "\\[\\[" in lint.PROT_CITE.pattern
    assert not lint.prot_documentado("El P_rot es 34 d (inferencia).")
    assert lint.prot_documentado("El P_rot es 34 d (inferencia de [[2020Fuente]]).")
    assert lint.prot_documentado("El P_rot es 34 d [[2020Fuente]].")


# ── Tanda 8 · issue 8.4 (D-37 + D-21) ─────────────────────────────────────────────────────────

def test_status_de_hipotesis_fuera_del_vocabulario_bloquea(toy_vault, capsys):
    """D-37. `status` es la única cosa que un consumidor lee para saber en qué quedó una hipótesis.
    En prosa libre no dice nada: el caso medido en la instancia real era
    `supuesto operativo con caveat conocido`. Mismo patrón que `role` (#73)."""
    mk_note(cfg.CONCEPTS / "hypotheses", "hip1",
            {"tags": ["concept"], "name": "hip1", "status": "supuesto operativo con caveat"})
    link_from_log(toy_vault, "hip1")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1 and "hip1" in _seccion(rep, "status")


def test_status_del_vocabulario_pasa(toy_vault, capsys):
    for i, st in enumerate(("abierta", "sostenida", "disputada", "refutada")):
        mk_note(cfg.CONCEPTS / "hypotheses", f"ok{i}",
                {"tags": ["concept"], "name": f"ok{i}", "status": st})
    link_from_log(toy_vault, *[f"ok{i}" for i in range(4)])
    _, rep = run_lint_reporte(capsys)
    assert not any(f"ok{i}" in _seccion(rep, "status") for i in range(4))


# ── Tanda 8 · issue 8.6 (D-56 + D-23 + D-32) ──────────────────────────────────────────────────

def test_data_local_no_bloquea_ni_toca_disco(toy_vault, capsys, monkeypatch):
    """D-56. `data_local` apunta a datos de la máquina del usuario: **no** es verificable desde otro
    clon, así que validar su existencia produciría un hallazgo falso en cada máquina ajena."""
    write_gt(toy_vault, [])
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test", "slug": "test_star",
                                     "data_local": "/no/existe/en/ningun/lado",
                                     "planets": [], "activity_indicators_expected": ["S-index"],
                                     "P_rot_days": None},
            "P_rot 34 d [[2020X]].\n")
    link_from_log(toy_vault, "test_star")
    rc, rep = run_lint_reporte(capsys)
    assert "data_local" not in _seccion(rep, "⛔"), "no puede bloquear"


def test_paper_sin_ningun_destino_bloquea(toy_vault, capsys):
    # @inv INV-94
    """D-23. Un paper sin `stars`, sin `thesis_links` y sin `methods` no pertenece a nada: no
    aparece en ningún roll-up y no lo alcanza ninguna síntesis. Hoy sólo caería como huérfano, y ni
    eso si alguien lo linkea — por eso se siembra CON link entrante."""
    mk_note(cfg.PAPERS, "2020Nada", {"tags": ["paper"], "bibcode": "2020Nada",
                                     "stars": [], "thesis_links": [], "methods": []})
    link_from_log(toy_vault, "2020Nada")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1 and "2020Nada" in _seccion(rep, "sin destino")


# ── D-49 · lente desincronizada, por ficha y offline ─────────────────────────

def _registro_con_lente(slug: str, lente, bibcodes=("2020A",)):
    """Registro versionado con UNA búsqueda. `lente=None` simula el registro pre-1.10.3 (la corrida
    no la guardó): el caso adversario del cero inventado."""
    b = {"fecha": "2026-01-01", "query": "q", "rows": 10, "n_total": len(bibcodes),
         "n_core": len(bibcodes), "n_candidates": 0, "bibcodes": list(bibcodes)}
    if lente is not None:
        b["lente"] = lente
    cfg.save_registro(slug, {"slug": slug, "busquedas": [b]})


def _paper_de_la_estrella(stem, *, titulo, abstract, keywords=()):
    return mk_note(cfg.PAPERS, stem,
                   {"tags": ["paper"], "bibcode": stem, "title": titulo,
                    "stars": ["Estrella Test"], "keywords": list(keywords),
                    "methods": []},
                   f"# {titulo}\n\n## Abstract\n{abstract}\n")


LENTE_VIEJA = {"facets": {"actividad": "activity|starspot", "rv": "radial velocity"},
               "require": [], "min_facets": 1, "noise_doctypes": ["catalog", "proposal"]}


def test_lente_igual_calla(toy_vault, capsys):
    """El caso NORMAL: la lente del registro es la vigente → ni hallazgo ni costo (el diff no corre).
    Es lo que hace viable el chequeo: cuando habla, hay algo real.  @inv INV-58"""
    _registro_con_lente("test_star", LENTE_VIEJA)
    _paper_de_la_estrella("2020A", titulo="Starspot evolution", abstract="activity")
    link_from_log(toy_vault, "2020A")
    rc, rep = run_lint_reporte(capsys)
    assert "Lente desincronizada" in rep, "la categoría tiene que existir en el reporte"
    assert _seccion(rep, "Lente desincronizada").strip() == "", "lente igual: sin hallazgos"


def test_lente_cambiada_reporta_diff_por_ficha(toy_vault, capsys):
    """D-49. Se saca la faceta `actividad` de la lente vigente → el paper que sólo matcheaba por
    ella deja de ser core, y el hallazgo NOMBRA su stem (contar no es accionable).  @inv INV-58"""
    obj = dict(cfg.load_objective())
    obj["relevance"] = {"facets": {"rv": "radial velocity"}, "noise_doctypes": ["catalog", "proposal"]}
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    _registro_con_lente("test_star", LENTE_VIEJA, bibcodes=("2020A", "2021B"))
    _paper_de_la_estrella("2020A", titulo="Starspot evolution", abstract="activity everywhere")
    _paper_de_la_estrella("2021B", titulo="Radial velocity survey", abstract="radial velocity")
    link_from_log(toy_vault, "2020A", "2021B")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Lente desincronizada")
    assert "faceta `actividad` eliminada" in sec, sec
    assert "2020A" in sec and "1 saldrían" in sec.replace("−", ""), sec
    assert "2021B" not in sec, "el que sigue matcheando `rv` no se mueve"
    assert rc == 0, "es backlog: no bloquea"


def test_lente_no_evaluable_manda_un_comando_que_CORRE(toy_vault, capsys):
    """#447 — el mensaje decía `query_ads.py --dry-run --slug X`, y `query_ads` no tiene `--slug`
    (es posicional): «unrecognized arguments». Y sin `--theme`, que el dry-run rehúsa (#682)."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"slug": "ica", "concept": "ICA", "facet": "ica"}})
    _registro_con_lente("ica", dict(LENTE_VIEJA, noise_doctypes=["catalog"], regla_tema={"facet": "ica"}))
    _registro_con_lente("test_star", dict(LENTE_VIEJA, noise_doctypes=["catalog"]))
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"facets": LENTE_VIEJA["facets"], "require": [],
                                                  "min_facets": 1,
                                                  "noise_doctypes": ["catalog", "dataset"]}})
    filas = {slug: msg for slug, msg in lint.check_lens_desync("ica") + lint.check_lens_desync("test_star")}
    assert "`python scripts/query_ads.py ica --dry-run`" in filas["ica"], filas
    assert "`python scripts/query_ads.py test_star --dry-run`" in filas["test_star"], filas
    assert "--slug" not in filas["ica"] + filas["test_star"]


def test_registro_sin_lente_no_evaluado(toy_vault, capsys):
    """Adversario del cero inventado (D-43): sin `lente` guardada no hay contra qué comparar. El
    hallazgo lo DICE; callarlo dejaría la ficha leyéndose como clasificada con la regla vigente."""
    _registro_con_lente("test_star", None)
    _paper_de_la_estrella("2020A", titulo="Starspot evolution", abstract="activity")
    link_from_log(toy_vault, "2020A")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Lente desincronizada")
    assert "no evaluado" in sec and "test_star" in sec, sec


def test_solo_cambian_los_doctypes_de_ruido_se_declara_no_evaluable(toy_vault, capsys):
    """La nota de paper no guarda `doctype`: un cambio que sólo mueve `noise_doctypes` es real y el
    diff offline no lo puede ver. Se declara — devolver `+0/−0` se leería como 'no movió nada'."""
    obj = dict(cfg.load_objective())
    obj["relevance"] = {"facets": {"actividad": "activity|starspot", "rv": "radial velocity"},
                        "noise_doctypes": ["catalog"]}
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    _registro_con_lente("test_star", LENTE_VIEJA)
    _paper_de_la_estrella("2020A", titulo="Starspot evolution", abstract="activity")
    link_from_log(toy_vault, "2020A")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Lente desincronizada")
    assert "no lo puede evaluar" in sec and "doctype" in sec, sec
    assert "entrarían" not in sec, "no puede afirmar un delta que no midió"


# ── D-50 · fuga por auto-referencia + `downstream: []` ───────────────────────

def _con_downstream(nombres):
    obj = dict(cfg.load_objective())
    obj["downstream"] = nombres
    write_yaml(cfg.OBJECTIVE_YAML, obj)


def _concepto_con_prosa(prosa: str, stem="conc"):
    return mk_note(cfg.CONCEPTS / "methods", stem,
                   {"tags": ["concept"], "name": stem, "confidence": "medium"},
                   f"# {stem}\n\n## Síntesis\n{prosa}\n")


def test_autoreferencia_detectada(toy_vault, capsys):
    """D-50, los dos casos reales medidos: el nombre propio del consumidor en posición de consumo
    (`downstream: [ICA]`) y el marcador genérico, que no necesita declarar nada."""
    _con_downstream(["ICA"])
    _concepto_con_prosa("El valor lo usan los scripts de ICA para fijar el corte.", "conc_nombre")
    _concepto_con_prosa("Supuesto de trabajo del pipeline: la señal es aditiva.", "conc_generico")
    link_from_log(toy_vault, "conc_nombre", "conc_generico")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Fuga de implementación")
    assert "conc_nombre" in sec and "ICA" in sec, sec
    assert "conc_generico" in sec and "supuesto de trabajo" in sec.lower(), sec
    assert rc == 0, "es WARN: no bloquea"


def test_downstream_vacio_apagado(toy_vault, capsys):
    """Sin `downstream` declarado esa mitad queda apagada y **no** hay WARN de ausencia: declarar a
    quién le sirve la bóveda es opcional por diseño (a diferencia de `concept_areas`)."""
    _concepto_con_prosa("El valor lo usan los scripts de ICA para fijar el corte.", "conc_nombre")
    link_from_log(toy_vault, "conc_nombre")
    rc, rep = run_lint_reporte(capsys)
    assert "conc_nombre" not in _seccion(rep, "Fuga de implementación")
    assert "downstream" not in rep, "la ausencia no se reporta"


def test_nombre_declarado_en_uso_legitimo_no_marca(toy_vault, capsys):
    """El nombre pelado NO alcanza: en esta bóveda `ICA` es además un método real (está en
    `relevance.facets`). Marcar cada mención volvería la categoría un rojo permanente — y un rojo
    permanente se deja de mirar. Lo que delata la fuga es el nombre en posición de CONSUMIDOR."""
    _con_downstream(["ICA"])
    _concepto_con_prosa("ICA es una separación ciega de fuentes [[2000Hyvarinen]]; aplicando ICA "
                        "a las CCF se recuperan las componentes.", "conc_metodo")
    link_from_log(toy_vault, "conc_metodo")
    rc, rep = run_lint_reporte(capsys)
    assert "conc_metodo" not in _seccion(rep, "Fuga de implementación")


def test_blockquote_sigue_exento(toy_vault, capsys):
    """Regresión: el blockquote meta (frontera/alcance/disclaimer de capa-LLM) puede NOMBRAR la
    frontera sin violarla. Si el scan lo mirara, cada cabecera estampada sería un hallazgo."""
    _con_downstream(["ICA"])
    _concepto_con_prosa("> Alcance: nada de esto describe los scripts de ICA ni su pipeline.",
                        "conc_bq")
    link_from_log(toy_vault, "conc_bq")
    rc, rep = run_lint_reporte(capsys)
    assert "conc_bq" not in _seccion(rep, "Fuga de implementación")


# ── D-34 · el alcance declarado de una hipótesis, y cómo queda corto ─────────

def _hipotesis(stem, cuerpo, status="abierta"):
    return mk_note(cfg.CONCEPTS / "hypotheses", stem,
                   {"tags": ["hypothesis"], "name": stem, "status": status}, cuerpo)


def _fulltexts(slug, n):
    d = cfg.FULLTEXT / slug
    d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (d / f"20{i:02d}Paper{i}.txt").write_text("texto", encoding="utf-8")


def test_alcance_sin_declarar_marca(toy_vault, capsys):
    # @inv INV-92
    """D-34. Sin alcance escrito, un veredicto negativo se lee como UNIVERSAL: "no existe evidencia"
    en vez de "no hay evidencia en estos 190 papers". Es *afirmar de más* aplicado a la conclusión."""
    _hipotesis("hip_pelada", "# hip\n\nEl corpus no dice nada [[2020X]].\n")
    mk_note(cfg.PAPERS, "2020X", {"tags": ["paper"], "bibcode": "2020X"})
    (cfg.FULLTEXT / "test_star").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "test_star" / "2020X.txt").write_text(
        "El corpus no dice nada sobre eso. " * 20, encoding="utf-8")
    link_from_log(toy_vault, "hip_pelada", "2020X")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Alcance de hipótesis")
    assert "hip_pelada" in sec and "universal" in sec, sec
    # backlog: la nota no es inválida, le falta una declaración. Se comprueba mirando el reporte,
    # no sólo el rc — la nota mínima dispara otros backlogs (cabecera, sin verificar) y un rc==0
    # obligaría a sembrarlos todos, que es tuning de fixture, no la propiedad que interesa.
    assert not any(l.startswith("## ⛔") and "Alcance" in l for l in rep.split("\n"))


def test_alcance_quedo_corto_marca(toy_vault, capsys):
    # @inv INV-92
    """El alcance CRECE: se declaró sobre 2 papers y hoy esos slugs tienen 5. El veredicto se testeó
    contra un universo que ya no es el vigente — misma familia de staleness que los pares."""
    _fulltexts("test_star", 5)
    _hipotesis("hip_corta",
               "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star] · 2 papers · 1 con hits\n\n"
               "Sostiene [[2020X]].\n")
    link_from_log(toy_vault, "hip_corta")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Alcance de hipótesis")
    assert "hip_corta" in sec and "+3" in sec and "2026-01-01" in sec, sec


def test_alcance_declarado_pero_no_evaluable_se_reporta(toy_vault, capsys):
    """AUD-171 / INV-92 — dos formas de «declarar» el alcance lo APAGABAN sin reportar nada.

    Un blockquote sin slugs pasa el primer caso (la línea existe) y no entra al `elif`: el veredicto
    sigue leyéndose como universal y encima ahora parece declarado. Y uno con slugs pero sin
    `· N papers` deja mudo al detector de «quedó corto», que es lo único que mide si el universo
    creció."""
    _fulltexts("test_star", 5)
    _hipotesis("hip_sin_slugs", "# hip\n\n> Alcance 2026-01-01 · 2 papers · 1 con hits\n\nX.\n")
    _hipotesis("hip_sin_n", "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star]\n\nX.\n")
    link_from_log(toy_vault, "hip_sin_slugs", "hip_sin_n")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Alcance de hipótesis")
    assert "hip_sin_slugs" in sec and "no nombra ningún slug" in sec, sec
    assert "hip_sin_n" in sec and "no declara `· N papers`" in sec, sec


def test_alcance_al_dia_calla(toy_vault, capsys):
    """El caso normal no puede ser ruido: si el universo no creció, la hipótesis no aparece."""
    _fulltexts("test_star", 2)
    _hipotesis("hip_ok",
               "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star] · 2 papers · 1 con hits\n\n"
               "Sostiene [[2020X]].\n")
    link_from_log(toy_vault, "hip_ok")
    rc, rep = run_lint_reporte(capsys)
    assert "hip_ok" not in _seccion(rep, "Alcance de hipótesis")


def test_alcance_con_slug_inexistente_lo_nombra(toy_vault, capsys):
    """No se puede contar lo que no existe: se DICE cuál falta. Contar sobre un universo recortado
    en silencio daría "quedó corto" al revés — el alcance se vería sobrado."""
    _fulltexts("test_star", 5)
    _hipotesis("hip_typo",
               "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star, tets_star] · 2 papers\n\n"
               "Sostiene [[2020X]].\n")
    link_from_log(toy_vault, "hip_typo")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Alcance de hipótesis")
    assert "tets_star" in sec and "typo" in sec, sec


# ── #579 · lista partida en dos renglones y subconjunto de un slug (`slug(N)`) ──
def test_alcance_lista_en_dos_renglones_no_pega_el_mayor_al_slug():
    r"""#579, defecto 2 (caso medido en rv-doppler): `[^\]]*` cruzaba el salto de línea y el `>` del
    renglón siguiente quedaba pegado al slug — `> kapteyn` caía en `slug_fantasma`. Regla de método
    4: el bloque se normaliza antes de mirarlo, y vale también para `scope_wikilinks` (#368)."""
    t = ("> Alcance 2026-10-06 · temas: [rv-doppler]\n> + estrellas: [tau_ceti, toliman,\n"
         "> kapteyn] · 58 papers\n> [[2020X]]\n")
    alc = lint.alcance_declarado(t)
    assert alc["slugs"] == ["rv-doppler", "tau_ceti", "toliman", "kapteyn"], alc
    assert alc["n_papers"] == 58 and alc["parciales"] == {}
    assert lint.scope_wikilinks(t) == ["2020X"]


@pytest.mark.parametrize("decl, n_total, estado", [
    ("[rv-doppler] + estrellas: [tau_ceti(15)]", 58, lint.SCOPE_OK),       # 43 + 15 declarados
    ("[rv-doppler, tau_ceti]", 58, "quedo_corto"),                         # sin (N): cuenta los 34
    ("[rv-doppler] + estrellas: [tau_ceti(40)]", 83, "parcial_imposible"),  # hay 34 < 40
    ("[rv-doppler] + estrellas: [tau_ceti(15)]", 50, "quedo_corto"),       # el slug ENTERO creció
])
def test_alcance_subconjunto_de_un_slug(toy_vault, decl, n_total, estado):
    """#579, defecto 1 (caso medido): rv-doppler declaró 58 papers —43 propios + 15 citados con el
    texto bajo otros slugs— y `corpus_vigente` contaba TODOS los `.txt` de esos slugs (164): un
    «quedó corto» falso. `slug(N)` aporta sus N declarados; el resto se sigue re-contando entero,
    así que el slug sin `(N)` todavía puede quedar corto, y un `(N)` mayor que el disco es
    imposible."""
    _fulltexts("rv-doppler", 43)
    _fulltexts("tau_ceti", 34)
    est, alc, vigente, faltan = lint.scope_state(
        f"> Alcance 2026-10-06 · temas: {decl} · {n_total} papers\n")
    assert est == estado, (est, vigente, faltan)
    if estado == "parcial_imposible":
        assert faltan == ["tau_ceti(40) con 34 `.txt`"]


def test_alcance_parcial_imposible_se_reporta_en_los_dos_consumidores(toy_vault, capsys):
    """El estado nuevo tiene su frase en la hipótesis (D-34) y en `## Huecos` (#342)."""
    _fulltexts("test_star", 3)
    _hipotesis("hip_parcial", "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star(5)] · 5 papers"
                              "\n\nSostiene [[2020X]].\n")
    link_from_log(toy_vault, "hip_parcial")
    _concepto_con_huecos(toy_vault, "ica", "## Huecos\n\n> Alcance 2026-01-01 · estrellas: "
                                          "[test_star(5)] · 5 papers\n\n- falta algo.\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star(5) con 3" in _seccion(rep, "Alcance de hipótesis")
    assert "test_star(5) con 3" in _seccion(rep, "Hueco sin ALCANCE declarado")


# ── #342 · el `## Huecos` declara su alcance (la red barata contra la negativa falsa) ──
HUECOS = "## Huecos\n\n- nadie da un criterio para elegir $n$.\n- ICASSO no aparece en ninguna fuente.\n"


def _concepto_con_huecos(toy_vault, stem, huecos):
    mk_note(cfg.CONCEPTS / "methods", stem, {"tags": ["methods"], "name": stem},
            f"# {stem}\n\n## Síntesis\n\ntexto.\n\n{huecos}")
    link_from_log(toy_vault, stem)


def test_hueco_sin_alcance_declarado_es_backlog(toy_vault, capsys):
    """#342 — una afirmación NEGATIVA («nadie da un criterio», «X no aparece en ninguna fuente») no
    tiene fuente que la respalde por construcción, así que **ninguna capa la mira**:
    `verify-citations` va claim↔su propia fuente y `find-contradictions` claim↔claim, y las dos
    parten de un `[[bibcode]]`. Medido el 2026-08-31: 2 huecos falsos en un tema y 4 en otro, los
    seis afirmando que la bóveda no puede responder algo que sí responde, y los seis cazados de
    casualidad. Con el alcance —el mismo blockquote que las hipótesis ya llevan (D-34)— la
    afirmación universal falsa pasa a acotada verdadera, que era todo lo que hacía falta."""
    _concepto_con_huecos(toy_vault, "ica", HUECOS)
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Hueco sin ALCANCE declarado")
    assert "ica" in sec and "2 afirmación(es) negativa(s)" in sec, sec
    # backlog, no bloqueante: al hueco le falta una declaración, no es inválido.
    assert not any(l.startswith("## ⛔") and "Hueco sin ALCANCE" in l for l in rep.split("\n")), rep


def test_hueco_con_alcance_al_dia_calla(toy_vault, capsys):
    """El simétrico: el caso correcto no puede ser ruido. El alcance va DENTRO de `## Huecos`."""
    _fulltexts("ica", 2)
    _concepto_con_huecos(toy_vault, "ica",
                         "## Huecos\n\n> Alcance 2026-01-01 · temas: [ica] · 2 papers\n\n"
                         "- nadie da un criterio para elegir $n$.\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "ica" not in _seccion(rep, "Hueco sin ALCANCE declarado"), rep


def test_un_wikilink_en_el_alcance_de_huecos_es_backlog(toy_vault, capsys):
    """#368 — el blockquote de alcance (D-34) es por diseño una afirmación sobre el CORPUS, y
    `## Huecos` no está entre las estampadas: un `[[bibcode]]` ahí entra al fan-out como par, y es
    un par que **ningún PDF puede respaldar** —«Remes 2011 dejó de estar pending el 2026-08-31» no
    es una afirmación sobre el paper—. Dos verificadores independientes devolvieron `no-soportada`
    con el mismo diagnóstico, y `no-soportada` pelada BLOQUEA (#91). Coste: dos lecturas de PDF
    completas para descubrir que la pregunta no tenía sentido.

    La regla es «no pongas un wikilink ahí», no «no mires ahí»: lint, backlog, con el reemplazo."""
    _fulltexts("ica", 2)
    _concepto_con_huecos(toy_vault, "ica",
                         "## Huecos\n\n> Alcance 2026-01-01 · temas: [ica] · 2 papers — los que "
                         "faltaban, [[2011Remes]] y [[2014spsi.conf..422D]], entraron el 2026-08-31.\n\n"
                         "- nadie da un criterio para elegir $n$.\n")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Wikilink en el blockquote de ALCANCE")
    assert "ica" in sec and "2011Remes" in sec, rep
    assert "nombre" in sec, "el remedio es reemplazar el link por el nombre del paper"
    assert not any(l.startswith("## ⛔") and "ALCANCE" in l for l in rep.split("\n")), rep


def test_hueco_con_alcance_que_quedo_corto_es_backlog(toy_vault, capsys):
    """#342 — el corpus crece debajo del hueco: se declaró sobre 2 papers y hoy el slug tiene 5, así
    que la negativa se pesó contra un universo que ya no es el vigente (la staleness de D-34)."""
    _fulltexts("ica", 5)
    _concepto_con_huecos(toy_vault, "ica",
                         "## Huecos\n\n> Alcance 2026-01-01 · temas: [ica] · 2 papers\n\n"
                         "- nadie da un criterio para elegir $n$.\n")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Hueco sin ALCANCE declarado")
    assert "ica" in sec and "+3" in sec and "2026-01-01" in sec, sec


def test_la_seccion_de_huecos_VACIA_no_es_deuda(toy_vault, capsys):
    """La plantilla del stub deja `## Huecos` con su glosa en cursiva y sin un solo bullet: exigirle
    alcance a una sección que no afirma nada sería deuda inventada, y la población declarada
    (INV-40) mentiría sobre el denominador."""
    _concepto_con_huecos(toy_vault, "ica", "## Huecos\n_(qué falta para entender el tema)._\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "ica" not in _seccion(rep, "Hueco sin ALCANCE declarado"), rep
    assert "> sobre 0 notas con `## Huecos` escrito" in rep, rep


def test_el_alcance_de_la_HIPOTESIS_no_tapa_el_de_sus_huecos(toy_vault, capsys):
    """#342 — el blockquote de nivel de nota (D-34) declara el alcance del VEREDICTO, que es otra
    afirmación: leerlo como si cubriera los huecos dejaría la negativa de la sección sin declarar y
    con cara de declarada. Por eso el corte es la sección, no la nota."""
    _fulltexts("test_star", 2)
    _hipotesis("hip_con_huecos",
               "# hip\n\n> Alcance 2026-01-01 · estrellas: [test_star] · 2 papers\n\n"
               "Sostiene [[2020X]].\n\n## Huecos\n\n- nadie midió esto en enanas M.\n")
    link_from_log(toy_vault, "hip_con_huecos")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Hueco sin ALCANCE declarado")
    assert "hip_con_huecos" in sec, sec
    assert "hip_con_huecos" not in _seccion(rep, "Alcance de hipótesis"), (
        "el alcance del veredicto está y cuadra: el hallazgo es SÓLO el de los huecos")


def test_la_tabla_estampada_de_planetas_no_cuenta_como_prosa(toy_vault, capsys):
    """Desde que `## Planetas` dejó de ser ```dataviewjs``` y pasó a tabla materializada
    (D-11/INV-81), sus celdas satisfacen el patrón `|\\s*b\\s*|` del proxy de autosuficiencia: TODO
    planeta quedaba "discutido en prosa" en una ficha con cero líneas escritas. Es el mismo falso
    limpio permanente que el bug del `[^*]*`, por otra puerta — y peor, porque lo introduce la
    propia máquina."""
    write_gt(toy_vault, [gt_planet(l) for l in "bcd"])
    import make_notes as mn
    mn.write_star_note("test_star", force=False)
    link_from_log(toy_vault, "test_star")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Campos incompletos")
    for l in "bcd":
        assert f"planeta {l} en frontmatter pero no discutido en prosa" in sec, sec


def test_solo_prosa_descuenta_las_secciones_estampadas():
    body = ("## Resumen\nEsto lo escribió alguien: la señal **b** es real.\n\n"
            "## Planetas (ground-truth NASA Exoplanet Archive) (1)\n| c |\n\n"
            "## Huecos\nfalta el P_rot de la **d**.\n")
    p = lint.solo_prosa(body)
    assert "señal **b**" in p and "**d**" in p
    assert "| c |" not in p, "la tabla estampada no es prosa"


# ── INV-19 · capas colgadas de una entidad que ya no existe ─────────────────

def test_capas_colgadas_se_reportan(toy_vault, capsys):
    """La otra mitad de INV-19 ("ni archivo huérfano en `raw/`") no tenía red: había chequeo para
    `wiki/` y para el ground-truth, y **ninguno** para el registro, `raw/{pdfs,fulltext}/` ni
    `build/`. Borrar una entidad a mano —que era el único modo— dejaba esos directorios ahí."""
    cfg.save_busqueda("fantasma", {"fecha": "2026-01-01", "n_total": 1})
    (cfg.PDFS / "fantasma").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "fantasma").mkdir(parents=True, exist_ok=True)
    # #230 — la capa de `build/` se reconoce por lo que la CADENA escribe (`ads.json` /
    # `extraccion/`), no por «es un subdirectorio de build»: `.gitignore` declara `build/` como
    # scratch del tooling, y tratar todo subdirectorio suyo como entidad garantizaba el falso
    # positivo (el directorio de trabajo de una auditoría se reportaba como defecto de la bóveda).
    (cfg.ROOT / "build" / "fantasma").mkdir(parents=True, exist_ok=True)
    (cfg.ROOT / "build" / "fantasma" / "ads.json").write_text('{"records": []}', encoding="utf-8")
    (cfg.ROOT / "build" / "scratch-de-una-auditoria").mkdir(parents=True, exist_ok=True)
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Capas colgadas")
    assert "scratch-de-una-auditoria" not in sec, \
        "`build/` es scratch del tooling: sólo es capa de entidad lo que la cadena escribió"
    for capa in ("registro/fantasma", "raw/pdfs/fantasma", "raw/fulltext/fantasma", "build/fantasma"):
        assert capa in sec, f"falta {capa}: {sec}"
    assert "ÚNICO artefacto no regenerable" in sec, "el registro es el peor de los cuatro"
    assert rc == 0, "backlog: no invalida lo que hay"


def test_la_entidad_viva_no_se_reporta_colgada(toy_vault, capsys):
    """El caso normal no puede ser ruido."""
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 1})
    (cfg.FULLTEXT / "test_star").mkdir(parents=True, exist_ok=True)
    rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "Capas colgadas")


def test_el_registro_de_red_no_es_una_capa_colgada(toy_vault, capsys):
    """`_red.yaml` es de la bóveda entera (la pasada de red, D-46), no de un sujeto: reportarlo
    sería un hallazgo permanente que nadie puede cerrar."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "_red.yaml").write_text("ultima_pasada: 2026-08-24\n", encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert "_red" not in _seccion(rep, "Capas colgadas")


# ── 10.1 · el lint expone su resultado estructurado ─────────────────────────

def test_collect_y_main_coinciden(toy_vault, capsys):
    """`collect()` es lo que `main()` renderiza: mismo contenido, mismo exit. Es el assert que hace
    del refactor un cambio de FORMA y no de comportamiento (el otro instrumento es el golden, que
    compara byte a byte sobre 900 notas)."""
    mk_note(cfg.CONCEPTS / "methods", "huerfano", {"tags": ["concept"], "name": "huerfano"}, "# h\n")
    res = lint.collect()
    rc, rep = run_lint_reporte(capsys)
    assert lint.render(res) == rep.rstrip("\n") or lint.render(res) == rep
    assert (rc == 1) == (res.n_block() > 0)
    assert res.por_clave("orphans") is not None and len(res.por_clave("orphans")) == 1


def test_la_severidad_se_declara_una_sola_vez(toy_vault):
    """El defecto que 10.1 cierra: la severidad vivía **dos veces** —el título decía "(backlog)" o
    llevaba "⚠ WARN", y la pertenencia a la tupla de `n_block` decidía el exit— sin nada que las
    atara. Agregar una categoría bloqueante y olvidarla en `n_block` (o al revés) no rompía ningún
    test. Ahora el exit se deriva de la tabla, así que el título y el exit no pueden divergir."""
    res = lint.collect()
    incoherentes = []
    for c in res.categorias:
        dice_backlog = "(backlog" in c.titulo
        dice_warn = "WARN" in c.titulo
        if c.severidad == lint.SEV_BLOQUEANTE and (dice_backlog or dice_warn):
            incoherentes.append(f"{c.clave}: bloqueante pero el título dice backlog/WARN")
        if c.severidad == lint.SEV_WARN and not dice_warn:
            incoherentes.append(f"{c.clave}: SEV_WARN pero el título no lo dice")
        if c.severidad == lint.SEV_BACKLOG and dice_warn:
            incoherentes.append(f"{c.clave}: SEV_BACKLOG con título de WARN")
        # #318 — la cuarta severidad entraba por la puerta de atrás: `SEV_CIERRE` no se miraba acá,
        # así que una categoría podía anunciarse como freno del cierre y no serlo (o al revés). El
        # gate de #318 quedó fuera de su tanda justamente por vivir en ese punto ciego.
        if c.severidad == lint.SEV_CIERRE and "cierre" not in c.titulo:
            incoherentes.append(f"{c.clave}: SEV_CIERRE y el título no dice que frena el cierre")
        if "--cierre" in c.titulo and c.severidad != lint.SEV_CIERRE:
            incoherentes.append(f"{c.clave}: el título promete frenar el cierre y no lo hace")
    assert incoherentes == [], "\n  ".join(incoherentes)


def test_las_claves_de_categoria_son_unicas_y_estables(toy_vault):
    """`clave` es lo estable; el título es prosa que se reescribe. Un consumidor (el tablero, un
    test, otro script) matchea por clave — y dos claves iguales lo mandarían a la categoría
    equivocada en silencio."""
    claves = [c.clave for c in lint.collect().categorias]
    assert len(claves) == len(set(claves)), [k for k in claves if claves.count(k) > 1]
    # #145: el conteo NO se escribe acá. El número literal ya caducó tres veces (INV-41 publicaba 48
    # con 63 en el código) y un test que lo fija a mano sólo mueve el problema de lugar. Lo que este
    # test protege es la unicidad; que el número publicado en la doc salga del código lo ata
    # `tests/poblada/test_conteos_exactos.py::test_los_numeros_que_la_doc_publica_salen_del_codigo`.
    assert len(claves) >= 60, "el reporte perdió categorías: alguien borró un detector"


def test_el_modo_cierre_solo_cambia_el_exit_de_los_pares(toy_vault):
    """R-1: el MISMO detector, dos severidades según el momento. `SEV_CIERRE` es la única que
    cambia de lado según el flag; ninguna otra puede depender de él."""
    sin, con = lint.collect(cierre=False), lint.collect(cierre=True)
    assert [c.clave for c in sin.categorias] == [c.clave for c in con.categorias]
    solo_con = {c.clave for c in con.bloquean()} - {c.clave for c in sin.bloquean()}
    assert solo_con <= {"stale_pairs"}, solo_con


def test_el_lint_no_depende_de_nada_que_ci_no_instale():
    """El lint es la compuerta de CI y su job instala **sólo `pyyaml`** — su docstring lo promete:
    *"Sólo necesita pyyaml + stdlib"*. Esa promesa no tenía test, y se rompió: al mover la
    comparación de lentes (D-49), `lint.py` pasó a importar `query_ads`, que importa `requests`.
    En CI el import fallaba, el fallo caía en «no evaluado» —que cuenta para el exit— y **el lint
    salía 1 sobre una bóveda sana**. Un chequeo que existe para no producir falsos limpios se
    volvió un falso rojo por una dependencia que no necesita.

    Se mira el árbol de imports transitivo de `lint.py` contra lo que el workflow instala."""
    import ast
    import sys as _sys
    raiz = Path(__file__).resolve().parent.parent
    permitidos = set(_sys.stdlib_module_names) | {"yaml"}
    # los módulos propios se recorren; lo que no es propio ni permitido, es dependencia externa
    vistos, pendientes, externas = set(), ["lint"], set()
    while pendientes:
        mod = pendientes.pop()
        if mod in vistos:
            continue
        vistos.add(mod)
        f = raiz / "scripts" / f"{mod}.py"
        if not f.exists():
            if mod not in permitidos:
                externas.add(mod)
            continue
        # SÓLO imports de nivel de módulo: los que se pagan al importar. `fetch_ground_truth`
        # importa `numpy`/`astroquery` **dentro de sus funciones** justamente para que el lint pueda
        # tomarle `msini_earth` sin arrastrarlos — un import lazy no es una dependencia del lint, y
        # contarlo haría que este test exigiera desinstalar la razón por la que el diseño funciona.
        arbol = ast.parse(f.read_text(encoding="utf-8"))
        cuerpo = list(arbol.body)
        for node in list(cuerpo):          # un import dentro de `try:`/`if` de nivel módulo cuenta
            if isinstance(node, (ast.Try, ast.If)):
                cuerpo += node.body + node.orelse + getattr(node, "finalbody", [])
                for h in getattr(node, "handlers", []):
                    cuerpo += h.body
        for node in cuerpo:
            if isinstance(node, ast.Import):
                pendientes += [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                pendientes.append(node.module.split(".")[0])
    assert externas == set(), (
        f"`lint.py` arrastra dependencias que el job de CI no instala: {sorted(externas)}. "
        f"El workflow corre `pip install pyyaml` y nada más — o se agrega al workflow (y se "
        f"justifica: el lint es OFFLINE), o el import no va.")


def test_ground_truth_cambiado_pide_la_marca_y_con_la_marca_baja(toy_vault, capsys):
    """AUD-42: la TERCERA marca en línea, `⚠desactualizado`.

    El ancla de fuente (D-20) hashea `raw/fulltext/**/*.txt` y **nunca** el ground-truth, así que un
    valor que NEA corrige cambia bajo los pies de la prosa que ya lo citó sin que ninguna fila de
    verificación se entere. `sweep_external.aplicar_ground_truth` deja `_cambios` en el JSON; acá se
    pide la marca. Mismo criterio que D-47 con las fuentes retractadas: **no se borra la afirmación**
    —puede seguir siendo correcta— se la hace visible.  @inv INV-128"""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(json.dumps({
        "star": "Estrella Test", "slug": "test_star", "host": {}, "planets": [],
        "_cambios": [{"campo": "host.teff_K", "viejo": 5344, "nuevo": 5390, "fecha": "2026-08-24"}],
    }), encoding="utf-8")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"},
            "La temperatura efectiva es 5344 K.\n")
    link_from_log(toy_vault, "test_star")
    _, out = run_lint_reporte(capsys)
    assert "NEA cambió host.teff_K" in out and "5344" in out and "5390" in out
    assert "Ground-truth que cambió bajo la prosa, sin marcar" in out

    # con la marca puesta baja a informativa (visible, no destruida)
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"},
            "La temperatura efectiva es 5344 K ⚠desactualizado.\n")
    _, out = run_lint_reporte(capsys)
    assert "Ground-truth que cambió bajo la prosa, sin marcar (backlog) (0)" in out
    assert "prosa marcada" in out


def test_inferencia_con_wikilink_que_no_es_bibcode_no_es_premisa():
    """INV-86 dice «≥1 **bibcode**», no «≥1 wikilink».  @inv INV-86

    El filtro era `"[[" not in ...`, así que `(inferencia de [[gp-kernels]])` —un link a una nota de
    concepto— pasaba limpia: el verify no tiene ahí ningún `.txt` que leer, que es justo lo que la
    marca promete. Encontrado por la pasada `/auditar` del 2026-08-24 (AUD-01)."""
    assert lint.inferencias_sin_premisas("Vale X (inferencia de [[2020Foo]]).") == []
    assert lint.inferencias_sin_premisas("Vale X (inferencia).") == ["(inferencia)"]
    assert lint.inferencias_sin_premisas("Vale X (inferencia de [[gp-kernels]]).") != [], \
        "una premisa que no es bibcode no es premisa"


def test_cita_sin_fulltext_en_una_ficha_de_estrella_es_precondicion(toy_vault, capsys):
    """INV-03: «Para cada clave de cita hay fulltext local **o** la nota declara por qué no. No hay
    tercer estado silencioso.»  @inv INV-03

    `in_verifiable_note` era sólo `queries/` + `concepts/`, así que la cita sin `.txt` en una ficha
    de estrella —donde el contrato pone el estándar de autosuficiencia y donde más `[[bibcode]]` se
    acumulan— no producía NINGÚN hallazgo (AUD-03)."""
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"},
            "Según [[2020citC...1..1C]] pasa X.\n")
    link_from_log(toy_vault, "test_star", "2020citC...1..1C")
    _, out = run_lint_reporte(capsys)
    assert "cita 2020citC...1..1C sin fulltext" in out


def test_nota_con_citas_y_sin_bloque_de_verificacion_no_cierra(toy_vault, capsys):
    """INV-79: «Una nota con citas sin verificar … **no cierra** la operación que la tocó.»

    D-5 dice que la nota NACE 100% verificada, así que «citas y ningún bloque» es el estado anómalo.
    Caía en el backlog `unverified` mientras `stale_pairs` —el detector que sí contaba para el exit
    de `--cierre`— sólo se poblaba con notas que YA tienen bloque: la nota nunca verificada se
    escapaba por abajo (AUD-04)."""
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020citC...1..1C.txt").write_text("texto legible del paper " * 20, encoding="utf-8")
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "con-citas", {"tags": ["methods"]},
            "Afirmación citada [[2020citC...1..1C]].\n")
    link_from_log(toy_vault, "con-citas", "2020citC...1..1C")
    assert lint.collect(cierre=True).n_block() > 0
    assert lint.collect(cierre=False).n_block() == 0, "sin --cierre es backlog, no bloqueante"


def test_los_bibcodes_estampados_no_cuentan_como_citas(toy_vault, capsys):
    """Un `[[bibcode]]` de la tabla `## Papers` NO es una cita: es metadata que estampó `make_notes`.

    `verify-citations` no puede chequearla —no hay afirmación que contrastar contra la fuente, hay
    una fila—, así que contarla hacía que una ficha recién creada, con la prosa todavía en
    plantilla, naciera pidiendo verificación de decenas de pares imposibles, y reportando como "no
    verificable" cada paper del universo sin fulltext. Medido en el clean-room del 2026-08-25:
    117 "citas" en la ficha de tau_ceti, **0** de ellas en prosa.

    Es el mismo lazo que `solo_prosa` ya cierra para los otros proxies (INV-81): un artefacto que se
    mide a sí mismo siempre da el resultado que su propia existencia produce.

    Se fija por los DOS lados: una cita **en prosa** tiene que seguir contando, o el arreglo apagaría
    el detector entero — que es justo la falla que el detector existe para no producir.
    """
    (cfg.STARS / "solo_tabla.md").write_text(
        "---\nname: Solo Tabla\nslug: solo_tabla\ntags: [star]\n---\n# Solo Tabla\n\n"
        "## Resumen\n_(plantilla sin escribir)_\n\n"
        "## Papers (1 · 0 sintetizados en esta ficha)\n\n"
        "| Bibcode | Año |\n|---|---|\n| [[2020Fantasma....1..1F]] | 2020 |\n",
        encoding="utf-8")
    (cfg.STARS / "con_prosa.md").write_text(
        "---\nname: Con Prosa\nslug: con_prosa\ntags: [star]\n---\n# Con Prosa\n\n"
        "## Resumen\nEl período es 4.3 d [[2020Fantasma....1..1F]].\n",
        encoding="utf-8")
    cats = {c.clave: c for c in lint.collect().categorias}
    sin_verificar = {stem for stem, _ in cats["unverified"].items}
    no_verificables = {stem for stem, _ in cats["unverifiable"].items}
    assert "solo_tabla" not in sin_verificar, \
        "la ficha cuya única 'cita' está en la tabla estampada no tiene nada que verificar"
    assert "solo_tabla" not in no_verificables, \
        "un paper del universo sin fulltext no es una 'cita no verificable' de la ficha"
    assert "con_prosa" in sin_verificar, \
        "una cita EN PROSA sin bloque de verificación tiene que seguir saliendo"
    assert "con_prosa" in no_verificables, \
        "una cita EN PROSA sin fulltext tiene que seguir saliendo"


def test_methods_sin_pagina_destino_es_backlog_no_bloqueante(toy_vault, capsys):
    """`methods` sin nota destino sale como backlog propio, no como wikilink roto bloqueante.

    La asimetría con `thesis_links` —que sí bloquea— es deliberada y está en el comentario del
    detector: un `thesis_links` nombra un concepto que `ingest-theme` **crea** en la misma operación
    que lo siembra; `methods` lo puebla la extracción de `ingest-star`, que no crea conceptos.
    Bloquear acá le pediría a `ingest-star` cerrar algo que no está en su cadena.
    """
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2020Metodo.md").write_text(
        "---\nbibcode: 2020Metodo\nstars: [Estrella Test]\nmethods: [gp_qp, sin_nota_alguna]\n"
        "year: 2020\ntags: [paper]\n---\n# T\n", encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "gp_qp.md").write_text(
        "---\nname: gp_qp\ntags: [concept]\n---\n# GP QP\n", encoding="utf-8")
    cats = {c.clave: c for c in lint.collect().categorias}
    colgados = {m for m, _ in cats["dangling_methods"].items}
    assert colgados == {"sin_nota_alguna"}, colgados
    assert cats["dangling_methods"].severidad == lint.SEV_BACKLOG, \
        "bloquear acá le pide a ingest-star cerrar algo que no está en su cadena"


def _ficha_con_inventario(toy_vault, filas: str, n_papers: int = 2):
    """Ficha que cita `n_papers` papers YA extraídos, con el inventario en el estado que se pase."""
    bibs = [f"2020ext{i}...1..1E" for i in range(n_papers)]
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    for b in bibs:
        (cfg.PAPERS / f"{b}.md").write_text(
            f"---\nbibcode: {b}\nstars: [Estrella Test]\nmethods: [gp]\nrole: [aplicacion]\n"
            f"year: 2020\ntags: [paper]\nno_sintetizado: [{{sujeto: X, motivo: poda}}]\n---\n# T\n", encoding="utf-8")
    citas = " ".join(f"[[{b}]]" for b in bibs)
    mk_note(toy_vault.STARS, "con_inv", {"tags": ["star"]},
            f"# con_inv\n\n## Resumen\nAlgo {citas}.\n\n## Inventario por eje\n{filas}\n")


PLANTILLA = "| Eje | Paper | Dice |\n|---|---|---|\n|  |  |  |"
LLENO = "| Eje | Paper | Dice |\n|---|---|---|\n| P_rot | [[2020ext0...1..1E]] | 47 d |"


def test_inventario_en_plantilla_con_dos_extraidos_es_backlog(toy_vault, capsys):
    """#101: la red que le faltaba al paso 3b. `CLAUDE.md` lo llama el paso con más apalancamiento y
    el que más fácil se saltea «porque su producto no se nota si falta», y su única red medía si el
    paper LLEGÓ (#75), no si el contraste OCURRIÓ."""
    _ficha_con_inventario(toy_vault, PLANTILLA)
    cats = {c.clave: c for c in lint.collect().categorias}
    assert [h[0] for h in cats["contrast_missing"].items] == ["con_inv"]
    assert cats["contrast_missing"].severidad == lint.SEV_BACKLOG


def test_inventario_lleno_no_dispara(toy_vault, capsys):
    """El lado positivo: una fila real apaga el hallazgo."""
    _ficha_con_inventario(toy_vault, LLENO)
    cats = {c.clave: c for c in lint.collect().categorias}
    assert cats["contrast_missing"].items == ()


def test_sin_seccion_es_la_escotilla_declarada_no_un_hallazgo(toy_vault, capsys):
    """La plantilla dice: «si no hay ningún eje en disputa, borrar la sección y decirlo en el log».
    Ausencia = declarado; presente-y-vacío = saltado. Sin esa asimetría el detector castigaría
    justo a quien siguió la instrucción."""
    _ficha_con_inventario(toy_vault, PLANTILLA)
    p = toy_vault.STARS / "con_inv.md"
    p.write_text(p.read_text(encoding="utf-8").split("## Inventario por eje")[0], encoding="utf-8")
    cats = {c.clave: c for c in lint.collect().categorias}
    assert cats["contrast_missing"].items == ()


def test_con_un_solo_paper_extraido_no_dispara(toy_vault, capsys):
    """Con un solo paper no hay contra qué contrastar: pedir el inventario sería ruido fijo, y un
    hallazgo que aparece siempre se deja de mirar."""
    _ficha_con_inventario(toy_vault, PLANTILLA, n_papers=1)
    cats = {c.clave: c for c in lint.collect().categorias}
    assert cats["contrast_missing"].items == ()


def test_lente_no_evaluable_nombra_el_motivo_correcto(tmp_path, monkeypatch, capsys):
    """#106: el mensaje decía SIEMPRE «la nota no guarda `doctype`». Sobre un cambio de umbral eso
    es la explicación de otro caso — el reporte atribuye mal, que es peor que no decir nada."""
    import lib_config as c
    assert c.lens_textual_changed(["fundacional_min_citas 2000 → 30"]) is False
    assert c.lens_textual_changed(["noise_doctypes ['a'] → ['b']"]) is False


# ── fulltext sin nota: extracción pagada que no alcanza ninguna síntesis (#108) ──
def test_fulltext_sin_nota_es_backlog(toy_vault, capsys):
    """Medido: al angostar la `query` de un tema, sus registros salen de `ads.json`, `make_notes`
    deja de escribirles nota y el `.txt` queda en disco — 10 de 30 en una bóveda real. Nadie lo
    miraba: es el hermano simétrico de la «cita no verificable» (bibcode citado SIN .txt)."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "q"}})
    d = cfg.FULLTEXT / "ica"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2012ApJ...747...12W.txt").write_text("texto", encoding="utf-8")
    lint.main([])
    out = capsys.readouterr().out
    assert "2012ApJ...747...12W.txt" in out
    assert "sin su nota" in out
    assert "python scripts/make_notes.py ica --theme" in out   # el arreglo, nombrado


def test_el_remedio_del_artefacto_colgado_CORRE_en_el_slug_que_nombra(toy_vault, capsys):
    """#338 — `_dir` sale de `raw/fulltext/`, o sea que puede ser una ESTRELLA, y el remedio traía
    `--theme` hardcodeado: la imagen especular de #334, que lo omitía sobre un tema. Sobre una
    estrella `make_notes` REHÚSA ese comando. El flag lo decide `cfg.make_notes_cmd` (INV-141), una
    sola vez — escribirlo a mano en cada sitio es el molde de #215/#324."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "q"}})
    for slug in ("ica", "test_star"):
        d = cfg.FULLTEXT / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / f"2012col{slug[:3]}..1..1C.txt").write_text("texto", encoding="utf-8")
    _rc, rep = run_lint_reporte(capsys)
    assert "`python scripts/make_notes.py ica --theme`" in rep, rep
    assert "`python scripts/make_notes.py test_star`" in rep, rep
    # ⛔ la estrella no se lleva el flag por arrastre: el remedio de un sujeto no puede nombrar la
    # config del otro.
    assert "make_notes.py test_star --theme" not in rep, rep


def test_el_gemelo_PDF_del_artefacto_colgado_emite_COMANDO(toy_vault, capsys):
    """#338 — el hermano de #230 decía «re-corré `make_notes.py` sobre `<slug>`»: prosa, no un
    comando que se pueda pegar, y la TERCERA forma de la misma regla en el mismo archivo. Desde #205
    es además el artefacto que más pesa (el PDF es la fuente de lectura, el `.txt` el índice)."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "q"}})
    d = cfg.PDFS / "ica"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2012ApJ...747...12W.pdf").write_bytes(b"%PDF-1.4")
    _rc, rep = run_lint_reporte(capsys)
    assert "`python scripts/make_notes.py ica --theme`" in rep, rep


# ── D-10 · la tabla estampada desactualizada, en los DOS tipos de sujeto (#338) ──
def _sujeto_con_rollup_vacio(toy_vault, encabezado_tema):
    """Un paper que reclama la estrella Y el tema, con las dos tablas estampadas VACÍAS.

    Es el repro de #338: `papers_universe` devuelve el paper para los dos sujetos y hasta 1.145.0
    sólo alguien lo comparaba del lado de la estrella."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "q"}})
    mk_note(cfg.PAPERS, "2020ambo...1..1A",
            {"bibcode": "2020ambo...1..1A", "tags": ["paper"], "stars": ["Estrella Test"],
             "thesis_links": ["ica"]}, "# p\n")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            "# Estrella Test\n\n## Papers (0 · 0 sintetizados en esta ficha)\n\n"
            "_(ninguna nota de paper declara este sujeto todavía.)_\n")
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["methods"], "name": "ICA"},
            f"# ICA\n\n{encabezado_tema} (0 · 0 sintetizados en este concepto)\n\n"
            "_(ninguna nota de paper declara este tema todavía.)_\n")
    link_from_log(toy_vault, "test_star", "ica", "2020ambo...1..1A")


def test_la_tabla_desactualizada_de_un_CONCEPTO_se_reporta(toy_vault, capsys):
    """#338 — #300 llevó las dos garantías de D-10 al estampador de conceptos y el detector se quedó
    en `stars/`: la promesa «el lint reporta la tabla desactualizada» valía para la mitad del vault
    (medido: 2 de 3 sujetos de una bóveda real son temas). Con el mismo paper reclamando los dos
    sujetos, se reportaba 1 de 2 — el roll-up subdeclarando su universo en silencio, que es
    exactamente lo que D-10 existe para evitar."""
    _sujeto_con_rollup_vacio(toy_vault, mn.CONCEPT_ROLLUP_HEADER)
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Lista de papers desactualizada")
    assert "test_star" in seccion, seccion
    assert "ica" in seccion and "2020ambo...1..1A" in seccion, seccion
    assert "`python scripts/make_notes.py ica --theme`" in seccion, seccion


def test_el_concepto_con_encabezado_estilo_ficha_tambien_se_compara(toy_vault, capsys):
    """#338, la otra mitad: una nota de concepto puede llevar `## Papers` en vez del roll-up de tema
    —los dos estampadores conviven desde #196— y ahí el universo es `papers_universe(slug, 'theme')`.
    ⚠ El corte es `cfg.section_span`: `## Papers` es PREFIJO de `## Papers que tocan este tema
    (auto)` y un `split("\\n## Papers")` se lleva el roll-up del tema como si fuera esta tabla
    (#176)."""
    _sujeto_con_rollup_vacio(toy_vault, mn.PAPERS_HEADER)
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Lista de papers desactualizada")
    assert "- ica → " in seccion and "2020ambo...1..1A" in seccion, seccion


def test_el_concepto_sin_ninguno_de_los_dos_encabezados(toy_vault, capsys):
    """#338 — la nota que no trae NINGUNO de los dos no puede recibir la cirugía nunca, y eso hasta
    hoy sólo lo decía un `print` de `make_notes` al pasar. Exigirle los DOS sería el error opuesto:
    la nota que eligió uno recibiría un hueco inventado por el otro."""
    _sujeto_con_rollup_vacio(toy_vault, mn.CONCEPT_ROLLUP_HEADER)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [methods]\nname: ICA\n---\n# ICA\n\nsin roll-up.\n", encoding="utf-8")
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Lista de papers desactualizada")
    assert "no trae `## Papers` ni" in seccion, seccion
    assert seccion.count("ica →") == 1, ("un solo hallazgo: exigir los dos encabezados inventaría "
                                         "un hueco en la nota que eligió el otro\n" + seccion)


def test_fulltext_con_nota_no_es_hallazgo(toy_vault, capsys):
    d = cfg.FULLTEXT / "ica"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2012ApJ...747...12W.txt").write_text("texto", encoding="utf-8")
    (cfg.PAPERS / "2012ApJ...747...12W.md").write_text(
        "---\nbibcode: 2012ApJ...747...12W\ntags: [paper]\nthesis_links: [ica]\n---\n# T\n",
        encoding="utf-8")
    lint.main([])
    assert "sin su nota" not in capsys.readouterr().out


# ── `sources:` sin procedencia: el último cuadrante de curación sin registro (#111) ──
def test_source_sin_via_ni_motivo_bloquea(toy_vault, capsys):
    """Los otros tres cuadrantes ya registran quién y por qué (extra_core D-58, drop #51,
    drop-source #81). En off-ADS **todo** entra por decisión de alguien, así que sin el campo la
    pregunta «¿lo pediste vos, lo propuso el descubrimiento, o salió de un reporte?» no tiene
    respuesta — medido: los 40 papers que la bóveda anterior tenía entraron los 40 a mano y no hay
    forma de saber cuáles pidió el usuario."""
    (cfg.CONFIG / "themes.yaml").write_text(
        "ica:\n  title: T\n  area: methods\n  concept: ica\n  source: local-pdfs\n"
        "  sources:\n    - key: 1994Comon\n      pdf: x.pdf\n", encoding="utf-8")
    rc = lint.main([])
    out = capsys.readouterr().out
    assert rc == 1
    assert "ica/1994Comon" in out and "sin `via`" in out
    assert "--accept-source" in out                    # el arreglo, nombrado


def test_source_con_via_fuera_del_vocabulario_bloquea(toy_vault, capsys):
    (cfg.CONFIG / "themes.yaml").write_text(
        "ica:\n  title: T\n  area: methods\n  concept: ica\n  source: local-pdfs\n"
        "  sources:\n    - key: 1994Comon\n      pdf: x.pdf\n      via: inventado\n"
        "      motivo: porque si\n", encoding="utf-8")
    assert lint.main([]) == 1
    assert "fuera del vocabulario cerrado" in capsys.readouterr().out


def test_source_completa_no_bloquea(toy_vault, capsys):
    (cfg.CONFIG / "themes.yaml").write_text(
        "ica:\n  title: T\n  area: methods\n  concept: ica\n  source: local-pdfs\n"
        "  sources:\n    - key: 1994Comon\n      pdf: x.pdf\n      via: usuario\n"
        "      motivo: canon del metodo\n", encoding="utf-8")
    lint.main([])
    assert "sin `via`" not in capsys.readouterr().out


def test_log_sin_entrada_se_reporta(toy_vault, capsys):
    """#118: lo que escribe un SCRIPT se registra solo (`cadena` del registro); lo que escribe el
    LLM depende de que se acuerde. Es el único paso salteable sin red. Medido sobre un tema real:
    22 pasos de cadena registrados, 0 entradas en el log.

    INV-131: es el paso salteable que escribe el LLM, y hasta #159 el contrato no nombraba
    esta población (INV-91 cubre la traza estructurada del registro, que es otra).  @inv INV-131"""
    import yaml
    reg = toy_vault.VAULT / "config" / "registro"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "elslug.yaml").write_text(
        yaml.safe_dump({"slug": "elslug", "cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    toy_vault.LOG.write_text("# log\n\n## 2026-01-01 — otra cosa\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## 📓 Operación sin entrada")]
    assert linea, rep
    assert int(linea[0].rsplit("(", 1)[1].rstrip(")")) == 1, linea[0]


def test_log_con_su_entrada_no_se_reporta(toy_vault, capsys):
    """El caso normal tiene que ser silencioso, o la categoría se vuelve ruido que nadie mira."""
    import yaml
    reg = toy_vault.VAULT / "config" / "registro"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "elslug.yaml").write_text(
        yaml.safe_dump({"slug": "elslug", "cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    toy_vault.LOG.write_text("# log\n\n## 2026-03-01 — ingest-theme: elslug\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## 📓 Operación sin entrada")]
    assert linea, rep
    assert int(linea[0].rsplit("(", 1)[1].rstrip(")")) == 0, linea[0]


def test_los_dos_umbrales_bloqueantes_estan_nombrados(toy_vault, capsys):
    """AUD-198 — los dos números que deciden categorías BLOQUEANTES eran literales sueltos adentro
    de un `if`. No cambian de valor: lo que cambia es que ahora se pueden citar, testear y
    discutir. Un número mágico dentro de una guarda es una decisión que nadie firmó."""
    assert lint.ESPEJO_TOL_REL == 1e-6 and lint.MASA_FACTOR_SOSPECHA == 3.0
    assert lint.same_value(34.0, 34) and not lint.same_value(34.0, 35)

    # y el factor de masa es el que decide: 2× no reporta, 4× sí
    cfg.GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    base = {"slug": "test_star", "host": {"mass_msun": 1.0},
            "planets": [{"letter": "b", "P_days": 20.0, "K_ms": 2.5, "e": 0.0,
                         "status": "confirmed"}]}
    implicita = lint.msini_earth(2.5, 20.0, 0.0, 1.0)
    for factor, esperado in ((2.0, False), (4.0, True)):
        base["planets"][0]["mass_earth"] = implicita * factor
        (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(base), encoding="utf-8")
        _rc, rep = run_lint_reporte(capsys)
        assert ("m·sini implícita" in _seccion(rep, "masa inconsistente")) is esperado, factor


def test_barrido_truncado_se_reporta(toy_vault, capsys):
    """AUD-181 / INV-118 — un barrido TRUNCADO se leía igual que uno completo: «la red se tendió y
    esto es todo lo que hay», sobre una cola que nadie miró.

    Es la SEGUNDA red del sujeto —el punto ciego de la query directa: surveys que tabulan la
    estrella sin nombrarla en el abstract—, así que su cola importa tanto como la de la primera."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.save_barrido("test_star", {"fecha": "2026-08-28", "rows": 200, "n_found": 1800,
                                   "truncated": True, "n_hits": 200})
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Barrido full-text")
    assert "TRUNCADO" in sec and "1800" in sec, sec


# ── INV-40 · el reporte declara sobre qué población corrió cada chequeo ──────

SIN_POBLACION = {
    # Su población no son notas de la bóveda sino los CHEQUEOS que dependen del entorno (git,
    # config legible). Un denominador de notas acá sería un mapa que atribuye mal.
    "not_evaluated",
    # Diez sitios con poblaciones distintas (papers core, planetas del frontmatter, fuentes largas,
    # fichas sin ground-truth…). Un solo denominador mezclaría diez cosas, que es peor que no darlo.
    "incomplete",
}


def test_el_schema_por_tipo_de_nota_se_chequea(toy_vault, capsys):
    """INV-63 — hasta 1.74.0 el schema vivía en la prosa de `CLAUDE.md` y se chequeaba campo por
    campo, ad-hoc: no había forma de preguntar «¿esta nota cumple el schema de su tipo?».

    Se exige la CLAVE, no el valor: un `null` es el caso normal y a propósito (el espejo #70 deja en
    `null` lo que la autoridad no trae, y rellenarlo con literatura está prohibido). Backlog, no
    bloqueante: el corpus viejo tiene notas anteriores al campo.  @inv INV-63"""
    mk_note(toy_vault.PAPERS, "2020minA...1..1A", {"tags": ["paper"], "bibcode": "2020minA...1..1A"})
    link_from_log(toy_vault, "2020minA...1..1A")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "schema de su tipo")
    assert "2020minA...1..1A" in sec and "`role`" in sec, sec
    assert rc == 0, "es backlog: no frena"

    # una clave presente y en `null` CUMPLE: es el estado que el contrato manda para lo que la
    # autoridad no trae, y exigir valor sería lo contrario de #70
    assert cfg.missing_schema_fields("paper", {k: None for k in cfg.SCHEMA_NOTA["paper"]}) == []
    assert "slug" in cfg.missing_schema_fields("star", {"name": "X"})
    assert cfg.missing_schema_fields("desconocido", {}) == [], "sin schema no se inventa uno"


def test_cada_categoria_declara_su_poblacion(toy_vault, capsys):
    """INV-40 — «cada chequeo se aplica a TODA la población que declara cubrir» no se podía
    verificar desde la salida: un `(0)` no dice si el chequeo miró 412 notas o ninguna.

    Las dos excepciones están **nombradas** y sólo pueden bajar: lo que no se puede declarar
    honestamente se dice `⚠ población no declarada`, que es el estado correcto — un denominador
    equivocado es peor que ninguno.  @inv INV-40"""
    res = lint.collect()
    sin = {c.clave for c in res.categorias if not c.poblacion}
    assert sin == SIN_POBLACION, f"cambió el conjunto sin población declarada: {sorted(sin)}"
    # y toda población declarada existe de verdad: una clave inventada dejaría la línea muda
    for c in res.categorias:
        if c.poblacion:
            assert c.poblacion in res.poblaciones, f"{c.clave} declara `{c.poblacion}`, que no existe"

    _rc, rep = run_lint_reporte(capsys)
    encabezados = [l for l in rep.split("\n") if l.startswith("## ")]
    denominadores = [l for l in rep.split("\n") if l.startswith(("> sobre ", "> ⚠ población"))]
    assert len(encabezados) == len(denominadores), "hay categorías sin su línea de población"
    assert any(l.startswith("> sobre ") and "notas de `vault/wiki/`" in l
               for l in rep.split("\n")), "ninguna categoría declaró la población de notas"


def test_dos_fuentes_con_la_misma_clave_sintetica_se_reportan(toy_vault, capsys):
    """INV-27 — la clave sintética (`AAAA+Autor`) la elige una persona, y dos trabajos del mismo
    autor y año la comparten sin esfuerzo.

    Toda la cadena resuelve el choque por «el archivo ya existe, no lo piso», así que la segunda
    fuente se queda con el `.txt` y la nota de la PRIMERA: la cita apunta a un documento que nadie
    abrió. `fetch_web` ya lo frena al capturar, pero eso sólo ve lo que llegó a bajarse y sólo dentro
    de un slug — acá se ve la colisión **declarada**, entre temas distintos y antes de gastar red.
    @inv INV-27"""
    write_yaml(cfg.THEMES_YAML, {
        "gp": {"concept": "gp", "area": "methods", "source": "web",
               "sources": [{"key": "2006Rasmussen", "url": "https://a.org/uno",
                            "via": "usuario", "motivo": "canon"}]},
        "ica": {"concept": "ica", "area": "methods", "source": "web",
                "sources": [{"key": "2006Rasmussen", "url": "https://b.org/OTRO",
                             "via": "usuario", "motivo": "otro trabajo del mismo autor y año"}]},
    })
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0
    sec = _seccion(rep, "sources")
    assert "2006Rasmussen" in sec and "2 fuentes distintas" in sec, sec

    # la MISMA fuente declarada en dos temas (mismo puntero) NO es colisión: es un paper compartido
    write_yaml(cfg.THEMES_YAML, {
        "gp": {"concept": "gp", "area": "methods", "source": "web",
               "sources": [{"key": "2006Rasmussen", "url": "https://a.org/uno",
                            "via": "usuario", "motivo": "canon"}]},
        "ica": {"concept": "ica", "area": "methods", "source": "web",
                "sources": [{"key": "2006Rasmussen", "url": "https://a.org/uno",
                             "via": "usuario", "motivo": "también toca ICA"}]},
    })
    _rc2, rep2 = run_lint_reporte(capsys)
    assert "fuentes distintas" not in _seccion(rep2, "sources")


def test_sources_con_forma_invalida_no_da_cero(toy_vault, capsys):
    """AUD-179 / INV-129 — `as_list` devuelve `[]` para un escalar Y para un mapa, así que un
    `sources:` con forma inválida daba **cero hallazgos**: el bucle no entraba y el tema salía
    limpio.

    Es el mismo modo de falla que `normalize_lists` cierra en el frontmatter, acá en la config — y
    en el cuadrante donde TODO entra por decisión de alguien."""
    write_yaml(cfg.THEMES_YAML, {
        "escalar": {"concept": "gp", "area": "methods", "source": "web", "sources": "2006R"},
        "mapa": {"concept": "ica", "area": "methods", "source": "web",
                 "sources": {"key": "2006R"}},
        "item_raro": {"concept": "crx", "area": "methods", "source": "web",
                      "sources": ["2006R"]},
    })
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "sources")
    assert "no es una lista (es str)" in sec and "no es una lista (es dict)" in sec, sec
    assert "que no es un mapa" in sec, sec


def test_cita_sin_txt_en_una_nota_de_PAPER_se_reporta(toy_vault, capsys):
    """AUD-176 / INV-3 — `papers/` faltaba en la población, y la prosa de una nota de paper cita
    otros bibcodes: la atribución de **segunda mano** (#103) es exactamente eso.

    Sin el `.txt` de la fuente citada esa afirmación no es chequeable, y no producía NINGÚN
    hallazgo — el tercer estado silencioso que INV-3 prohíbe, en la nota donde vive la extracción."""
    mk_note(toy_vault.PAPERS, "2020citA...1..1A",
            {"tags": ["paper"], "bibcode": "2020citA...1..1A"},
            "## Vista — Estrella Test\n\nSegunda mano: el valor es de [[1997fueB...1..1B]].\n")
    mk_note(toy_vault.PAPERS, "1997fueB...1..1B", {"tags": ["paper"], "bibcode": "1997fueB...1..1B"})
    link_from_log(toy_vault, "2020citA...1..1A", "1997fueB...1..1B")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Citas no verificables")
    assert "1997fueB...1..1B" in sec, sec


def test_vistas_en_cuerpo_no_inventa_incoherencias(toy_vault, capsys):
    """AUD-178 / INV-134 — dos recortes que faltaban, y los dos daban hallazgos BLOQUEANTES sobre
    una nota bien leída: el peor tipo de falso positivo, porque obliga a «arreglar» trabajo correcto.

    (a) Un encabezado dentro de un ```code fence``` es un EJEMPLO (la doc del repo está llena), y
    (b) el sufijo `(2026-08-27)` es la forma que el framework documenta para el encabezado de la
    vista, así que sin recortarlo `X (2026-08-27)` no matchea `X` y la nota dispara LAS DOS
    incoherencias a la vez."""
    cuerpo = ("## Vista — Estrella Test (2026-08-27)\n\nprosa de la vista.\n\n"
              "Un ejemplo de la doc:\n\n```\n## Vista — Ejemplo\n```\n")
    mk_note(toy_vault.PAPERS, "2020visA...1..1A",
            {"tags": ["paper"], "bibcode": "2020visA...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-27",
                         "txt": "test_star", "fuente": "pdf"}]}, cuerpo)
    link_from_log(toy_vault, "2020visA...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "vistas[]")
    assert "2020visA" not in sec, sec


def test_log_con_el_NOMBRE_del_sujeto_tampoco_se_reporta(toy_vault, capsys):
    """AUD-177 / INV-131 — se exigía el SLUG en el encabezado y la convención documentada usa el
    título de la operación, que es el **nombre**: «## 2026-03-01 — ingest: Estrella Test».

    El detector reportaba entonces backlog permanente sobre bitácora correcta, y un falso positivo
    así erosiona la categoría entera: la primera vez que alguien la ve mentir, deja de mirarla."""
    import yaml
    reg = toy_vault.VAULT / "config" / "registro"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "test_star.yaml").write_text(
        yaml.safe_dump({"slug": "test_star",
                        "cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    for entrada in ("## 2026-03-01 — ingest-star: Estrella Test",   # el nombre canónico
                    "## 2026-03-01 — ingest-star: HD 12345",        # un alias declarado
                    "## 2026-03-01 — ingest-star: test_star"):      # el slug (lo que ya andaba)
        toy_vault.LOG.write_text(f"# log\n\n{entrada}\n", encoding="utf-8")
        _, rep = run_lint_reporte(capsys)
        linea = [l for l in rep.splitlines() if l.startswith("## 📓 Operación sin entrada")]
        assert int(linea[0].rsplit("(", 1)[1].rstrip(")")) == 0, (entrada, linea[0])


# ── #121 · `--cierre <slug>`: el gate de cierre se acota al sujeto que la operación tocó ─────────
# El razonamiento de R-1 —«un par sin verificar significa que NO TERMINASTE»— es correcto y estaba
# aplicado al alcance equivocado: la bóveda entera. Medido al cerrar un tema real, el único
# bloqueante era la deuda de OTRA estrella (147 citas sin bloque), así que el gate arrancaba en rojo
# y seguía en rojo sin importar lo que la operación hiciera. Un gate que hay que auditar a mano,
# categoría por categoría, para saber si el rojo es tuyo, dejó de ser un gate.

def _dos_sujetos(toy_vault):
    """Dos sujetos con deuda de cierre INDEPENDIENTE: una estrella y un tema.

    La estrella `test_star` y el tema `gp` tienen cada uno una nota con citas y sin bloque de
    `verify-citations` (la categoría `unverified`, severidad de cierre)."""
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "Procesos gaussianos", "area": "methods",
                                        "concept": "procesos-gaussianos"}})
    for slug, bib in (("test_star", "2020ajeC...1..1A"), ("gp", "2021propC...1..1B")):
        d = toy_vault.FULLTEXT / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{bib}.txt").write_text("texto legible del paper " * 20, encoding="utf-8")
    mk_note(toy_vault.PAPERS, "2020ajeC...1..1A", {"tags": ["paper"], "stars": ["Estrella Test"]}, "")
    mk_note(toy_vault.PAPERS, "2021propC...1..1B", {"tags": ["paper"], "methods": ["gp"]}, "")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "slug": "test_star"},
            "Afirmación de la estrella [[2020ajeC...1..1A]].\n")
    mk_note(toy_vault.CONCEPTS / "methods", "procesos-gaussianos", {"tags": ["methods"]},
            "Afirmación del tema [[2021propC...1..1B]].\n")
    link_from_log(toy_vault, "test_star", "procesos-gaussianos",
                    "2020ajeC...1..1A", "2021propC...1..1B")


def test_el_cierre_acotado_no_cuenta_la_deuda_del_otro_sujeto(toy_vault):
    """El caso medido: cerrar un tema no se frena por lo que le falta a una estrella ajena.

    Y el simétrico, que es lo que impide que el flag sea una escotilla: la deuda PROPIA del sujeto
    sigue contando. Acotar el alcance no es apagar el gate.  @inv INV-105"""
    _dos_sujetos(toy_vault)
    def deuda(res):
        return {a for a, _ in res.en_alcance(res.por_clave("unverified"))}

    assert deuda(lint.collect(cierre=True)) == {"test_star", "procesos-gaussianos"}, \
        "sin alcance, las dos deudas frenan"
    assert deuda(lint.collect(cierre=True, slug="gp")) == {"procesos-gaussianos"}, "sólo la propia"
    assert deuda(lint.collect(cierre=True, slug="test_star")) == {"test_star"}, "y el simétrico"
    # la categoría se sigue reportando ENTERA: lo que cambia es qué cuenta para el exit
    assert len(lint.collect(cierre=True, slug="gp").por_clave("unverified")) == 2


def test_el_alcance_no_debilita_a_los_bloqueantes(toy_vault):
    """⛔ El alcance acota SÓLO la severidad de cierre. Un bloqueante ajeno sigue frenando.

    Si no, `--cierre <slug>` sería un gate MÁS DÉBIL que un `lint` pelado —que hoy sale 1 con
    cualquier bloqueante, venga de donde venga— y el paso de cierre de una operación pasaría a
    garantizar menos que la pasada de higiene. Es la inversión exacta de para qué existe el flag.

    @inv INV-105"""
    _dos_sujetos(toy_vault)
    mk_note(toy_vault.CONCEPTS / "methods", "otro-tema", {"tags": ["methods"]},
            "Link a una página que no existe: [[pagina-fantasma]].\n")
    link_from_log(toy_vault, "test_star", "procesos-gaussianos", "otro-tema",
                    "2020ajeC...1..1A", "2021propC...1..1B")
    gp = lint.collect(cierre=True, slug="gp")
    rotos = gp.por_clave("broken")
    assert len(rotos) == 1 and gp.en_alcance(rotos) == rotos.items, \
        "un bloqueante NO se acota por slug"
    assert "broken" in {c.clave for c in gp.bloquean()}, "el wikilink roto ajeno frena igual"


def test_el_alcance_junta_las_tres_poblaciones(toy_vault):
    """El alcance de un tema son su nota Y sus papers, por las tres vías que existen.

    (a) la nota se llama por `concept`, que NO es el slug; (b) el paper cuyo `.txt` vive bajo el
    slug; (c) el paper RETRO-LINKEADO, cuyo artefacto vive bajo otro slug y que sólo se alcanza por
    el frontmatter — y por `methods`, no sólo por `thesis_links` (D-24: las dos llaves viven en
    papers distintos y quedarse con una pierde la mitad)."""
    _dos_sujetos(toy_vault)
    mk_note(toy_vault.PAPERS, "2019retroC...1..1C",
            {"tags": ["paper"], "stars": ["Estrella Test"], "thesis_links": ["gp"]}, "")
    alcance = entity.notas_del_slug("gp")
    assert "procesos-gaussianos" in alcance, "(a) la nota del tema se llama por `concept`"
    assert "2021propC...1..1B" in alcance, "(b) el paper con artefacto bajo el slug"
    assert "2019retroC...1..1C" in alcance, "(c) el retro-linkeado, sólo visible por frontmatter"
    assert "2020ajeC...1..1A" not in alcance, "el paper del otro sujeto no entra"


def test_un_slug_inexistente_no_da_un_verde_inventado(toy_vault, capsys):
    """Acotar a una entidad que no existe daría 0 hallazgos EN ALCANCE, o sea exit 0 sobre una
    bóveda con deuda: el falso limpio que este lint existe para no producir. Se rehúsa.  @inv INV-105"""
    _dos_sujetos(toy_vault)
    with pytest.raises(ValueError, match="entidad desconocida"):
        lint.collect(cierre=True, slug="no-existe")
    assert lint.main(["--cierre", "no-existe"]) == 2


def test_el_resultado_se_etiqueta_con_el_slug_pedido(toy_vault):
    """El alcance se captura ANTES del barrido: `collect` rebindea `slug` como variable de loop en
    cuatro lugares, así que leerlo al final etiquetaba el resultado con el último slug que tocó el
    barrido — un alcance inventado, y encima plausible. Medido: `collect(slug=None)` volvía
    diciendo `slug='tau_ceti'`."""
    _dos_sujetos(toy_vault)
    write_gt(toy_vault, [gt_planet()])          # puebla los loops que usan `slug` adentro de collect
    assert lint.collect(cierre=True).slug is None
    assert lint.collect(cierre=True, slug="gp").slug == "gp"


def test_el_reporte_acotado_no_esconde_la_deuda_ajena(toy_vault):
    """El modo de falla obvio de la idea: que acotar el exit acote también el REPORTE, y la deuda
    de al lado se vuelva invisible. El ítem ajeno se sigue listando, marcado."""
    _dos_sujetos(toy_vault)
    txt = lint.render(lint.collect(cierre=True, slug="gp"))
    assert "test_star" in txt, "la deuda ajena se sigue listando entera"
    assert "ajeno a `gp`" in txt, "y marcada como que no frena"
    assert "Alcance del exit: `gp`" in txt


# ── #117 · la FILA declara contra qué archivo se verificó; el lint no lo infiere ─────────────────

def test_ocr_verificado_contra_el_PDF_no_vence_al_re_extraer_el_txt(toy_vault, capsys):
    """El caso medido, y el que la regla de #113 no cubría.

    Una fuente `fulltext_source: ocr` **también** se verifica a veces contra el PDF —el OCR del
    editor destruye los símbolos— y eso pasó con 3 de las 5 fuentes marcadas de un tema real. La
    regla vieja miraba `symbols_lost` en el frontmatter, así que para estas hasheaba el `.txt`:
    **17 pares volvieron «vencidos por fuente»** sin que nadie tocara nada. Acá la fuente NO está
    marcada `symbols_lost` y la fila dice `pdf:`; re-extraer el `.txt` no la mueve.

    @inv INV-107"""
    ft = _con_ancla(toy_vault, CUERPO)
    (toy_vault.PDFS / "slug").mkdir(parents=True, exist_ok=True)
    pdf = toy_vault.PDFS / "slug" / "2020citC...1..1C.pdf"
    pdf.write_bytes(b"%PDF-1.4\n el escaneo del editor \xff\n")
    _editar_tabla(toy_vault, f"txt:{lb.source_hash(ft)}", f"pdf:{lb.bytes_hash(pdf)}")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0, "nace verificada contra el PDF que declara"

    ft.write_text("otro texto re-extraido\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0, "el `.txt` no es su fuente: re-extraerlo no la vence"

    pdf.write_bytes(b"%PDF-1.4\n otro escaneo \xfe\n")
    _, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1, "y el archivo que SÍ declaró, sí la vence"


def test_fila_sin_declarar_archivo_no_se_adivina(toy_vault, capsys):
    """Una celda `Hash fuente` sin prefijo es la plantilla anterior a 1.54.0: **no consta** contra
    qué archivo se verificó. Inferirlo del frontmatter es exactamente lo que fabricaba pares
    vencidos, así que se declara no evaluable y se migra — no se adivina ni se da por limpio
    (D-43).  @inv INV-107"""
    _con_ancla(toy_vault, CUERPO, kind=None)
    rc, rep = run_lint_reporte(capsys)
    assert "no declara contra qué archivo" in rep
    assert "re-verificar el par con `verify-citations`" in rep, "el hallazgo trae su salida"
    assert _n_vencidos(rep) == 0, "no se cuenta DOS veces: o es sin declarar, o es vencido"
    assert rc == 1, "bloqueante: un bloque que nadie puede evaluar no es un bloque limpio"


def test_fila_que_declara_un_archivo_ausente_no_da_limpio(toy_vault, capsys):
    """Dice haberse verificado contra el PDF y el PDF no está: el hash no se puede comparar. Es
    «no evaluado», que no es «al día».  @inv INV-107"""
    ft = _con_ancla(toy_vault, CUERPO)
    _editar_tabla(toy_vault, f"txt:{lb.source_hash(ft)}", "pdf:aaaaaaaaaa")
    rc, rep = run_lint_reporte(capsys)
    assert "ese archivo no está en la bóveda" in rep
    assert rc == 1


def test_pending_sin_motivo_se_reporta_pero_no_bloquea(toy_vault, capsys):
    """#80: la categoría sola no dice si alguien está consiguiendo la fuente o si nadie la miró
    nunca. El motivo no se puede **inventar** —a diferencia del archivo de #117, que se deduce del
    hash—, así que esto es backlog: nombra la nota para que alguien lo escriba.  @inv INV-108"""
    mk_note(toy_vault.PAPERS, "2001Libro",
            {"tags": ["paper"], "thesis_links": ["ica"], "pending_source": "adquisicion",
             "doi": "10.1/x"}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "ica", {"tags": ["methods"]}, "Tema.\n")
    link_from_log(toy_vault, "ica", "2001Libro")
    rc, rep = run_lint_reporte(capsys)
    assert "sin `pending_motivo`" in rep
    assert rc == 0, "backlog: una fuente sin conseguir no invalida ninguna afirmación"


def test_pending_fuera_del_vocabulario_se_nombra(toy_vault, capsys):
    """Un `pending` que nadie valida deja al consumidor leyendo un valor que no significa nada —
    la familia de `role` y de `via`. En la config aborta; acá, sobre una nota ya escrita, se
    nombra.  @inv INV-108"""
    mk_note(toy_vault.PAPERS, "2001Typo",
            {"tags": ["paper"], "thesis_links": ["ica"], "pending_source": "paywal",
             "pending_motivo": "x", "doi": "10.1/x"}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "ica", {"tags": ["methods"]}, "Tema.\n")
    link_from_log(toy_vault, "ica", "2001Typo")
    _, rep = run_lint_reporte(capsys)
    assert "fuera del vocabulario" in rep


def test_documento_largo_sin_alcance_se_reporta(toy_vault, capsys):
    """#80: si la unidad de cita no es la línea, la fuente es un documento largo y casi nunca entró
    entera. Sin `alcance`, el chequeo de completitud de `verify-citations` no puede distinguir un
    recorte deliberado de una omisión.  @inv INV-109"""
    mk_note(toy_vault.PAPERS, "2001Libro",
            {"tags": ["paper"], "thesis_links": ["ica"], "unidad_cita": "pagina"}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "ica", {"tags": ["methods"]}, "Tema.\n")
    link_from_log(toy_vault, "ica", "2001Libro")
    rc, rep = run_lint_reporte(capsys)
    assert "sin `alcance`" in rep and rc == 0, "backlog: no invalida lo que la nota afirma"


def test_unidad_de_cita_invalida_bloquea(toy_vault, capsys):
    """Vocabulario cerrado, misma severidad que `role`: un typo deja el campo mudo para la única
    operación que existe para consumirlo.  @inv INV-109"""
    mk_note(toy_vault.PAPERS, "2001Libro",
            {"tags": ["paper"], "thesis_links": ["ica"], "unidad_cita": "paginas",
             "alcance": "cap. 6"}, "")
    mk_note(toy_vault.CONCEPTS / "methods", "ica", {"tags": ["methods"]}, "Tema.\n")
    link_from_log(toy_vault, "ica", "2001Libro")
    rc, rep = run_lint_reporte(capsys)
    assert "fuera del vocabulario" in rep and rc == 1


def test_core_sin_pdf_no_se_confunde_con_sin_leer(toy_vault, capsys):
    """#90: el lint reportaba **dos situaciones opuestas con el mismo mensaje**.

    | situación | qué hay que hacer | dueño |
    |---|---|---|
    | bajado, con fulltext, nadie lo leyó | leerlo | el agente |
    | nunca se pudo bajar | conseguir la fuente | el usuario |

    Las dos salían como *«paper relevante sin `methods` (sin extraer)»*, así que el backlog mezclaba
    trabajo del agente con fuentes que faltan: dos colas con dueños distintos, imposibles de
    priorizar o derivar.  @inv INV-112"""
    # bajado y sin leer: sigue siendo "falta extraerlo"
    d = toy_vault.FULLTEXT / "slug"; d.mkdir(parents=True, exist_ok=True)
    (d / "2020Leido..1..1A.txt").write_text("texto legible " * 40, encoding="utf-8")
    mk_note(toy_vault.PAPERS, "2020Leido..1..1A",
            {"tags": ["paper"], "stars": ["Estrella Test"]}, "")
    # nunca se consiguió: sin fulltext y sin PDF
    mk_note(toy_vault.PAPERS, "2020Falta..1..1A",
            {"tags": ["paper"], "stars": ["Estrella Test"]}, "")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "slug": "test_star"}, "Ficha.\n")
    link_from_log(toy_vault, "test_star", "2020Leido..1..1A", "2020Falta..1..1A")
    _, rep = run_lint_reporte(capsys)
    sin_fuente = [l for l in rep.splitlines() if "2020Falta" in l]
    sin_leer = [l for l in rep.splitlines() if "2020Leido" in l]
    assert any("sin fuente" in l for l in sin_fuente), \
        "el que nunca se bajó se reporta como fuente faltante (cola del usuario)"
    assert not any("sin fuente" in l for l in sin_leer), \
        "el que está en disco y nadie leyó sigue siendo trabajo del agente"


def test_localizador_que_contradice_al_archivo_vigilado(toy_vault, capsys):
    """#122: `Evidencia` y `Hash fuente` dicen lo mismo desde ángulos distintos, y nada los cruzaba.

    Una fila puede citar `p. 628` y vigilar el `.txt`: el hash cuida un archivo del que esa cita no
    salió, se dispara en falso al re-extraerlo y no ve que el PDF cambió. Es el modo de falla de
    #117 sobrevivido a #117 — medido, 11 de 114 filas de un concepto real.

    Backlog y no bloqueante: el par puede estar perfectamente verificado; lo que hay que hacer es
    re-anclarlo.  @inv INV-113"""
    ft = _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (p. 628)')
    _, rep = run_lint_reporte(capsys)
    assert "cita una PÁGINA y la fila vigila el `.txt`" in rep
    cat = lint.collect().por_clave("verif_localizador")
    assert cat.severidad == lint.SEV_BACKLOG and len(cat) == 1, \
        "backlog: el par puede estar bien verificado, lo que hay que hacer es re-anclarlo"
    assert lint.collect().por_clave("stale_pairs").items == (), \
        "y NO se cuenta además como vencido: es un hallazgo propio"


def test_doble_localizador_no_es_hallazgo_y_el_mensaje_lo_propone(toy_vault, capsys):
    """#200: la tensión #80 ↔ #117, y la salida que la resuelve sin ablandar nada.

    Una fuente `unidad_cita: pagina` **leída del `.txt`** cae siempre en esta categoría: #80 manda
    citar por página (*«línea 18443» no es una referencia utilizable*) y #117 exige que el prefijo
    case con el localizador. Las dos reglas son correctas, y las dos salidas que el mensaje sugería
    empeoran la fila: poner `pdf:` **miente** sobre qué archivo se leyó y hace que el ancla vigile
    un archivo que nadie abrió; citar por línea rompe #80. Medido: **6 de 8** filas marcadas de un
    concepto real eran este caso, todas correctas.

    La salida es el **doble localizador**: la evidencia lleva la página *y* la línea del archivo
    vigilado. El detector ya lo soporta (exige `len(_locs) == 1`); lo que faltaba es que el mensaje
    lo proponga en vez de mandar a empeorar la fila.  @inv INV-113"""
    ft = _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (p. 628 / `.txt` L120)')
    run_lint_reporte(capsys)
    assert lint.collect().por_clave("verif_localizador").items == (), \
        "una fila con los DOS localizadores no es hallazgo: dice la verdad en los dos ejes"


def test_el_mensaje_del_localizador_propone_el_doble_localizador(toy_vault, capsys):
    """#200: el mensaje mandaba a `re-anclar a pdf:`, que sobre un libro leído del `.txt` es mentir
    sobre qué archivo se abrió. Tiene que nombrar la salida que no ablanda nada.  @inv INV-113"""
    ft = _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (p. 628)')
    _, rep = run_lint_reporte(capsys)
    assert "los DOS localizadores" in rep, \
        "el mensaje tiene que proponer el doble localizador, no sólo re-anclar"


def test_veredicto_sin_resolver_en_el_bloque_bloquea(toy_vault, capsys):
    """#91: el lint leía el bloque `## Verificación de citas` **sólo por su encabezado** —¿existe?
    ¿está fresco?— y nunca su contenido. La columna `Veredicto` no la miraba nadie.

    Entonces esto pasaba limpio: una fila `no-soportada` sentada bajo un encabezado que se lee como
    garantía. Eso es **una afirmación que la bóveda hace y que su propia fuente no respalda** — el
    contrato dice que cada falla se RESUELVE (bajar la afirmación, reasignar la cita, marcar
    `inferencia`, o taguear la disputa), no que se registre y se deje.

    Bloqueante: es la frontera dura, igual que una fuente retractada citada.  @inv INV-117"""
    _con_ancla(toy_vault, CUERPO)
    _editar_tabla(toy_vault, "| soportada |", "| no-soportada |")
    rc, rep = run_lint_reporte(capsys)
    assert "SIN RESOLVER" in rep, "la categoría se nombra"
    assert "afirma algo que su propia fuente no respalda" in rep, "y el hallazgo dice qué hacer"
    assert rc == 1
    cat = lint.collect().por_clave("verif_sin_resolver")
    assert cat.severidad == lint.SEV_BLOQUEANTE and len(cat) == 1


def test_contradice_tambien_cuenta_y_soportada_no(toy_vault, capsys):
    """`contradice` es el otro veredicto que exige acción (corrección o disputa tagueada). Y el
    caso normal —todo `soportada`— no dispara nada: si lo hiciera, el detector sería ruido y se
    dejaría de mirar.  @inv INV-117"""
    _con_ancla(toy_vault, CUERPO)
    assert lint.collect().por_clave("verif_sin_resolver").items == ()
    _editar_tabla(toy_vault, "| soportada |", "| contradice |")
    assert len(lint.collect().por_clave("verif_sin_resolver")) == 1


def test_el_barrido_sin_rastro_se_reporta(toy_vault, capsys):
    """#88: el barrido full-text es el **único** camino para el punto ciego de la query directa —los
    surveys que TABULAN la estrella sin nombrarla en el abstract y que tampoco están en el grafo de
    citas—. Mientras fue un preview de stdout, no se podía saber si se había tendido esa red.

    Backlog: no invalida nada de lo que la ficha afirma; dice que falta un chequeo.  @inv INV-118"""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "test_star.yaml").write_text("slug: test_star\nbusquedas: []\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "barrido full-text (2b) no consta" in rep
    (cfg.REGISTRO / "test_star.yaml").write_text(
        "slug: test_star\nbusquedas: []\nbarridos:\n- fecha: '2026-01-01'\n  n_nuevos: 0\n",
        encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "barrido full-text (2b) no consta" not in rep, "un barrido vacío TAMBIÉN cuenta"


def test_alias_que_simbad_conoce_y_la_boveda_no(toy_vault, capsys):
    """#82, el lado de MENOS: SIMBAD lista identificadores que `stars.yaml` no declara. Cada uno que
    falta degrada los **tres** mecanismos de recall a la vez —query directa, `--sweep` y rescate por
    glifo— y el modo de falla es silencioso: un paper que nunca aparece.

    Backlog y **propuesta**, no adopción: SIMBAD devuelve identificadores que no sirven para buscar
    texto (Gaia DR3, 2MASS J…) junto a los que sí, así que cuáles entran es curación humana.

    @inv INV-122"""
    (toy_vault.GROUND_TRUTH).mkdir(parents=True, exist_ok=True)
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(json.dumps({
        "star": "Estrella Test", "slug": "test_star", "host": {}, "planets": [],
        "_unresolved_aliases": [],
        "_simbad_aliases": ["HD 12345", "HIP 99999", "GJ 71"]}), encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "HIP 99999" in rep and "GJ 71" in rep, "los que SIMBAD conoce y stars.yaml no"
    assert "HD 12345" not in rep.split("SIMBAD conoce")[-1].split("##")[0], \
        "el que ya está declarado no se propone"


def _nota_con_vista(toy_vault, stem, vista, no_vista=None):
    fm = {"tags": ["paper"], "bibcode": stem, "stars": ["Estrella Test"], "vistas": [vista]}
    if no_vista is not None:
        fm["no_vista"] = no_vista
    mk_note(toy_vault.PAPERS, stem, fm,
            f"# {stem}\n\n## Vista — {vista['sujeto']}\n\ntexto\n")


def test_no_vista_saca_la_vista_sin_fecha_del_bolson_de_deuda(toy_vault, capsys):
    """#256: la escotilla `no_vista` se consultaba en la rama `reclamos - declaradas`, que el propio
    sembrado de #188 deja SIEMPRE vacía —`make_notes` pone una entrada de `vistas[]` por cada
    reclamo—, así que ni la deuda ni la escotilla podían dispararse desde ahí. Medido sobre una
    bóveda real: **0 de 138** notas la alcanzaban, o sea que `load_no_vista` se parseaba y su
    resultado no lo consumía nadie.

    El caso que lo destapó: dos catálogos VizieR sin PDF y sin cuerpo —tablas de datos, no papers—
    declarados con motivo y contados igual junto a la deuda real de lo que sí hay que leer.

    @inv INV-145"""
    _nota_con_vista(toy_vault, "2020Cat", {"sujeto": "Estrella Test", "tipo": "star"},
                    no_vista=[{"sujeto": "Estrella Test",
                               "motivo": "catálogo VizieR: es la tabla, no un paper"}])
    _, rep = run_lint_reporte(capsys)
    assert "catálogo VizieR: es la tabla" in rep, \
        "la declaración se ve, con su motivo (visible, no es deuda)"
    sin_fecha = rep.split("Vista declarada y sin `fecha`")[-1].split("##")[0]
    assert "2020Cat" not in sin_fecha, "y sale del bolsón de la deuda real"


def test_la_vista_sin_fecha_y_SIN_declarar_sigue_siendo_deuda(toy_vault, capsys):
    """La otra mitad: acotar no puede apagar la señal. Lo que falta leer de verdad —y es la enorme
    mayoría— sigue reportándose.  @inv INV-145"""
    _nota_con_vista(toy_vault, "2020Falta", {"sujeto": "Estrella Test", "tipo": "star"})
    _, rep = run_lint_reporte(capsys)
    sin_fecha = rep.split("Vista declarada y sin `fecha`")[-1].split("##")[0]
    assert "2020Falta" in sin_fecha


def test_481_la_vista_con_fecha_SIN_COMILLAS_se_reporta_y_la_str_no(toy_vault, capsys):
    """#481 — 1 de 336 vistas llevaba `fecha: 2026-08-30` sin comillas (YAML: `date`), invisible
    para toda comparación con str. El lint cruza el tipo CRUDO y nombra la nota con su migrador."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2020Date.md").write_text(
        "---\ntags: [paper]\nbibcode: 2020Date\nstars: [Estrella Test]\nvistas:\n"
        "- sujeto: Estrella Test\n  tipo: star\n  fecha: 2026-08-30\n---\n\n# p\n\n"
        "## Vista — Estrella Test\n\ntexto\n", encoding="utf-8")
    _nota_con_vista(toy_vault, "2020Str", {"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-30"})
    cat = lint.collect().por_clave("vista_fecha_no_str")
    assert [s for s, _ in cat.items] == ["2020Date"], cat.items
    assert "--restamp-lente" in cat.items[0][1]


def _gt_con_simbad(toy_vault, conocidos):
    (toy_vault.GROUND_TRUTH).mkdir(parents=True, exist_ok=True)
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(json.dumps({
        "star": "Estrella Test", "slug": "test_star", "host": {}, "planets": [],
        "_unresolved_aliases": [], "_simbad_aliases": list(conocidos)}), encoding="utf-8")


def _declarar_descartados(toy_vault, entradas):
    stars = yaml.safe_load(toy_vault.STARS_YAML.read_text(encoding="utf-8"))
    stars["Estrella Test"]["aliases_descartados"] = entradas
    write_yaml(toy_vault.STARS_YAML, stars)


def _nota_con_salvedades(toy_vault, bloques):
    mk_note(toy_vault.PAPERS, "2020Test.1..1A",
            {"tags": ["paper"], "bibcode": "2020Test.1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-29"}]},
            "# 2020Test.1..1A\n\n## Vista — Estrella Test\n\n" + bloques)


def test_la_salvedad_YA_verificada_por_el_cosechador_no_es_hallazgo(toy_vault, capsys):
    """#253: el detector de #234 recorría TODAS las líneas de ítem de la nota, así que caía sobre
    las que estampa el propio cosechador bajo `**Salvedades (verificadas contra el archivo):**` —
    o sea que pedía «emitila estructurada» sobre la línea que **prueba** que se emitió estructurada
    y se chequeó contra el disco.

    Medido en `hd_40307` tras una tanda de extracción donde los extractores SÍ usaron
    `SALVEDAD_TIPOS`: **12 de 17** hallazgos eran líneas `⚙ verificada:` del cosechador, y el número
    crece con cada salvedad correctamente estructurada — cuanto mejor se cumple #213, más ruidoso se
    pone el detector que existe para hacerla cumplir. Misma exención y mismo argumento que #214 para
    las `SECCIONES_ESTAMPADAS`.

    @inv INV-142"""
    _nota_con_salvedades(toy_vault,
                         "**Salvedades (verificadas contra el archivo):**\n\n"
                         "- ⚙ verificada: el PDF tiene 13 página(s) (la salvedad dice 13)\n"
                         "- ⚙ verificada: el `.txt` NO contiene `R′HK`\n")
    _, rep = run_lint_reporte(capsys)
    assert "salvedad en prosa que un script podría decidir" not in rep, \
        "lo que estampa la máquina no se le reprocha al extractor"


def test_la_salvedad_decidible_del_extractor_SIGUE_siendo_hallazgo(toy_vault, capsys):
    """La otra mitad: acotar el barrido no puede apagar la señal. El bloque de juicio del extractor
    —y el `**Salvedades:**` PELADO del schema anterior a #213, que es donde se coló la salvedad
    falsa que #213 midió— siguen mirándose.  @inv INV-142"""
    _nota_con_salvedades(toy_vault,
                         "**Salvedades (verificadas contra el archivo):**\n\n"
                         "- ⚙ verificada: el PDF tiene 13 página(s) (la salvedad dice 13)\n\n"
                         "**Salvedades (⚠ NO VERIFICADAS — juicio del extractor):**\n\n"
                         "- el `.txt` no contiene la cadena `log R'HK` en ninguna parte\n")
    _, rep = run_lint_reporte(capsys)
    assert "salvedad en prosa que un script podría decidir" in rep and "log R'HK" in rep, \
        "el juicio del extractor que un grep podría decidir sigue reportándose"


def test_453_la_estructurada_NO_EVALUABLE_no_es_deuda_de_prosa(toy_vault, capsys):
    """⛔ #453 — la salvedad que YA está estructurada y salió **no evaluable** (D-43) se publica como
    prosa marcada, y su `evidencia` matchea el ancla: el lint la contaba como deuda. Estructurarla es
    exactamente lo que esta categoría pide, así que listarla deja un backlog que **ninguna acción
    cierra** (medido: 2 de 44 al cobrar #452). La marca la escribe el cosechador y la lee el lint —
    una sola constante (`cfg.NO_EVALUABLE_MARCA`)."""
    _nota_con_salvedades(toy_vault,
                         "**Salvedades (⚠ NO VERIFICADAS — juicio del extractor):**\n\n"
                         "- el PDF en disco es el manuscrito del autor "
                         f"{cfg.NO_EVALUABLE_MARCA} `documento: web` no lo deciden los testigos)\n"
                         "- el `.txt` no contiene la cadena `log R'HK` en ninguna parte\n")
    _, rep = run_lint_reporte(capsys)
    assert "log R'HK" in rep, "la que NO está estructurada sigue siendo deuda"
    assert "manuscrito del autor" not in rep, "la ya estructurada y no evaluable, no"


def test_el_alias_rechazado_con_motivo_deja_de_ser_deuda(toy_vault, capsys):
    """#252: el carril de `aliases` era el ÚNICO sin escotilla del NO. El mensaje del hallazgo manda
    dejar afuera el catálogo-máquina (*«los `Gaia DR3`/`2MASS J` no»*), o sea que **instruía
    descartar y reportaba el descarte para siempre**. Medido en `hd_40307`, con la curación hecha y
    documentada uno por uno: 18 identificadores reportados igual, en una categoría que quedaba en
    rojo permanente en cualquier bóveda que siguiera el consejo del propio mensaje.

    Se cierra como sus hermanos (`--drop`, `no_vista`, `no_sintetizado`): declarándolo **con
    motivo**. Y va a su PROPIA categoría, no al silencio — el mismo criterio con que el lint separa
    «reclamo sin vista DECLARADO» de la deuda real.

    @inv INV-142"""
    _gt_con_simbad(toy_vault, ["HD 12345", "HIP 99999", "Gaia DR3 4758877919212831104"])
    _declarar_descartados(toy_vault, [
        {"id": "Gaia DR3 4758877919212831104",
         "motivo": "identificador de catálogo-máquina: ningún paper de RV lo usa en el texto"}])
    _, rep = run_lint_reporte(capsys)
    faltantes = rep.split("SIMBAD conoce")[-1].split("##")[0]
    assert "4758877919212831104" not in faltantes, "el declarado con motivo sale de la deuda"
    assert "HIP 99999" in faltantes, "y el que nadie miró sigue ahí — la señal no se apaga"
    assert "considerado y rechazado" in rep and "catálogo-máquina" in rep, \
        "queda VISIBLE en su propia categoría, con el motivo (no se silencia)"
    assert "4758877919212831104" in rep.split("considerado y rechazado")[0].split("##")[-1] \
        or "4758877919212831104" in rep, "y se lo nombra, no es un conteo pelado"


def test_el_alias_descartado_sin_motivo_aborta(toy_vault, capsys):
    """Forma dura como `extra_core` (D-58): sin `motivo` el campo no dice si alguien lo miró, que es
    **toda** la información que aporta — sería silenciar la señal en vez de cerrarla.

    ⚠ Sin la guarda esto no pasa limpio: revienta con un `TypeError` adentro del lint (`x["id"]`
    sobre un string). O sea que la guarda no es cosmética — es lo que convierte un crash ilegible
    en un abort que dice qué arreglar.  @inv INV-142"""
    _gt_con_simbad(toy_vault, ["HD 12345", "HIP 99999"])
    _declarar_descartados(toy_vault, ["HIP 99999"])          # lista de strings: la forma prohibida
    with pytest.raises(SystemExit) as e:
        run_lint_reporte(capsys)
    assert "aliases_descartados" in str(e.value) and "motivo" in str(e.value)


def test_la_marca_de_ground_truth_se_evalua_POR_CAMPO(toy_vault, capsys):
    """Issue #131 — el chequeo era `GT_STALE_MARK in nota_gt.read_text(...)`, o sea **a nivel
    archivo**: una sola marca en cualquier parte de la ficha silenciaba **todos** los `_cambios` de
    esa estrella.

    `CLAUDE.md` dice `⚠desactualizado` **pegado al valor**, y su gemelo `⛔retractada` sí se evalúa
    por ocurrencia. Marcar un campo apagando la alarma de los otros es un falso limpio sobre prosa
    que sigue citando un número que NEA retiró — exactamente lo que la marca existe para no
    permitir.  @inv INV-128"""
    (toy_vault.GROUND_TRUTH / "test_star.json").write_text(json.dumps({
        "star": "Estrella Test", "slug": "test_star", "host": {}, "planets": [],
        "_cambios": [{"campo": "host.teff_K", "viejo": 5344, "nuevo": 5390, "fecha": "2026-08-24"},
                     {"campo": "planets.b.P_days", "viejo": 3.1, "nuevo": 9.9, "fecha": "2026-08-24"}],
    }), encoding="utf-8")
    mk_note(toy_vault.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                           "slug": "test_star"},
            "La temperatura efectiva es 5344 K ⚠desactualizado.\n\n"
            "El período de b es 3.1 d.\n")
    link_from_log(toy_vault, "test_star")
    r = lint.collect()
    sin_marcar = [d for _, d in r.por_clave("gt_cambiado").items]
    marcados = [d for _, d in r.por_clave("gt_cambiado_marcado").items]
    assert any("planets.b.P_days" in d for d in sin_marcar), \
        "el campo cuya prosa NO lleva la marca sigue pidiéndola"
    assert any("host.teff_K" in d for d in marcados), "y el que sí la lleva baja a informativo"
    assert not any("host.teff_K" in d for d in sin_marcar)
    assert not any("planets.b.P_days" in d for d in marcados)


def test_un_pending_source_fuera_de_vocabulario_BLOQUEA(toy_vault, capsys):
    """Issue #129 — INV-46 dice *"Todo campo con vocabulario cerrado se valida contra él y un valor
    fuera de vocabulario **bloquea**"*, y para `pending_source` el typo caía en `pending_srcs`, que
    es **backlog**: no contaba para el exit.

    El argumento de INV-108 (*"el motivo no se puede inventar"*) justifica el backlog del
    `pending_motivo` faltante — no el del typo de vocabulario, que es el mismo modo de falla que
    `role` y `unidad_cita` sí bloquean: un valor mudo para la operación que lo consume.

    @inv INV-46, INV-129"""
    mk_note(toy_vault.PAPERS, "2020Test.....1....1X",
            {"tags": ["paper"], "bibcode": "2020Test.....1....1X", "stars": ["Estrella Test"],
             "pending_source": "banana", "pending_motivo": "el usuario lo está consiguiendo"},
            "# x\n")
    r = lint.collect()
    bad = r.por_clave("vocabulario_cerrado")
    assert bad.severidad == lint.SEV_BLOQUEANTE
    assert any("banana" in d for _, d in bad.items), "el typo de vocabulario bloquea"
    assert "vocabulario_cerrado" in [c.clave for c in r.bloquean()], "cuenta para el exit"


def test_un_pending_motivo_faltante_sigue_siendo_backlog(toy_vault, capsys):
    """La otra mitad de #129: sólo se movió el **typo de vocabulario**. La falta de motivo se
    queda en backlog — el motivo no se puede inventar y el hallazgo existe para que alguien lo
    escriba, no para frenar la operación (INV-108)."""
    mk_note(toy_vault.PAPERS, "2020Test.....1....1X",
            {"tags": ["paper"], "bibcode": "2020Test.....1....1X", "stars": ["Estrella Test"],
             "pending_source": "paywall"},
            "# x\n")
    r = lint.collect()
    assert r.por_clave("vocabulario_cerrado").items == (), "un valor válido no bloquea"
    assert any("pending_motivo" in d for _, d in r.por_clave("pending_srcs").items)
    assert r.por_clave("pending_srcs").severidad == lint.SEV_BACKLOG


def test_una_hipotesis_sostenida_con_filas_desafia_se_marca(toy_vault, capsys):
    """Issue #177 — `CLAUDE.md:429` y el skill `test-hypothesis` prometen: *"se **deriva de la tabla
    de evidencia**, y si hay filas `desafía` con `status: sostenida` el lint lo marca"*. Ningún
    código leía la tabla ni la palabra `desafía`: el único chequeo de `status` era pertenencia al
    vocabulario.

    Es el único chequeo que hace que `status` sea **derivado** y no un campo que el agente elige. El
    consumidor lo lee para decidir si se apoya en la hipótesis, así que la contradicción
    tabla↔status pasando muda es una afirmación sin respaldo con forma de dato."""
    mk_note(toy_vault.CONCEPTS / "hypotheses", "h1",
            {"tags": ["hypotheses"], "name": "H1", "status": "sostenida"},
            "## Evidencia\n\n| Paper | Postura | Qué dice | L | Régimen |\n|---|---|---|---|---|\n"
            "| [[2019A]] | apoya | \"x\" | 1 | — |\n"
            "| [[2020B]] | desafía | \"y\" | 2 | — |\n")
    cat = lint.collect().por_clave("status_vs_evidencia")
    assert len(cat) == 1 and "desafía" in cat.items[0][1]
    assert "h1" in cat.items[0][0]


def test_una_hipotesis_disputada_con_filas_desafia_no_se_marca(toy_vault, capsys):
    """La otra mitad de #177: `disputada` es JUSTAMENTE el status que corresponde cuando hay filas
    de los dos lados. Marcarla también volvería el detector ruido fijo sobre el uso correcto."""
    mk_note(toy_vault.CONCEPTS / "hypotheses", "h1",
            {"tags": ["hypotheses"], "name": "H1", "status": "disputada"},
            "## Evidencia\n\n| Paper | Postura | Qué dice | L | Régimen |\n|---|---|---|---|---|\n"
            "| [[2019A]] | apoya | \"x\" | 1 | — |\n"
            "| [[2020B]] | desafía | \"y\" | 2 | — |\n")
    assert lint.collect().por_clave("status_vs_evidencia").items == ()


# ── #188 paso 2 · el detector de `vistas[]` ─────────────────────────────────────────────────────
#
# La extracción es una lectura CON LENTE y hasta ahora la nota no declaraba cuál se hizo. Los
# detectores separan estados que antes eran uno solo (silencio):
#   · declarado y ausente → vista sin sección / sección sin vista
#   · reclamado y no leído → backlog, o informativo si `no_vista` lo declara con motivo

def paper_con_vista(toy_vault, stem="2020vis....1V", *, vistas=None, body=None, **extra):
    """Nota de paper en el schema NUEVO: `vistas[]` + su sección `## Vista — <sujeto>`."""
    vistas = [{"sujeto": "Estrella Test", "tipo": "star"}] if vistas is None else vistas
    fm = {"tags": ["paper"], "methods": ["periodograma"],
          "stars": ["Estrella Test"], "role": ["aplicacion"], "no_sintetizado": [{"sujeto": "Estrella Test", "motivo": "tangencial"}],
          "vistas": vistas}
    fm.update(extra)
    if body is None:
        body = "".join(f"## Vista — {v['sujeto']}\n\nLo que dice sobre el sujeto.\n\n"
                       for v in vistas if isinstance(v, dict))
    return mk_note(toy_vault.PAPERS, stem, fm, body)


def test_vista_declarada_sin_su_seccion_es_bloqueante(toy_vault, capsys):
    """Declarar una lectura que no está es peor que no declararla: el frontmatter afirma que el
    paper se leyó desde ese sujeto y no hay prosa que `verify-citations` pueda contrastar.

    @inv INV-134"""
    paper_con_vista(toy_vault, body="Prosa suelta, sin la sección de la vista.\n")
    r = lint.collect()
    cat = r.por_clave("vistas_vs_cuerpo")
    assert len(cat) == 1 and "Estrella Test" in cat.items[0][1]
    assert "vistas_vs_cuerpo" in [c.clave for c in r.bloquean()]


def test_seccion_de_vista_sin_declarar_es_bloqueante(toy_vault, capsys):
    """El otro lado: hay prosa de una lectura que el frontmatter no declara, así que no consta ni
    de qué `.txt` salió ni con qué lente — la misma conflación, al revés."""
    paper_con_vista(toy_vault, body="## Vista — Estrella Test\n\nx\n\n## Vista — s_index\n\ny\n")
    cat = lint.collect().por_clave("vistas_vs_cuerpo")
    assert len(cat) == 1 and "s_index" in cat.items[0][1]


def test_vista_y_seccion_coherentes_no_disparan(toy_vault, capsys):
    """Contra-caso del par de arriba: el caso bueno tiene que quedar en cero, o el detector es
    ruido fijo y se apaga."""
    paper_con_vista(toy_vault)
    assert lint.collect().por_clave("vistas_vs_cuerpo").items == ()


def test_reclamo_sin_vista_es_backlog_y_nombra_al_sujeto(toy_vault, capsys):
    """El caso medido: 141 de 908 notas reclamadas por 2+ sujetos y NI UNA con segunda vista. Es
    backlog —la vista del sujeto que sólo aporta al roll-up es opcional— pero **nombrada**: hoy eso
    salía como "extraído pero no sintetizado", que atribuye el hueco al lugar equivocado.

    @inv INV-134"""
    paper_con_vista(toy_vault, thesis_links=["s_index"])
    r = lint.collect()
    cat = r.por_clave("reclamo_sin_vista")
    assert len(cat) == 1 and "s_index" in cat.items[0][1]
    # la severidad, no el rc: el rc de este escenario lo mueve el `thesis_links` sin página
    # destino (bloqueante, otra categoría) y assertarlo acá mediría el fixture, no el detector.
    assert "reclamo_sin_vista" not in [c.clave for c in r.bloquean()], "backlog: no bloquea"


def test_el_reclamo_por_methods_se_reconoce_con_otra_grafia(toy_vault, capsys):
    """#348 — la regla que `CLAUDE.md` escribe como «`methods` cuenta sólo si ese nombre ES un tema
    declarado» se evaluaba con el string CRUDO: con `methods: [PCA]` y el tema `pca` declarado la
    categoría salía vacía, y con `[pca]` reportaba. O sea que el reclamo existe o no según la grafía
    que eligió el extractor — exactamente lo que #243 sacó del roll-up.

    El caso simétrico —un `methods` que NO es tema— va adentro: contarlo entero le exigiría una
    vista a cada método nombrado, que es el backlog de centenares que el recorte existe para
    evitar."""
    write_yaml(cfg.THEMES_YAML, {"pca": {"title": "PCA", "area": "methods", "concept": "pca",
                                         "query": "principal component analysis"}})
    paper_con_vista(toy_vault, methods=["PCA", "periodograma"])
    link_from_log(toy_vault, "2020vis....1V")
    mensajes = [d for _stem, d in lint.collect().por_clave("reclamo_sin_vista").items]
    assert any("**pca**" in d for d in mensajes), \
        f"`PCA` denota al tema declarado `pca`: el reclamo existe (#243) — {mensajes}"
    assert not any("periodograma" in d for d in mensajes), \
        f"`periodograma` no es tema declarado: `methods` no cuenta entero — {mensajes}"


def test_reclamo_declarado_con_no_vista_es_informativo(toy_vault, capsys):
    """La escotilla con motivo obligatorio, misma familia que `no_sintetizado` y que la prosa
    retractada MARCADA: el hallazgo baja a informativo y el motivo queda a la vista."""
    paper_con_vista(toy_vault, thesis_links=["s_index"],
                    no_vista=[{"sujeto": "s_index", "motivo": "sólo aporta al roll-up"}])
    r = lint.collect()
    assert r.por_clave("reclamo_sin_vista").items == ()
    cat = r.por_clave("reclamo_sin_vista_declarado")
    assert len(cat) == 1 and "sólo aporta al roll-up" in cat.items[0][1]
    assert "reclamo_sin_vista_declarado" not in [c.clave for c in r.bloquean()]


def test_vistas_con_forma_invalida_se_reporta_y_no_tumba_el_lint(toy_vault, capsys):
    """`load_vistas` levanta `VistasError`, no `SystemExit`, justamente para esto: el lint recorre
    todas las notas y una rota se REPORTA. Cae en `fm_broken`, que es lo que la categoría dice —
    una nota cuyo frontmatter no se puede leer evade los chequeos de su tipo."""
    paper_con_vista(toy_vault, vistas="Estrella Test", body="")
    r = lint.collect()
    cat = r.por_clave("fm_broken")
    assert len(cat) == 1 and "vistas" in cat.items[0][1]
    assert run_lint(capsys)[0] == 1


def test_no_vista_con_forma_invalida_tambien_se_reporta(toy_vault, capsys):
    paper_con_vista(toy_vault, thesis_links=["s_index"], no_vista="sólo roll-up")
    cat = lint.collect().por_clave("fm_broken")
    assert len(cat) == 1 and "no_vista" in cat.items[0][1]


def test_methods_no_es_un_reclamo_salvo_que_sea_un_tema_declarado(toy_vault, capsys):
    """`stars` y `thesis_links` los SIEMBRA el ingest (*este sujeto pidió que se leyera este
    paper*); `methods` lo puebla la EXTRACCIÓN, así que es un producto de la lectura (*este paper
    usa un periodograma*), no un sujeto que la pidió. Contarlo entero le exigiría vista propia a
    cada método nombrado — un backlog de centenares el primer día."""
    paper_con_vista(toy_vault, methods=["periodograma"])
    assert lint.collect().por_clave("reclamo_sin_vista").items == ()

    # …pero sí cuenta cuando ese nombre ES un tema declarado: ahí su roll-up alcanza al paper
    # (mismo predicado de pertenencia que `_papers_del_sujeto`, D-24).
    write_yaml(toy_vault.THEMES_YAML, {"periodograma": {"title": "Periodograma",
                                                        "concept": "periodograma"}})
    cat = lint.collect().por_clave("reclamo_sin_vista")
    assert len(cat) == 1 and "periodograma" in cat.items[0][1]


def test_vista_declarada_sin_fecha_es_backlog(toy_vault, capsys):
    """El stub nace con la vista de su sujeto y SIN `fecha` (#188 paso 3), y la fecha es lo que
    dice que la lectura ocurrió. Sin este detector, sembrar la vista al crear el stub apagaría
    `reclamo_sin_vista` para ese sujeto y el silencio volvería a leerse como «se miró y no hay
    nada» — el defecto de #188, entrando por la otra puerta.

    @inv INV-134"""
    paper_con_vista(toy_vault)                     # vista sin `fecha`
    r = lint.collect()
    cat = r.por_clave("vista_sin_fecha")
    assert len(cat) == 1 and "Estrella Test" in cat.items[0][1]
    assert "vista_sin_fecha" not in [c.clave for c in r.bloquean()]


def test_vista_con_fecha_no_dispara(toy_vault, capsys):
    """Contra-caso: la lectura hecha y fechada queda en cero, o el detector es ruido fijo."""
    paper_con_vista(toy_vault, vistas=[{"sujeto": "Estrella Test", "tipo": "star",
                                        "fecha": "2026-08-27", "txt": "test_star"}])
    assert lint.collect().por_clave("vista_sin_fecha").items == ()




def test_via_reporte_se_reporta_como_RETIRADO_no_como_typo(toy_vault, capsys):
    """#206 — `reporte` y `usuario` eran la misma decisión: el paper lo trajo una persona y no salió
    de ninguna query. Partirla obligaba a sumar dos casilleros para contestar la única pregunta que
    `via` existe para contestar; el documento de origen lo lleva `motivo`, que dice CUÁL.

    Un valor retirado y un typo se arreglan distinto —el typo se corrige, el retirado se **traduce**—
    así que el mensaje no puede ser el mismo: mandar a buscar un error de tipeo a quien escribió
    `reporte` a conciencia es un mapa que atribuye mal."""
    (cfg.CONFIG / "themes.yaml").write_text(
        "ica:\n  title: T\n  area: methods\n  concept: ica\n  source: local-pdfs\n"
        "  sources:\n    - key: 1994Comon\n      pdf: x.pdf\n      via: reporte\n"
        "      motivo: vino del reporte de Undermind\n", encoding="utf-8")
    assert lint.main([]) == 1
    out = capsys.readouterr().out
    assert "RETIRADO" in out and "#206" in out
    assert "`motivo`" in out


def test_via_typo_sigue_diciendo_fuera_del_vocabulario(toy_vault, capsys):
    """La otra mitad: un valor que nunca existió no es un retiro, y su mensaje no puede mandar a
    traducirlo a nada."""
    (cfg.CONFIG / "themes.yaml").write_text(
        "ica:\n  title: T\n  area: methods\n  concept: ica\n  source: local-pdfs\n"
        "  sources:\n    - key: 1994Comon\n      pdf: x.pdf\n      via: usuraio\n"
        "      motivo: typo\n", encoding="utf-8")
    assert lint.main([]) == 1
    out = capsys.readouterr().out
    assert "fuera del vocabulario cerrado" in out and "RETIRADO" not in out


def test_vista_sin_fuente_es_backlog(toy_vault, capsys):
    """#207 — sin el campo, una vista escrita desde ocho líneas de abstract es indistinguible de
    una escrita leyendo el paper. Backlog y no bloqueante: ausente es *no consta*, y el dato no se
    inventa, se pide."""
    mk_note(toy_vault.PAPERS, "2020vfu...1..1V",
            {"tags": ["paper"], "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-28"}]},
            "## Vista — Estrella Test\n\ntexto\n")
    _, out = run_lint(capsys)
    assert "2020vfu...1..1V" in out and "no dice de qué se construyó" in out


def test_vista_solo_abstract_pide_el_PDF_y_no_es_un_error(toy_vault, capsys):
    """La vista es legítima y está declarada; el hallazgo pide **conseguir el PDF**. Mismo carril
    que `pending_source`, visto desde la lectura en vez de desde la adquisición."""
    #  @inv INV-138
    mk_note(toy_vault.PAPERS, "2020abs...1..1A",
            {"tags": ["paper"], "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-28",
                         "fuente": "abstract"}]},
            "## Vista — Estrella Test\n\ntexto\n")
    _, out = run_lint(capsys)
    assert "SÓLO del abstract: conseguir el PDF" in out
    assert "no dice de qué se construyó" not in out


def test_vista_desde_el_pdf_no_dispara_ninguno_de_los_dos(toy_vault, capsys):
    mk_note(toy_vault.PAPERS, "2020pdf...1..1P",
            {"tags": ["paper"], "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-28",
                         "fuente": "pdf"}]},
            "## Vista — Estrella Test\n\ntexto\n")
    out = run_lint_reporte(capsys)[1]
    # contra el STEM y por CATEGORÍA: el encabezado la contiene aunque el conteo sea (0), así que un
    # assert sobre el texto pasaría con la categoría poblada — y un `not in out` a secas confunde
    # estas dos con los otros backlogs que una nota mínima dispara (INV-63, campos del schema).
    for cat in ("Vista sin `fuente`", "SÓLO del abstract"):
        assert "2020pdf...1..1P" not in _seccion(out, cat), cat


def test_vista_solo_abstract_se_juzga_por_sujeto(toy_vault, capsys):
    """#519 — una segunda lectura del PDF (`enfasis`) cierra el pedido del sujeto; la de OTRO
    sujeto no."""
    mk_note(toy_vault.PAPERS, "2020enf...1..1E",
            {"tags": ["paper"], "stars": ["Estrella Test", "Otra"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-28",
                         "fuente": "abstract"},
                        {"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-09-10",
                         "fuente": "pdf", "enfasis": "relectura"},
                        {"sujeto": "Otra", "tipo": "star", "fecha": "2026-08-28",
                         "fuente": "abstract"}]},
            "## Vista — Estrella Test\n\ntexto\n\n### Lente — relectura\n\nx\n\n"
            "## Vista — Otra\n\ntexto\n")
    sec = _seccion(run_lint_reporte(capsys)[1], "SÓLO del abstract")
    assert "**Otra**" in sec
    assert "**Estrella Test**" not in sec


@pytest.mark.parametrize("declarado", [False, True])
def test_resumen_de_congreso_declarado_solo_abstract(toy_vault, capsys, declarado):
    # @inv INV-167
    """#520 — un resumen de congreso no tiene PDF: el `## Abstract` es TODA la fuente. Sin la
    escotilla, las cuatro categorías piden un documento que no existe; con `solo_abstract:
    <motivo>` salen, se lista aparte, y la cita se evalúa contra el `## Abstract` de la nota."""
    frase = "no model results in a significant detection of the planetary signal"
    fm = {"tags": ["paper"], "stars": ["Estrella Test"],
          "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-28",
                      "fuente": "abstract"}]}
    if declarado:
        fm["solo_abstract"] = "resumen de COSPAR: no hay paper completo"
    mk_note(toy_vault.PAPERS, "2022cosp...44..588J", fm,
            f"## Abstract\n\nWe find that {frase}.\n\n## Vista — Estrella Test\n\ntexto\n")
    mk_note(toy_vault.QUERIES, "mi-query", {"tags": ["query"]},
            f"Según «{frase}» [[2022cosp...44..588J]].\n")
    link_from_log(toy_vault, "mi-query")
    rep = run_lint_reporte(capsys)[1]
    for cat in ("SÓLO del abstract", "SIN fuente en disco", "Citas no verificables",
                "NO EVALUABLE"):
        assert ("2022cosp...44..588J" in _seccion(rep, cat)
                or "mi-query" in _seccion(rep, cat)) is not declarado, cat
    assert ("2022cosp...44..588J" in _seccion(rep, "ES su abstract")) is declarado


@pytest.mark.parametrize("bloque, tipo", [("- a\n- b", "list"), ("una frase", "str"), ("42", "int")])
def test_frontmatter_valido_pero_no_mapa_grita(toy_vault, capsys, bloque, tipo):
    """La otra mitad: `split_fm` devuelve `{}` para honrar su firma, así que sin este detector la
    nota **evade en silencio** todos los chequeos de su tipo — el modo de falla que `fm_error`
    existe para cerrar. Bloqueante, y nombrando el tipo real.  @inv INV-40"""
    (toy_vault.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (toy_vault.CONCEPTS / "methods" / "raro.md").write_text(
        f"---\n{bloque}\n---\nCita a [[2020noexiste]].\n", encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "NO es un mapa" in out and tipo in out


def test_una_nota_no_mapa_no_tumba_el_lint(toy_vault, capsys):
    """Lo que el hallazgo midió: el lint **moría** en vez de reportar, así que ni siquiera escribía
    el output — la compuerta de CI se caía en lugar de dar su veredicto."""
    (toy_vault.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (toy_vault.CONCEPTS / "methods" / "raro.md").write_text(
        "---\n- a\n- b\n---\nCita rota a [[2020noexiste]].\n", encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "2020noexiste" in out, "el lint murió antes de reportar el wikilink roto"


@pytest.mark.parametrize("texto", [
    "Usamos GP (la inferencia bayesiana es cara) para el ajuste.",
    "El costo es alto (la inferencia exacta cuesta O(N^3)).",
])
def test_la_palabra_inferencia_en_prosa_no_es_una_marca(texto):
    """Falso positivo **bloqueante** en una bóveda cuyo dominio incluye inferencia bayesiana y
    procesos gaussianos. El comentario del propio código decía *«"la inferencia bayesiana permite…"
    no es una marca»* — y lo era en cuanto iba entre paréntesis.  @inv INV-86"""
    assert lint.inferencias_sin_premisas(texto) == []


def test_un_parentesis_anidado_ya_no_esconde_la_marca():
    """El otro lado del mismo regex: `[^()]*` no cruza un paréntesis interno, así que el mismo texto
    disparaba o no según un anidado. Ahora se admite un nivel."""
    assert lint.inferencias_sin_premisas("X (inferencia (mi lectura)).") == \
        ["(inferencia (mi lectura))"]


def test_la_marca_PELADA_se_sigue_cazando():
    """El abuso central de INV-86 —una afirmación sin respaldo disfrazada de marca— usa la forma
    pelada, así que apretar el regex no puede pedir el `de`."""
    assert lint.inferencias_sin_premisas("El período es de 34 d (inferencia).") == ["(inferencia)"]


def test_la_marca_con_premisas_sigue_pasando():
    assert lint.inferencias_sin_premisas("El armónico (inferencia de [[2020a]], [[2020b]]).") == []


@pytest.mark.parametrize("prosa, campo, viejo, marcado", [
    # falsos limpios medidos el 2026-08-28: `in` pelado sobre la línea entera
    (["XYZ 34 ⚠desactualizado."], "b.e", 0.1, False),               # «desactualizado» contiene una `e`
    (["Teff = 5344 K ⚠desactualizado"], "b.mass_earth", 4, False),  # el `4` dentro de `5344`
    (["$P=20.0$ d ⚠desactualizado y $K=1.0$ m/s"], "b.K_ms", 1.0, False),  # K no está marcado
    # y lo que SÍ tiene que seguir contando
    (["Teff = 5344 K ⚠desactualizado"], "host.teff_K", 5344, True),
    (["La excentricidad e = 0.1 ⚠desactualizado"], "b.e", 0.1, True),
    (["$P=20.0$ d ⚠desactualizado y $K=1.0$ m/s"], "b.P_days", 20.0, True),
])
def test_la_marca_desactualizado_se_evalua_por_ocurrencia(prosa, campo, viejo, marcado):
    """INV-128 dice explícitamente *«se evalúa por ocurrencia»* y el código usaba `in` sobre la
    línea entera. Dos formas de falso limpio: el **nombre corto** de `<letra>.e` es `"e"`, y la
    palabra «desactualizado» la contiene —así que una marca cualquiera silenciaba toda excentricidad
    que NEA hubiera cambiado—; y el **valor** matcheaba como substring (`4` dentro de `5344`).

    Tercero: la marca vale para lo que la **precede** (*«va pegada al valor»*), no para toda la
    línea.  @inv INV-128"""
    assert lint._field_is_marked(prosa, campo, viejo) is marcado


def test_un_wikilink_sin_cerrar_no_se_traga_el_siguiente():
    """`LINK_RE` no exigía el cierre y su clase incluía `\\n`, así que un `[[` mal escrito se comía
    el link siguiente: el destino real dejaba de contar como entrante y se reportaba **huérfano**
    —categoría bloqueante— con un target multilínea inservible en el mensaje.  @inv INV-02"""
    t = "Escribo mal un link [[ y sigo.\nEl radio vive en [[gp-kernels]]."
    assert lint.LINK_RE.findall(t) == ["gp-kernels"]


@pytest.mark.parametrize("texto, esperado", [
    ("[[bibcode]]", ["bibcode"]), ("[[bib|alias]]", ["bib"]), ("[[bib#heading]]", ["bib"]),
    ("texto [[a]] y [[b]] juntos", ["a", "b"]),
])
def test_las_formas_validas_de_wikilink_siguen_matcheando(texto, esperado):
    """La otra mitad: exigir el cierre no puede romper alias ni anclas de encabezado."""
    assert lint.LINK_RE.findall(texto) == esperado


def test_un_BOM_no_esconde_un_frontmatter_roto(toy_vault, capsys):
    """La otra mitad en el detector: con BOM, `fm_error` ni miraba la nota.  @inv INV-40"""
    (toy_vault.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (toy_vault.CONCEPTS / "methods" / "bom.md").write_text(
        "﻿---\nname: [X\n---\nProsa.\n", encoding="utf-8")
    rc, out = run_lint(capsys)
    assert rc == 1 and "YAML inválido" in out


def test_simbad_null_es_NO_EVALUADO_y_no_cero_alias_faltantes(toy_vault, capsys):
    """`_simbad_aliases: null` (SIMBAD no contestó) ≠ `[]` (contestó y no hay más). `as_list` los
    aplanaba a los dos, y «cero faltantes» se leía como «está todo declarado» sobre una consulta que
    nunca volvió — el falso limpio de D-43 en el chequeo que INV-122 sostiene."""
    (cfg.GROUND_TRUTH).mkdir(parents=True, exist_ok=True)
    (cfg.GROUND_TRUTH / "test_star.json").write_text(
        '{"slug": "test_star", "host": {}, "planets": [], "_simbad_aliases": null, '
        '"_unresolved_aliases": []}', encoding="utf-8")
    _, out = run_lint(capsys)
    assert "NO EVALUADO" in out and "SIMBAD no contestó" in out


def test_un_typo_en_el_veredicto_se_reporta_como_typo_y_bloquea(toy_vault, capsys):
    """Se arreglan distinto: un typo se corrige en la celda, un `no-soportada` se resuelve volviendo
    a la fuente. Mandar el mensaje equivocado manda a hacer el trabajo equivocado. Y hasta el
    2026-08-28 esto pasaba **limpio**.  @inv INV-117"""
    (toy_vault.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    par = "Afirmación con cita [[2020tip...1..1T]]."
    import lib_blocks as lb
    ancla = lb.pairs_of(par + "\n")[0].anchor
    (toy_vault.CONCEPTS / "methods" / "typo.md").write_text(
        "---\ntags: [methods]\nname: typo\n---\n" + par + "\n\n"
        "## Verificación de citas (2026-08-28)\n\n"
        "| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | Condición |\n"
        "|---|---|---|---|---|---|---|---|\n"
        f"| 1 | x | [[2020tip...1..1T]] | contradise | \"y\" (p. 1) | {ancla} | pdf:aaaaaaaaaa | — |\n",
        encoding="utf-8")
    _al_hermano(toy_vault.CONCEPTS / "methods" / "typo.md")      # #344: la tabla vive en el hermano
    mk_note(toy_vault.PAPERS, "2020tip...1..1T", {"tags": ["paper"], "stars": []}, "")
    rc, out = run_lint(capsys)
    assert rc == 1
    assert "no está en el vocabulario cerrado" in out and "contradise" in out


# ── #214 · el detector de fuga exime las SECCIONES ESTAMPADAS ────────────────

def test_traduccion_estampada_no_dispara_fuga(toy_vault, capsys):
    """#214 — el «nuestro código» de una `## Traducción del abstract` es el *our code* del PAPER,
    traducido: no hay ninguna fuga, la bóveda no se describe a sí misma ni a un consumidor.

    `verify-citations` ya exime `SECCIONES_ESTAMPADAS` con el argumento correcto —una traducción no
    es una afirmación de la bóveda— y este detector no lo hacía: la misma prosa era «no es una
    afirmación» para una red y «candidata a fuga» para la otra. Como el castellano dice «nuestro»
    donde el inglés dice *our*, TODO abstract en primera persona del plural disparaba el WARN al
    traducirse, y una categoría de alta señal que crece linealmente con falsos positivos se deja
    de mirar."""
    mk_note(cfg.PAPERS, "2007AN....328.1043C",
            {"bibcode": "2007AN....328.1043C", "tags": ["paper"], "stars": ["tau Cet"]},
            "# 2007AN....328.1043C\n\n"
            "## Traducción del abstract\nAdemás, nuestro código utiliza un nuevo esquema de "
            "regularización basado en entropía máxima local.\n")
    link_from_log(toy_vault, "2007AN....328.1043C")
    rc, rep = run_lint_reporte(capsys)
    assert "2007AN....328.1043C" not in _seccion(rep, "Fuga de implementación"), rep
    assert rc == 0


def test_la_exencion_no_alcanza_a_la_vista(toy_vault, capsys):
    """#214, el recorte — `## Vista — <sujeto>` NO es sección estampada: la escribe el extractor,
    así que ahí una fuga sí sería una fuga real. Sin este límite, la exención apagaría el detector
    justo en la única prosa que una nota de paper aporta."""
    mk_note(cfg.PAPERS, "2015MNRAS.447.1984D",
            {"bibcode": "2015MNRAS.447.1984D", "tags": ["paper"], "stars": ["tau Cet"],
             "vistas": [{"sujeto": "tau Cet", "tipo": "star", "fecha": "2026-08-29",
                         "fuente": "pdf"}]},
            "# 2015MNRAS.447.1984D\n\n"
            "## Traducción del abstract\nPresentamos nuestro método.\n\n"
            "## Vista — tau Cet\nLa perilla del contraste se ajusta así.\n")
    link_from_log(toy_vault, "2015MNRAS.447.1984D")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Fuga de implementación")
    assert "2015MNRAS.447.1984D" in sec and "perilla" in sec, sec
    # la traducción, en la MISMA nota, no aparece: la exención es por sección, no por nota
    assert "Presentamos nuestro" not in sec, sec


def test_vista_fechada_sin_fuente_en_disco_es_backlog(toy_vault, capsys):
    """#217, el punto abierto — una nota puede quedar con una vista `fuente: pdf`, con citas por
    página, y SIN fuente en disco: `verify-citations` no puede contrastarla nunca más. El ancla de
    fuente (D-20) no lo ve —el archivo no cambió, DESAPARECIÓ— y `## Citas no verificables` mira
    los bibcodes citados desde conceptos/queries, no los pares ya verificados de una ficha."""
    mk_note(cfg.PAPERS, "2021PASP..133g4501V",
            {"bibcode": "2021PASP..133g4501V", "tags": ["paper"], "stars": ["tau Cet"],
             "vistas": [{"sujeto": "tau Cet", "tipo": "star", "fecha": "2026-08-29",
                         "fuente": "pdf"}]},
            "# 2021PASP..133g4501V\n\n## Vista — tau Cet\nDice X.\n")
    link_from_log(toy_vault, "2021PASP..133g4501V")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "ya no es re-verificable")
    assert "2021PASP..133g4501V" in sec, rep
    assert rc == 0, "es backlog: no bloquea"


def test_vista_con_su_txt_en_disco_no_es_hallazgo(toy_vault, capsys):
    """#217 — el simétrico: mientras la fuente esté, no hay nada que reportar."""
    (cfg.FULLTEXT / "tau-ceti").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "tau-ceti" / "2021PASP..133g4501V.txt").write_text("x", encoding="utf-8")
    mk_note(cfg.PAPERS, "2021PASP..133g4501V",
            {"bibcode": "2021PASP..133g4501V", "tags": ["paper"], "stars": ["tau Cet"],
             "vistas": [{"sujeto": "tau Cet", "tipo": "star", "fecha": "2026-08-29",
                         "fuente": "pdf"}]},
            "# 2021PASP..133g4501V\n\n## Vista — tau Cet\nDice X.\n")
    link_from_log(toy_vault, "2021PASP..133g4501V")
    _rc, rep = run_lint_reporte(capsys)
    assert "2021PASP..133g4501V" not in _seccion(rep, "ya no es re-verificable")


# ── #216 · duplicado sin doi ni arxiv_id ─────────────────────────────────────

_ABS = ("we present espresso observations of wasp-166 b and report a tentative detection of "
        "sodium and lithium in its atmosphere. the transmission spectrum was extracted with a "
        "standard telluric correction and compared against forward models spanning a range of "
        "temperatures and metallicities, with the residuals analysed at high spectral resolution.")


def _paper_sin_id(stem, abstract, toy_vault, **fm):
    mk_note(cfg.PAPERS, stem,
            {"bibcode": stem, "tags": ["paper"], "stars": ["tau Cet"],
             "doi": None, "arxiv_id": None, **fm},
            f"# {stem}\n\n## Abstract\n{abstract}\n")


def test_duplicado_sin_identificador_es_backlog(toy_vault, capsys):
    """#216 — D-19 identifica por `doi`/`arxiv_id`, y la clase de fuentes donde el duplicado es MÁS
    probable es la que no tiene ninguno: resúmenes de congreso, tesis, material pre-DOI. Medido en
    `ica`: 6 de 52 core sin identificador (12 % invisible al chequeo) y ahí un duplicado real."""
    _paper_sin_id("2023eas..conf.1090L", _ABS, toy_vault)
    _paper_sin_id("2023spfi.confE..19L", _ABS, toy_vault)
    link_from_log(toy_vault, "2023eas..conf.1090L", "2023spfi.confE..19L")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Posible duplicado SIN doi ni arxiv_id")
    assert "2023eas..conf.1090L" in sec and "2023spfi.confE..19L" in sec, rep
    assert rc == 0, "backlog: REPORTA y no fusiona — la decisión es del usuario"


def test_duplicado_por_abstract_truncado(toy_vault, capsys):
    """#216 — el caso medido es «el mismo texto palabra por palabra, en otro congreso, y TRUNCADO»,
    así que exigir igualdad exacta lo perdería justo donde el duplicado es más probable."""
    _paper_sin_id("2023eas..conf.1090L", _ABS, toy_vault)
    _paper_sin_id("2023spfi.confE..19L", _ABS[:320], toy_vault)
    link_from_log(toy_vault, "2023eas..conf.1090L", "2023spfi.confE..19L")
    _rc, rep = run_lint_reporte(capsys)
    assert "2023spfi.confE..19L" in _seccion(rep, "Posible duplicado SIN doi ni arxiv_id"), rep


def test_con_doi_no_entra_a_esta_categoria(toy_vault, capsys):
    """#216 — con identificador ya lo mira el detector BLOQUEANTE de D-19: duplicar el hallazgo
    en dos categorías con severidades distintas es cómo una de las dos se deja de mirar."""
    _paper_sin_id("2023eas..conf.1090L", _ABS, toy_vault, doi="10.1/a")
    _paper_sin_id("2023spfi.confE..19L", _ABS, toy_vault, doi="10.1/b")
    link_from_log(toy_vault, "2023eas..conf.1090L", "2023spfi.confE..19L")
    _rc, rep = run_lint_reporte(capsys)
    assert "2023eas..conf.1090L" not in _seccion(rep, "Posible duplicado SIN doi ni arxiv_id")


def test_abstract_placeholder_no_agrupa(toy_vault, capsys):
    """#216 — el piso de largo: `_(no disponible)_` es idéntico en decenas de notas off-ADS y sin
    él la categoría nacería con un hallazgo gigante que no es un duplicado de nada."""
    _paper_sin_id("2023eas..conf.1090L", "_(no disponible)_", toy_vault)
    _paper_sin_id("2023spfi.confE..19L", "_(no disponible)_", toy_vault)
    link_from_log(toy_vault, "2023eas..conf.1090L", "2023spfi.confE..19L")
    _rc, rep = run_lint_reporte(capsys)
    assert "2023eas..conf.1090L" not in _seccion(rep, "Posible duplicado SIN doi ni arxiv_id")


# ── #212 · la vista refuta el reclamo que la trajo ───────────────────────────

def test_reclamo_refutado_por_la_vista_es_backlog(toy_vault, capsys):
    """#212 — el reclamo sembrado era INFALSIFICABLE por la lectura. `stars`/`thesis_links` se
    siembran ANTES de leer y `harvest_views` mergea add-only (bien: protege la extracción de que un
    re-seed la pise), así que la nota quedaba con `thesis_links: [ica]` y una vista adjunta que
    dice, textual, que el paper no tiene nada que ver con ICA. #188 daba dos salidas para un
    reclamo SIN vista y ninguna para el tercer caso: hice la vista y el reclamo es FALSO."""
    mk_note(cfg.PAPERS, "2012MNRAS.421..666G",
            {"bibcode": "2012MNRAS.421..666G", "tags": ["paper"], "thesis_links": ["ica"],
             "vistas": [{"sujeto": "ica", "tipo": "theme", "fecha": "2026-08-29",
                         "fuente": "pdf", "refuta": ["ica"]}]},
            "# 2012MNRAS.421..666G\n\n## Vista — ica\nAporte: Nada. Es álgebra tensorial.\n")
    mk_note(cfg.CONCEPTS / "methods", "ica",
            {"tags": ["concept"], "name": "ica", "confidence": "medium"}, "# ica\n")
    link_from_log(toy_vault, "2012MNRAS.421..666G", "ica")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "REFUTA un reclamo")
    assert "2012MNRAS.421..666G" in sec and "ica" in sec, rep
    assert rc == 0, "backlog: sacar el paper del sujeto lo decide el usuario"


def test_refuta_de_un_sujeto_que_ya_no_reclama_no_es_hallazgo(toy_vault, capsys):
    """#212 — resuelto el reclamo (a mano o con `--drop-core`), la categoría se apaga sola: lo que
    se reporta es la CONTRADICCIÓN viva, no el hecho histórico de haber refutado."""
    mk_note(cfg.PAPERS, "2012MNRAS.421..666G",
            {"bibcode": "2012MNRAS.421..666G", "tags": ["paper"], "stars": ["tau Cet"],
             "vistas": [{"sujeto": "tau Cet", "tipo": "star", "fecha": "2026-08-29",
                         "fuente": "pdf", "refuta": ["ica"]}]},
            "# 2012MNRAS.421..666G\n\n## Vista — tau Cet\nDice X.\n")
    link_from_log(toy_vault, "2012MNRAS.421..666G")
    _rc, rep = run_lint_reporte(capsys)
    assert "2012MNRAS.421..666G" not in _seccion(rep, "REFUTA un reclamo")


def test_refuta_FIRMADO_con_drop_core_sale_de_la_deuda(toy_vault, capsys):
    # @inv INV-160
    """#543 — `--drop-core` deja el reclamo en `stars` a propósito (#116), así que el lint, que sólo
    miraba el frontmatter, pedía para siempre el comando que ya se había corrido. La firma vive en
    `decisiones` del registro por SLUG y el reclamo lleva el NOMBRE: se cruza como en `proposals`
    (#435) y el par firmado se lista aparte (AUD-207), con su motivo."""
    mk_note(cfg.PAPERS, "2023A&A...674A..10H",
            {"bibcode": "2023A&A...674A..10H", "tags": ["paper"], "stars": ["HD 41248"],
             "vistas": [{"sujeto": "HD 41248", "tipo": "star", "fecha": "2026-09-25",
                         "fuente": "pdf", "refuta": ["HD 41248"]}]},
            "# 2023A&A...674A..10H\n\n## Vista — HD 41248\nNo habla de la estrella.\n")
    link_from_log(toy_vault, "2023A&A...674A..10H")
    (cfg.CONFIG / "stars.yaml").write_text("HD 41248:\n  slug: hd_41248\n", encoding="utf-8")
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("hd_41248").write_text(
        "decisiones:\n  2023A&A...674A..10H:\n    decision: descartado\n    origen: sujeto\n"
        "    motivo: polisemia del nombre\n    fecha: '2026-09-25'\n", encoding="utf-8")
    _rc, rep = run_lint_reporte(capsys)
    assert "2023A&A...674A..10H" not in _seccion(rep, "REFUTA un reclamo"), "firmado: no es deuda"
    firm = _seccion(rep, "ya FIRMADO")
    assert "2023A&A...674A..10H" in firm and "polisemia" in firm, "visible y aparte, con el motivo"
    # #628 — con el reclamo quitado a mano la firma NO se silencia (la regla es la de `proposals`)
    nota = cfg.PAPERS / "2023A&A...674A..10H.md"
    nota.write_text(nota.read_text(encoding="utf-8").replace("stars:\n- HD 41248\n", "stars: []\n")
                    .replace("stars: [HD 41248]", "stars: []"), encoding="utf-8")
    assert "HD 41248" not in str(cfg.split_fm(nota.read_text(encoding="utf-8")).get("stars"))
    _rc, rep = run_lint_reporte(capsys)
    assert "2023A&A...674A..10H" in _seccion(rep, "ya FIRMADO"), rep


def test_no_verificable_no_tiene_archivo_que_declarar(toy_vault, capsys):
    """#223 — `no verificable por extracción` es propiedad de la FUENTE: la nota de paper no tiene
    PDF ni `.txt` en disco (un `fuente: abstract` de #207, o un paper cuyos artefactos borró
    `--drop-core`), así que su fila **no puede** declarar un archivo — no hay qué hashear.

    El chequeo de #117 la bloqueaba igual, o sea que el contrato exigía nombrar un archivo justo a
    la fila que existe para decir que no lo hay. Medido en un concepto real: 9 filas correctas
    frenando el cierre. Es el mismo criterio con que ese veredicto ya está fuera de
    `VERDICTS_SIN_RESOLVER`."""
    _con_ancla(toy_vault, CUERPO, kind=None, source="",
               verdict="no verificable por extracción").unlink()   # #686: la premisa, cierta
    _rc, rep = run_lint_reporte(capsys)
    # el encabezado de la categoría se imprime siempre (declara su población): lo que no puede
    # haber es un HALLAZGO, y la fila tampoco puede contarse como par vencido
    assert "2020citC...1..1C" not in _seccion(rep, "no declara contra qué archivo"), rep
    assert _n_vencidos(rep) == 0
    cat = lint.collect().por_clave("verif_sin_archivo")
    assert cat is not None and not cat.items, cat.items
    # ⚠ el exit del fixture NO sirve acá: sin `git` la categoría «⛔ No evaluado» bloquea siempre
    # (D-43), así que se mide la categoría, que es lo que este fix cambia.


def test_686_no_verificable_REABRE_el_par_cuando_llega_el_archivo(toy_vault, capsys):
    """#686 (AUD-696) — `no verificable por extracción` dice «la fuente no tiene PDF ni `.txt`»
    (#223); vale mientras esa premisa vale. Cuando el archivo llega, la fila no cierra el par:
    nadie lo juzgó contra la fuente que ahora existe, así que sale **sin verificar** en
    `--cierre` (no `no-soportada`: no hubo juez).  @inv INV-161"""
    ft = _con_ancla(toy_vault, CUERPO, kind=None, source="",
                    verdict="no verificable por extracción")
    ft.unlink()
    _rc, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 0, "sin archivo, la fila cierra el par (AUD-659)"
    ft.write_text("El período es de 40 días.\n", encoding="utf-8")   # llega, y contradice
    _rc, rep = run_lint_reporte(capsys)
    assert _n_vencidos(rep) == 1, rep
    cat = lint.collect(cierre=True).por_clave("stale_pairs")
    assert [i for i in cat.items if "2020citC...1..1C" in str(i) and "sin verificar" in str(i)], \
        cat.items


def test_la_exencion_no_alcanza_a_los_otros_veredictos(toy_vault, capsys):
    """#223 — el recorte: `soportada` SÍ tiene que declarar su archivo. Sin este límite la exención
    apagaría el detector entero, que es lo que #117 existe para no permitir."""
    _con_ancla(toy_vault, CUERPO, kind=None, verdict="soportada")
    rc, rep = run_lint_reporte(capsys)
    assert "2020citC...1..1C" in _seccion(rep, "no declara contra qué archivo"), rep
    assert rc == 1


# ── #227 · la FORMA del artefacto ────────────────────────────────────────────

def test_fila_de_tabla_que_no_renderiza_bloquea(toy_vault, capsys):
    """#227 — una fila con más celdas que su encabezado NO se renderiza: GFM descarta el excedente,
    así que el contenido es invisible para el lector mientras toda herramienta que parsea el archivo
    sí lo ve. Medido en una nota real: dos filas de `## Régimen de validez` fusionadas en una línea
    por un empalme (9 celdas en una tabla de 4), y la fila perdida era un par **verificado** — la
    nota certificaba como chequeada una afirmación que su propio artefacto no muestra.  @inv INV-149"""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\n| A | B |\n|---|---|\n| uno | dos |\n| tres | cuatro | cinco | seis |\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "fila de tabla que NO renderiza")
    assert "nota" in sec and "4 celda(s)" in sec, rep
    assert rc == 1, "bloqueante: es contenido que el lector no ve"


def test_una_tabla_bien_formada_no_es_hallazgo(toy_vault, capsys):
    """#227 — el simétrico, y con el escape de INV-99: un `\\|` dentro de una celda no la parte."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\n| A | B |\n|---|---|\n| uno | dos |\n| con \\| barra | otra |\n")
    link_from_log(toy_vault, "nota")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "fila de tabla que NO renderiza"), rep


def test_486_la_tabla_PARTIDA_por_una_linea_en_blanco_bloquea(toy_vault, capsys):
    """#486 — una tabla es una tabla por su ENCABEZADO: las filas que quedan del otro lado de una
    línea en blanco no tienen contra qué compararse, así que pasaban limpias por TODOS los chequeos
    de tabla (#227 compara contra un encabezado que ahí no existe) y el lector ve un párrafo con
    `|` literales. Medido en una bóveda real: 17 filas en 2 notas de 287 con `lint` en rc 0, y dos
    condiciones `acota` dadas por RESUELTAS apuntando a filas que no se leen."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\n| A | B |\n|---|---|\n| uno | dos |\n\n| tres | cuatro |\n| cinco | seis |\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "fila de tabla que NO renderiza")
    assert "nota" in sec and "2 fila(s)" in sec and "línea en blanco" in sec, rep
    assert rc == 1, "bloqueante: es contenido que el lector no ve, como #227"


def test_486_una_tabla_entera_y_una_en_un_fence_no_son_hallazgo(toy_vault, capsys):
    """El simétrico: la tabla bien formada no dispara, y una tabla DENTRO de un bloque de código es
    un ejemplo, no un artefacto — reportarla sería pedir que se arregle lo que no se renderiza a
    propósito."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\n| A | B |\n|---|---|\n| uno | dos |\n\n```\n| x | y |\n| 1 | 2 |\n```\n")
    link_from_log(toy_vault, "nota")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "fila de tabla que NO renderiza"), rep


def test_backtick_sin_cerrar_es_backlog(toy_vault, capsys):
    """#227 — un `` ` `` abierto se traga el texto que sigue. Medido: uno abierto en la línea 104
    cuyo siguiente backtick estaba en la **372**."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nUn párrafo que abre un `inline-code y nunca lo cierra, y sigue hablando de\n"
            "otras cosas durante un buen rato sin cerrarlo jamás en ningún lado.\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    assert "sin cerrar" in _seccion(rep, "Forma del artefacto: marcador"), rep
    assert rc == 0, "backlog: molesta, no oculta"


def test_una_formula_envuelta_no_dispara(toy_vault, capsys):
    """#227, el recorte que hace usable la categoría: las notas van hard-wrapped a ~100 columnas, así
    que un `$…$` cruza el salto de línea con toda naturalidad. Contar por LÍNEA daba 5 falsos
    positivos en la primera nota real probada; se cuenta por PÁRRAFO."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl paso itera con $w_i^{+} = E[X g(w_i^T X)] -\n"
            "E[g'(w_i^T X)] w_i$ hasta converger.\n")
    link_from_log(toy_vault, "nota")
    _rc, rep = run_lint_reporte(capsys)
    assert "sin cerrar" not in _seccion(rep, "Forma del artefacto: marcador"), rep


def test_parrafo_duplicado_es_backlog(toy_vault, capsys):
    """#227 — un empalme duplica un párrafo y nadie lo nota. ⚠ Se compara el ARRANQUE: el caso
    medido venía duplicado **con dos finales distintos**, y la igualdad exacta lo perdería justo
    donde la edición fallida es más probable."""
    p = ("⚠ Que el defecto sea estructural no implica que el método lo arregle en datos reales, y "
         "el único paper del corpus que lo mide contra verdad conocida encuentra que ")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            f"# nota\n\n{p}sí, con S/N alto.\n\nOtro párrafo en el medio del todo.\n\n{p}no, por "
            "debajo de un umbral.\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    assert "párrafo repetido" in _seccion(rep, "Forma del artefacto: marcador"), rep
    assert rc == 0


#: #349 · el bloque de ejes que **cada vista** estampa por su cuenta: idénticos por construcción,
#: porque la lente es la misma y la fuente calló los mismos ejes en las dos lecturas.
_EJES_VACIOS = ("**Ejes:**\n\n- **rv:** _(sin datos)_\n- **activity:** _(sin datos)_\n"
                "- **planet:** _(sin datos)_\n- **discovery:** _(sin datos)_\n"
                "- **method:** _(sin datos)_\n- **detection:** _(sin datos)_\n")


def test_dos_vistas_con_el_mismo_eje_vacio_no_es_duplicado(toy_vault, capsys):
    """#349 — el detector marcaba como daño lo que **estampa el framework**. Con varias vistas
    (#239) cada una escribe su línea estructural y son idénticas por construcción: medido en una
    bóveda real, 7 hallazgos y los 7 falsos. Cada `## Vista` es su propio ámbito."""
    paper_con_vista(toy_vault, vistas=[{"sujeto": "Estrella Test", "tipo": "star"},
                                       {"sujeto": "s_index", "tipo": "theme"}],
                    body=(f"## Vista — Estrella Test\n\n{_EJES_VACIOS}\n"
                          f"## Vista — s_index\n\n{_EJES_VACIOS}"))
    link_from_log(toy_vault, "2020vis....1V")
    rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Forma del artefacto: marcador")
    assert "párrafo repetido" not in seccion, seccion
    assert rc == 0, rep


def test_parrafo_repetido_DENTRO_de_una_vista_sigue_siendo_hallazgo(toy_vault, capsys):
    """#349, la mitad que no se afloja: acotar el ámbito a la vista no puede apagar el caso real.
    El mismo párrafo dos veces **en la misma vista** es el empalme de #227, y se sigue reportando.
    ⚠ Y `### Lente — <énfasis>` (#239) es otro ámbito: la segunda lectura del mismo sujeto vive
    dentro de la `## Vista` y no se compara contra la primera."""
    p = ("⚠ Que el defecto sea estructural no implica que el método lo arregle en datos reales, y "
         "el único paper del corpus que lo mide contra verdad conocida encuentra que ")
    paper_con_vista(toy_vault,
                    vistas=[{"sujeto": "Estrella Test", "tipo": "star"},
                            {"sujeto": "Estrella Test", "tipo": "star",
                             "enfasis": "segunda lectura"}],
                    body=(f"## Vista — Estrella Test\n\n{p}sí, con S/N alto.\n\n"
                          f"Otro párrafo en el medio del todo.\n\n{p}no, bajo un umbral.\n\n"
                          f"### Lente — segunda lectura\n\n{p}sí, con S/N alto.\n"))
    link_from_log(toy_vault, "2020vis....1V")
    rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Forma del artefacto: marcador")
    assert seccion.count("párrafo repetido") == 1, seccion
    assert rc == 0, rep


def test_alias_con_nota_propia_bloquea(toy_vault, capsys):
    """#229 — la exención por `versions[]` es incondicional y eso APAGA los dos detectores de
    identidad sobre una nota VIVA. Medido: una nota usó `versions[]` para decir «no son duplicados,
    se conservan los dos» —lo contrario de lo que el campo significa en D-19— y con eso dejó a una
    de las 4 notas sin `doi` ni `arxiv_id` (la población que #216 existe para cubrir) fuera de los
    dos chequeos, para siempre, mientras el lint declaraba «sobre 32 notas» mirando 31."""
    mk_note(cfg.PAPERS, "2023MNRAS.521.1233L",
            {"bibcode": "2023MNRAS.521.1233L", "tags": ["paper"], "stars": ["tau Cet"],
             "versions": [{"bibcode": "2022eas..conf.1709L", "nota": "se conserva como nota propia"}]},
            "# a\n")
    mk_note(cfg.PAPERS, "2022eas..conf.1709L",
            {"bibcode": "2022eas..conf.1709L", "tags": ["paper"], "stars": ["tau Cet"]}, "# b\n")
    link_from_log(toy_vault, "2023MNRAS.521.1233L", "2022eas..conf.1709L")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "listado en `versions[]` que TIENE su propia nota")
    assert "2022eas..conf.1709L" in sec and "2023MNRAS.521.1233L" in sec, rep
    assert rc == 1


def test_alias_sin_nota_sigue_exento(toy_vault, capsys):
    """#229, el recorte — el caso legítimo de D-19 (el bibcode viejo del preprint, sin nota) no se
    toca: sigue exento y no es hallazgo. Sin este límite el arreglo rompería la consolidación."""
    mk_note(cfg.PAPERS, "2026RASTI...5ag038F",
            {"bibcode": "2026RASTI...5ag038F", "tags": ["paper"], "stars": ["tau Cet"],
             "versions": [{"bibcode": "2026arXiv260528635F", "tipo": "eprint"}]}, "# a\n")
    link_from_log(toy_vault, "2026RASTI...5ag038F")
    rc, rep = run_lint_reporte(capsys)
    assert "2026arXiv260528635F" not in _seccion(rep, "listado en `versions[]` que TIENE"), rep
    assert rc == 0


# ── #233 / #234 / #236 · lo que el estampador da vs lo que la nota publica ───

def test_faceta_con_token_corto_sin_frontera(toy_vault, capsys):
    """#236 — un token alfabético corto sin `\\b` matchea DENTRO de otra palabra. Medido: `expres`
    (por el espectrógrafo EXPRES) entraba por «Venus Express» y «expressed», `neid` por el apellido
    «Schneider»; 4 de 32 papers vivos eran core por accidente. El falso positivo de una faceta NO
    deja rastro —el paper entra, se baja, se lee y se sintetiza—, así que sólo se ve mirando QUÉ
    matcheó."""
    obj = dict(cfg.load_objective())
    obj["relevance"] = dict(obj.get("relevance", {}),
                            facets={"rv": r"radial velocit|EXPRES|\bCCF\b"})
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "token corto sin")
    assert "EXPRES" in sec and "CCF" not in sec, rep
    assert rc == 0, "backlog: es una recomendación, no una violación"


def test_la_faceta_nombra_la_palabra_que_la_disparo(toy_vault, capsys):
    """#236, la mitad que la vuelve accionable — el token solo es una sospecha; la palabra dentro de
    la que cayó es la evidencia. Sin esto el operador lee «rv» en un probe y no puede saber que fue
    «Schneider»."""
    (cfg.ROOT / "build" / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.ROOT / "build" / "ica" / "ads.json").write_text(json.dumps({"records": [
        {"title": "Venus Express observations", "abstract": "as expressed by Schneider"}]}),
        encoding="utf-8")
    obj = dict(cfg.load_objective())
    obj["relevance"] = dict(obj.get("relevance", {}), facets={"rv": r"radial velocit|EXPRES"})
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    _rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "token corto sin")
    assert "Express" in sec or "expressed" in sec, sec


def test_salvedad_decidible_en_prosa_es_backlog(toy_vault, capsys):
    """#234 — #213 le dio a la afirmación decidible una forma estructurada y un `grep`; lo que no le
    dio es nada que haga que el extractor la use. Medido: **0 de 43** extracciones emitieron una
    salvedad estructurada y una salvedad FALSA volvió a colarse."""
    mk_note(cfg.PAPERS, "2020citC...1..1C",
            {"bibcode": "2020citC...1..1C", "tags": ["paper"], "stars": ["tau Cet"]},
            "# a\n\n**Salvedades:**\n\n- el `.txt` de pdftotext no los contiene, así que el valor "
            "salió de la figura\n")
    link_from_log(toy_vault, "2020citC...1..1C")
    rc, rep = run_lint_reporte(capsys)
    assert "2020citC...1..1C" in _seccion(rep, "un script podría decidir"), rep
    assert "2020citC...1..1C" in _seccion(rep, "sin la marca de #213"), rep
    assert rc == 0


def test_una_salvedad_de_juicio_no_dispara(toy_vault, capsys):
    """#234, el recorte: heurística de alta señal. «la Fig. 3 es difícil de leer» no la decide
    ningún script, y marcarla ahogaría el caso real."""
    mk_note(cfg.PAPERS, "2020citC...1..1C",
            {"bibcode": "2020citC...1..1C", "tags": ["paper"], "stars": ["tau Cet"]},
            "# a\n\n**Salvedades (⚠ NO VERIFICADAS — juicio del extractor):**\n\n"
            "- la Fig. 3 es difícil de leer y el valor se estimó a ojo\n")
    link_from_log(toy_vault, "2020citC...1..1C")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020citC...1..1C" not in _seccion(rep, "un script podría decidir"), rep
    assert "2020citC...1..1C" not in _seccion(rep, "sin la marca de #213"), rep


def test_cabecera_de_estado_desfasada_es_backlog(toy_vault, capsys):
    """#233 — nadie compara la cabecera que la nota PUBLICA con la que el estampador daría hoy.
    `estado_line` y el lint comparten la regla de la fecha (AUD-136), pero ningún chequeo cruza «lo
    que se publicó» con «lo que se produciría». Medido: una nota publicaba DOS de las tres fechas
    obligatorias habiendo pasado el gate de cierre, y el estampador daba la correcta."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "facet": "independent component"}})
    cfg.save_busqueda("ica", {"fecha": "2026-08-28", "query": "q", "rows": 10, "n_found": 951,
                              "n_total": 951, "n_core": 52, "bibcodes": []})
    mk_note(cfg.CONCEPTS / "methods", "ica",
            {"tags": ["concept"], "name": "ica", "confidence": "medium"},
            "# ica\n\n> _Generado con Almagesto v1.0_\n> _Estado — búsqueda 1999-01-01 (0 → 0 core)._\n")
    link_from_log(toy_vault, "ica")
    rc, rep = run_lint_reporte(capsys)
    assert "ica" in _seccion(rep, "Cabecera `> _Estado"), rep
    assert rc == 0, "backlog: la nota es válida, lo que falta es re-estampar"


def test_cabecera_al_dia_no_es_hallazgo(toy_vault, capsys):
    """#233, el simétrico: con la cabecera que el estampador produce, no hay hallazgo."""
    import make_notes as mn
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "facet": "independent component"}})
    cfg.save_busqueda("ica", {"fecha": "2026-08-28", "query": "q", "rows": 10, "n_found": 951,
                              "n_total": 951, "n_core": 52, "bibcodes": []})
    dest = cfg.CONCEPTS / "methods" / "ica.md"
    mk_note(cfg.CONCEPTS / "methods", "ica",
            {"tags": ["concept"], "name": "ica", "confidence": "medium"},
            "# ica\n\n> _Generado con Almagesto v1.0_\nPLACEHOLDER\n")
    dest.write_text(dest.read_text(encoding="utf-8").replace(
        "PLACEHOLDER", mn.estado_line("ica", dest).rstrip("\n")), encoding="utf-8")
    link_from_log(toy_vault, "ica")
    _rc, rep = run_lint_reporte(capsys)
    assert "ica" not in _seccion(rep, "Cabecera `> _Estado"), rep


def test_marca_de_verificar_en_el_pdf_es_backlog(toy_vault, capsys):
    """#225 — la cuarta marca en línea. Una afirmación que una auditoría de ficha no pudo cerrar
    queda marcada EN LA NOTA, no en un reporte que se pierde: visible para el consumidor, sin
    destruir la afirmación (puede ser cierta), y levantada por el lint hasta que alguien la
    verifique. Misma doctrina que `⛔retractada` y `⚠desactualizado`: hacer visible, no borrar."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl umbral es $S/N=800$ ⚠verificar en el PDF (la página citada no lo trae, "
            "2026-08-29).\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    assert "nota" in _seccion(rep, "Marcada para chequear contra el PDF"), rep
    assert rc == 0, "backlog: la afirmación puede ser cierta; la marca la hace visible"


def test_sin_la_marca_no_hay_hallazgo(toy_vault, capsys):
    """#225, el simétrico — la categoría existe para la deuda ABIERTA: sacada la marca (porque
    alguien la verificó), el hallazgo desaparece solo."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl umbral es $S/N=800$ ([[2020citC...1..1C]], p. 6).\n")
    mk_note(cfg.PAPERS, "2020citC...1..1C", {"bibcode": "2020citC...1..1C", "tags": ["paper"],
                                             "stars": ["tau Cet"]}, "# p\n")
    link_from_log(toy_vault, "nota", "2020citC...1..1C")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "Marcada para chequear contra el PDF"), rep


def _paper_con_txt(bib: str, texto: str, extra: dict | None = None):
    """Una nota de paper con su `.txt` en disco — el par que el chequeo de #220 necesita."""
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["tau Cet"],
                              **(extra or {})}, "# p\n")
    d = cfg.FULLTEXT / "tau-cet"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{bib}.txt").write_text(texto, encoding="utf-8")


def test_cita_que_no_esta_en_el_txt_es_hallazgo(toy_vault, capsys):
    """#220 — la cita textual es una afirmación DECIDIBLE sobre un archivo, y hoy sólo la miraba el
    fan-out (juicio de LLM, que la deja pasar: el contenido está respaldado aunque las palabras no
    sean las del paper). Medido: seis misquotes con veredicto `soportada`, uno invirtiendo el
    sentido de la oración."""
    _paper_con_txt("2023A&A...675A.187O",
                   "real-world systematics that are not orthogonal might become entangled\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl paper advierte que «real-world systematics do not become orthogonal and "
            "might become entangled» ([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" in _seccion(rep, "no está en su fuente"), rep


def test_la_cita_verbatim_no_dispara(toy_vault, capsys):
    """#220, el simétrico — la misma cadena tal cual la dice el paper (con el salto de línea y el
    guión de corte que mete `pdftotext`, que la normalización declarada une) no es hallazgo."""
    _paper_con_txt("2023A&A...675A.187O",
                   "real-world systematics that are not ortho-\ngonal might become entangled\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl paper advierte que «real-world systematics that are not orthogonal might "
            "become entangled» ([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "no está en su fuente"), rep


def test_una_de_las_dos_fuentes_alcanza(toy_vault, capsys):
    """#220 — se marca sólo si NINGUNA fuente citada en el bloque la tiene: un párrafo que cita dos
    papers puede legítimamente entrecomillar a uno solo, y marcar al otro sería inventar un defecto."""
    _paper_con_txt("2023A&A...675A.187O", "agnostic to the origin of the systematics involved\n")
    _paper_con_txt("2025A&A...696A.152O", "nada que ver con la cita de al lado\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nEl método es «agnostic to the origin of the systematics involved» "
            "([[2023A&A...675A.187O]]), y lo replica ([[2025A&A...696A.152O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O", "2025A&A...696A.152O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "no está en su fuente"), rep


def test_la_cita_de_la_PROPIA_nota_no_se_juzga_contra_el_vecino(toy_vault, capsys):
    """#394 — el simétrico de #373, que `contrast` ya tenía y este gate no.

    En una nota de PAPER el bibcode **es la nota**, no un `[[wikilink]]`, así que la transcripción
    de su `## Vista` se juzgaba contra el `.txt` del vecino —que en esa frase es una MENCIÓN—.
    Medido en una bóveda real: 5 de 19 hallazgos de esta categoría eran palabras del propio paper,
    3 verbatim en su propio `.txt`, y la misma cita salía limpia en `contrast --validar`: dos
    veredictos sobre una cita es la divergencia que #324 declaró prohibida.

    ⚠ El bibcode propio se SUMA, no reemplaza: el test hermano de abajo cubre esa mitad."""
    _paper_con_txt("2012embc.conf..101A",
                   "the artefact subspace is estimated from a clean calibration segment\n")
    _paper_con_txt("2014Artoni", "nada que ver con la frase que transcribe la vista de al lado\n")
    mk_note(cfg.PAPERS, "2012embc.conf..101A",
            {"bibcode": "2012embc.conf..101A", "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Vista — ica\n\nDice «the artefact subspace is estimated from a clean "
            "calibration segment», sobre lo que después construye [[2014Artoni]].\n")
    link_from_log(toy_vault, "nota", "2012embc.conf..101A", "2014Artoni")
    _rc, rep = run_lint_reporte(capsys)
    assert "2012embc" not in _seccion(rep, "no está en su fuente"), rep


def test_el_bibcode_propio_se_SUMA_a_los_adyacentes_y_no_los_reemplaza(toy_vault, capsys):
    """#394, la otra mitad — y la que decide entre arreglar y romper.

    Si el bibcode propio *reemplazara* a los adyacentes en vez de sumarse, una nota de paper que
    entrecomilla legítimamente al vecino («sobre esto se construye…») quedaría juzgada contra su
    propio `.txt`, donde esa frase no está: el falso positivo cambiaría de dirección en vez de
    desaparecer. Es el modo de falla de #325 dentro de una nota de paper, y lo que la docstring de
    `with_own_bibcode` llama «suma, nunca reemplaza».

    Mutación que lo mata: `_bibs = [_propio]` en lugar de `cfg.with_own_bibcode(_bibs, _propio)`."""
    _paper_con_txt("2012embc.conf..101A",
                   "nada de lo que la vista entrecomilla vive en el txt de esta nota\n")
    _paper_con_txt("2014Artoni",
                   "the calibration segment must be free of ocular and muscular artefacts\n")
    mk_note(cfg.PAPERS, "2012embc.conf..101A",
            {"bibcode": "2012embc.conf..101A", "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Vista — ica\n\nSobre esto se construye [[2014Artoni]], que pide que "
            "«the calibration segment must be free of ocular and muscular artefacts».\n")
    link_from_log(toy_vault, "nota", "2012embc.conf..101A", "2014Artoni")
    _rc, rep = run_lint_reporte(capsys)
    assert "2012embc" not in _seccion(rep, "no está en su fuente"), rep


def test_ocr_se_declara_no_evaluable(toy_vault, capsys):
    """#220, el tercer estado — con `fulltext_source: ocr` el fallo es esperable (el OCR erra
    símbolos). Se DECLARA, en su propia categoría, en vez de contarse en contra: es la doctrina D-43
    dentro del detector. ⚠ `eprint` salió de la exención en #275, y tiene su propio test."""
    _paper_con_txt("2023A&A...675A.187O", "texto ocreado que no matchea nada de la nota\n",
                   {"fulltext_source": "ocr"})
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nDice «a phrase long enough to be worth checking against the source file» "
            "([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "no está en su fuente"), rep
    assert "nota" in _seccion(rep, "NO EVALUABLE"), rep


def test_eprint_ya_no_exime_del_chequeo_de_cita(toy_vault, capsys):
    """#275 — la exención por `pdf_source: eprint` cubría **45 de 49** papers de una ficha real y
    dejaba el chequeo con población CERO: 66 citas, 0 evaluadas, y un `(0)` que se lee verde.

    Desde #205 el `.txt` se deriva del MISMO PDF eprint que el extractor abrió, y #220 no pregunta
    «¿este valor coincide con el publicado?» —ahí `eprint` sí es salvedad, y sigue rigiendo para
    `verify-citations`— sino «¿esta cadena está en el archivo que se leyó?», que es igual de
    decidible sobre un preprint."""
    _paper_con_txt("2023A&A...675A.187O", "el preprint dice otra cosa completamente distinta\n",
                   {"pdf_source": "eprint"})
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nDice «a phrase long enough to be worth checking against the source file» "
            "([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" in _seccion(rep, "no está en su fuente"), rep
    assert "nota" not in _seccion(rep, "NO EVALUABLE"), rep


def test_cita_de_un_txt_a_dos_columnas_no_es_hallazgo(toy_vault, capsys):
    """#275 — en un `.txt` de `pdftotext -layout` cada línea física lleva la columna 1, la canaleta
    y la columna 2, así que el texto plano **interleava** y ninguna cita de más de una línea se
    encuentra. Se busca por columna (`cfg.source_texts`)."""
    _paper_con_txt("2023A&A...675A.187O",
                   "the temporal variance of the residual ACF is        The Whittle approximation\n"
                   "between 2.5 and 4.5 orders of magnitude            applies only in the case of\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nDice «the temporal variance of the residual ACF is between 2.5 and 4.5 "
            "orders of magnitude» ([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" not in _seccion(rep, "no está en su fuente"), rep


def test_el_empalme_por_la_canaleta_NO_pasa_como_verbatim(toy_vault, capsys):
    """La dirección peligrosa de #275, pineada desde #46: la frase que cruza la canaleta —fin de la
    columna 1 + arranque de la columna 2— **no la escribió nadie**. Buscar también en el texto plano
    «por las dudas» la haría pasar como verbatim."""
    _paper_con_txt("2023A&A...675A.187O",
                   "the temporal variance of the residual ACF is        The Whittle approximation\n"
                   "between 2.5 and 4.5 orders of magnitude            applies only in the case of\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nDice «the residual ACF is The Whittle approximation applies only» "
            "([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "nota" in _seccion(rep, "no está en su fuente"), rep


def test_la_poblacion_del_chequeo_de_citas_son_las_citas(toy_vault, capsys):
    """INV-40 dentro de #275: la categoría declaraba «sobre N notas», así que un cero sobre
    población efectiva CERO se leía como veredicto. La población son las citas evaluables."""
    _paper_con_txt("2023A&A...675A.187O", "a phrase long enough to be worth checking against the "
                                          "source file\n")
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\nDice «a phrase long enough to be worth checking against the source file» "
            "([[2023A&A...675A.187O]]).\n")
    link_from_log(toy_vault, "nota", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "sobre 1 citas «…»" in rep, rep


def _cabecera(toy_vault, stem="nota-verif"):
    """La línea canónica que da la tabla del hermano — el mismo código que la lee (INV-81/#344)."""
    return lb.verif_summary(lb.verif_rows(toy_vault.CONCEPTS / "methods" / f"{stem}.md"))


def _con_evidencia(toy_vault, celda: str) -> None:
    """La tabla de `_con_ancla` con la columna `Evidencia` puesta y su celda cargada (#226).

    ⚠ Se escribe en el HERMANO (#344): desde 1.165.0 la tabla no vive en la nota."""
    h = _hermano(toy_vault)
    t = h.read_text(encoding="utf-8")
    t = t.replace("| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |",
                  "| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | Condición |")
    t = t.replace("|---|---|---|---|---|---|---|", "|---|---|---|---|---|---|---|---|")
    t = t.replace("| soportada | ", f"| soportada | {celda} | ")
    h.write_text(t, encoding="utf-8")


def test_evidencia_truncada_es_hallazgo(toy_vault, capsys):
    """#226 — truncar `Evidencia`/`Condición` tira el output más valioso del fan-out y NO se
    recupera desde la nota: una fila real cortaba en «(a) la calibración sintética…» y nunca llegaba
    a (b). Medido: 81 de 99 `Evidencia` y 79 de 99 `Condición` cortadas a 191 caracteres."""
    _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (p. 628) omite dos condiciones más del montaje: (a) la…')
    _, rep = run_lint_reporte(capsys)
    assert "quedó cortada" in rep, rep
    assert lint.collect().por_clave("verif_truncada").severidad == lint.SEV_BACKLOG


def test_evidencia_sin_localizador_se_declara_NO_EVALUABLE(toy_vault, capsys):
    """#226, la mitad que apagaba otro chequeo: al truncar `Evidencia` se va el `p. N` del final, y
    el cruce de #122 sólo dispara `if _locs and …`. Con `_locs` vacío no reportaba NADA — 62 de 90
    filas de una nota real, o sea un cero que se lee como verde sobre el 69 %. Sub-disparo
    silencioso: acá se DECLARA (D-43)."""
    _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"una cita sin ningún localizador"')
    _, rep = run_lint_reporte(capsys)
    assert "no trae localizador" in rep, rep
    assert lint.collect().por_clave("verif_localizador").items == (), \
        "no es un localizador que contradice: es que no hay ninguno — son categorías distintas"


def test_evidencia_con_localizador_coherente_no_dispara_ninguna(toy_vault, capsys):
    """#226, el simétrico — la fila completa, con su localizador y sin truncar, no cae en ninguna de
    las dos categorías nuevas."""
    _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (`.txt` L120)')
    _, rep = run_lint_reporte(capsys)
    res = lint.collect()
    assert res.por_clave("verif_truncada").items == (), rep
    assert res.por_clave("verif_sin_localizador").items == (), rep


def _con_condicion(toy_vault, celda: str) -> None:
    """La tabla de `_con_ancla` con la celda `Condición` cargada (#221) — en el hermano (#344)."""
    h = _hermano(toy_vault)
    h.write_text(h.read_text(encoding="utf-8").replace("| — |", f"| {celda} |"), encoding="utf-8")


def test_condicion_sin_clasificar_es_hallazgo(toy_vault, capsys):
    """#221 — el fan-out puebla `condicion` al 89 % de los pares (86 de 96 medidos), así que
    «resolvé cada condición no vacía» no es una lista de trabajo: es la nota entera, y se deja de
    cumplir EN SILENCIO. El vocabulario cerrado separa la que obliga a editar de la que no."""
    _con_ancla(toy_vault, CUERPO)
    _con_condicion(toy_vault, "el S/N está medido en el continuo a 4000 Å")
    _, rep = run_lint_reporte(capsys)
    assert "no declara si" in rep, rep
    assert lint.collect().por_clave("cond_sin_clasificar").severidad == lint.SEV_BACKLOG


def test_condicion_clasificada_y_condicion_vacia_no_disparan(toy_vault, capsys):
    """#221, los dos simétricos: la clasificada está resuelta, y la vacía no tiene nada que
    clasificar — confundirlas haría que la categoría marcara toda fila sin condición."""
    _con_ancla(toy_vault, CUERPO)
    _con_condicion(toy_vault, "acota: el umbral 200→75 es para la enana K, no para la G")
    run_lint_reporte(capsys)
    assert lint.collect().por_clave("cond_sin_clasificar").items == ()
    # ⚠ #202 — la celda vacía hay que RE-CREARLA: `_con_condicion` reemplaza `| — |`, que después
    # de la línea de arriba ya no existe, así que un segundo llamado sería un no-op y el test
    # pasaría sin haber probado la rama de la celda vacía.
    _con_ancla(toy_vault, CUERPO)
    run_lint_reporte(capsys)
    assert lint.collect().por_clave("cond_sin_clasificar").items == (), \
        "la celda vacía no tiene nada que clasificar: marcarla sería marcar toda fila sin condición"


def test_pdf_sin_nota_es_el_gemelo_de_108(toy_vault, capsys):
    """#230 — el barrido de #108 mira SÓLO `raw/fulltext/*/*.txt`, así que un PDF sin nota no lo
    veía nadie: el glob de PDFs es para el drift nota→archivo e INV-19 mira directorios de primer
    nivel. Y desde #205 pesa más que su hermano, porque el PDF es la fuente de lectura."""
    (cfg.PDFS / "un-tema").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "un-tema" / "2020colg...1..1C.pdf").write_bytes(b"%PDF-1.4")
    _, rep = run_lint_reporte(capsys)
    assert "2020colg...1..1C.pdf` sin su nota" in rep, rep


def test_fulltext_source_sin_fulltext_es_hallazgo(toy_vault, capsys):
    """#230 — `fulltext: null` + `fulltext_source: pdftotext` afirma CÓMO se extrajo un texto que no
    existe. Es una contradicción sobre el disco y ninguna categoría la cruzaba."""
    mk_note(cfg.PAPERS, "2020huer...1..1H",
            {"bibcode": "2020huer...1..1H", "tags": ["paper"], "stars": ["tau Cet"],
             "fulltext": None, "fulltext_source": "pdftotext"}, "# p\n")
    link_from_log(toy_vault, "2020huer...1..1H")
    _, rep = run_lint_reporte(capsys)
    assert "sin `fulltext`" in rep, rep


def test_pdf_source_SI_sobrevive_al_borrado(toy_vault, capsys):
    """#230, la asimetría deliberada: `pdf_source` no describe un archivo sino la PROCEDENCIA de la
    lectura que ocurrió. Una nota cuelga su salvedad de `pdf_source: eprint` para decir que sus
    citas son contra el preprint; borrarlo al borrar el PDF destruiría la salvedad junto con el
    archivo. El contrato lo declara, así que el par NO es hallazgo."""
    mk_note(cfg.PAPERS, "2020epri...1..1E",
            {"bibcode": "2020epri...1..1E", "tags": ["paper"], "stars": ["tau Cet"],
             "pdf": None, "pdf_source": "eprint"}, "# p\n")
    link_from_log(toy_vault, "2020epri...1..1E")
    _, rep = run_lint_reporte(capsys)
    assert not [l for l in _seccion(rep, "Campos incompletos").splitlines()
                if "2020epri...1..1E" in l and "pdf_source" in l], rep


def test_la_cita_fabricada_del_log_se_reporta(toy_vault, capsys):
    """#238 — `log.md` es append-only por contrato, y está bien; lo que faltaba era la MARCA. Medido:
    una entrada publica como cita textual con página una frase que invierte el sentido de lo que dice
    el paper, y el propio log lo reconoce 268 líneas después. La cita fabricada sigue publicada, sin
    marca y sin puntero a su corrección — el sistema tiene `⚠desactualizado` para un valor y
    `⛔retractada` para una fuente, y nada para una entrada de bitácora refutada."""
    _paper_con_txt("2023A&A...675A.187O",
                   "real-world systematics that are not orthogonal might become entangled\n")
    (cfg.WIKI / "log.md").write_text(
        "# log\n\n## 2026-08-29 — ingest\n\n- dice «real-world systematics do not become orthogonal "
        "and might become entangled» ([[2023A&A...675A.187O]], p. 10)\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "la bitácora entrecomilla" in rep, rep
    motivo = lint.collect().por_clave("cita_log").items[0][1]
    assert "no afirma citas textuales" in motivo and "blockquote" in motivo, \
        "la salida es sacar la cita del log (#391), no marcarla"


def test_la_marca_del_log_YA_NO_exime_la_cita(toy_vault, capsys):
    """⛔ #391 — la marca `⚠ corregido` era una convención en TEXTO LIBRE que decidía un chequeo, así
    que cada consumidor nuevo tenía que aprenderla o la entrada volvía a salir como defecto. Y
    existía por un motivo más de fondo: el `log` llevaba una CITA TEXTUAL, que es una afirmación
    chequeable por máquina en el único lugar de `vault/wiki/` que ninguna capa de verificación
    audita — `verify-citations` va nota por nota y no lee la bitácora.

    La salida no es una marca mejor: es que la cita no viva ahí. Con la marca puesta, la cita
    alterada **sigue siendo un hallazgo**."""
    _paper_con_txt("2023A&A...675A.187O",
                   "real-world systematics that are not orthogonal might become entangled\n")
    (cfg.WIKI / "log.md").write_text(
        "# log\n\n## 2026-08-29 — ingest\n\n- dice «real-world systematics do not become orthogonal "
        "and might become entangled» ([[2023A&A...675A.187O]], p. 10) ⚠ corregido 2026-08-30 → "
        "entrada del 2026-08-30\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "la bitácora entrecomilla" in rep, rep


def test_la_cita_como_MENCION_en_un_blockquote_no_es_deuda(toy_vault, capsys):
    """#387/#391 — la única exención que queda, y es ESTRUCTURAL: sale de `Block.kind`, no de
    olfatear un string. Cubre el caso reflexivo —una entrada que documenta una cita defectuosa tiene
    que citarla para explicarla— sin ninguna convención que aprender."""
    _paper_con_txt("2023A&A...675A.187O",
                   "real-world systematics that are not orthogonal might become entangled\n")
    (cfg.WIKI / "log.md").write_text(
        "# log\n\n## 2026-08-30 — corrección\n\n> la entrada del 2026-08-29 decía «real-world "
        "systematics do not become orthogonal and might become entangled» "
        "([[2023A&A...675A.187O]], p. 10), que invierte el sentido\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "la bitácora entrecomilla" not in rep, rep


def test_el_hub_que_nombra_un_radio_sin_wikilink(toy_vault, capsys):
    """#235 — la convención hub/radio pide que el hub «referencie cada radio explícitamente», y no
    había red: en una bóveda real el radio aparecía una sola vez, como slug entre backticks dentro de
    un bullet. Sin el `[[wikilink]]` el radio no entra al grafo, no cuenta como link entrante para el
    detector de huérfanos, y el hub se lee como si el sub-aspecto no existiera."""
    mk_note(cfg.CONCEPTS / "methods", "noisy-ica", {"tags": ["concept"], "name": "noisy ICA"},
            "# noisy ICA\n\nEl radio de [[ica]].\n")
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["concept"], "name": "ica"},
            "# ica\n\n- el ruido vive en el radio `noisy-ica`\n")
    link_from_log(toy_vault, "ica", "noisy-ica")
    _, rep = run_lint_reporte(capsys)
    assert "noisy-ica" in _seccion(rep, "sin `[[wikilink]]`"), rep


def test_el_hub_que_SI_linkea_el_radio_no_dispara(toy_vault, capsys):
    """#235, el simétrico: nombrarlo entre backticks Y linkearlo es la forma correcta — el backtick
    es la referencia al slug del tema, el wikilink es lo que lo mete en el grafo."""
    mk_note(cfg.CONCEPTS / "methods", "noisy-ica", {"tags": ["concept"], "name": "noisy ICA"},
            "# noisy ICA\n\nEl radio de [[ica]].\n")
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["concept"], "name": "ica"},
            "# ica\n\n- el ruido vive en el radio `noisy-ica` → [[noisy-ica]]\n")
    link_from_log(toy_vault, "ica", "noisy-ica")
    _, rep = run_lint_reporte(capsys)
    assert "ica" not in _seccion(rep, "sin `[[wikilink]]`"), rep


def test_el_bloque_sin_las_tres_subsecciones(toy_vault, capsys):
    """#232 — las tres sub-secciones que la plantilla cierra son el ÚNICO lugar donde queda escrito
    el triage de la corrida. Medido: de 91 condiciones pobladas, 28 declaraban una omisión de la
    nota y nada decía cuáles se juzgaron no vinculantes — el razonamiento se hizo, vivió en `build/`
    (scratch) y no llegó al artefacto que viaja. Van aunque digan «ninguna»: la diferencia entre «no
    hubo» y «nadie miró» es exactamente lo que este framework persigue."""
    _con_ancla(toy_vault, CUERPO)
    _, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "Bloque de verificación incompleto")
    assert "Inferencias declaradas" in sec and "Omisiones en transcripciones" in sec, rep


def test_la_cabecera_del_bloque_publica_los_pares_de_su_tabla(toy_vault, capsys):
    """#232/#344 — los conteos de la cabecera los da el mismo código que lee la tabla (INV-81). A
    mano derivan: la cabecera de un bloque real describía la ronda 1 sobre 96 pares mientras su
    tabla tenía 99, sin decir de dónde salían los 3 nuevos (los agregaron las propias correcciones).

    Desde #344 la tabla vive en OTRO archivo, así que la cabecera es lo único del rastro que viaja
    con la nota: se exige la línea canónica entera, no el fragmento «N pares».  @inv INV-148"""
    _con_ancla(toy_vault, CUERPO)
    nota = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas", "## Verificación de citas\n\n96 pares; 96 soportadas\n", 1),
        encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "1 pares; 1 soportadas" in _seccion(rep, "desincronizada de la tabla de su hermano"), rep


def test_el_bloque_completo_no_dispara(toy_vault, capsys):
    """#232, el simétrico: con las tres sub-secciones y la cabecera que cuadra, no hay hallazgo."""
    _con_ancla(toy_vault, CUERPO)
    nota = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    t = nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas",
        f"## Verificación de citas\n\n{_cabecera(toy_vault)}\n", 1)
    # #280 — las sub-secciones publican el conteo que su propia tabla da, generado por el mismo
    # código que la lee. Sin los fragmentos, la nota es justamente el caso que el issue mide.
    nota.write_text(t + "\nInferencias declaradas (sin cita, por diseño) — 0 marcas en el cuerpo: "
                        "ninguna.\n"
                        "Omisiones en transcripciones: ninguna.\n"
                        "Condiciones perdidas (afirmaciones sobre-generalizadas) — 0 con condición: "
                        "0 `acota` (0 resueltas) / 0 `contextualiza` / 0 sin clasificar: ninguna.\n",
                    encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "nota-verif" not in _seccion(rep, "Bloque de verificación incompleto"), rep


def test_la_subseccion_con_un_conteo_que_su_tabla_desmiente_es_hallazgo(toy_vault, capsys):
    """#280 — INV-81 mecanizó la cabecera y dejó las tres sub-secciones como prosa libre; derivaron
    igual. Medido: «las 20 marcadas `acota`» sobre una tabla con **3**, y 4 de los 5 ejemplos
    citados como `acota` resueltas viven hoy en filas `contextualiza` o vacías."""
    _con_ancla(toy_vault, CUERPO)
    nota = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    t = nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas",
        f"## Verificación de citas\n\n{_cabecera(toy_vault)}\n", 1)
    nota.write_text(t + "\nInferencias declaradas (sin cita, por diseño): ninguna.\n"
                        "Omisiones en transcripciones: ninguna.\n"
                        "Condiciones perdidas — las 20 marcadas `acota` se resolvieron.\n",
                    encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Bloque de verificación incompleto")
    assert "Condiciones perdidas" in seccion, rep
    assert "0 `acota`" in seccion, "el mensaje tiene que traer la línea canónica"


def test_la_subseccion_ausente_no_se_reporta_dos_veces(toy_vault, capsys):
    """Sin la guarda de «presente», la sub-sección que falta genera DOS hallazgos —el de #232 y el
    del conteo— y manda a hacer dos veces el mismo trabajo."""
    _con_ancla(toy_vault, CUERPO)
    nota = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    nota.write_text(nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas",
        f"## Verificación de citas\n\n{_cabecera(toy_vault)}\n", 1),
        encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Bloque de verificación incompleto")
    assert seccion.count("Condiciones perdidas") == 1, seccion


def _nota_con_bloque(toy_vault, stem, cuerpo, ft):
    """Nota-concepto con su bloque de verificación bien formado, calculado de SU propio cuerpo.

    Hermana de `_con_ancla`, que sólo sabe escribir una nota: #337 se mide con VARIAS notas
    verificadas en la misma bóveda, que es cuando se ve que el conteo sale de otra."""
    pares = lb.pairs_of(cuerpo)
    filas = ["| # | Afirmación (extracto) | Fuente | Veredicto | Ancla | Hash fuente | Condición |",
             "|---|---|---|---|---|---|---|"]
    for i, par in enumerate(pares, 1):
        filas.append(f"| {i} | extracto | [[{par.bibcode}]] | soportada | {par.anchor} | "
                     f"txt:{lb.source_hash(ft)} | — |")
    n_marcas = len(lb.inference_marks(cuerpo))
    bloque = (f"\n## Verificación de citas (2026-01-01)\n\n{len(pares)} pares; {len(pares)} "
              f"soportadas\n\n" + "\n".join(filas) + "\n\n"
              f"Inferencias declaradas (sin cita, por diseño) — {n_marcas} marcas en el cuerpo: "
              f"las del cuerpo.\nOmisiones en transcripciones: ninguna.\n"
              f"Condiciones perdidas (afirmaciones sobre-generalizadas) — 0 con condición: "
              f"0 `acota` (0 resueltas) / 0 `contextualiza` / 0 sin clasificar: ninguna.\n")
    mk_note(toy_vault.CONCEPTS / "methods", stem, {"tags": ["methods"]}, cuerpo + bloque)
    return stem


def test_cada_nota_publica_SU_conteo_de_inferencias(toy_vault, capsys):
    """#337 — la línea canónica de «Inferencias declaradas» salía de `body_full`, que lo asigna el
    barrido principal (OTRO loop, ya terminado): las tres notas de un `--cierre` real recibían el
    conteo de la última nota barrida —«19 marcas» sobre conteos reales de 1, 7 y 19—. Es INV-81
    violado en el chequeo que lo mecaniza, y deja como deuda PERMANENTE a la nota que publica su
    número correcto."""
    mk_note(toy_vault.PAPERS, "2020citC...1..1C", {"tags": ["paper"]}, "")
    (toy_vault.FULLTEXT / "slug").mkdir(parents=True, exist_ok=True)
    ft = toy_vault.FULLTEXT / "slug" / "2020citC...1..1C.txt"
    ft.write_text("El período es de 34 días.\n", encoding="utf-8")
    una = "Afirmación con cita [[2020citC...1..1C]].\n\nUna (inferencia de [[2020citC...1..1C]]).\n"
    dos = una + "\nOtra (inferencia de [[2020citC...1..1C]]).\n"
    _nota_con_bloque(toy_vault, "nota-una", una, ft)
    _nota_con_bloque(toy_vault, "nota-dos", dos, ft)
    link_from_log(toy_vault, "nota-una", "nota-dos", "2020citC...1..1C")
    _, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "Bloque de verificación incompleto")
    assert "Inferencias declaradas" not in seccion, (
        "cada nota publica el conteo que SU propia tabla y SU propio cuerpo dan: " + seccion)


def test_la_cita_correcta_del_log_no_se_multiplica_por_bibcode(toy_vault, capsys):
    """#337 — la rama de `log.md` iteraba `_bibcodes` y probaba cada cita contra CADA bibcode de la
    entrada, mientras la rama gemela de la prosa —17 líneas más abajo— ya usaba `quote_owner`:
    #316/#325 se arregló en un camino y quedó vivo en el hermano. Efecto: una cita correcta y
    verbatim en un párrafo que nombra varios papers produce un hallazgo POR BIBCODE, y partir el
    párrafo en dos los baja."""
    _paper_con_txt("2023A&A...675A.187O", "real-world systematics might become entangled\n")
    for otro in ("2021otrA...1..1A", "2022otrB...1..1B"):
        _paper_con_txt(otro, "un texto que no dice nada de eso\n")
    (cfg.WIKI / "log.md").write_text(
        "# log\n\n## 2026-08-29 — ingest\n\n- se contrastó con [[2021otrA...1..1A]] y "
        "[[2022otrB...1..1B]]: la fuente dice «real-world systematics might become entangled» "
        "[[2023A&A...675A.187O]]\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    assert "la bitácora entrecomilla" not in rep, rep


def test_index_desactualizado_nombra_los_stems(toy_vault, capsys):
    """#237 — `index.md` era el ÚNICO artefacto que quedó 100 % Dataview, o sea lo que #60 prohibió
    para los roll-ups y con más fuerza: el catálogo es lo primero que un agente abre para orientarse
    y una de las cuatro piezas de la memoria in-repo, y un bloque ```dataview``` le muestra la query,
    no sus resultados, con el plugin sin versionar. Medido: los tres commits del `index.md` de una
    bóveda real son anteriores a su instanciación — y no tenía cómo actualizarse, porque el paso de
    bookkeeping manda «agregar el concepto» a un archivo sin una sola línea estática."""
    mk_note(cfg.CONCEPTS / "methods", "un-metodo", {"tags": ["concept"], "name": "un método"},
            "# un método\n")
    link_from_log(toy_vault, "un-metodo")
    (cfg.WIKI / "index.md").write_text(
        "# Índice\n\n## Estrellas\n\n## Conceptos (por área)\n\n## Papers\n\n[[un-metodo]]\n",
        encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "desactualizado contra la verdad de disco")
    # ⚠ #202 — «`un-metodo` aparece» lo cumple también el hallazgo INVERSO («sobran»), así que el
    # test pasaría con la tabla de conceptos vacía. Lo que hay que exigir es la dirección.
    assert "faltan un-metodo" in sec and "Área" not in sec and "---" not in sec, sec
    assert "--restamp-index" in sec, "el hallazgo nombra el comando que lo cierra"


def test_index_al_dia_no_dispara(toy_vault, capsys):
    """#237, el simétrico: estampado por el propio estampador, el detector calla — que es lo que
    hace que la categoría signifique algo cuando habla."""
    mk_note(cfg.CONCEPTS / "methods", "un-metodo", {"tags": ["concept"], "name": "un método"},
            "# un método\n")
    (cfg.WIKI / "index.md").write_text(
        "# Índice\n\n## Estrellas\n\n## Conceptos (por área)\n\n## Papers\n\n## Matrices\n",
        encoding="utf-8")
    import make_notes as mn
    mn.restamp_index()
    _, rep = run_lint_reporte(capsys)
    assert "un-metodo" not in _seccion(rep, "desactualizado contra la verdad de disco"), rep


def test_el_backtick_del_ABSTRACT_verbatim_no_es_hallazgo(toy_vault, capsys):
    """AUD-227 — `## Abstract` es copia VERBATIM de catálogo, y ADS devuelve comillas tipo LaTeX
    (``cleaning'`` con un solo backtick) que la bóveda no puede editar: el verbatim es la capa
    auditable. Reportarlo era pedir que se arregle algo que el contrato prohíbe tocar — backlog
    permanente sobre una nota correcta, que es el falso positivo que erosiona la categoría."""
    mk_note(cfg.PAPERS, "2021A&A...653A..43C",
            {"bibcode": "2021A&A...653A..43C", "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Abstract\nby `cleaning' individual extracted spectra using the wealth of\n"
            "information contained in spectral time series.\n")
    link_from_log(toy_vault, "2021A&A...653A..43C")
    _, rep = run_lint_reporte(capsys)
    assert "2021A&A...653A..43C" not in _seccion(rep, "marcador sin cerrar"), rep


def test_el_backtick_abierto_en_PROSA_sigue_siendo_hallazgo(toy_vault, capsys):
    """AUD-227, el simétrico: la exención es de las secciones estampadas, no del chequeo. En prosa
    propia un backtick abierto se traga el resto de la nota — medido, 268 líneas."""
    mk_note(cfg.CONCEPTS / "methods", "nota", {"tags": ["concept"], "name": "nota"},
            "# nota\n\n## Síntesis\nver `## Régimen de validez\n")
    link_from_log(toy_vault, "nota")
    _, rep = run_lint_reporte(capsys)
    assert "nota" in _seccion(rep, "marcador sin cerrar"), rep


def test_el_rollup_junta_las_grafias_del_mismo_metodo(toy_vault, capsys):
    """#243 — `methods` lo puebla la extracción sin vocabulario cerrado, así que el mismo método
    llega escrito de varias maneras. Comparando el string exacto, un concepto `pca` alcanzaba 21
    papers de 24 y no decía nada de los 3 que escribieron `PCA`: un roll-up **subdeclarando su
    propio universo en silencio**, que es lo que D-10 existe para evitar."""
    import make_notes as mn
    write_yaml(cfg.THEMES_YAML, {"pca": {"title": "PCA", "area": "methods", "concept": "pca",
                                         "source": "web", "aliases": ["PCA"]}})
    for stem, m in (("2020a....1A", ["pca"]), ("2020b....1B", ["PCA"]), ("2020c....1C", ["SysRem"])):
        mk_note(cfg.PAPERS, stem, {"bibcode": stem, "tags": ["paper"], "methods": m,
                                   "stars": ["tau Cet"]}, "# p\n")
    stems = {r["stem"] for r in mn.concept_rollup_rows("pca")}
    assert stems == {"2020a....1A", "2020b....1B"}, stems


def test_las_grafias_no_son_dos_deudas_distintas(toy_vault, capsys):
    """#243, el otro lado: `PCA` y `pca` se reportaban como dos entradas del backlog «sin página
    destino», y la nota `concepts/methods/pca.md` no contaba como destino de `PCA`."""
    mk_note(cfg.CONCEPTS / "methods", "pca", {"tags": ["concept"], "name": "pca"}, "# pca\n")
    for stem, m in (("2020a....1A", ["pca"]), ("2020b....1B", ["PCA"])):
        mk_note(cfg.PAPERS, stem, {"bibcode": stem, "tags": ["paper"], "methods": m,
                                   "stars": ["tau Cet"]}, "# p\n")
    link_from_log(toy_vault, "pca", "2020a....1A", "2020b....1B")
    _, rep = run_lint_reporte(capsys)
    assert "PCA" not in _seccion(rep, "sin página destino"), \
        "`concepts/methods/pca.md` ES el destino de `PCA`"
    # #628 — con destino, la grafía no tiene consecuencia (roll-up y link juntan por clave) y la
    # grafía del extractor es información: no hay categoría que pida unificarla
    assert "varias grafías" not in rep, rep


# ── #277 · los tres ⛔ del schema de nota de paper que no tenían detector ─────────────────────────

def _paper_completo(bib="2020aaa...1..1A", body=None, fm=None):
    """Nota de paper con todo lo que el schema exige, para que el test aísle lo que quita."""
    cuerpo = body if body is not None else (
        f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nun abstract cualquiera\n\n"
        "## Conclusiones\nlo que el paper concluye\n")
    return mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["tau Cet"],
                                     **(fm or {})}, cuerpo, crudo=True)


def _pdf_en_disco(bib="2020aaa...1..1A"):
    d = cfg.RAW / "pdfs" / "tau-cet"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{bib}.pdf").write_bytes(b"%PDF-1.4\n")


def test_paper_sin_abstract_bloquea(toy_vault, capsys):
    # @inv INV-156
    """#277 — `## Abstract` es la única capa AUDITABLE del cuerpo y `cfg.note_lens_text` la lee
    para re-clasificar sin `build/` (D-49). Medido: **39 de 138** notas de una bóveda real ya no la
    tenían, con el lint en rc 0 — el stub off-ADS nunca la escribió."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Conclusiones\nx\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0, "borrar la capa auditable del cuerpo no puede pasar limpio"
    assert "2020aaa...1..1A" in _seccion(rep, "sin `## Abstract`"), rep


def test_paper_sin_conclusiones_es_backlog(toy_vault, capsys):
    """Con PDF en disco y vista del PDF, faltar `## Conclusiones` es deuda: son lo que el paper
    afirma SIN lente, o sea lo que hace barata una segunda vista (#124)."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n")
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "es backlog, no bloqueante"
    assert "2020aaa...1..1A" in _seccion(rep, "sin `## Conclusiones`"), rep


def test_documento_largo_no_debe_conclusiones(toy_vault, capsys):
    """Exención estructural: un libro no tiene esa sección y transcribir algo que no existe fabrica
    contenido (#80). No es un umbral de largo."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n",
                    fm={"unidad_cita": "pagina", "alcance": "caps. 6 y 15"})
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "sin `## Conclusiones`"), rep


def test_la_vista_construida_del_abstract_no_debe_conclusiones(toy_vault, capsys):
    """La otra exención estructural (#207): un abstract no tiene conclusiones **por
    construcción**, así que pedirlas sería deuda inextinguible sobre una nota correcta."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n",
                    fm={"vistas": [{"sujeto": "tau Cet", "tipo": "star", "fuente": "abstract"}]})
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "sin `## Conclusiones`"), rep


def test_sin_conclusiones_declarado_con_motivo_no_es_deuda(toy_vault, capsys):
    """La escotilla declarada: la fuente que legítimamente no tiene esa sección (un catálogo de
    datos) se declara, y sale en «visible, no es deuda» en vez de en el backlog."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n",
                    fm={"sin_conclusiones": "catálogo de datos: no tiene esa sección"})
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "sin `## Conclusiones` ni exención"), rep
    assert "2020aaa...1..1A" in _seccion(rep, "DECLARADA con motivo"), rep


def test_sin_conclusiones_sin_motivo_sigue_siendo_deuda(toy_vault, capsys):
    """El centinela: sin él, la clave vacía apaga el chequeo — que es curar en silencio, lo que
    todas las escotillas de este framework prohíben."""
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n",
                    fm={"sin_conclusiones": ""})
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" in _seccion(rep, "sin `## Conclusiones` ni exención"), rep


@pytest.mark.parametrize("valor", [True, "<motivo>", "true"])
def test_545_sin_conclusiones_con_true_o_plantilla_sigue_siendo_deuda(toy_vault, capsys, valor):
    """#545 — `true` dice QUE se eximió, no POR QUÉ; la plantilla sin llenar tampoco. Cada lector
    tenía su `str(x or "").strip()`, que aceptaba las dos: ahora leen con `cfg.declared_motive`."""
    # @inv INV-167
    _paper_completo(body=f"# p\n\n{mn.LLM_DISCLAIMER['paper']}\n\n## Abstract\nx\n",
                    fm={"sin_conclusiones": valor})
    _pdf_en_disco()
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" in _seccion(rep, "sin `## Conclusiones` ni exención"), rep
    assert "2020aaa...1..1A" not in _seccion(rep, "DECLARADA con motivo"), rep


def test_paper_sin_aviso_de_capa_llm_es_backlog(toy_vault, capsys):
    """#247 — la nota de paper es la que más contenido generado tiene y era la única de las tres
    clases sin el aviso que dice cuál de sus capas es auditable. Nadie lo chequeaba."""
    _paper_completo(body="# p\n\n## Abstract\nx\n\n## Conclusiones\ny\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" in _seccion(rep, "aviso de capa LLM"), rep


def test_679_cabecera_incompleta_es_UN_item_por_nota(toy_vault):
    """#679 (B6) — la línea del generador y el aviso de capa LLM son la misma cabecera, con la misma
    receta (`--restamp-headers`) y la misma severidad: una categoría, un ítem por nota que nombra
    lo que falta. El aviso se sigue pidiendo sólo a los papers (#247): una ficha no lo lleva."""
    # @inv INV-40
    _paper_completo(body="# p\n\n## Abstract\nx\n\n## Conclusiones\ny\n")
    mk_note(cfg.STARS, "s", {"name": "S", "slug": "s", "tags": ["star"]},
            f"# s\n\n{cfg.AVISO_DATO_AJENO}\n>\n{cfg.GENERATOR_LINE}1.0_\n")
    cats = {c.clave: c for c in lint.collect().categorias}
    assert "sin_aviso_llm" not in cats, "el aviso vive en `headerless`, no en una categoría propia"
    del_paper = [m for s, m in cats["headerless"].items if s == "2020aaa...1..1A"]
    assert len(del_paper) == 1, del_paper
    assert "Generado con Almagesto" in del_paper[0] and "capa LLM" in del_paper[0], del_paper
    assert "--restamp-headers" in del_paper[0]
    assert not [s for s, _m in cats["headerless"].items if s == "s"], \
        "una ficha con la línea del generador no debe el aviso de paper"


def test_el_aviso_nombrado_en_el_frontmatter_no_cuenta(toy_vault, capsys):
    """AUD-135 — se busca en el CUERPO: un `pending_motivo` que mencione esas dos palabras daría
    falso negativo sobre una nota que no tiene el aviso."""
    _paper_completo(body="# p\n\n## Abstract\nx\n\n## Conclusiones\ny\n",
                    fm={"pending_motivo": "la Capa LLM del PDF está pendiente"})
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" in _seccion(rep, "aviso de capa LLM"), rep


# ── #267 · las citas del frontmatter (`disputes[]`) también se chequean ──────────────────────────

def _ficha_con_disputa(disputas, body="# f\n"):
    return mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                            "planets": [], "disputes": disputas}, body)


def test_cita_en_disputes_value_que_el_txt_no_dice_es_hallazgo(toy_vault, capsys):
    """#267 — `pairs_of` opera sobre el CUERPO, así que las citas de `disputes[]` quedaban fuera del
    fan-out y de #220 las dos. Medido en una ficha real: 23 posiciones con `ref:` y 6 citas «…»,
    cero chequeadas — y una corrección de la verificación aterrizó sólo en la prosa, dejando el
    frontmatter (la capa que el contrato llama auditable) con el número ya corregido."""
    _paper_con_txt("2023A&A...675A.187O", "el paper dice una cosa completamente distinta\n")
    _ficha_con_disputa([{"field": "P_rot",
                         "posiciones": [{"ref": "2023A&A...675A.187O",
                                         "value": "«a phrase long enough to be worth checking here»"},
                                        {"source": "ground_truth", "value": 34.0}]}])
    link_from_log(toy_vault, "test_star", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "disputes[P_rot]" in _seccion(rep, "no está en su fuente"), rep


def test_cita_verbatim_en_disputes_no_dispara(toy_vault, capsys):
    """El simétrico: la misma cadena presente en el `.txt` de SU `ref` no es hallazgo."""
    _paper_con_txt("2023A&A...675A.187O", "a phrase long enough to be worth checking here\n")
    _ficha_con_disputa([{"field": "P_rot",
                         "posiciones": [{"ref": "2023A&A...675A.187O",
                                         "value": "«a phrase long enough to be worth checking here»"},
                                        {"source": "ground_truth", "value": 34.0}]}])
    link_from_log(toy_vault, "test_star", "2023A&A...675A.187O")
    _rc, rep = run_lint_reporte(capsys)
    assert "disputes[P_rot]" not in _seccion(rep, "no está en su fuente"), rep


def test_la_cita_de_disputes_no_cruza_a_otra_fuente(toy_vault, capsys):
    """⛔ La falla obvia de implementación: juntar los refs de la nota. El `value` se chequea contra
    **su propia** `ref` — llevarlo a otra fabricaría la atribución cruzada que este framework
    persigue como modo de falla dominante."""
    _paper_con_txt("2023A&A...675A.187O", "nada que ver\n")
    _paper_con_txt("2025A&A...696A.152O", "a phrase long enough to be worth checking here\n")
    _ficha_con_disputa([{"field": "P_rot",
                         "posiciones": [{"ref": "2023A&A...675A.187O",
                                         "value": "«a phrase long enough to be worth checking here»"},
                                        {"ref": "2025A&A...696A.152O", "value": 34.0}]}])
    link_from_log(toy_vault, "test_star", "2023A&A...675A.187O", "2025A&A...696A.152O")
    _rc, rep = run_lint_reporte(capsys)
    assert "disputes[P_rot]" in _seccion(rep, "no está en su fuente"), rep


def test_la_note_de_la_disputa_usa_cualquiera_de_sus_refs(toy_vault, capsys):
    """La `note` habla de la disputa entera, así que rige la misma regla que en el cuerpo: alcanza
    con que UNA de las fuentes de la disputa la tenga."""
    _paper_con_txt("2023A&A...675A.187O", "nada que ver\n")
    _paper_con_txt("2025A&A...696A.152O", "a phrase long enough to be worth checking here\n")
    _ficha_con_disputa([{"field": "P_rot",
                         "note": "El árbitro dice «a phrase long enough to be worth checking here».",
                         "posiciones": [{"ref": "2023A&A...675A.187O", "value": 48.0},
                                        {"ref": "2025A&A...696A.152O", "value": 34.0}]}])
    link_from_log(toy_vault, "test_star", "2023A&A...675A.187O", "2025A&A...696A.152O")
    _rc, rep = run_lint_reporte(capsys)
    assert "disputes[P_rot].note" not in _seccion(rep, "no está en su fuente"), rep


def test_633_la_firma_cita_revisada_exime_la_cita_de_disputes_y_no_queda_huerfana(toy_vault):
    """#633 — la rama de `disputes[]` agregaba a `cita_no_verbatim` sin consultar `cita_revisada`:
    la cita confirmada en la página seguía abierta Y su firma salía huérfana (Tesis: hd_40307, 2 de
    2). La firma la decide la misma función que el cuerpo (`cfg.reviewed_quote`, #516)."""
    bib = "2023A&A...675A.187O"
    _paper_con_txt(bib, "el paper dice una cosa completamente distinta\n")
    pdf = cfg.PDFS / "tau-cet" / f"{bib}.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"%PDF-1.4 uno")
    cita = "a phrase long enough to be worth checking here"
    firma = {"ref": bib, "cita": cita, "pdf_sha": cfg.quote_pdf_sha(bib), "pagina": 7,
             "motivo": "verbatim en la hoja"}
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": [], "cita_revisada": [firma],
                                     "disputes": [{"field": "P_rot", "posiciones": [
                                         {"ref": bib, "value": f"«{cita}»"},
                                         {"source": "ground_truth", "value": 34.0}]}]}, "# f\n")
    link_from_log(toy_vault, "test_star", bib)
    rep = lint.collect()
    assert not [m for s, m in rep.por_clave("cita_no_verbatim").items if s == "test_star"]
    assert not rep.por_clave("cita_revisada_huerfana").items
    assert any("p. 7" in m for s, m in rep.por_clave("cita_revisada").items if s == "test_star")
    # el PDF cambia → la firma deja de cubrir: el hallazgo vuelve y la firma se nombra
    pdf.write_bytes(b"%PDF-1.4 dos")
    rep = lint.collect()
    assert [m for s, m in rep.por_clave("cita_no_verbatim").items if s == "test_star"]
    assert rep.por_clave("cita_revisada_huerfana").items


def test_un_value_numerico_no_voltea_el_lint(toy_vault, capsys):
    """`value` puede ser un número: sin el `str()` defensivo, `quotes_in(47.2)` revienta y el lint
    entero se cae — sobre el schema NORMAL de una disputa de valores."""
    _ficha_con_disputa([{"field": "b.K", "posiciones": [{"ref": "2019A....1A", "value": 47.2},
                                                        {"source": "ground_truth", "value": 2.5}]}])
    mk_note(cfg.PAPERS, "2019A....1A", {"bibcode": "2019A....1A", "tags": ["paper"],
                                        "stars": ["Test"]}, "# p\n")
    link_from_log(toy_vault, "test_star", "2019A....1A")
    rc, _rep = run_lint_reporte(capsys)
    assert rc in (0, 1), "el lint tiene que terminar, no explotar"


# ── #279 · la marca «segunda mano» que se pierde de la nota de paper a la ficha ──────────────────

def _paper_con_segunda_mano(bib="2010A....2A", first_author="Autor, A."):
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["Test"],
                              "first_author": first_author,
                              "vistas": [{"sujeto": "Test", "tipo": "star", "fecha": "2026-08-30",
                                          "fuente": "pdf"}]},
            "# p\n\n## Vista — Test (2026-08-30)\n\n"
            "| Qué | Valor | Localizador | Régimen | Segunda mano |\n|---|---|---|---|---|\n"
            "| m_V | 7,15 | p. 3 | — | Koen et al. 2010 |\n"
            "| P_rot | 34,8 d | p. 5 | HARPS | — |\n")


def test_valor_de_segunda_mano_sin_marca_en_la_ficha_es_backlog(toy_vault, capsys):
    """#279/#103 — la extracción marca el valor que la fuente atribuye a OTRO trabajo, y la síntesis
    lo tira. Medido: 4 casos en una ficha real, uno usado como **falsa corroboración
    independiente** («otras dos fuentes dan 7,15» era una sola medición ajena contada dos veces)."""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\nLa magnitud es $V = 7{,}15$ [[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "es backlog"
    seccion = _seccion(rep, "SEGUNDA MANO")
    assert "test_star" in seccion and "Koen" in seccion, rep


def test_la_ficha_que_declara_la_segunda_mano_no_dispara(toy_vault, capsys):
    """La escotilla: sin ella la deuda es inextinguible aunque el operador ya la haya resuelto, y
    una categoría que no se puede cerrar se deja de mirar."""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\nLa magnitud es $V = 7{,}15$ (de segunda mano: Koen+2010) [[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "SEGUNDA MANO"), rep


def test_la_tabla_estampada_de_papers_no_cuenta_como_apoyo(toy_vault, capsys):
    """⛔ Se mira por bloque de `pairs_of`, que excluye las secciones estampadas: `## Papers` cita
    TODOS los bibcodes de la ficha y haría estallar la categoría sobre notas correctas."""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\n## Papers (1 · 1 sintetizados)\n\n| Bibcode |\n|---|\n| [[2010A....2A]] |\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "SEGUNDA MANO"), rep


def test_la_linea_que_cita_OTRO_valor_del_mismo_paper_no_dispara(toy_vault, capsys):
    """#350 — el aviso preguntaba *«¿este paper tiene ALGUNA segunda mano?»*, que sobre un survey o
    un handbook —llenos de atribuciones por construcción— se contesta que sí siempre: medido, 398
    de 462 pares, el 86 %. La forma de #198, con 6 de cada 7 avisos no accionables. La pregunta
    accionable es la otra: *¿el valor que ESTA línea toma es uno de ellos?*"""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\nEl período de rotación es de $34{,}8$ d [[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "SEGUNDA MANO")
    assert "test_star" not in seccion, seccion


def test_el_hallazgo_de_segunda_mano_declara_su_poblacion_en_PARES(toy_vault, capsys):
    """#350 / INV-40 — la categoría declaraba «sobre N notas de entidad» y publicaba 398 hallazgos:
    con 8 de denominador el número no se puede leer. El denominador natural es el **par** (bloque
    citante, bibcode), que es la unidad sobre la que el chequeo se pronuncia."""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\nLa magnitud es $V = 7{,}15$ [[2010A....2A]].\n\n"
            "El período es de $34{,}8$ d [[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    # ⚠ el denominador NO está en `_seccion` (que lo descuenta a propósito): se lee del reporte
    assert "> sobre 2 pares (bloque citante, bibcode)" in rep, rep


def test_el_hallazgo_de_segunda_mano_NOMBRA_el_valor_que_cruza(toy_vault, capsys):
    """#350 — sin nombrar el literal, el aviso manda a releer la vista entera; con él es triage.
    Y la escotilla nueva: si el bloque ya nombra al tercero —en prosa o citando su paper— la ficha
    YA dice de quién es, que es todo lo que el hallazgo pide."""
    _paper_con_segunda_mano()
    mk_note(cfg.STARS, "test_star", {"name": "Test", "slug": "test_star", "tags": ["star"],
                                     "planets": []},
            "# f\n\nLa magnitud es $V = 7{,}15$ [[2010A....2A]].\n\n"
            "Y la misma magnitud, dicha por su dueño: $V = 7{,}15$, de Koen et al. 2010 "
            "[[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "SEGUNDA MANO")
    assert seccion.count("test_star") == 1, seccion
    assert "toma 7.15" in seccion, seccion


# ── #433 · la escotilla del NO para el cruce revisado ────────────────────────────────────────────

def _ficha_que_cruza(revisada: object = None):
    """La ficha del cruce de #279, con la escotilla de #433 si se la declara."""
    fm = {"name": "Test", "slug": "test_star", "tags": ["star"], "planets": []}
    if revisada is not None:
        fm["segunda_mano_revisada"] = revisada
    return mk_note(cfg.STARS, "test_star", fm,
                   "# f\n\nLa magnitud es $V = 7{,}15$ [[2010A....2A]].\n")


def test_el_cruce_REVISADO_con_motivo_deja_de_ser_deuda(toy_vault, capsys):
    """⛔ #433 — medido cerrando la categoría entera, caso por caso: **48 de 66 hallazgos seguían
    listados** después de que alguien los revisó uno a uno. 40 son coincidencias numéricas —el
    bloque no toma ese valor de nadie, así que **no hay nada que escribir** que las saque— y la nota
    no tenía dónde registrar que ya se las mirara.

    Una categoría que no puede llegar a cero mide la tasa de disparo del detector, no la deuda de la
    bóveda; y la primera vez que grita en falso se deja de mirar. Se cierra como sus seis hermanos:
    **con motivo**, versionado, y en su PROPIA categoría (AUD-207).  @inv INV-142"""
    _paper_con_segunda_mano()
    _ficha_que_cruza([{"ref": "2010A....2A", "que": "m_V",
                       "motivo": "coincidencia: 7,15 es la magnitud propia, no el valor de Koen"}])
    link_from_log(toy_vault, "test_star", "2010A....2A")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0
    assert "test_star" not in _seccion(rep, "SEGUNDA MANO levantado"), "sale de la deuda"
    revisados = _seccion(rep, "REVISADO y rechazado")
    assert "test_star" in revisados and "coincidencia" in revisados, \
        "queda VISIBLE con su motivo, en su propia categoría"


def test_la_escotilla_de_segunda_mano_es_POR_CRUCE_no_por_nota(toy_vault, capsys):
    """La identidad de la declaración es el par `(ref, que)`: una nota que cruza dos valores del
    mismo paper firma uno y el otro **sigue siendo deuda**. Sin eso la escotilla sería un `noqa` de
    nota entera, que es lo que `no_vista` evitó pidiendo el sujeto."""
    mk_note(cfg.PAPERS, "2010A....2A",
            {"bibcode": "2010A....2A", "tags": ["paper"], "stars": ["Test"],
             "first_author": "Autor, A.",
             "vistas": [{"sujeto": "Test", "tipo": "star", "fecha": "2026-08-30",
                         "fuente": "pdf"}]},
            "# p\n\n## Vista — Test (2026-08-30)\n\n"
            "| Qué | Valor | Localizador | Régimen | Segunda mano |\n|---|---|---|---|---|\n"
            "| m_V | 7,15 | p. 3 | — | Koen et al. 2010 |\n"
            "| Teff | 4866 K | p. 5 | — | Ghezzi et al. 2010 |\n")
    mk_note(cfg.STARS, "test_star",
            {"name": "Test", "slug": "test_star", "tags": ["star"], "planets": [],
             "segunda_mano_revisada": [{"ref": "2010A....2A", "que": "m_V",
                                        "motivo": "coincidencia numérica"}]},
            "# f\n\nLa magnitud es $V = 7{,}15$ [[2010A....2A]].\n\n"
            "La fotosfera está a $T_{eff} = 4866$ K [[2010A....2A]].\n")
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    deuda = _seccion(rep, "SEGUNDA MANO levantado")
    assert "4866" in deuda, "el cruce NO firmado sigue siendo deuda"
    assert "7.15" not in deuda, "y el firmado no"


def test_la_escotilla_que_no_EXIME_nada_se_reporta(toy_vault, capsys):
    """La declaración que no corresponde a ningún hallazgo es el modo de falla de #256 —un campo
    parseado y consumido por nadie—: un `que` mal copiado deja la escotilla en no-op **en silencio**
    y la deuda sigue listada sin que nadie entienda por qué."""
    _paper_con_segunda_mano()
    _ficha_que_cruza([{"ref": "2010A....2A", "que": "magnitud aparente",   # el `qué` es `m_V`
                       "motivo": "coincidencia"}])
    link_from_log(toy_vault, "test_star", "2010A....2A")
    _rc, rep = run_lint_reporte(capsys)
    huerfana = _seccion(rep, "no corresponde a ningún hallazgo")
    assert "test_star" in huerfana and "magnitud aparente" in huerfana, rep
    assert "test_star" in _seccion(rep, "SEGUNDA MANO levantado"), "y la deuda sigue ahí"


def test_la_escotilla_de_segunda_mano_SIN_motivo_se_reporta_y_no_tumba_el_lint(toy_vault, capsys):
    """Forma dura como `extra_core` (D-58): sin `motivo` el campo no dice si alguien lo miró, que es
    toda la información que aporta. ⚠ Y como vive en el frontmatter de una NOTA, la forma inválida
    se **reporta** —no mata el barrido: una nota rota no se lleva las otras 400— que es la razón por
    la que `load_no_vista` levanta `VistasError` en vez de salir."""
    _paper_con_segunda_mano()
    _ficha_que_cruza([{"ref": "2010A....2A", "que": "m_V"}])            # sin motivo
    link_from_log(toy_vault, "test_star", "2010A....2A")
    rc, rep = run_lint_reporte(capsys)
    assert "segunda_mano_revisada" in rep and "motivo" in rep, rep
    assert "test_star" in _seccion(rep, "SEGUNDA MANO levantado"), \
        "la forma inválida NO exime: el cruce sigue siendo deuda"
    assert rc in (0, 1), "el lint termina"


# ── #278 · la prosa que contradice su propio ground-truth ────────────────────────────────────────

def test_la_prosa_que_afirma_lo_que_NEA_no_lista_es_hallazgo(toy_vault, capsys):
    """#278 — el espejo #70 vigila el frontmatter campo por campo y **nunca el cuerpo**. Medido: una
    ficha publica «NEA publica las dos como `confirmed`» sobre un planeta que NEA no lista — falso
    contra cuatro lugares del mismo archivo, con el lint en verde. `verify-citations` no lo cubre
    (los valores de ground-truth están exentos por contrato) y `find-contradictions` compara
    claim↔claim entre fuentes."""
    write_gt(toy_vault, [gt_planet("g")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "g", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]},
                "# f\n\nLas señales `e` y `g` siguen discutidas.\nNEA publica las dos como `confirmed`.\n")
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "su ground-truth desmiente")
    assert "test_star" in seccion and "`e`" in seccion, rep
    assert "NEA publica las dos" in seccion, "el hallazgo reporta la FRASE (#236)"


def test_la_negacion_correcta_no_dispara(toy_vault, capsys):
    """La dirección peligrosa: reportar la frase CORRECTA de una disputa sería un falso positivo
    permanente sobre la nota que sí está bien — y una categoría que grita en falso se deja de mirar."""
    write_gt(toy_vault, [gt_planet("g")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "g", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]},
                "# f\n\nNEA no lista el planeta `e`, así que la señal sigue sin árbitro.\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "su ground-truth desmiente"), rep


def test_la_anafora_sin_aridad_exacta_no_se_reporta(toy_vault, capsys):
    """«las dos» se resuelve hacia atrás y **sólo** si encuentra exactamente esa cantidad: con tres
    letras la oración no es evaluable, y adivinar cuál de las tres es sería inventar el hallazgo."""
    write_gt(toy_vault, [gt_planet("g")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "g", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]},
                "# f\n\nLas señales `e`, `f` y `g` siguen discutidas.\nNEA publica las dos como `confirmed`.\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "su ground-truth desmiente"), rep


def test_la_tabla_estampada_de_planetas_no_es_prosa(toy_vault, capsys):
    """⛔ `## Planetas` nombra la autoridad en su propio encabezado y lista todas las letras: sin el
    recorte de `solo_prosa` el detector se dispara contra la tabla que el estampador escribe."""
    write_gt(toy_vault, [gt_planet("g")])
    ficha_espejo(toy_vault, {"planets": [{"letter": "g", "P_days": 365.25, "K_ms": 0.0895,
                                          "e": 0.0, "mass_earth": 1.0, "status": "confirmed"}]},
                "# f\n\n## Planetas (ground-truth NASA Exoplanet Archive)\n\n"
                "| Letra |\n|---|\n| `e` |\n")
    _rc, rep = run_lint_reporte(capsys)
    assert "test_star" not in _seccion(rep, "su ground-truth desmiente"), rep


def test_gt_prose_conflicts_exige_autoridad_Y_verbo():
    """Las dos mitades del filtro, cada una aislada: sin esto la mutación por cláusula sobrevive
    porque un solo caso falla las dos a la vez y no distingue cuál manda (#204)."""
    assert lint.gt_prose_conflicts("El planeta `e` figura como confirmed.", {"g"}) == [], \
        "sin nombrar la autoridad, la oración habla de otra cosa"
    assert lint.gt_prose_conflicts("NEA y el planeta `e` aparecen acá.", {"g"}) == [], \
        "sin verbo de listar no se está afirmando qué lista la autoridad"


def test_gt_prose_conflicts_exige_que_la_letra_este_INTRODUCIDA():
    """Un `` `e` `` suelto es la excentricidad, y `` `b.K` `` un campo de disputa: sin el
    introductor (`planeta`/`señal`/`candidata`) la letra no se cuenta."""
    assert lint.gt_prose_conflicts("NEA publica `e` = 0,2 para ese ajuste.", {"g"}) == []
    assert lint.gt_prose_conflicts("NEA publica el planeta `e`.", {"g"}) != []


def test_gt_prose_conflicts_resuelve_la_anafora_con_la_oracion_previa():
    """«las dos» mira hacia atrás y toma las letras de la oración que las introdujo — que es el caso
    medido, donde la afirmación falsa no nombra ninguna letra por sí misma."""
    p = "Las señales `e` y `g` siguen abiertas. NEA publica las dos como confirmed."
    assert len(lint.gt_prose_conflicts(p, {"g"})) == 1
    assert lint.gt_prose_conflicts(p, {"e", "g"}) == []


def test_gt_prose_conflicts_prefiere_las_letras_PROPIAS_de_la_oracion():
    """Si la oración nombra sus letras, la anáfora no manda: leer hacia atrás igual traería letras
    de otra frase y el hallazgo apuntaría a la señal equivocada."""
    p = "Las señales `b` y `c` están confirmadas. NEA publica las dos y el planeta `e` como confirmed."
    hallazgos = lint.gt_prose_conflicts(p, {"b", "c"})
    assert len(hallazgos) == 1 and "`e`" in hallazgos[0][1], hallazgos


def test_gt_prose_conflicts_marca_la_negacion_que_el_ground_truth_desmiente():
    """La otra dirección del cruce: la ficha dice que la autoridad NO lo lista y el JSON sí lo
    trae. Sin esta rama el detector sólo ve la mitad de los desacuerdos."""
    assert lint.gt_prose_conflicts("NEA no lista el planeta `e`.", {"e"}) != []


def test_708_el_punto_del_localizador_no_esconde_la_contradiccion():
    """#708 — «p. 5» partía la oración entre la autoridad y el planeta, y el conflicto no se veía."""
    assert lint.gt_prose_conflicts("NEA (Fig. 2, p. 5) lista el planeta `e`.", {"b"}) != []


@pytest.mark.parametrize("letra,prosa,discutido", [
    ("f", "La órbita de `f` pasa por la zona habitable.", True),
    ("e", "El ajuste deja libre `e` y sale 0,2.", False),              # la excentricidad
    ("e", "La señal `e` sigue en 147 d.", True),
])
def test_708_la_letra_del_planeta_en_codigo_cuenta_como_discutida(toy_vault, capsys, letra, prosa, discutido):
    mk_note(toy_vault.STARS, "test_star",
            {"tags": ["star"], "P_rot_days": 1.0, "activity_indicators_expected": ["x"],
             "planets": [{"letter": letra}]}, prosa + "\n")
    _, out = run_lint(capsys)
    assert (f"planeta {letra} en frontmatter pero no discutido" not in out) is discutido


def test_gt_prose_conflicts_actualiza_las_letras_previas_en_cada_oracion():
    """La anáfora se resuelve contra la ÚLTIMA introducción, no contra la primera de la nota."""
    p = ("Las señales `b` y `c` están confirmadas. Las señales `e` y `f` siguen abiertas. "
         "NEA publica las dos como confirmed.")
    hallazgos = lint.gt_prose_conflicts(p, {"b", "c"})
    assert {h[1].split("`")[1] for h in hallazgos} == {"e", "f"}, hallazgos


def test_gt_prose_conflicts_una_oracion_de_autoridad_tambien_deja_sus_letras():
    """La oración que nombra la autoridad Y sus letras es la introducción de la siguiente: si no
    actualizara `letras_previas`, la anáfora de después se resolvería contra una frase más vieja."""
    p = "NEA confirma los planetas `e` y `f`. NEA publica las dos como confirmed."
    hallazgos = lint.gt_prose_conflicts(p, set())
    assert len(hallazgos) == 4, hallazgos      # 2 de la primera oración + 2 por la anáfora


# ── #268 · `no_vista` se consulta en las CUATRO redes, no en una ─────────────────────────────────

def test_con_no_vista_no_se_manda_conseguir_el_PDF(toy_vault, capsys):
    """#268 — la escotilla decidía sobre UNA categoría (#256) y las otras tres contaban la misma
    nota como deuda. Medido: una nota con `no_vista` declarado y motivo seguía recibiendo
    *«conseguir el PDF»* sobre una **tabla VizieR**, que no es un paper — y ninguno de los cuatro
    valores de `pending` dice eso."""
    mk_note(cfg.PAPERS, "2009yCat..1", {"tags": ["paper"], "bibcode": "2009yCat..1",
                                        "stars": ["Estrella Test"], "vistas": [{"sujeto": "Estrella Test", "tipo": "star"}],
                                        "no_vista": [{"sujeto": "Estrella Test",
                                                      "motivo": "tabla VizieR, no es un paper"}]},
            "# p\n\n## Vista — Estrella Test\n\ntexto\n")
    link_from_log(toy_vault, "2009yCat..1")
    _rc, rep = run_lint_reporte(capsys)
    assert "conseguir el PDF" not in _seccion(rep, "Campos incompletos"), rep


def test_el_no_vista_mal_formado_sigue_siendo_bloqueante(toy_vault, capsys):
    """⛔ El parseo temprano no puede TRAGARSE la forma inválida: si la tragara, la nota evadiría el
    chequeo de su propio campo — el bug que ese bloqueante existe para cerrar."""
    mk_note(cfg.PAPERS, "2009yCat..1", {"tags": ["paper"], "bibcode": "2009yCat..1",
                                        "stars": ["Estrella Test"], "vistas": [{"sujeto": "Estrella Test", "tipo": "star"}],
                                        "no_vista": [{"sujeto": "Estrella Test"}]},
            "# p\n\n## Vista — Estrella Test\n\ntexto\n")
    link_from_log(toy_vault, "2009yCat..1")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "2009yCat..1" in _seccion(rep, "Frontmatter"), rep


# ── #270 · la vista que no contesta los ejes de su propia lente ──────────────────────────────────

def _nota_con_lente(toy_vault, lente, ejes_contestados):
    bullets = "\n".join(f"- **{e}:** algo" for e in ejes_contestados)
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-30",
                         "lente": lente, "fuente": "pdf"}]},
            f"# p\n\n## Vista — Estrella Test (2026-08-30)\n\n**Ejes:**\n\n{bullets}\n")
    link_from_log(toy_vault, "2020aaa...1..1A")


def test_la_vista_que_contesta_menos_ejes_que_su_lente_los_NOMBRA(toy_vault, capsys):
    """#270 — #254 arregló el prompt (los ejes salen de `relevance.facets`) y no dejó red: nada
    compara los ejes CONTESTADOS contra la lente DECLARADA. Medido: 257 huecos sobre 79 vistas.

    ⛔ Es el lado LINT de INV-146 (#489): el invariante estaba marcado sólo con un test de
    `test_harvest_views.py`, que no puede tocar `lint.check_paper_views`.  @inv INV-146"""
    _nota_con_lente(toy_vault, ["rv", "activity", "ml"], ["rv"])
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "es backlog"
    seccion = _seccion(rep, "ejes de su propia lente")
    assert "activity" in seccion and "ml" in seccion, rep


def test_la_vista_que_cubre_su_lente_no_dispara(toy_vault, capsys):
    _nota_con_lente(toy_vault, ["rv", "activity"], ["rv", "activity"])
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "ejes de su propia lente"), rep


def test_una_vista_sin_lente_declarada_no_se_reporta(toy_vault, capsys):
    """Sin `lente` no hay contra qué comparar: reportarla sería inventar la deuda (D-43)."""
    _nota_con_lente(toy_vault, [], [])
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "ejes de su propia lente"), rep


def test_la_SEGUNDA_lente_se_compara_contra_su_propia_subseccion(toy_vault, capsys):
    """#395c — la vista de segunda lente (#239) contesta SUS ejes en su `### Lente — …`, y el
    chequeo los buscaba en el bloque de la primera: medido, 13 vistas reportadas como «no contesta
    NINGUNO de sus 7 ejes» con los siete ahí mismo. Es la forma de #373 en otro consumidor — el
    parser no entra donde vive el contenido.

    Las dos lentes contestan cada una LA SUYA y ninguna contesta la de la otra: si la clave volviera
    a ser el sujeto, la unión de los dos bloques taparía el hueco y este test pasaría por casualidad,
    así que abajo va el simétrico que exige que el hueco real siga saliendo."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-30",
                         "lente": ["rv", "activity"], "fuente": "pdf"},
                        {"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-09-01",
                         "enfasis": "ruido", "lente": ["blanqueo", "momentos"], "fuente": "pdf"}]},
            "# p\n\n## Vista — Estrella Test\n\n**Ejes:**\n\n- **rv:** algo\n"
            "- **activity:** _(sin datos)_\n\n### Lente — ruido\n\n**Ejes:**\n\n"
            "- **blanqueo:** algo\n- **momentos:** otra cosa\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "ejes de su propia lente"), rep


def test_cada_lente_se_juzga_SOLA_y_la_otra_no_le_tapa_el_hueco(toy_vault, capsys):
    """#395c, el simétrico — y el que decide entre arreglar y romper.

    Las dos lecturas del mismo sujeto se juzgan por separado: si el parser volviera a indexar por
    SUJETO, la unión de los dos bloques taparía el hueco de la primera lente (contesta `rv` y
    declara también `blanqueo`, que sólo contesta la segunda) y el chequeo quedaría mudo justo donde
    tiene que hablar. Y el mensaje NOMBRA la lente: con dos lecturas del mismo sujeto, «la vista de
    X» a secas no dice cuál hay que completar.

    Las dos mutaciones que lo matan: indexar por sujeto (`(sujeto, "")`) tapa el primer hueco; que
    el parser no entre en `### Lente` mete `blanqueo` en el hueco de la segunda."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-30",
                         "lente": ["rv", "blanqueo"], "fuente": "pdf"},
                        {"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-09-01",
                         "enfasis": "ruido", "lente": ["blanqueo", "momentos"], "fuente": "pdf"}]},
            "# p\n\n## Vista — Estrella Test\n\n**Ejes:**\n\n- **rv:** algo\n"
            "\n### Lente — ruido\n\n**Ejes:**\n\n- **blanqueo:** algo\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "ejes de su propia lente")
    assert "no contesta `blanqueo`" in seccion, seccion          # el hueco de la PRIMERA lente
    assert "(lente «ruido»)" in seccion, seccion
    assert "no contesta `momentos`" in seccion, seccion          # el de la segunda, y SÓLO ése


def test_una_vista_sin_fecha_no_se_reporta(toy_vault, capsys):
    """La fecha es lo que dice que la lectura OCURRIÓ: sin ella el hueco no es de la vista."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "lente": ["rv", "ml"]}]},
            "# p\n\n## Vista — Estrella Test\n\n**Ejes:**\n\n- **rv:** algo\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa...1..1A" not in _seccion(rep, "ejes de su propia lente"), rep


def test_dangling_methods_no_reporta_lo_que_un_alias_resuelve(toy_vault, capsys):
    """#245 — `bisector span` y `bis` eran dos métodos distintos: el detector comparaba sólo contra
    el stem y el backlog contaba dos deudas donde hay una. Medido en una bóveda real: el índice de
    alias cierra 7 de 121 (chico, y del tipo correcto — lo que vacía el backlog es que el extractor
    VEA la lista antes de inventar la grafía)."""
    mk_note(cfg.CONCEPTS / "methods", "bis", {"tags": ["concept"], "name": "bis",
                                              "aliases": ["bisector span"]}, "# bis\n")
    mk_note(cfg.PAPERS, "2020aaa...1..1A", {"tags": ["paper"], "bibcode": "2020aaa...1..1A",
                                            "stars": ["Estrella Test"],
                                            "methods": ["Bisector Span"]}, "# p\n")
    link_from_log(toy_vault, "2020aaa...1..1A", "bis")
    _rc, rep = run_lint_reporte(capsys)
    assert "Bisector Span" not in _seccion(rep, "sin página destino"), rep


def test_thesis_links_con_otra_grafia_no_es_un_colgante_bloqueante(toy_vault, capsys):
    """#348 — el peor de los tres, porque la categoría **bloquea**: un paper con
    `thesis_links: [PCA]` y la nota `concepts/methods/pca.md` en disco se reportaba «sin página
    destino» mientras `make_notes.theme_membership` —que desde #347 compara por clave normalizada—
    decía que es el mismo concepto y lo acumulaba en el roll-up. El framework contradiciéndose, con
    la mitad que bloquea obligando a "arreglar" trabajo correcto.

    El typo REAL va en el mismo test: sin él, un detector que no reportara nunca nada pasaría."""
    mk_note(cfg.CONCEPTS / "methods", "pca", {"tags": ["concept"], "name": "pca"}, "# pca\n")
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A",
             "thesis_links": ["PCA"]}, "# p\n")
    mk_note(cfg.PAPERS, "2020bbb...1..1B",
            {"tags": ["paper"], "bibcode": "2020bbb...1..1B",
             "thesis_links": ["shift_vs_shape"]}, "# p\n")
    link_from_log(toy_vault, "pca", "2020aaa...1..1A", "2020bbb...1..1B")
    r = lint.collect()
    colgantes = {tl for tl, _ in r.por_clave("dangling_thesis").items}
    assert "PCA" not in colgantes, "`pca.md` ES el destino de `PCA` (#243): no es un colgante"
    assert "shift_vs_shape" in colgantes, "el typo real sigue siendo hallazgo"
    assert "dangling_thesis" in [c.clave for c in r.bloquean()], "y sigue bloqueando"


def test_el_alias_reclamado_por_dos_conceptos_se_reporta(toy_vault, capsys):
    """Cuál concepto denota un nombre es curación: el roll-up resuelve al primero en orden
    alfabético y el lint lo dice, en vez de elegir en silencio (regla de método 5)."""
    mk_note(cfg.CONCEPTS / "methods", "aaa", {"tags": ["concept"], "name": "aaa",
                                              "aliases": ["señal común"]}, "# aaa\n")
    mk_note(cfg.CONCEPTS / "methods", "bbb", {"tags": ["concept"], "name": "bbb",
                                              "aliases": ["señal común"]}, "# bbb\n")
    link_from_log(toy_vault, "aaa", "bbb")
    _rc, rep = run_lint_reporte(capsys)
    assert "señal común" in _seccion(rep, "mismo alias"), rep


# ── #250 · el indicador de actividad esperado y su nota de concepto ─────────────────────────────

def test_indicador_sin_pagina_destino_es_backlog_y_lo_nombra(toy_vault, capsys):
    """#250 — era el único campo-lista de `stars/` sin destino chequeado ni link: `thesis_links`
    bloquea, `methods` es backlog, y éste no tenía ninguno de los dos. La ficha nombra cinco
    indicadores y el lector no puede llegar al concepto que explica ninguno."""
    ficha_espejo(toy_vault, {"activity_indicators_expected": ["BIS (bisector de la CCF)"]})
    write_gt(toy_vault, [gt_planet("b")])
    _rc, rep = run_lint_reporte(capsys)
    assert "BIS (bisector de la CCF)" in _seccion(rep, "Indicador de actividad"), rep


def test_la_glosa_entre_parentesis_no_rompe_el_matcheo(toy_vault, capsys):
    """⚠ El campo es **prosa para un humano**: comparando crudo, `BIS (bisector de la CCF)` no
    matchea `bis.md` y el backlog nace 100 % falso — que es cómo una categoría se deja de mirar."""
    mk_note(cfg.CONCEPTS / "methods", "bis", {"tags": ["concept"], "name": "bis"}, "# bis\n")
    ficha_espejo(toy_vault, {"activity_indicators_expected": ["BIS (bisector de la CCF)"]})
    write_gt(toy_vault, [gt_planet("b")])
    link_from_log(toy_vault, "bis")
    _rc, rep = run_lint_reporte(capsys)
    assert "BIS" not in _seccion(rep, "Indicador de actividad"), rep


def test_el_indicador_llega_por_alias(toy_vault, capsys):
    """La otra mitad de #245 aplicada acá: el nombre canónico puede estar en `aliases`."""
    mk_note(cfg.CONCEPTS / "methods", "activity-rv-indicators",
            {"tags": ["concept"], "name": "x", "aliases": ["S-index"]}, "# x\n")
    ficha_espejo(toy_vault, {"activity_indicators_expected": ["S-index (Ca II H&K)"]})
    write_gt(toy_vault, [gt_planet("b")])
    link_from_log(toy_vault, "activity-rv-indicators")
    _rc, rep = run_lint_reporte(capsys)
    assert "S-index" not in _seccion(rep, "Indicador de actividad"), rep


def _contar_indices(monkeypatch) -> list:
    """Cuenta las construcciones del índice de alias, delegando en la función real (red #3)."""
    n, real = [0], cfg.concept_alias_index

    def contando():
        n[0] += 1
        return real()
    monkeypatch.setattr(cfg, "concept_alias_index", contando)
    return n


def test_el_indice_de_alias_se_construye_una_sola_vez_por_corrida(toy_vault, monkeypatch, capsys):
    """#352 — `_alias_idx_cached` sobrevivía a la mutación: vaciarlo entero (→ `return None`) deja
    el veredicto INTACTO, porque `method_target(nombre, None)` re-construye el índice solo. Lo que
    se pierde es lo único que la función promete: construirlo **una** vez por corrida. Sin eso,
    `concept_alias_index` —que lee y parsea TODAS las notas de `concepts/`— corre una vez por
    indicador de cada ficha y por cada `methods` sin destino, o sea O(notas × conceptos).

    Dos garantías, y por eso dos asserts: que **cachea** (el conteo) y que el índice que devuelve es
    el bueno (el indicador que sólo se alcanza por `aliases` no se reporta). La mutación mata sólo
    la primera — el conteo es el assert que hace al test significar algo."""
    mk_note(cfg.CONCEPTS / "methods", "activity-rv-indicators",
            {"tags": ["concept"], "name": "x", "aliases": ["S-index"]}, "# x\n")
    for s in ("est-uno", "est-dos", "est-tres"):
        mk_note(toy_vault.STARS, s,
                {"tags": ["star"], "P_rot_days": 1.0, "planets": [],
                 "activity_indicators_expected": ["S-index (Ca II H&K)", "BIS", "FWHM"]},
                "Prosa.\n")
    link_from_log(toy_vault, "activity-rv-indicators", "est-uno", "est-dos", "est-tres")
    n = _contar_indices(monkeypatch)
    lint.collect()
    capsys.readouterr()
    assert n[0] == 1, f"el índice se re-construyó {n[0]} veces: la caché no está cacheando"
    _rc, rep = run_lint_reporte(capsys)
    assert "S-index" not in _seccion(rep, "Indicador de actividad"), rep


def test_el_indice_vacio_igual_se_cachea(toy_vault, monkeypatch, capsys):
    """El centinela `or {"__vacio__": ""}` es la otra mitad: sin él, una bóveda **sin conceptos**
    deja `_alias_idx` en `{}`, `not _alias_idx` sigue siendo verdadero para siempre y la caché
    no cachea nunca — justo en la bóveda joven, donde cada indicador cuelga sin destino y el bucle
    es más largo."""
    for s in ("est-uno", "est-dos", "est-tres"):
        mk_note(toy_vault.STARS, s,
                {"tags": ["star"], "P_rot_days": 1.0, "planets": [],
                 "activity_indicators_expected": ["BIS", "S-index", "FWHM"]}, "Prosa.\n")
    link_from_log(toy_vault, "est-uno", "est-dos", "est-tres")
    n = _contar_indices(monkeypatch)
    lint.collect()
    capsys.readouterr()
    assert n[0] == 1, f"el índice se re-construyó {n[0]} veces sin un solo concepto en la bóveda"


def test_la_lente_declarada_sin_su_sub_seccion_bloquea(toy_vault, capsys):
    """#239 — el chequeo de coherencia de #188, un nivel abajo: la lente es lo que distingue dos
    lecturas del mismo sujeto, así que sin él la segunda vuelve a ser invisible."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star", "enfasis": "ruido"}]},
            "# p\n\n## Vista — Estrella Test\n\ntexto\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "ruido" in _seccion(rep, "vista declarada sin su sección"), rep


def test_la_sub_seccion_de_lente_sin_declarar_tambien_bloquea(toy_vault, capsys):
    """El otro sentido: una lectura escrita en el cuerpo que `vistas[]` no declara."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [{"sujeto": "Estrella Test", "tipo": "star"}]},
            "# p\n\n## Vista — Estrella Test\n\ntexto\n\n### Lente — ruido\n\notra lectura\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "ruido" in _seccion(rep, "vista declarada sin su sección"), rep


# ── #291 · la alternativa de faceta con POBLACIÓN CERO (la simétrica de #236) ─
def test_alternativa_de_faceta_con_poblacion_cero(toy_vault, monkeypatch):
    """#291 — #236 cubrió la faceta que matchea DE MÁS y dejó abierta la simétrica, que es más
    silenciosa: la alternativa que no matchea nada. La faceta sigue compilando, el corte sigue
    dando un número plausible, el registro guarda la lente como vigente, y el término no participa
    — indistinguible de «ese término no aparece en la literatura». Medido: `non-?gaussianity
    matrix` (un `|` perdido) sobre un corpus con 29 archivos que dicen `non-gaussianity`."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "facet": "non-?gaussianity matrix|negentropy|negentropy"}})
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nVer [[2000Hyv]].\n", encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2000Hyv.md").write_text(
        "---\nbibcode: 2000Hyv\ntitle: Independent component analysis\nthesis_links: [ica]\n"
        "keywords: [non-gaussianity]\n---\n\n## Abstract\n\nnegentropy maximisation.\n",
        encoding="utf-8")
    cat = lint.collect().por_clave("faceta_muerta")
    hallazgos = [m for _n, m in cat.items]
    assert any("non-?gaussianity matrix" in h and "no matchea" in h for h in hallazgos)
    assert any("DUPLICADA" in h and "negentropy" in h for h in hallazgos)
    assert not any("negentropy" in h and "no matchea" in h for h in hallazgos), \
        "la alternativa VIVA no se reporta"
    assert cat.severidad == lint.SEV_BACKLOG, "nunca bloqueante (#291)"


def test_faceta_sin_notas_es_NO_EVALUABLE_y_no_todas_muertas(toy_vault, monkeypatch):
    """D-43 — sobre un tema recién declarado el chequeo no puede correr, y «todas muertas» sería el
    veredicto inventado que la categoría existe para no producir."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "facet": "independent component|negentropy"}})
    hallazgos = [m for _n, m in lint.collect().por_clave("faceta_muerta").items]
    assert any("no evaluable" in h and "población 0" in h for h in hallazgos)
    assert not any("no matchea" in h for h in hallazgos)


# ── #296 · los dos vocabularios cerrados que nadie validaba ──────────────────
def test_pdf_source_fuera_de_vocabulario_bloquea(toy_vault, capsys):
    """#296 — `CLAUDE.md` los declara CERRADOS y nadie los validaba, a diferencia de sus hermanos
    (`role`, `pending_source`, `unidad_cita`). No es cosmético: el campo DECIDE LECTURAS —`eprint`
    dice que las citas son contra el preprint— y un valor fuera de vocabulario cae por el `else` de
    todo `== "eprint"` en silencio, y un `eprint` mal escrito enciende ramas que no lo
    son. Medido: 2 de 138 notas llevaban PROSA en el campo."""
    paper_extraido(toy_vault, "2020malA....1A", pdf_source="null el 2026-08-29")
    rc, out = run_lint(capsys)
    assert rc != 0
    assert "pdf_source" in out and "fuera del vocabulario" in out


def test_fulltext_source_fuera_de_vocabulario_bloquea(toy_vault, capsys):
    paper_extraido(toy_vault, "2020malB....1B", fulltext_source="a mano")
    rc, out = run_lint(capsys)
    assert rc != 0 and "fulltext_source" in out


def test_source_ausente_o_null_es_DESCONOCIDO_y_no_bloquea(toy_vault, capsys):
    """`null`/ausente es el valor legítimo de *desconocido*, que NO es «publicado» (#57): tratarlo
    como error obligaría a inventar una procedencia."""
    paper_extraido(toy_vault, "2020okA....1A", pdf_source=None)
    rc, out = run_lint(capsys)
    assert rc == 0
    assert "`pdf_source: None`" not in out and "pdf_source` fuera" not in out
    # #479 — desconocido sigue sin ser error; lo que sí es, con PDF en disco, es BACKLOG que nombra
    # dónde declararlo (y sin PDF ni siquiera eso)
    cat = lint.collect().por_clave("pdf_sin_procedencia")
    assert cat.severidad == lint.SEV_BACKLOG


# ── #297 · el reuso D-18 y la pasada de red que nunca corrió ─────────────────
def test_reuso_entre_slugs_con_eprint_y_sin_versions_es_backlog(toy_vault, capsys):
    """#297 — `↺ copiado sin ir a la red` se lee como «nos ahorramos una descarga», y lo que también
    pasó es que un sujeto nuevo heredó un artefacto cuya antigüedad nadie chequeó. La respuesta
    natural —«si hubiera versión nueva la búsqueda habría traído OTRO bibcode y D-19 los une»— es
    falsa justo en el caso frecuente: el DOI del preprint identifica el **depósito**, así que #216
    garantiza que preprint y publicado no colisionen. Medido: 62 % de un corpus real es `eprint`."""
    paper_extraido(toy_vault, "2002arXiv0201001C", pdf_source="eprint")
    for slug in ("ica", "ica_ruido"):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2002arXiv0201001C.pdf").write_bytes(b"%PDF-1.4\n")
    cat = lint.collect().por_clave("reuso_sin_chequear")
    assert any(stem == "2002arXiv0201001C" and "sin `versions[]`" in m for stem, m in cat.items)
    assert any("--bibcodes 2002arXiv0201001C" in m for _s, m in cat.items), "el comando, listo para pegar"
    assert cat.severidad == lint.SEV_BACKLOG


def test_reuso_chequeado_sin_version_publicada_se_cierra(toy_vault):
    """#705 — `sweep_external --bibcodes` miró y no hay versión publicada: el hallazgo se cierra."""
    paper_extraido(toy_vault, "2002arXiv0201001C", pdf_source="eprint", versions_chequeado="2026-12-19")
    paper_extraido(toy_vault, "2003arXiv0301001D", pdf_source="eprint",
                   versions_disponible="2004ApJ...1D")   # found: the debt is #298's, not this one's
    for stem in ("2002arXiv0201001C", "2003arXiv0301001D"):
        for slug in ("ica", "ica_ruido"):
            (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
            (cfg.PDFS / slug / f"{stem}.pdf").write_bytes(b"%PDF-1.4\n")
    assert not [stem for stem, _m in lint.collect().por_clave("reuso_sin_chequear").items
                if stem != "(la bóveda)"]


def test_549_el_reuso_con_bibcode_de_revista_es_de_298_no_de_297(toy_vault):
    """#549 — con bibcode de revista «¿salió publicado?» ya está contestado: es la población de
    #298, que además manda el `acepta_preprint` firmado a «decisión declarada». Listarlo acá era
    doble conteo con dos acciones distintas (medido: 27 de 31 en una bóveda real)."""
    paper_extraido(toy_vault, "2016ApJ...821L..19N", pdf_source="eprint")
    for slug in ("kapteyn", "gj_581"):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2016ApJ...821L..19N.pdf").write_bytes(b"%PDF-1.4\n")
    stems = {s for s, _m in lint.collect().por_clave("reuso_sin_chequear").items}
    assert "2016ApJ...821L..19N" not in stems


def test_el_reuso_ya_chequeado_no_es_hallazgo(toy_vault):
    """Con `versions[]` poblado alguien ya miró: repetirlo convierte la categoría en ruido. Y un
    artefacto que vive bajo UN solo slug no fue reusado."""
    paper_extraido(toy_vault, "2002Cardoso", pdf_source="eprint",
                   versions=[{"bibcode": "2002arXiv...1C"}])
    for slug in ("ica", "ica_ruido"):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2002Cardoso.pdf").write_bytes(b"%PDF-1.4\n")
    paper_extraido(toy_vault, "2015Solo", pdf_source="eprint")
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "ica" / "2015Solo.pdf").write_bytes(b"%PDF-1.4\n")
    stems = {s for s, _m in lint.collect().por_clave("reuso_sin_chequear").items}
    assert "2002Cardoso" not in stems and "2015Solo" not in stems


def test_la_pasada_de_red_que_nunca_corrio_se_dice(toy_vault, capsys):
    """D-43 aplicado a la caducidad: una bóveda donde `sweep_external` nunca corrió no tiene
    NINGUNA de las seis caducidades chequeadas, y eso no se veía en ningún lado — el mismo falso
    limpio que un chequeo que no corrió leído como verde."""
    paper_extraido(toy_vault, "2020unoA....1A")
    hallazgos = [m for _s, m in lint.collect().por_clave("reuso_sin_chequear").items]
    assert any("_red.yaml` no existe" in h and "seis caducidades" in h for h in hallazgos)
    (cfg.REGISTRO).mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "_red.yaml").write_text(
        "ultima_pasada_red:\n  fecha: 2026-08-30\n  cubrio: [versiones]\n", encoding="utf-8")
    hallazgos = [m for _s, m in lint.collect().por_clave("reuso_sin_chequear").items]
    assert not any("_red.yaml" in h for h in hallazgos)


def test_el_registro_de_la_pasada_de_red_no_es_un_sujeto(toy_vault, capsys):
    """#297 — `_red.yaml` es de la bóveda entera (D-46), no de un sujeto: no tiene `busquedas`, así
    que el bloque de *lente desincronizada* lo reportaba como «no evaluado» y mandaba a re-correr
    «la cadena del sujeto» sobre un slug que no existe. Un hallazgo sobre un sujeto inventado es la
    atribución falsa de la regla de método nº 4."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "_red.yaml").write_text(
        "ultima_pasada_red:\n  fecha: 2026-08-30\n  cubrio: [versiones]\n", encoding="utf-8")
    slugs = {s for s, _m in lint.collect().por_clave("lente_desync").items}
    assert "_red" not in slugs


# ── #298 · la bóveda apoyada en el preprint ─────────────────────────────────
def test_la_version_publicada_disponible_es_backlog(toy_vault):
    """#298 — versiones era la ÚNICA de las seis caducidades que no dejaba nada en la bóveda: una
    línea en stdout y listo, así que correr la pasada y no actuar en el momento borraba el
    hallazgo. `versions_disponible` lo hace sobrevivir, y el lint lo levanta con el comando."""
    paper_extraido(toy_vault, "2024arXiv240108468K", versions_disponible="2025ITSP...73..876S")
    hallazgos = dict(lint.collect().por_clave("version_publicada").items)
    assert "2025ITSP...73..876S" in hallazgos["2024arXiv240108468K"]
    assert "--rename-paper" in hallazgos["2024arXiv240108468K"]


def test_el_eprint_con_bibcode_publicado_es_backlog(toy_vault):
    """El hueco que ningún detector tenía dueño: `fetch_pdf` prueba el eprint PRIMERO (bien: es
    libre y es la rama que más rinde), y la consecuencia no la miraba nadie — 82 de 138 notas
    medidas leen el preprint **teniendo bibcode publicado**, o sea sin problema de identidad que
    `discover_versions` pueda ver, y nada empuja en la otra dirección. ⚠ #363: acá decía además que
    el `eprint` exime del chequeo de cita textual — salió en 1.111.0 (#275)."""
    paper_extraido(toy_vault, "2018IEEEA...625336F", pdf_source="eprint")
    hallazgos = dict(lint.collect().por_clave("version_publicada").items)
    assert "bibcode PUBLICADO" in hallazgos["2018IEEEA...625336F"]
    # el que sigue siendo eprint NO es este hallazgo: ahí manda `discover_versions` (D-19)
    paper_extraido(toy_vault, "2024arXiv240513912Z", pdf_source="eprint")
    assert "2024arXiv240513912Z" not in dict(lint.collect().por_clave("version_publicada").items)
    assert lint.collect().por_clave("version_publicada").severidad == lint.SEV_BACKLOG


# ── #302 · el STATUS es ESTADO, no bitácora ─────────────────────────────────
def test_status_con_varias_listas_de_proximos_pasos_es_backlog(toy_vault):
    """#302 — el `STATUS.md` se volvió append-only, que es el trabajo del `log`. Medido: 537 líneas,
    12 encabezados fechados y **cuatro** listas de próximos pasos, una de las cuales afirma que
    falta algo que otra parte del mismo archivo declara hecho. Es el primer archivo que un agente
    lee al iniciar sesión, así que arranca por la lista equivocada y trabaja sobre un estado que no
    existe."""
    cfg.STATUS.write_text(
        "# Estado\n\n## Próximos pasos, en orden\n\n1. a\n\n# ESTADO AL 2026-08-29\n\n"
        "## Próximos pasos, en orden\n\n1. b\n\n## Lo que sigue\n\n- c\n", encoding="utf-8")
    hallazgos = [m for _f, m in lint.collect().por_clave("status_apilado").items]
    assert any("3 secciones de próximos pasos" in h for h in hallazgos)
    assert any("wiki/log.md" in h for h in hallazgos)
    assert lint.collect().por_clave("status_apilado").severidad == lint.SEV_BACKLOG


def test_status_con_encabezados_fechados_apilados_y_su_techo(toy_vault):
    """La firma del apilamiento: un `# ESTADO AL <fecha>` por corte de contexto, uno arriba del
    otro. El agente, al quedarse sin contexto, appendea un snapshot de handoff en vez de reemplazar
    el estado — porque reemplazar destruiría lo que todavía no está en el `log`, y nada le decía
    que el `log` es el lugar de eso."""
    cabeceras = "\n".join(f"# ESTADO AL 2026-08-2{i}\n\ntexto\n" for i in range(5))
    cfg.STATUS.write_text("# Estado\n\n" + cabeceras, encoding="utf-8")
    hallazgos = [m for _f, m in lint.collect().por_clave("status_apilado").items]
    assert any("encabezados fechados apilados" in h and "se reescribe" in h for h in hallazgos)
    # y el techo de tamaño, declarado
    cfg.STATUS.write_text("# Estado\n\n" + "línea\n" * (lint.STATUS_MAX_LINEAS + 5),
                          encoding="utf-8")
    assert any("techo declarado" in m and "líneas" in m
               for _f, m in lint.collect().por_clave("status_apilado").items)


def test_un_status_sano_no_es_hallazgo(toy_vault):
    """La semilla del template: un estado con UNA lista de próximos pasos y sin bitácora."""
    cfg.STATUS.write_text("# Estado de la bóveda\n\n## Estado actual\n\n- recién instanciada\n\n"
                          "## Próximos pasos\n\n1. definir el objetivo\n", encoding="utf-8")
    assert lint.collect().por_clave("status_apilado").items == ()


def test_alcance_desfasado_es_backlog(toy_vault):
    """#312 — el chequeo de completitud compara contra el `alcance` de la NOTA, así que uno viejo lo
    hace concluir que se citó material fuera de alcance cuando lo que pasó es que el alcance se
    amplió y nadie lo estampó."""
    write_yaml(cfg.THEMES_YAML, {"ica_ruido": {
        "title": "ICA ruidosa", "concept": "ica-ruido", "area": "methods", "source": "local-pdfs",
        "sources": [{"key": "2001HKO", "unidad_cita": "pagina", "alcance": "caps. 6-9, 15, cap. 13"}]}})
    paper_extraido(toy_vault, "2001HKO", unidad_cita="pagina", alcance="caps. 6-9 y 15")
    hallazgos = dict(lint.collect().por_clave("alcance_desfasado").items)
    assert "cap. 13" in hallazgos["2001HKO"] and "--restamp-alcance" in hallazgos["2001HKO"]
    assert lint.collect().por_clave("alcance_desfasado").severidad == lint.SEV_BACKLOG


# ── #315/#316 · a quién se le pregunta, y contra qué se decide ───────────────
def test_la_cita_se_prueba_contra_SU_fuente(toy_vault, capsys):
    """#316 — un párrafo que contrasta dos papers es la forma normal de la prosa que este framework
    pide, y probar cada cita contra cada bibcode marca la nota **por decir la verdad**: medido, 12
    de 12 hallazgos duros de un hub, en cuatro líneas que atribuyen bien en prosa. Y el arreglo
    aparente —reatribuir la cita al bibcode contra el que se testeó— **destruye la inferencia**."""
    for stem, txt in (("2013Voss", "requires the latent signals to be whitened"),
                      ("2004Davies", "the issues become significantly more complicated")):
        paper_extraido(toy_vault, stem)
        (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / "ica" / f"{stem}.txt").write_text(txt, encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\n"
        "El primero pide «requires the latent signals to be whitened» [[2013Voss]], mientras que "
        "«the issues become significantly more complicated» [[2004Davies]] lo generaliza.\n",
        encoding="utf-8")
    assert lint.collect().por_clave("cita_no_verbatim").items == (), \
        "cada cita está en SU fuente: probarlas contra todas fabricaba dos hallazgos"


def test_la_cita_ambigua_declara_que_lo_es(toy_vault):
    """Sin `[[bibcode]]` adyacente la ambigüedad es un DATO FALTANTE, no un hallazgo: se prueba
    contra todas —como antes— pero el mensaje dice que el hallazgo es más débil."""
    paper_extraido(toy_vault, "2013Voss")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2013Voss.txt").write_text("otra cosa", encoding="utf-8")
    paper_extraido(toy_vault, "2004Davies")
    (cfg.FULLTEXT / "ica" / "2004Davies.txt").write_text("otra cosa", encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nSegún [[2013Voss]] y [[2004Davies]], vale la "
        "afirmación «una cita que no lleva su bibcode al lado».\n", encoding="utf-8")
    hallazgos = [m for _s, m in lint.collect().por_clave("cita_no_verbatim").items]
    assert any("no lleva `[[bibcode]]` adyacente" in h and "más débil" in h for h in hallazgos)


def test_la_cita_que_esta_en_la_EXTRACCION_no_es_defecto_de_la_nota(toy_vault):
    """#315/#317 — la extracción es la transcripción hecha **leyendo el PDF**, así que si la cita
    está ahí la nota es fiel y lo que falló es el `.txt` (#205 lo declara índice degradado). Medido
    con el `.txt` como único juez: señal 2 de 17 en un concepto y **0 de 35** en otro."""
    paper_extraido(toy_vault, "1998Hyvarinen")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "1998Hyvarinen.txt").write_text(
        "texto con   columnas   empalmadas y la fórmula vaciada", encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "1998Hyvarinen.json").write_text(json.dumps(
        {"bibcode": "1998Hyvarinen", "ejes": {},
         "ground_truth": [{"que": "ruido", "valor": "The noise in the model is assumed to be "
                                                    "Gaussian with known covariance"}]}),
        encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nDice «The noise in the model is assumed to be "
        "Gaussian with known covariance» [[1998Hyvarinen]].\n", encoding="utf-8")
    assert lint.collect().por_clave("cita_no_verbatim").items == ()
    degradado = [m for _s, m in lint.collect().por_clave("cita_txt_degradado").items]
    assert any("está en la EXTRACCIÓN" in m and "la nota está bien" in m for m in degradado)


def test_las_dos_lecturas_del_MISMO_pdf_que_no_coinciden_tienen_categoria(toy_vault):
    """#333 — la extracción aprueba la cita y el `.txt` de esa misma fuente trae el arranque y sigue
    distinto, en prosa. Sin esta rama el veredicto nuevo caía por el `else` y se reportaba como
    *«no se puede chequear»*, que es la atribución falsa que la regla de método nº 4 llama peor.

    Backlog, nunca bloqueante: el `.txt` es un índice degradado (#205) y el lint no puede decidir
    cuál de las dos lecturas gana — la marca `⚠verificar en el PDF` es lo que sí puede pedir."""
    paper_extraido(toy_vault, "1998Hyvarinen")
    comun = "The noise in the model is assumed to be Gaussian with a covariance matrix that is "
    cita = comun + "known in advance"
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "1998Hyvarinen.txt").write_text(
        "prosa. " + comun + "estimated from the residuals of the fit. más prosa.",
        encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "1998Hyvarinen.json").write_text(json.dumps(
        {"bibcode": "1998Hyvarinen", "ejes": {},
         "ground_truth": [{"que": "ruido", "valor": cita}]}), encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        f"---\ntags: [concept]\n---\n\n# ICA\n\nDice «{cita}» [[1998Hyvarinen]].\n",
        encoding="utf-8")
    rep = lint.collect()
    assert rep.por_clave("cita_txt_degradado").items == (), "no es «el índice lo perdió»"
    discrepa = [m for _s, m in rep.por_clave("cita_txt_discrepa").items]
    assert any("el `.txt` de 1998Hyvarinen dice" in m and lint.VERIFICAR_PDF_MARK in m
               for m in discrepa)


def test_437_la_extraccion_de_un_PDF_REEMPLAZADO_no_bloquea_sola_y_el_txt_nuevo_si(toy_vault):
    """⛔ #437 — con `_paginacion` la extracción describe un documento que ya no está: su cola
    distinta es la redacción del preprint, no evidencia contra el PDF en disco. El `.txt` nuevo
    que calla → backlog con la marca (no `cita_inventada`); el `.txt` nuevo que trae el arranque y
    sigue distinto → bloquea, nombrando al testigo nuevo."""
    paper_extraido(toy_vault, "1998Hyvarinen")
    comun = "The noise in the model is assumed to be Gaussian with a covariance matrix that is "
    preprint, publicada = comun + "known in advance", comun + "assumed to be known"
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "1998Hyvarinen.txt").write_text("prosa que no la dice.", encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "1998Hyvarinen.json").write_text(json.dumps(
        {"bibcode": "1998Hyvarinen", "ejes": {}, "ground_truth": [{"que": "ruido", "valor": preprint}],
         "_paginacion": {"reemplazo": "2026-09-10", "motivo": "versión del editor"}}), encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        f"---\ntags: [concept]\n---\n\n# ICA\n\nDice «{publicada}» [[1998Hyvarinen]].\n",
        encoding="utf-8")
    rep = lint.collect()
    assert rep.por_clave("cita_inventada").items == (), "la lectura vieja no acusa sola"
    discrepa = [m for _s, m in rep.por_clave("cita_txt_discrepa").items]
    assert any("PDF REEMPLAZADO" in m and lint.VERIFICAR_PDF_MARK in m for m in discrepa), discrepa


def test_437_el_txt_NUEVO_que_sigue_distinto_BLOQUEA(toy_vault):
    """La mitad que bloquea: «cambiada» se mide contra el PDF que está en disco."""
    paper_extraido(toy_vault, "1998Hyvarinen")
    comun = "The noise in the model is assumed to be Gaussian with a covariance matrix that is "
    preprint, publicada = comun + "known in advance", comun + "assumed to be known"
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "1998Hyvarinen.txt").write_text(
        "prosa. " + comun + "estimated from the residuals of the fit. más prosa.", encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "1998Hyvarinen.json").write_text(json.dumps(
        {"bibcode": "1998Hyvarinen", "ejes": {}, "ground_truth": [{"que": "ruido", "valor": preprint}],
         "_paginacion": {"reemplazo": "2026-09-10", "motivo": "versión del editor"}}), encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        f"---\ntags: [concept]\n---\n\n# ICA\n\nDice «{publicada}» [[1998Hyvarinen]].\n",
        encoding="utf-8")
    inventada = [m for _s, m in lint.collect().por_clave("cita_inventada").items]
    assert any("`.txt` NUEVO" in m and "1998Hyvarinen" in m for m in inventada), inventada


def test_el_silencio_de_la_extraccion_NO_es_fabricacion(toy_vault):
    """#321 — la premisa de #317 §5 («si no está en el JSON, la fabricó el sintetizador») sólo
    valdría si la extracción contuviera toda frase citable del paper. Es una transcripción
    **selectiva y lenteada** (#188), y el framework manda citar del PDF (#205): medido, entre los 20
    hits «no está en ninguna extracción» había citas legítimas, una de ellas usada por #315 como
    ejemplo de cita CORRECTA. El silencio se declara, no bloquea (D-43)."""
    paper_extraido(toy_vault, "2010ComonJutten")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2010ComonJutten.txt").write_text("texto   con   columnas empalmadas",
                                                              encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "2010ComonJutten.json").write_text(
        '{"bibcode": "2010ComonJutten", "ground_truth": [{"valor": "otra cosa que sí extrajo"}]}',
        encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nDice «If the noise spatial coherence is known one "
        "can build an unbiased estimator of the mixing matrix» [[2010ComonJutten]].\n",
        encoding="utf-8")
    assert lint.collect().por_clave("cita_inventada").items == (), \
        "una cita leída del PDF que la extracción no transcribió NO es una fabricación"
    assert lint.collect().por_clave("cita_no_verbatim").items != ()


def test_la_cita_ATRIBUIDA_a_otra_fuente_si_bloquea(toy_vault):
    """#321 — evidencia POSITIVA: la frase está verbatim en la extracción de **otro** bibcode de la
    misma nota. Ahí la extracción no calla: dice que la cita se movió de fuente (6 de 32 medidos)."""
    for stem, valor in (("2013Voss", "la frase que este paper sí dice sobre el blanqueo previo"),
                        ("2004Davies", "otra cosa completamente distinta que dice el otro paper")):
        paper_extraido(toy_vault, stem)
        (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / "ica" / f"{stem}.txt").write_text("nada de eso", encoding="utf-8")
        (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
        (cfg.EXTRACCION / "ica" / f"{stem}.json").write_text(
            '{"bibcode": "%s", "ground_truth": [{"valor": "%s"}]}' % (stem, valor),
            encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nPor un lado [[2013Voss]] lo plantea.\n\n"
        "Y «la frase que este paper sí dice sobre el blanqueo previo» [[2004Davies]].\n",
        encoding="utf-8")
    hallazgos = [m for _s, m in lint.collect().por_clave("cita_inventada").items]
    assert any("atribuida a la fuente equivocada" in h and "2013Voss" in h for h in hallazgos)


def test_la_cita_COMPLETADA_al_copiar_bloquea_el_cierre(toy_vault):
    """#318 con la premisa de #321: la otra evidencia positiva es el patrón medido en #314 — el
    arranque coincide con lo que la extracción transcribió y la **cola diverge**, o sea que el
    recorte se completó con lo plausible. Eso sí prueba que la cita se alteró, y una operación que
    altera una cita textual no puede cerrar en verde."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "query": "q"}})
    paper_extraido(toy_vault, "2013Voss", thesis_links=["ica"])
    real = ("conflicts with the definition of quasi-whitening given in the reference which "
            "requires the latent signals to be whitened")
    inventada = ("conflicts with the definition of quasi-whitening given in the reference which "
                 "requires the noise covariance to be known")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2013Voss.txt").write_text(real, encoding="utf-8")
    (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica" / "2013Voss.json").write_text(
        '{"bibcode": "2013Voss", "ground_truth": [{"valor": "%s"}]}' % real, encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        f"---\ntags: [concept]\n---\n\n# ICA\n\nDice «{inventada}» [[2013Voss]].\n",
        encoding="utf-8")
    cat = lint.collect().por_clave("cita_inventada")
    assert any("se completó al copiar" in m for _s, m in cat.items)
    assert cat.severidad == lint.SEV_CIERRE
    sin, con = lint.collect(cierre=False), lint.collect(cierre=True, slug="ica")
    assert "cita_inventada" not in {c.clave for c in sin.bloquean()}
    assert "cita_inventada" in {c.clave for c in con.bloquean()}


def test_sin_extraccion_en_disco_NO_es_una_cita_inventada(toy_vault):
    """D-43 — «no está en la extracción» sólo significa algo si la extracción EXISTE: una fuente
    off-ADS sin extraer, o una bóveda pre-#311 sin migrar, daría un **bloqueante inventado**, que es
    la simétrica del falso limpio. Queda en backlog, como siempre."""
    paper_extraido(toy_vault, "2013Voss")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2013Voss.txt").write_text("otra cosa", encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nDice «una frase larga que no está en ningún lado del corpus» "
        "[[2013Voss]].\n", encoding="utf-8")
    assert lint.collect().por_clave("cita_inventada").items == ()
    assert lint.collect().por_clave("cita_no_verbatim").items != ()


def test_la_cita_AMBIGUA_tampoco_sube_a_cierre(toy_vault):
    """La tercera parte de la partición (#316): sin `[[bibcode]]` adyacente el hallazgo ya se declara
    más débil — subirlo a bloqueante sería frenar el cierre por un dato faltante."""
    for stem in ("2013Voss", "2004Davies"):
        paper_extraido(toy_vault, stem)
        (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / "ica" / f"{stem}.txt").write_text("otra cosa", encoding="utf-8")
        (cfg.EXTRACCION / "ica").mkdir(parents=True, exist_ok=True)
        (cfg.EXTRACCION / "ica" / f"{stem}.json").write_text(
            '{"bibcode": "%s", "ground_truth": [{"valor": "otra cosa"}]}' % stem, encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "ica.md").write_text(
        "---\ntags: [concept]\n---\n\n# ICA\n\nSegún [[2013Voss]] y [[2004Davies]], vale «una cita larga "
        "que no lleva su bibcode adyacente en ningún lado».\n", encoding="utf-8")
    assert lint.collect().por_clave("cita_inventada").items == ()
    assert lint.collect().por_clave("cita_no_verbatim").items != ()


def _con_estado_desfasado(dirpath, stem, slug, tags):
    """Nota que PUBLICA una línea de estado distinta de la que el estampador daría hoy (#233)."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.save_registro(slug, {"slug": slug, "busquedas": [
        {"fecha": "2026-01-01", "query": "q", "rows": 10, "n_total": 3, "n_found": 3,
         "n_core": 1, "n_candidates": 0, "bibcodes": ["2013Voss"]}]})
    return mk_note(dirpath, stem, {"tags": tags},
                   f"{mn.GENERATOR_LINE}1.0.0_\n{lint.ESTADO_PREFIJO}algo viejo_\n\ncuerpo\n")


def test_el_remedio_de_la_cabecera_desfasada_CORRE_en_el_sujeto_que_nombra(toy_vault, capsys):
    """#334 — el remedio salía como `make_notes.py <slug>` pelado, y `_entity_slug` devuelve el slug
    del TEMA para toda nota de `concepts/`: el 100 % de la población de conceptos recibía un comando
    que `make_notes` REHÚSA (desde #331; antes reventaba con `KeyError`). El comando es uno solo y
    vive en `lib_config.make_notes_cmd` (INV-141) — escribirlo acá otra vez es el molde de #215/#324.
    """
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ICA",
                                         "query": "q"}})
    _con_estado_desfasado(cfg.CONCEPTS / "methods", "ICA", "ica", ["methods"])
    _con_estado_desfasado(cfg.STARS, "test_star", "test_star", ["star"])
    link_from_log(toy_vault, "ICA", "test_star")
    _rc, rep = run_lint_reporte(capsys)
    assert "`python scripts/make_notes.py ica --theme`" in rep
    assert "`python scripts/make_notes.py test_star`" in rep
    # ⛔ La estrella NO se lleva el flag de arrastre: el remedio de un sujeto no puede nombrar la
    # config del otro.
    assert "make_notes.py test_star --theme" not in rep


# ── #351 · el tema de MÉTODO que hereda el `fq` del objetivo en silencio ─────

def _tema_ica(**extra):
    return {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                    "facet": "independent component", **extra}}


def test_tema_de_metodo_sin_search_fq_se_reporta_con_lo_que_hereda(toy_vault):
    """#351 — `facet:` propia = tema de MÉTODO (D-26); sin `search_fq` hereda el del objetivo, que
    acota el universo **server-side, antes de traer nada**, y ninguna faceta puede recuperar lo que
    ese `fq` dejó afuera. Medido en `ica`: 0 papers por la puerta fundacional con el fq heredado
    (con `fundacional_min_citas: 2000` declarado) y 2 sin él. Ese tema se ingestó, se sintetizó y se
    cerró sin su canon, y nada en el reporte decía que faltara."""
    write_yaml(cfg.THEMES_YAML, _tema_ica())
    cat = lint.collect().por_clave("tema_fq_heredado")
    hallazgos = [m for _n, m in cat.items]
    assert any("NO declara `search_fq`" in h and "database:astronomy" in h for h in hallazgos), \
        hallazgos
    assert cat.severidad == lint.SEV_BACKLOG, "heredar puede ser correcto: nunca bloqueante"
    assert cat.poblacion == "temas", "INV-40: la categoría declara sobre qué población miró"


def test_search_fq_DECLARADO_incluido_null_calla_al_lint(toy_vault):
    """#351 — el hallazgo es sobre el NO declarar. Un `null` declarado es una decisión (D-43) y no
    se lee igual que no declarar nada: si lo reportáramos, la única salida sería la que el usuario
    ya tomó."""
    for declarado in ("database:(astronomy OR physics)", None):
        write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=declarado))
        assert lint.collect().por_clave("tema_fq_heredado").items == (), declarado


def test_tema_sin_facet_propia_no_es_tema_de_metodo(toy_vault):
    """#351 — un tema sin `facet:` propia corre con la lente global a propósito: heredar el `fq`
    del objetivo es exactamente lo que le corresponde."""
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "GP", "concept": "gp", "query": "abs:x"}})
    assert lint.collect().por_clave("tema_fq_heredado").items == ()


def test_objetivo_que_no_acota_no_deja_nada_afuera(toy_vault):
    """#351 — con `search_fq: null` en el objetivo, heredar no excluye nada: nombrar una exclusión
    que no existe es la atribución falsa que la regla de método nº 4 prohíbe."""
    obj = yaml.safe_load(cfg.OBJECTIVE_YAML.read_text(encoding="utf-8"))
    obj["relevance"]["search_fq"] = None
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    write_yaml(cfg.THEMES_YAML, _tema_ica())
    assert lint.collect().por_clave("tema_fq_heredado").items == ()

# ── #344 · el par nota ↔ hermano de auditoría ────────────────────────────────────────────────────

def _con_subsecciones(toy_vault, stem="nota-verif"):
    """La nota de `_con_ancla` con su cabecera canónica y las tres sub-secciones: así el escenario
    nace limpio y cada test de abajo rompe UNA sola cosa."""
    nota = toy_vault.CONCEPTS / "methods" / f"{stem}.md"
    frags = lb.verif_subsection_lines(lb.verif_rows(nota), "")
    t = nota.read_text(encoding="utf-8").replace(
        "## Verificación de citas",
        f"## Verificación de citas\n\n{_cabecera(toy_vault, stem)}\n", 1)
    nota.write_text(t + f"\nInferencias declaradas {frags['Inferencias declaradas']}: ninguna.\n"
                        f"Omisiones en transcripciones: ninguna.\n"
                        f"Condiciones perdidas {frags['Condiciones perdidas']}: ninguna.\n",
                    encoding="utf-8")
    return nota


def test_el_par_completo_no_dispara_ninguna_de_las_cuatro(toy_vault, capsys):
    """Control de cordura (#344): nota con cabecera canónica + hermano con la tabla = sin hallazgo.
    Sin este test, los cuatro de abajo podrían pasar por un escenario roto de base."""
    _con_ancla(toy_vault, CUERPO)
    _con_subsecciones(toy_vault)
    rc, _ = run_lint_reporte(capsys)
    res = lint.collect()
    for clave in ("verif_sin_hermano", "verif_huerfano", "verif_cabecera"):
        assert res.por_clave(clave).items == (), clave
    assert rc == 0


def test_la_cabecera_sin_su_hermano_BLOQUEA(toy_vault, capsys):
    """#344 — la nota publica una línea que afirma N pares y la tabla que la respalda no está en
    ningún lado. No es «cero vencidos»: es una afirmación que nadie puede evaluar (D-43)."""
    _con_ancla(toy_vault, CUERPO)
    _hermano(toy_vault).unlink()
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    assert "nota-verif.verif.md" in _seccion(rep, "SIN su hermano"), rep
    assert lint.collect().por_clave("verif_sin_hermano").severidad == lint.SEV_BLOQUEANTE


def test_el_hermano_sin_su_nota_BLOQUEA(toy_vault, capsys):
    """La otra mitad del par: un rastro de auditoría cuya nota ya no existe no se puede cerrar
    contra nada, y dentro de tres meses se lee como si la nota nunca hubiera existido."""
    _con_ancla(toy_vault, CUERPO)
    _con_subsecciones(toy_vault)
    (toy_vault.CONCEPTS / "methods" / "nota-verif.md").unlink()
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1
    assert "nota-verif.verif.md" in _seccion(rep, "HUÉRFANO"), rep
    assert lint.collect().por_clave("verif_huerfano").severidad == lint.SEV_BLOQUEANTE


def test_la_cabecera_desincronizada_del_hermano_bloquea_en_el_cierre(toy_vault, capsys):
    """INV-148 — INV-81 cruzando archivos. Desde #344 la cabecera es lo ÚNICO del rastro que viaja
    con la nota, y la tabla que describe vive en otro archivo: si deriva, el consumidor no tiene
    con qué notarlo. Severidad R-1: la escribe `verify-citations`, que es paso de cierre."""
    _con_ancla(toy_vault, CUERPO)
    _con_subsecciones(toy_vault)
    nota = toy_vault.CONCEPTS / "methods" / "nota-verif.md"
    nota.write_text(nota.read_text(encoding="utf-8").replace("1 pares", "96 pares"),
                    encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "en la pasada periódica es deuda, no bloqueo"
    assert "1 pares; 1 soportadas" in _seccion(rep, "desincronizada de la tabla de su hermano"), rep
    assert lint.main(["--cierre"]) == 1, "con --cierre bloquea: la escribe el paso de cierre"
    capsys.readouterr()


def test_el_hermano_no_se_barre_como_NOTA(toy_vault, capsys):
    """#344 — un hermano no tiene frontmatter, no tiene tipo y su stem (`nota-verif.verif`) no lo
    nombra ningún wikilink: barrerlo como nota lo reportaría como frontmatter roto y como huérfano,
    las dos bloqueantes, en TODA bóveda migrada."""
    _con_ancla(toy_vault, CUERPO)
    _con_subsecciones(toy_vault)
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0
    assert "nota-verif.verif" not in _seccion(rep, "huérfanas"), rep
    assert "nota-verif.verif" not in _seccion(rep, "Frontmatter"), rep


def test_los_wikilinks_del_hermano_siguen_contando(toy_vault, capsys):
    """La tabla vivía en la nota hasta 1.164.0, así que sacarla del barrido bajaría en SILENCIO la
    población del detector de wikilinks rotos —bloqueante— justo sobre el artefacto que existe para
    poder re-auditar."""
    _con_ancla(toy_vault, CUERPO)
    _con_subsecciones(toy_vault)
    h = _hermano(toy_vault)
    h.write_text(h.read_text(encoding="utf-8").replace("[[2020citC...1..1C]]", "[[2020noExiste]]"),
                 encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    assert rc == 1 and "2020noExiste" in rep, rep


# ── #361 · la cascada de descubrimiento (paso 0b) que nunca corrió, o corrió coja ─────────────────

def _tema_offads(source="local-pdfs+web"):
    return {"icasso": {"title": "Icasso", "concept": "icasso", "area": "methods",
                       "facet": "icasso", "search_fq": None, "source": source,
                       "query": 'abs:"icasso"'}}


def _descubrimiento(n_records, cobertura):
    return {"fecha": "2026-08-31", "rows": 25, "n_records": n_records, "n_undedupable": 0,
            "cobertura": {b: {"n": n, "error": e} for b, n, e in cobertura},
            "encontrados": [], "no_deduplicables": [], "almagesto_version": "1.0"}


def test_tema_offads_cuya_cascada_nunca_corrio_es_backlog(toy_vault):
    """#361 (b) — el paso 0b es manual por diseño (#95/#209) y el registro versionado guarda si
    corrió: `descubrimientos`. Nadie lo leía. Medido: un tema cerrado entero —12 papers, 107 pares
    verificados, `lint --cierre` en 0— sin haber corrido la cascada, y ningún gate lo dijo."""
    write_yaml(cfg.THEMES_YAML, _tema_offads())
    cat = lint.collect().por_clave("cascada_sin_correr")
    hallazgos = [m for _n, m in cat.items]
    assert any("nunca corrió" in h and "discover.py --theme icasso" in h for h in hallazgos), hallazgos
    assert cat.severidad == lint.SEV_BACKLOG
    assert cat.poblacion == "temas", "INV-40: la categoría declara sobre qué población miró"


def test_cascada_que_corrio_con_backends_caidos_nombra_cual(toy_vault):
    """#361 (b) — «corrió» con OpenAlex en 429 no es «los tres miraron»: el tercer estado, con el
    backend caído nombrado. Medido en `icasso`: dos corridas, las dos con OpenAlex FALLÓ."""
    write_yaml(cfg.THEMES_YAML, _tema_offads())
    cfg.save_descubrimiento("icasso", _descubrimiento(25, [
        ("ads", 0, None), ("arxiv", 25, None), ("openalex", 0, "OpenAlex HTTP 429: Insufficient budget")]))
    hallazgos = [m for _n, m in lint.collect().por_clave("cascada_sin_correr").items]
    assert len(hallazgos) == 1 and "openalex" in hallazgos[0] and "FALLÓ" in hallazgos[0], hallazgos
    assert "nunca corrió" not in hallazgos[0]


def test_cascada_que_corrio_y_no_trajo_nada_lo_dice(toy_vault):
    """#361 (b) — segundo estado: corrió entera y devolvió cero. No es deuda de correrla: es que la
    consulta no trae nada, y eso pide revisar `query`/`aliases`/`topic`."""
    write_yaml(cfg.THEMES_YAML, _tema_offads())
    cfg.save_descubrimiento("icasso", _descubrimiento(0, [
        ("ads", 0, None), ("arxiv", 0, None), ("openalex", 0, None)]))
    hallazgos = [m for _n, m in lint.collect().por_clave("cascada_sin_correr").items]
    assert len(hallazgos) == 1 and "no trajo nada" in hallazgos[0], hallazgos


def test_un_backend_caido_en_una_corrida_y_sano_en_otra_no_es_deuda(toy_vault):
    """#361 (b) — la unión de las corridas: si OpenAlex cayó el lunes y contestó el martes, el tema
    SÍ tiene su mitad OpenAlex mirada. Y `NO CORRIÓ` (sin `topic:`) no es «caído»: es una decisión
    declarada, que ya reporta la cascada al correr."""
    write_yaml(cfg.THEMES_YAML, _tema_offads())
    cfg.save_descubrimiento("icasso", _descubrimiento(3, [
        ("ads", 3, None), ("arxiv", 0, None), ("openalex", 0, "timeout")]))
    cfg.save_descubrimiento("icasso", _descubrimiento(9, [
        ("ads", 3, None), ("arxiv", 0, None), ("openalex", 6, None),
        ("seed_terms", 0, "NO CORRIÓ: sin `seed_terms:`")]))
    assert lint.collect().por_clave("cascada_sin_correr").items == ()


def test_tema_ads_puro_no_tiene_paso_0b(toy_vault):
    """#361 (b) — el paso 0b lo prescribe el skill para el tema off-ADS o mixto; un tema `source:
    ads` (o sin `source`) se descubre por `query_ads`, y exigirle la cascada inventaría deuda."""
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "GP", "concept": "gp", "query": "abs:gp"}})
    assert lint.collect().por_clave("cascada_sin_correr").items == ()


# ── #360 · tema de MÉTODO sin `ejes:`: hereda los de una bóveda astro, y nadie avisaba ───────────

def test_tema_de_metodo_sin_ejes_se_reporta_con_lo_que_hereda(toy_vault):
    """#360 — simétrico literal de #351 (`tema_fq_heredado`). Medido: un tema cerrado con
    `lint --cierre` en 0 sin proponer nunca sus `ejes:`, y la lectura siguiente preguntando
    `rv`/`activity`/`planet`/`discovery` a papers de neuroimagen."""
    write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None))
    cat = lint.collect().por_clave("tema_ejes_heredados")
    hallazgos = [m for _n, m in cat.items]
    assert any("NO declara `ejes:`" in h for h in hallazgos), hallazgos
    assert cat.severidad == lint.SEV_BACKLOG and cat.poblacion == "temas"


def test_ejes_DECLARADOS_incluido_vacio_callan_al_lint(toy_vault):
    """#360 — `ejes: []` es decisión (D-43), no omisión."""
    for ejes in ([], ["identificabilidad"]):
        write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None, ejes=ejes))
        assert lint.collect().por_clave("tema_ejes_heredados").items == (), ejes


def test_vista_ejes_faltantes_es_NO_EVALUABLE_si_el_tema_hereda_los_ejes(toy_vault):
    """#360 — `vista_ejes_faltantes` compara los ejes que la vista contesta contra la lente que
    declara; con `ejes:` sin declarar esa lente es la GLOBAL, o sea el conjunto equivocado, y el
    chequeo devolvía un cero limpio (o huecos sobre ejes que el tema nunca debió preguntar). D-43:
    no evaluable con su motivo, nunca verde."""
    write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None))
    cuerpo = "## Vista — ica\n\n**Ejes:**\n- **rv:** nada.\n\nprosa.\n"
    paper_con_vista(toy_vault, "2020ejeX...1..1X", thesis_links=["ica"], stars=[], no_sintetizado=None,
                    vistas=[{"sujeto": "ica", "tipo": "theme", "fecha": "2026-08-27",
                             "lente": ["rv", "activity"]}], body=cuerpo)
    hallazgos = [m for n, m in lint.collect().por_clave("vista_ejes_faltantes").items
                 if n == "2020ejeX...1..1X"]
    assert len(hallazgos) == 1 and "no evaluable" in hallazgos[0] and "`ejes:`" in hallazgos[0], hallazgos
    # con los ejes declarados el chequeo vuelve a comparar contra la lente propia
    write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None, ejes=["rv", "activity"]))
    hallazgos = [m for n, m in lint.collect().por_clave("vista_ejes_faltantes").items
                 if n == "2020ejeX...1..1X"]
    assert len(hallazgos) == 1 and "no contesta `activity`" in hallazgos[0], hallazgos


# ── #353 · lo declarado en `sources:` contra lo que dice su `doi` ────────────────────────────────

def _tema_con_fuente(**item):
    base = {"key": "2011Yang", "doi": "10.1371/x", "author": "Yang", "year": 2011,
            "title": "RAICAR-N", "via": "usuario", "motivo": "m"}
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "source": "local-pdfs", "sources": [{**base, **item}]}})


def _registro_fuente(via="crossref", veredicto="autor", detalle="declarado «Yang», Crossref dice «Pendse»",
                     declarado=None, encontrado=None):
    cfg.save_registro("ica", {"slug": "ica", "fuentes_chequeadas": {"2011Yang": {
        "key": "2011Yang", "fecha": "2026-09-04", "via": via, "doi": "10.1371/x",
        "declarado": declarado or {"author": "Yang", "year": 2011, "title": "RAICAR-N"},
        "encontrado": encontrado or {"family": "Pendse", "year": 2011, "title": "A Simple…"},
        "veredicto": veredicto, "detalle": detalle}}})


def test_autor_desmentido_por_crossref_bloquea(toy_vault):
    # @inv INV-159
    """#353 — medido: una nota publicaba autor y título de OTRO paper, derivados del nombre del
    archivo. Sólo el `doi` y el PDF eran correctos. Es la regla de método nº 4 en su forma pura."""
    _tema_con_fuente(); _registro_fuente()
    cat = lint.collect().por_clave("fuente_metadata_falsa")
    assert [n for n, _m in cat.items] == ["2011Yang"] and cat.severidad == lint.SEV_BLOQUEANTE
    assert cat.poblacion == "temas"
    assert lint.collect().por_clave("fuente_metadata_dudosa").items == ()


def test_anio_a_uno_es_backlog_y_a_dos_bloquea(toy_vault):
    # @inv INV-159
    """#353 — medido: un año a ±1 es online-first vs impreso (Crossref «issued» 2007, la revista
    2008): no es falso. A ≥2 sí."""
    _tema_con_fuente(year=2008); _registro_fuente(veredicto="anio", detalle="2008 vs 2007",
                                                  declarado={"author": "Yang", "year": 2008, "title": "RAICAR-N"},
                                                  encontrado={"family": "Yang", "year": 2007, "title": "RAICAR-N"})
    assert lint.collect().por_clave("fuente_metadata_falsa").items == ()
    assert len(lint.collect().por_clave("fuente_metadata_dudosa").items) == 1
    _registro_fuente(veredicto="anio", detalle="2008 vs 2005",
                     declarado={"author": "Yang", "year": 2008, "title": "RAICAR-N"},
                     encontrado={"family": "Yang", "year": 2005, "title": "RAICAR-N"})
    assert len(lint.collect().por_clave("fuente_metadata_falsa").items) == 1


def test_el_carril_pdf_nunca_bloquea(toy_vault):
    """#353 — medido: la primera página no confirma apellido o año en 14 de 20 fuentes sin DOI
    (capítulos, preprints, `Hyv¨arinen`): evidencia débil, backlog con motivo."""
    _tema_con_fuente(doi=None); _registro_fuente(via="pdf", veredicto="autor", detalle="no está en la primera página")
    assert lint.collect().por_clave("fuente_metadata_falsa").items == ()
    hallazgos = [m for _n, m in lint.collect().por_clave("fuente_metadata_dudosa").items]
    assert len(hallazgos) == 1 and "[pdf] autor" in hallazgos[0]


def test_fuente_nunca_cruzada_o_cruce_viejo_es_backlog_con_el_comando(toy_vault):
    """#353 — D-43: sin cruce no hay verde. Y si lo declarado cambió desde el cruce, el veredicto
    guardado habla de otra declaración."""
    _tema_con_fuente()
    hallazgos = [m for _n, m in lint.collect().por_clave("fuente_metadata_dudosa").items]
    assert len(hallazgos) == 1 and "nunca se cruzó" in hallazgos[0] and "check_sources.py ica" in hallazgos[0]
    _registro_fuente(veredicto="ok", detalle="")
    assert lint.collect().por_clave("fuente_metadata_dudosa").items == ()
    _tema_con_fuente(author="Pendse")          # se corrigió la entrada: el cruce viejo ya no vale
    hallazgos = [m for _n, m in lint.collect().por_clave("fuente_metadata_dudosa").items]
    assert len(hallazgos) == 1 and "cambió desde el cruce" in hallazgos[0]
    assert lint.collect().por_clave("fuente_metadata_falsa").items == ()


def test_el_bib_del_usuario_bloquea_como_crossref(toy_vault):
    """#392 (3) — el `.bib` es la planilla del usuario: un autor que la contradice es la misma
    atribución falsa que #353 caza por Crossref, y bloquea igual."""
    _tema_con_fuente(); _registro_fuente(via="bib", detalle="declarado «VanDerBaan», `biblio.bib` dice «Vrabie»")
    assert len(lint.collect().por_clave("fuente_metadata_falsa").items) == 1
    _registro_fuente(via="web", detalle="no está en el arranque del snapshot web")
    assert lint.collect().por_clave("fuente_metadata_falsa").items == ()


# ── Auditoría 2026-09-04 · tests rojos (xfail estricto: pasan a rojo cuando el defecto se arregle) ──

# AUD-216 — cerrado en la pasada de fix de la auditoría 2026-09-04
def test_AUD216_el_log_no_da_por_escrita_una_entrada_que_solo_CONTIENE_el_slug(toy_vault, capsys):
    """AUD-216 — el predicado de `log_sin_entrada` es `x in ln` sobre el encabezado: un tema con
    slug corto (`ica`) queda «con entrada» por cualquier `## <fecha> — verificación …`."""
    import yaml
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "query": "abs:x"}})
    reg = toy_vault.VAULT / "config" / "registro"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "ica.yaml").write_text(
        yaml.safe_dump({"slug": "ica", "cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    toy_vault.LOG.write_text("# log\n\n## 2026-03-01 — verificación de otra cosa\n", encoding="utf-8")
    _, rep = run_lint_reporte(capsys)
    linea = [l for l in rep.splitlines() if l.startswith("## 📓 Operación sin entrada")]
    assert linea, rep
    assert int(linea[0].rsplit("(", 1)[1].rstrip(")")) == 1, linea[0]


# ── AUD-283 · `puertas` es vocabulario cerrado y el lint lo consume ──────────────────────────────

def test_una_puerta_fuera_del_vocabulario_se_reporta_y_una_valida_no(toy_vault):
    """`cfg.PUERTAS` (#126) existía sin consumidor: un `puertas: [fundacionl]` en `ads.json` lo
    agrupaba `triage --prioridad` como una política más. Población: los `records` de
    `build/<slug>/ads.json`; el hallazgo nombra el bibcode y el valor."""
    d = toy_vault.ROOT / "build" / "test_star"
    d.mkdir(parents=True)
    (d / "ads.json").write_text(json.dumps({"slug": "test_star", "records": [
        {"bibcode": "2020ok.....1A", "puertas": ["fundacional", "manual"]},
        {"bibcode": "2020typo...1B", "puertas": ["fundacionl"]}]}), encoding="utf-8")
    hallazgos = [m for _s, m in lint.collect().por_clave("bad_decisions").items]
    assert len(hallazgos) == 1, hallazgos
    assert "2020typo...1B" in hallazgos[0] and "fundacionl" in hallazgos[0]
    assert "fundacional | astro | manual" in hallazgos[0]


# ── #667 · el lint lee cada archivo de config UNA vez por corrida (#396) ─────────────────────────

def test_collect_parsea_cada_yaml_de_config_UNA_vez_por_corrida(toy_vault, monkeypatch):
    """`stars.yaml`, `themes.yaml`, `objective.yaml` y cada registro se re-parseaban cientos de
    veces por corrida (81 % del `collect` de la Tesis, #667). Identifica la lectura por el archivo
    del stream o por su texto: lo que mide es el ARCHIVO parseado, no qué función lo pidió."""
    write_yaml(cfg.THEMES_YAML, {"gls": {"title": "GLS", "area": "methods", "concept": "gls",
                                         "query": "gls"}})
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "test_star.yaml").write_text("busquedas: []\ndecisiones: {}\n", encoding="utf-8")
    config = [cfg.STARS_YAML, cfg.THEMES_YAML, cfg.OBJECTIVE_YAML, cfg.REGISTRO / "test_star.yaml"]
    por_texto = {p.read_text(encoding="utf-8"): p.name for p in config}
    assert len(por_texto) == len(config), "dos archivos con el mismo texto: el espía no los separa"
    vistos: dict = {}
    real = yaml.safe_load

    def contando(stream, *a, **kw):
        nombre = (por_texto.get(stream) if isinstance(stream, str)
                  else Path(getattr(stream, "name", "")).name)
        if nombre in por_texto.values():
            vistos[nombre] = vistos.get(nombre, 0) + 1
        return real(stream, *a, **kw)
    monkeypatch.setattr(yaml, "safe_load", contando)
    lint.collect()
    assert vistos.get("stars.yaml"), f"el espía no vio la config: {vistos}"
    assert all(n == 1 for n in vistos.values()), vistos


# ── AUD-286 · lo que `collect` salteaba en silencio pasa por «No evaluado» (D-43) ────────────────

def test_el_registro_que_no_se_puede_leer_en_la_bitacora_sale_NO_EVALUADO(toy_vault, monkeypatch):
    """El `except Exception: continue` del chequeo #118 saltaba el sujeto y el reporte publicaba
    `(0)`. `cfg.load_registro` es tolerante (YAML roto → `{}`, categoría `registro_ilegible`), así
    que lo que este test simula es lo que NINGUNA categoría cubre. La primera lectura del registro
    de un sujeto en `collect` es la de la bitácora; el doble falla sólo esa vez."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "test_star.yaml").write_text("busquedas: []\n", encoding="utf-8")
    real, fallas = cfg.load_registro, []

    def una_vez(slug):
        if slug == "test_star" and not fallas:
            fallas.append(slug)
            raise RuntimeError("disco raro")
        return real(slug)
    monkeypatch.setattr(cfg, "load_registro", una_vez)
    hallazgos = dict(lint.collect().por_clave("not_evaluated").items)
    assert fallas, "el doble no llegó a fallar: el escenario no prueba nada"
    assert "bitácora de `test_star` (#118)" in hallazgos, hallazgos
    assert "RuntimeError: disco raro" in hallazgos["bitácora de `test_star` (#118)"]


def test_el_universo_del_roll_up_que_revienta_sale_NO_EVALUADO(toy_vault, monkeypatch):
    """`universo()` del chequeo de `## Papers` desactualizado: el `continue` decía «config rota: ya
    lo reporta otra categoría», que era cierto sólo para los YAML ilegibles. Un bug en el universo
    dejaba ESA nota sin chequear con cara de verde."""
    write_gt(toy_vault, [gt_planet("b")])
    ficha_espejo(toy_vault)

    def revienta(*a, **k):
        raise KeyError("stem")
    monkeypatch.setattr(mn, "papers_universe", revienta)
    hallazgos = dict(lint.collect().por_clave("not_evaluated").items)
    clave = [k for k in hallazgos if k.startswith("roll-up `## Papers") and "test_star" in k]
    assert clave, hallazgos
    assert "KeyError" in hallazgos[clave[0]]


def test_los_ejes_heredados_que_revientan_salen_NO_EVALUADO_salvo_objetivo_ilegible(toy_vault, monkeypatch):
    """El chequeo #360 callaba TODO fallo con «objetivo ilegible: lo reporta su detector». Eso vale
    sólo cuando `cfg.objective_error()` lo dice; otro fallo se declara — y con el objetivo roto no
    se duplica lo que «clasificación de relevancia (la lente)» ya reporta."""
    write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None))

    def revienta(meta):
        raise TypeError("facets no es un mapa")
    monkeypatch.setattr(cfg, "theme_inherited_axes", revienta)
    hallazgos = dict(lint.collect().por_clave("not_evaluated").items)
    assert "ejes heredados de `ica` (#360)" in hallazgos, hallazgos
    assert "TypeError" in hallazgos["ejes heredados de `ica` (#360)"]
    cfg.OBJECTIVE_YAML.write_text("relevance: [mal\n", encoding="utf-8")
    hallazgos = dict(lint.collect().por_clave("not_evaluated").items)
    assert "ejes heredados de `ica` (#360)" not in hallazgos, "duplicaría el hallazgo del objetivo"
    assert any("lente" in k for k in hallazgos), hallazgos


# ── #397 · el BibTeX oficial de la ficha ─────────────────────────────────────────────────────────

_BTX_OK = ('@ARTICLE{2020aaa...1..1A,\n         year = 2020,\n'
           '          doi = {10.1/ok},\n        title = "{Un titulo}",\n}\n')


def _paper_con_bibtex(toy_vault, extra: dict):
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"], **extra},
            "# p\n")
    link_from_log(toy_vault, "2020aaa...1..1A")


def test_bibtex_sin_fuente_BLOQUEA(toy_vault, capsys):
    """#397 — una entrada de cita sin procedencia es, por definición, un bloque que escribió
    alguien. Y una entrada BibTeX redactada de memoria sale plausible —volumen y páginas
    verosímiles— y nadie la vuelve a mirar: es la regla #0 sobre el único objeto de la bóveda que
    hasta ahora se reconstruía en vez de traerse, y el que termina IMPRESO en un informe.

    @inv INV-151"""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK})
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0, "es bloqueante"
    assert "2020aaa" in _seccion(rep, "sin `bibtex_source`"), rep


def test_bibtex_con_fuente_declarada_no_dispara(toy_vault, capsys):
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads",
                                  "doi": "10.1/ok", "year": 2020, "title": "Un titulo"})
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" not in _seccion(rep, "sin `bibtex_source`"), rep


def test_bibtex_source_fuera_de_vocabulario_BLOQUEA(toy_vault, capsys):
    """Mismo criterio que `pdf_source`/`fulltext_source` (#296): el campo dice si la cita que va a
    un paper es una exportación oficial, y un valor fuera de la lista cae por el `else` de cualquier
    chequeo en silencio."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "lo copié de google scholar"})
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "bibtex_source" in _seccion(rep, "Valor fuera de un vocabulario CERRADO"), rep


def test_484_venue_sin_bibtex_url_BLOQUEA_y_con_url_pasa(toy_vault, capsys):
    """#484 — `venue` es el único carril donde el bloque lo pega una persona: sin la URL de donde
    se copió vuelve a ser «un bloque que escribió alguien» (misma categoría que #397); con
    `bibtex_url` es una exportación oficial con procedencia."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "venue"})
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "bibtex_url" in _seccion(rep, "sin `bibtex_source`"), rep
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "venue",
                                  "bibtex_url": "https://www.jmlr.org/papers/v20/19-034.html"})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0 and "2020aaa" not in _seccion(rep, "sin `bibtex_source`"), rep


def test_el_drift_entre_el_frontmatter_y_la_exportacion_se_reporta(toy_vault, capsys):
    """#397 — el caso que lo motivó: una ficha `2011Naik` con `year: 2012` en su propio frontmatter,
    y la clave sintética contradiciendo al campo que tiene al lado. Backlog: cuál de los dos está
    mal es juicio, pero el que viaja al informe es el BibTeX."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads",
                                  "year": 2011, "doi": "10.1/ok", "title": "Un titulo"})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "es backlog, no frena"
    seccion = _seccion(rep, "exportación oficial dicen cosas distintas")
    assert "2020aaa" in seccion and "2011" in seccion and "2020" in seccion, rep


def test_483_el_drift_FIRMADO_baja_a_declarado_y_la_firma_vieja_vuelve(toy_vault, capsys):
    """#483 — la regla de #463 sobre el carril de #397: cuando el equivocado es el catálogo (medido,
    2 de 2: `2008Yang` año online-first, `2006Tichavsky` residuo SGML) se firma EN LA NOTA. Firmada
    → categoría aparte (AUD-207); firma que ya no cubre el par → el drift vuelve, nombrándola."""
    firma = {"campo": "year", "declarado": "2011", "catalogo": "2020",
             "motivo": "el impreso dice 2011; 2020 es la fecha online-first", "fecha": "2026-09-16"}
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads", "year": 2011,
                                  "doi": "10.1/ok", "title": "Un titulo", "metadata_revisada": [firma]})
    r = lint.collect()
    assert r.por_clave("bibtex_drift").items == ()
    [(stem, msg)] = r.por_clave("bibtex_drift_firmado").items
    assert stem == "2020aaa...1..1A" and "online-first" in msg and r.por_clave("bibtex_drift_firmado").severidad == lint.SEV_BACKLOG
    # la firma cubre un ESTADO: el bibtex re-bajado dice otro año → vence y vuelve a reportar
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK.replace("year = 2020", "year = 2019"), "bibtex_source": "ads",
                                  "year": 2011, "doi": "10.1/ok", "title": "Un titulo", "metadata_revisada": [firma]})
    r = lint.collect()
    assert r.por_clave("bibtex_drift_firmado").items == ()
    [(_s, msg)] = r.por_clave("bibtex_drift").items
    assert "NO cubre" in msg and "--firmar --campo year" in msg, msg
    # y el hallazgo sin firma nombra la salida
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads", "year": 2011,
                                  "doi": "10.1/ok", "title": "Un titulo"})
    [(_s, msg)] = lint.collect().por_clave("bibtex_drift").items
    assert "fetch_bibtex.py --paper 2020aaa...1..1A --firmar --campo year" in msg


def test_593_pages_contra_la_SEGUNDA_autoridad_y_su_firma(toy_vault):
    """#593 — ADS `pages = 31`, Crossref `81-84`: el drift de #397 no lo ve (frontmatter y bloque
    salen del mismo registro). Se compara la PRIMERA página (`591-592` vs `591-607` no es hallazgo:
    Crossref puede dar el rango del volumen), y la firma en `pages` lo baja a declarado."""
    btx = _BTX_OK.replace("year = 2020,", "year = 2020,\n        pages = {31},")
    sa = {"fuente": "crossref", "pages": "81-84", "fecha": "2026-10-29"}
    _paper_con_bibtex(toy_vault, {"bibtex": btx, "bibtex_source": "ads",
                                  "bibtex_segunda_autoridad": sa})
    [(_s, msg)] = lint.collect().por_clave("bibtex_drift").items
    assert "«31»" in msg and "«81-84»" in msg and "--firmar --campo pages" in msg, msg
    _paper_con_bibtex(toy_vault, {"bibtex": btx, "bibtex_source": "ads",
                                  "bibtex_segunda_autoridad": {**sa, "pages": "31--40"}})
    assert lint.collect().por_clave("bibtex_drift").items == ()
    firma = {"campo": "pages", "declarado": "31", "catalogo": "81-84",
             "motivo": "el PDF imprime pp. 81-84", "fecha": "2026-10-29"}
    _paper_con_bibtex(toy_vault, {"bibtex": btx, "bibtex_source": "ads",
                                  "bibtex_segunda_autoridad": sa, "metadata_revisada": [firma]})
    r = lint.collect()
    assert r.por_clave("bibtex_drift").items == ()
    assert "81-84" in r.por_clave("bibtex_drift_firmado").items[0][1]


def test_el_campo_que_una_de_las_dos_no_dice_no_es_una_discrepancia(toy_vault, capsys):
    """Sin `year` en el frontmatter no hay dos afirmaciones que comparar: reportarlo sería inventar
    el hallazgo, y el hueco ya lo levanta el chequeo de schema por tipo (INV-63)."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads", "doi": "10.1/ok"})
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" not in _seccion(rep, "exportación oficial dicen cosas distintas"), rep


def test_el_drift_no_se_dispara_por_mayusculas_del_doi(toy_vault, capsys):
    """Se compara NORMALIZADO (`cfg.method_key`, #243): un DOI difiere en mayúsculas entre catálogos
    y eso no es una discrepancia — un falso positivo acá manda a revisar a mano una cita correcta."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads",
                                  "doi": "10.1/OK", "year": 2020, "title": "Un  titulo"})
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" not in _seccion(rep, "exportación oficial dicen cosas distintas"), rep


# ── #398 · el stub que quedó publicando el prompt, y el `vistas: []` que apagaba el chequeo ──────

def test_vistas_vacia_NO_apaga_el_chequeo_de_reclamos(toy_vault, capsys):
    """#398 — la salida obvia del operador (sacar la entrada y la sección) dejaba `vistas: []`, y
    con `if vistas:` la nota salía del chequeo de reclamos ENTERO: ni deuda ni declarada. Medido: la
    categoría de reclamos declarados cayó de 66 a 30 sin que las 36 restantes aparecieran en ninguna
    otra — el falso limpio de D-43 dentro de la categoría que #188 existe para sostener.

    @inv INV-153"""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": []}, "# p\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" in _seccion(rep, "nunca leído"), rep


def test_vistas_vacia_con_no_vista_sale_DECLARADO_y_no_como_deuda(toy_vault, capsys):
    """El simétrico: con la escotilla declarada y su motivo, el mismo estado es «visible, no es
    deuda». Sin las dos mitades, arreglar el punto ciego convertiría 36 declaraciones en deuda."""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "vistas": [], "no_vista": [{"sujeto": "Estrella Test", "motivo": "sólo aporta al roll-up"}]},
            "# p\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" not in _seccion(rep, "nunca leído"), rep
    assert "2020aaa" in _seccion(rep, "DECLARADO"), rep


def test_669_la_nota_SIN_la_clave_vistas_tambien_pide_su_vista(toy_vault, capsys):
    """#669 — borrado el detector de `## Extracción (LLM)`, la nota sin la clave `vistas` ya no se
    saltea: un reclamo sin lectura es `reclamo_sin_vista` (backlog), declare o no el campo.
    @inv INV-153"""
    mk_note(cfg.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"]},
            "# p\n\n## Extracción (LLM)\n\n- x\n")
    link_from_log(toy_vault, "2020aaa...1..1A")
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" in _seccion(rep, "nunca leído"), rep




# ── #396 · los bloques que salieron de `collect` ─────────────────────────────────────────────────

def test_evidence_hash_lookup_declara_lo_que_necesita(tmp_path):
    """#396 — era una closure sobre dos locales del barrido; sale como factory con esos dos
    DECLARADOS. Lo que se gana es lo que el issue mide: aislable por la mutación dirigida y con test
    propio, en vez de una función que ES todo el lint.

    Las tres ramas: el `.txt` sale del índice ya calculado, el PDF se hashea **a demanda** (hashear
    todos costaría más que el resto del lint junto) y `None` significa «el archivo no está», nunca
    «no cambió»."""
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"contenido")
    lookup = lint.evidence_hash_lookup({"2020A": str(pdf)}, {"2020A": "hash-del-txt"})
    assert lookup("2020A", "txt") == "hash-del-txt"
    assert lookup("2020A", "pdf") == lb.bytes_hash(pdf)
    assert lookup("2020A", "pdf") == lb.bytes_hash(pdf), "memoizado: la segunda no re-hashea"
    assert lookup("2020SinPdf", "pdf") is None and lookup("2020SinTxt", "txt") is None


def test_check_ground_truth_movido_pide_la_marca_y_con_la_marca_baja(toy_vault):
    """#396 — el primer bloque extraído, ahora con test propio y directo (antes sólo lo alcanzaba
    el barrido entero). Sigue siendo INV-128: la prosa escrita contra un valor que NEA cambió se
    marca, no se borra, y la marca se evalúa POR CAMPO."""
    cfg.GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(
        {"_cambios": [{"campo": "P_rot", "viejo": 34, "nuevo": 41, "fecha": "2026-09-01"},
                      {"campo": "teff", "viejo": 5200, "nuevo": 5300, "fecha": "2026-09-01"}]}),
        encoding="utf-8")
    cfg.STARS.mkdir(parents=True, exist_ok=True)
    (cfg.STARS / "test_star.md").write_text(
        f"---\nname: Estrella Test\n---\n\n# x\n\nEl P_rot es 34 d {lint.GT_STALE_MARK}\n",
        encoding="utf-8")
    sin_marca, con_marca, _pob = lint.check_ground_truth_movido()
    assert [s for s, _ in con_marca] == ["test_star"] and "P_rot" in con_marca[0][1]
    assert [s for s, _ in sin_marca] == ["test_star"] and "teff" in sin_marca[0][1]

    # Y el `_cambios` con una entrada que no es un mapa se saltea sin tirar la corrida: el JSON lo
    # escribe `sweep_external` pero es un archivo editable a mano, y una entrada rota no puede dejar
    # al lint sin reportar las que sí están bien.
    (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(
        {"_cambios": ["basura", {"campo": "P_rot", "viejo": 34, "nuevo": 41}]}), encoding="utf-8")
    sin_marca, con_marca, _pob = lint.check_ground_truth_movido()
    assert len(sin_marca) + len(con_marca) == 1

    # Los tres silencios legítimos, que antes de #396 no tenían cómo probarse por separado: el
    # ground-truth sin `_cambios` (nadie aplicó un diff), el que lo trae VACÍO (se aplicó y no
    # cambió nada) y el que no tiene ficha (lo reporta el hermano simétrico, no esta categoría).
    for datos in ({"nombre": "x"}, {"_cambios": []}, {"_cambios": "no es una lista"},
                  {"_cambios": 5}):        # ⛔ un escalar haría reventar el `for` y tiraría el lint
        (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(datos), encoding="utf-8")
        assert lint.check_ground_truth_movido()[:2] == ([], []), datos
    (cfg.GROUND_TRUTH / "sin_ficha.json").write_text(json.dumps(
        {"_cambios": [{"campo": "P_rot", "viejo": 34, "nuevo": 41}]}), encoding="utf-8")
    assert lint.check_ground_truth_movido()[:2] == ([], []), "sin ficha no es hallazgo de esta categoría"


def test_check_duplicate_without_id_agrupa_por_abstract_y_no_por_titulo(toy_vault):
    """#216/#396 — la clase de fuentes donde el duplicado es MÁS probable es justo la que no tiene
    `doi` ni `arxiv_id`: resúmenes de congreso, tesis, material pre-DOI. La señal es el `## Abstract`
    verbatim, nunca el título —comparar títulos está medido en `openalex` y es peor que el problema
    (18 de 25 resueltos, **2 apuntando a otro trabajo**)—.

    Tercer bloque extraído de `collect` (#396): sus cuatro insumos son de sólo lectura, así que
    salen como parámetros y no queda nada capturado."""
    # `2020C` y `2020E` cubren los DOS identificadores: con cualquiera de los dos el par ya lo
    # mira el detector bloqueante de D-19, y esta categoría existe para los que no tienen NINGUNO.
    fms = {"2020A": {}, "2020B": {}, "2020C": {"doi": "10.1/x"},
           "2020D": {}, "2020E": {"arxiv_id": "2301.00001"}}
    largo = "un abstract lo bastante largo como para que el detector lo mire " * 6
    assert len(largo) > lint.ABSTRACT_MIN
    abst = {"2020A": largo, "2020B": largo, "2020C": largo, "2020D": "corto",
            "2020E": largo}
    dup = lint.check_duplicate_without_id(fms, abst, set(), set())
    assert len(dup) == 1 and "2020A, 2020B" in dup[0][0], dup
    assert "2020C" not in dup[0][0] and "2020E" not in dup[0][0], \
        "con `doi` o con `arxiv_id` lo mira el detector bloqueante"
    assert "2020D" not in dup[0][0], "un abstract corto no es evidencia de nada"
    assert lint.check_duplicate_without_id(fms, abst, {"2020A"}, set()) == [], \
        "lo ya reportado por identidad no se re-reporta acá"
    assert lint.check_duplicate_without_id(fms, abst, set(), {"2020B"}) == []


def test_el_drift_no_se_dispara_por_el_MARKUP_de_cada_mundo(toy_vault, capsys):
    """#400 — el frontmatter trae el HTML del catálogo ADS y la exportación el TeX: el MISMO título
    escrito en dos marcados. Medido sobre los 7 primeros hallazgos de la categoría, **3** eran esto
    —`H<SUB>2</SUB>O` vs `H$_2$O`, `s<SUP>-1</SUP>` vs `s$^-1$`, `H&amp;K` vs `H\\&K`—, o sea que
    todo título con un subíndice o un `&` era un hallazgo permanente. Se pliegan los DOS lados, así
    que ningún marcado gana."""
    _paper_con_bibtex(toy_vault, {
        "bibtex": '@ARTICLE{k,\n  title = "{Detecting H$_2$O with CRIRES+ and Ca II H\\\\&K}",\n}\n',
        "bibtex_source": "ads", "title": "Detecting H<SUB>2</SUB>O with CRIRES+ and Ca II H&amp;K"})
    _rc, rep = run_lint_reporte(capsys)
    assert "2020aaa" not in _seccion(rep, "exportación oficial dicen cosas distintas"), rep


def test_el_titulo_TRUNCADO_se_nombra_como_tal(toy_vault, capsys):
    """#400 — «uno de los dos está mal» no ayuda a decidir cuál, y en el caso frecuente SÍ se puede:
    si el título del frontmatter es **prefijo estricto** del oficial, está truncado. Medido: 3 de 7,
    cortados en 84, 80 y 71 caracteres —no es un `[:N]`— y ahí el BibTeX es el correcto."""
    _paper_con_bibtex(toy_vault, {
        "bibtex": '@ARTICLE{k,\n  title = "{The CORALIE survey VII. Two short-period Saturnian '
                  'companions to HD 108147}",\n}\n',
        "bibtex_source": "ads", "title": "The CORALIE survey VII. Two short-period Saturnian"})
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "exportación oficial dicen cosas distintas")
    assert "TRUNCADO" in seccion and "companions to HD 108147" in seccion, rep
    assert "uno de los dos está mal" not in seccion, "el caso decidible no se reporta como indeciso"


def test_el_titulo_DISTINTO_sigue_saliendo_como_indeciso(toy_vault, capsys):
    """El simétrico, y el que importa: el acierto real de la categoría fue un paper con el título de
    OTRO paper (`2014Waldmann`, declarado de memoria — el caso de #392). Ahí no hay prefijo y la
    salida sigue siendo «uno de los dos está mal», que es lo honesto: decidirlo pide abrir la
    portada."""
    _paper_con_bibtex(toy_vault, {
        "bibtex": '@ARTICLE{k,\n  title = "{A new look at Spitzer observations of HD189733b}",\n}\n',
        "bibtex_source": "ads", "title": "A new look at Spitzer observations of GJ 436b"})
    _rc, rep = run_lint_reporte(capsys)
    seccion = _seccion(rep, "exportación oficial dicen cosas distintas")
    assert "uno de los dos está mal" in seccion and "TRUNCADO" not in seccion, rep


def test_los_bloques_extraidos_de_collect_devuelven_lo_que_el_llamador_acumula():
    """#396 — la forma con la que salen los bloques que ESCRIBÍAN en un acumulador compartido: la
    función calcula y devuelve su lista, el llamador hace `incomplete += …`. Lo único que eso puede
    cambiar es el ORDEN de los ítems dentro del acumulador, y eso lo detecta el golden byte-idéntico
    —que es la razón por la que este refactor se hace con esa red y no a ojo—.

    El test fija el CONTRATO de las siete: todas devuelven tuplas o listas, ninguna muta un
    parámetro. Sin esto, la próxima extracción puede volver a appendear a un global y nadie lo ve."""
    import inspect
    # ⛔ La lista NO se mantiene a mano: se enumera `lint.check_*`. Con una lista escrita, la
    # extracción siguiente se olvida de agregarse y el contrato deja de cubrirla en silencio — que
    # es exactamente el modo de falla que este test existe para cerrar.
    extraidas = [f for n, f in sorted(vars(lint).items())
                 if n.startswith("check_") and callable(f) and getattr(f, "__module__", "") == "lint"]
    assert len(extraidas) >= 30, f"sólo {len(extraidas)} funciones `check_*`: ¿se renombró el prefijo?"
    for fn in extraidas:
        fuente = inspect.getsource(fn)
        assert "\n    return " in fuente, f"{fn.__name__} no devuelve nada: ¿escribe en un global?"
        for acumulador in ("incomplete.append", "not_evaluated.append", "illegible_txt.append",
                           "segunda_mano_perdida.append", "log_sin_entrada.append",
                           "sweep_pendiente.append"):
            nombre = acumulador.split(".")[0]
            # ⚠ el nombre puede ser una LOCAL de la propia función (`check_log_coverage` arma su
            # `not_evaluated` y lo devuelve): lo que este test prohíbe es escribir en el acumulador
            # DE `collect`, no reusar la palabra. La declaración local es la que los distingue.
            if f"    {nombre}: list = []" in fuente:
                continue
            assert acumulador not in fuente, \
                f"{fn.__name__} appendea a `{nombre}`: el bloque calcula, el llamador acumula"


# ── #396 · los tres chequeos que vivían bajo el marcador `# ── #118` ─────────────────────────────

def test_subject_log_names_junta_slug_alias_y_concept(toy_vault):
    """#396/#118 — el nombre con el que el `log.md` puede nombrar al sujeto no es uno solo, y por
    eso sale como función propia: es la regla de CÓMO se nombra un sujeto en esta bóveda, y lee
    tres fuentes que fallan por separado (el slug, `stars.yaml`, `themes.yaml`).

    La rama del `concept` es la que ningún test alcanzaba antes de la extracción: mutada a `False`,
    un tema cuyo `concept` no se parece al slug queda sin su nombre y toda entrada correcta del log
    se reporta como faltante — el falso positivo permanente que AUD-177 cerró."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "query": "abs:x",
                                         "concept": "analisis-de-componentes-independientes",
                                         "aliases": ["ICA", "componentes independientes"]}})
    nombres = lint.subject_log_names("ica")
    assert "ica" in nombres
    assert "analisis-de-componentes-independientes" in nombres, nombres
    assert {"ICA", "componentes independientes"} <= nombres, nombres
    # y un slug que no está declarado en ningún lado devuelve lo que se puede saber sin config
    assert lint.subject_log_names("tau_ceti") == {"tau_ceti", "tau ceti"}


def test_check_sweep_registered_solo_habla_de_estrellas_y_distingue_truncado(toy_vault):
    """#396/#88/AUD-181 — las dos guardas que el chequeo tiene y que mutar `collect` no podía
    aislar. La primera: la segunda red es de ESTRELLAS (un tema no tiene barrido 2b), así que un
    tema sin barridos es silencio, no deuda. La segunda: un barrido completo NO es uno truncado —
    invertida, la categoría reportaría «la cola no se miró» sobre una cola que se miró entera."""
    assert lint.check_sweep_registered("un_tema", {}, set()) == []
    sin_barrido = lint.check_sweep_registered("test_star", {}, {"test_star"})
    assert len(sin_barrido) == 1 and "no consta en el registro" in sin_barrido[0][1]

    completo = {"barridos": [{"fecha": "2026-03-01", "n_found": 40, "rows": 200}]}
    assert lint.check_sweep_registered("test_star", completo, {"test_star"}) == []
    truncado = {"barridos": [{"fecha": "2026-03-01", "n_found": 900, "rows": 200,
                              "truncated": True}]}
    filas = lint.check_sweep_registered("test_star", truncado, {"test_star"})
    assert len(filas) == 1 and "TRUNCADO" in filas[0][1] and "900" in filas[0][1]
    # el barrido que NO es un mapa no cuenta como barrido: la estrella sigue debiendo el suyo
    assert len(lint.check_sweep_registered("test_star", {"barridos": ["x"]}, {"test_star"})) == 1


def test_check_log_entry_missing_pide_la_entrada_por_cualquiera_de_sus_nombres(toy_vault):
    """#396/#118/INV-131 — la fecha la registra un SCRIPT (`cadena`, D-57) y la entrada la escribe
    el LLM: es el único paso salteable sin red. Se da por escrita si el encabezado lleva la fecha y
    alguno de los nombres del sujeto.  @inv INV-131"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "query": "abs:x",
                                         "concept": "ica"}})
    reg = {"cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}
    assert lint.check_log_entry_missing("ica", reg, "## 2026-01-01 — ingest-theme: ica\n")
    assert lint.check_log_entry_missing("ica", reg, "## 2026-03-01 — ingest-theme: otra cosa\n")
    assert lint.check_log_entry_missing("ica", reg, "## 2026-03-01 — ingest-theme: ica") == []
    # sin fechas en la cadena no hay nada que exigir
    assert lint.check_log_entry_missing("ica", {}, "") == []


def test_check_log_coverage_saltea_red_yaml_y_devuelve_sus_tres_listas(toy_vault):
    """#396 — el driver. `_red.yaml` es la pasada de red de la BÓVEDA entera (D-46), no un sujeto:
    sin la guarda del `_`, la bitácora le exigiría a `_red` una entrada de `log.md` con su nombre y
    la categoría publicaría deuda que nadie puede cerrar.

    Fija además la forma de salida: tres listas que el llamador acumula (#396), no tres globales
    que el bloque mutaba."""
    reg = toy_vault.VAULT / "config" / "registro"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "_red.yaml").write_text(
        yaml.safe_dump({"cadena": [{"paso": "sweep_external", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    (reg / "test_star.yaml").write_text(
        yaml.safe_dump({"slug": "test_star", "cadena": [{"paso": "query_ads", "fecha": "2026-03-01"}]}),
        encoding="utf-8")
    toy_vault.LOG.write_text("# log\n\n## 2026-01-01 — otra cosa\n", encoding="utf-8")

    log_sin, sweep, no_eval = lint.check_log_coverage({"test_star"})
    assert [s for s, _ in log_sin] == ["test_star"], log_sin
    assert [s for s, _ in sweep] == ["test_star"], sweep
    assert no_eval == []


# ── #396 · los diez chequeos de la región del registro y el objetivo ─────────────────────────────

def test_check_root_obsidian_mira_la_raiz_y_no_la_boveda(toy_vault):
    """#396/INV-65 — la bóveda es `vault/`; un `.obsidian/` en la RAÍZ significa que el repo entero
    se abrió como vault y el grafo indexa andamiaje. Error de operación silencioso: sólo se nota
    mirando el grafo.  @inv INV-65"""
    assert lint.check_root_obsidian() == []
    (cfg.VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
    assert lint.check_root_obsidian() == [], "el `.obsidian/` de `vault/` es el caso CORRECTO"
    (cfg.ROOT / ".obsidian").mkdir(parents=True, exist_ok=True)
    filas = lint.check_root_obsidian()
    assert len(filas) == 1 and "andamiaje" in filas[0][1]


def test_check_verif_orphan_sidecar_pide_la_nota_que_audita(toy_vault):
    """#396/#344 — un `<x>.verif.md` sin su nota es un rastro de auditoría que no se puede cerrar
    contra nada. Es la otra mitad de INV-148."""
    assert lint.check_verif_orphan_sidecar() == []
    (cfg.STARS / f"test_star{cfg.VERIF_SUFFIX}").write_text("# verif\n", encoding="utf-8")
    filas = lint.check_verif_orphan_sidecar()
    assert len(filas) == 1 and "huérfano" in filas[0][1]
    mk_note(cfg.STARS, "test_star", {"tags": ["star"]})
    assert lint.check_verif_orphan_sidecar() == [], "con la nota al lado el par cierra"


def test_check_status_stacked_tiene_tres_techos_y_cada_uno_habla_solo(toy_vault):
    """#396/#302 — el `STATUS.md` es ESTADO, no bitácora. Los tres techos son independientes y se
    reportan por separado: una lista de próximos pasos de más, encabezados fechados apilados, y el
    largo total. Sin el archivo no hay nada que medir (la instancia recién clonada)."""
    assert lint.check_status_stacked() == []
    cfg.STATUS.write_text("# Estado\n\n## Próximos pasos\n- a\n", encoding="utf-8")
    assert lint.check_status_stacked() == [], "UNA lista de próximos pasos es lo correcto"
    cfg.STATUS.write_text("# Estado\n\n## Próximos pasos\n- a\n\n## Próximos pasos (viejo)\n- b\n",
                          encoding="utf-8")
    filas = lint.check_status_stacked()
    assert len(filas) == 1 and "2 secciones de próximos pasos" in filas[0][1]

    fechados = "\n".join(f"## 2026-0{i}-01 — algo" for i in range(1, 6))
    cfg.STATUS.write_text(f"# Estado\n\n{fechados}\n", encoding="utf-8")
    filas = lint.check_status_stacked()
    assert len(filas) == 1 and "encabezados fechados apilados" in filas[0][1]

    cfg.STATUS.write_text("# Estado\n" + "x\n" * (lint.STATUS_MAX_LINEAS + 5), encoding="utf-8")
    filas = lint.check_status_stacked()
    assert len(filas) == 1 and "no crece sin techo" in filas[0][1]


def test_check_scope_desync_compara_contra_la_config_y_calla_cuando_no_declara(toy_vault):
    """#396/#312 — la autoridad es la config: la nota desfasada deja al chequeo de completitud con
    información FALSA, no sin información. Las dos guardas que ningún test alcanzaba antes de la
    extracción: el item de `sources:` SIN `key` (que sin la guarda revienta con `KeyError`) y el
    campo que la config NO declara (que sin la guarda reportaría «sin declarar ≠ …» sobre una nota
    correcta, o sea deuda que nadie puede cerrar)."""
    fm = {"tags": ["paper"], "alcance": "caps. 1-3", "unidad_cita": "pagina"}
    def _tema(item):
        write_yaml(cfg.THEMES_YAML, {"libros": {"title": "L", "area": "methods",
                                                "source": "local-pdfs", "sources": [item]}})
    _tema({"key": "2001Libro", "alcance": "caps. 1-3", "unidad_cita": "pagina"})
    assert lint.check_scope_desync({"2001Libro": fm}) == []
    _tema({"key": "2001Libro", "alcance": "caps. 1-9"})
    filas = lint.check_scope_desync({"2001Libro": fm})
    assert len(filas) == 1 and "caps. 1-9" in filas[0][1] and "restamp-alcance" in filas[0][1]
    # la config que NO declara el campo no contradice a la nota que sí lo trae
    _tema({"key": "2001Libro"})
    assert lint.check_scope_desync({"2001Libro": fm}) == []
    # item sin `key`: no hay a qué nota compararlo — se saltea, no revienta
    _tema({"pdf": "x.pdf"})
    assert lint.check_scope_desync({"2001Libro": fm}) == []
    # y la clave declarada que no tiene nota tampoco es hallazgo de ESTA categoría
    _tema({"key": "9999Fantasma", "alcance": "caps. 1-9"})
    assert lint.check_scope_desync({"2001Libro": fm}) == []


def test_check_red_pass_missing_calla_en_la_boveda_sin_papers(toy_vault):
    """#396/AUD-282 — «`sweep_external` nunca corrió» sólo es deuda si hay corpus del que hablar.
    La guarda de los papers es la que ningún test distinguía: sin ella, una bóveda recién
    instanciada arranca debiendo una pasada de red sobre cero fuentes."""
    assert lint.check_red_pass_missing() == [], "sin papers no hay caducidad que chequear"
    mk_note(cfg.PAPERS, "2001Test", {"tags": ["paper"], "bibcode": "2001Test"})
    filas = lint.check_red_pass_missing()
    assert len(filas) == 1 and "sweep_external.py" in filas[0][1]
    write_yaml(cfg.REGISTRO / "_red.yaml",
               {"ultima_pasada_red": {"fecha": "2026-03-01", "cubrio": ["retracciones"]}})
    assert lint.check_red_pass_missing() == []


def test_check_reused_artifact_unchecked_solo_habla_del_eprint_sin_versions(toy_vault):
    """#396/#297/D-18 — el reuso importa a un sujeto nuevo un artefacto cuya antigüedad nadie
    chequeó, y eso sólo importa si el PDF es un PREPRINT que todavía no se cruzó contra su versión
    publicada. Las dos guardas que sobrevivían: el PDF sin nota (no es esta categoría, es #230) y
    el `pdf_source` que no es `eprint`."""
    for slug in ("a", "b"):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2001astro.ph..1T.pdf").write_bytes(b"%PDF-1.4\n")
    assert lint.check_reused_artifact_unchecked({}) == [], "sin nota no es hallazgo de esta categoría"
    assert lint.check_reused_artifact_unchecked(
        {"2001astro.ph..1T": {"pdf_source": "publisher"}}) == [], "un publicado no tiene versión que esperar"
    assert lint.check_reused_artifact_unchecked(
        {"2001astro.ph..1T": {"pdf_source": "eprint", "versions": ["2002astro.ph..2T"]}}) == []
    filas = lint.check_reused_artifact_unchecked({"2001astro.ph..1T": {"pdf_source": "eprint"}})
    assert len(filas) == 1 and "a, b" in filas[0][1] and "--bibcodes 2001astro.ph..1T" in filas[0][1]
    # #549 — el mismo reuso con bibcode de revista es de #298
    assert lint.check_reused_artifact_unchecked(
        {"2001astro.ph..1T": {"pdf_source": "eprint", "bibcode": "2001ApJ...1..1T"}}) == []
    # bajo un solo slug no hay reuso
    (cfg.PDFS / "b" / "2001astro.ph..1T.pdf").unlink()
    assert lint.check_reused_artifact_unchecked({"2001astro.ph..1T": {"pdf_source": "eprint"}}) == []


def test_check_fulltext_y_pdf_without_note_saltean_lo_que_no_es_un_slug(toy_vault):
    """#396/#108/#230 — extracción y descarga ya pagadas que no alcanzan ninguna síntesis.

    Lo que fija este test es el CONTRATO observable: un archivo suelto en `raw/fulltext/` o en
    `raw/pdfs/` —que no es un slug— no produce hallazgo, y el par slug+artefacto sin nota sí.

    ⛔ Y lo sostiene SIN guarda de directorio: `Path(<archivo>).glob("*")` devuelve vacío y no
    levanta, así que el `if not _dir.is_dir(): continue` que los dos tenían no decidía nada y se
    SACÓ (red 8). Este test es lo que prueba que sacarlo no cambió el contrato."""
    (cfg.FULLTEXT / "suelto.txt").write_text("x", encoding="utf-8")
    (cfg.PDFS / "suelto.pdf").write_bytes(b"%PDF-1.4\n")
    assert lint.check_fulltext_without_note() == [] and lint.check_pdf_without_note() == []

    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2001Test.txt").write_text("x", encoding="utf-8")
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "ica" / "2001Test.pdf").write_bytes(b"%PDF-1.4\n")
    ft, pdf = lint.check_fulltext_without_note(), lint.check_pdf_without_note()
    assert len(ft) == 1 and "raw/fulltext/ica/2001Test.txt" in ft[0][1]
    assert len(pdf) == 1 and "raw/pdfs/ica/2001Test.pdf" in pdf[0][1]
    mk_note(cfg.PAPERS, "2001Test", {"tags": ["paper"], "bibcode": "2001Test"})
    assert lint.check_fulltext_without_note() == [] and lint.check_pdf_without_note() == []


def test_check_index_stale_reporta_lo_que_falta_Y_lo_que_sobra(toy_vault):
    """#396/#237 — el índice se ESTAMPA por verdad de frontmatter. Se compara en los DOS sentidos:
    la nota nueva que falta y —la guarda que sobrevivía— el link que SOBRA, que es lo que queda
    cuando alguien borra una entidad y el índice se quedó nombrándola."""
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"})
    todos = {p.as_posix(): cfg.split_fm(p.read_text(encoding="utf-8"))
             for p in cfg.note_paths(cfg.WIKI)}
    (cfg.WIKI / "index.md").write_text("# Índice\n", encoding="utf-8")
    faltan = lint.check_index_stale(todos)
    assert faltan and any("faltan" in m for _s, m in faltan), faltan

    tablas = mn.index_tables(fms=todos)
    cuerpo = "".join(mn.index_section(h, c) for h, c in tablas.items())
    (cfg.WIKI / "index.md").write_text(f"# Índice\n{cuerpo}", encoding="utf-8")
    assert lint.check_index_stale(todos) == [], "el índice al día es silencioso"

    # #563 — una columna que deriva del frontmatter (`P_rot`) cambia sin que cambie ningún link:
    # comparar sólo los links lo dejaba mudo.
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test", "P_rot_days": 12.5})
    cambiado = lint.check_index_stale({})
    assert cambiado and "cambió la fila de test_star" in cambiado[0][1], cambiado
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"})

    # el link que SOBRA va DENTRO de la última sección: es lo que queda cuando se borra una entidad
    (cfg.WIKI / "index.md").write_text(f"# Índice\n{cuerpo}\n[[fantasma]]\n", encoding="utf-8")
    sobran = lint.check_index_stale(todos)
    assert sobran and any("sobran" in m and "fantasma" in m for _s, m in sobran), sobran


# ── #396 · la lente, las áreas, el triage viejo, las capas colgadas y `sources:` ─────────────────

def test_check_lens_broken_distingue_sus_tres_estados(toy_vault):
    """#396/AUD-56 — el falso limpio exacto que el lint existe para no producir: el objetivo parsea,
    tiene nombre propio, y NADA puede ser core. Los tres estados que ningún test separaba antes de
    la extracción: el objetivo ilegible (no se evalúa, lo reporta `not_evaluated`), la lente sin
    facetas, y el `require` que exige una faceta que no existe.  @inv INV-150"""
    assert lint.check_lens_broken(None) == [], "la lente sana del fixture no es hallazgo"
    assert lint.check_lens_broken("el YAML no parsea") == [], \
        "con el objetivo ilegible NO se opina: eso lo dice `not_evaluated` (D-43)"

    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {"facets": {}}})
    filas = lint.check_lens_broken(None)
    assert len(filas) == 1 and "`relevance.facets` está vacío" in filas[0][1]

    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {
        "facets": {"rv": "radial velocit"}, "require": ["rv", "fantasma"]}})
    filas = lint.check_lens_broken(None)
    assert len(filas) == 1 and "fantasma" in filas[0][1] and "no hay papers" in filas[0][1]


def test_check_undeclared_areas_es_blando_y_se_apaga_sin_declaracion(toy_vault):
    """#396/INV-47 — un `area` mal tipeado crea carpeta en silencio. WARN blando: un typo y un área
    nueva legítima se ven igual. Las dos guardas que sobrevivían: el área DECLARADA no se reporta
    (si no, la categoría sería ruido permanente) y un archivo suelto en `concepts/` no es un
    área.  @inv INV-47"""
    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {k: v for k, v in obj.items() if k != "concept_areas"})
    filas = lint.check_undeclared_areas()
    assert len(filas) == 1 and "APAGADO" in filas[0][1]

    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "concept_areas": ["methods", "hypotheses"]})
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "suelto.md").write_text("x", encoding="utf-8")
    assert lint.check_undeclared_areas() == [], \
        "un área declarada y un archivo suelto no son hallazgos"
    (cfg.CONCEPTS / "indicatorz").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "indicatorz" / "bis.md").write_text("x", encoding="utf-8")
    filas = lint.check_undeclared_areas()
    assert len(filas) == 1 and "indicatorz" in filas[0][0] and "1 nota(s)" in filas[0][1]


def test_check_dangling_layers_saltea_lo_que_no_es_capa_de_entidad(toy_vault):
    """#396/INV-19 — las cuatro capas de una entidad que ya no existe. Tres guardas que separan una
    capa colgada de algo que no lo es: `build/auditoria/` (scratch del tooling, no capa), `_red.yaml`
    (de la bóveda entera, D-46), y un archivo suelto donde se esperan directorios de slug.

    ⛔ Sostenido SIN `if not base.exists()`: `Path(<inexistente>).glob("*")` devuelve vacío y no
    levanta, así que esa guarda no decidía nada y se SACÓ (red 8).  @inv INV-19"""
    assert lint.check_dangling_layers() == []
    (cfg.ROOT / "build" / "auditoria").mkdir(parents=True)
    write_yaml(cfg.REGISTRO / "_red.yaml", {"ultima_pasada_red": {"fecha": "2026-03-01"}})
    (cfg.PDFS / "suelto.pdf").write_bytes(b"%PDF-1.4\n")
    assert lint.check_dangling_layers() == [], \
        "scratch de auditoría, `_red.yaml` y un archivo suelto no son capas de entidad"

    (cfg.PDFS / "muerta").mkdir(parents=True)
    write_yaml(cfg.REGISTRO / "muerta.yaml", {"slug": "muerta"})
    filas = dict(lint.check_dangling_layers())
    assert set(filas) == {"raw/pdfs/muerta", "registro/muerta"}, filas
    assert "no regenerable" in filas["registro/muerta"], "el registro dice por qué es el peor"


def test_check_source_key_collision_mira_los_punteros_no_los_usos(toy_vault):
    """#396/INV-27 — dos trabajos con la misma clave sintética comparten nota y `.txt`: la segunda
    se queda con el documento de la primera. Lo que define la colisión es que los PUNTEROS
    difieran; la misma fuente declarada en dos temas es reuso legítimo.  @inv INV-27"""
    def _temas(items):
        write_yaml(cfg.THEMES_YAML, {s: {"title": s, "area": "methods", "source": "local-pdfs",
                                         "sources": it} for s, it in items.items()})
    _temas({"a": [{"key": "2001X", "url": "http://u/1"}],
            "b": [{"key": "2001X", "url": "http://u/1"}]})
    assert lint.check_source_key_collision() == [], "el mismo puntero en dos temas es reuso"
    _temas({"a": [{"key": "2001X", "url": "http://u/1"}],
            "b": [{"key": "2001X", "pdf": "otro.pdf"}]})
    filas = lint.check_source_key_collision()
    assert len(filas) == 1 and filas[0][0] == "2001X" and "2 fuentes distintas" in filas[0][1]
    _temas({"a": [{"url": "http://u/1"}, "no soy un mapa"]})
    assert lint.check_source_key_collision() == [], "sin `key` no hay clave que colisionar"


def test_check_sources_provenance_cubre_la_forma_y_el_vocabulario(toy_vault):
    """#396/#111/#206/INV-129 — en off-ADS TODO entra por decisión de alguien, así que `via` y
    `motivo` son obligatorios. Y la forma inválida no puede salir limpia: un `sources:` escalar o
    una entrada que no es mapa evaden los chequeos por elemento (el modo de falla de AUD-179).
    @inv INV-129"""
    def _tema(src):
        write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods",
                                             "source": "local-pdfs", "sources": src}})
    _tema([{"key": "2001X", "pdf": "x.pdf", "via": "usuario", "motivo": "canon"}])
    assert lint.check_sources_provenance() == []
    _tema("no soy una lista")
    assert "no es una lista" in lint.check_sources_provenance()[0][1]
    _tema(["no soy un mapa"])
    assert "no es un mapa" in lint.check_sources_provenance()[0][1]
    _tema([{"key": "2001X", "pdf": "x.pdf"}])
    assert "sin `via` ni `motivo`" in lint.check_sources_provenance()[0][1]
    _tema([{"key": "2001X", "pdf": "x.pdf", "via": "reporte", "motivo": "m"}])
    assert "RETIRADO" in lint.check_sources_provenance()[0][1]
    _tema([{"key": "2001X", "pdf": "x.pdf", "via": "inventado", "motivo": "m"}])
    assert "fuera del vocabulario cerrado" in lint.check_sources_provenance()[0][1]


def test_check_sources_metadata_separa_lo_que_bloquea_de_lo_que_es_backlog(toy_vault):
    """#396/#353 — el cruce lo hace `check_sources` (red) y esto lo lee del registro, offline. Sólo
    bloquea autor por Crossref y año por Crossref con diferencia ≥ 2; lo demás es backlog con su
    motivo. Y lo que nunca se cruzó no es verde: es dudoso con su comando (D-43)."""
    decl = {"key": "2001X", "pdf": "x.pdf", "via": "usuario", "motivo": "m",
            "author": "Comon", "year": 1994, "title": "ICA"}
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods",
                                         "source": "local-pdfs", "sources": [decl]}})
    falsa, dudosa, _ = lint.check_sources_metadata()
    assert falsa == [] and "nunca se cruzó" in dudosa[0][1]

    def _cruce(**rec):
        write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "fuentes_chequeadas": {"2001X": {
            "fecha": "2026-03-01",
            "declarado": {"author": "Comon", "year": 1994, "title": "ICA"}, **rec}}})
    _cruce(veredicto="ok", via="crossref")
    assert lint.check_sources_metadata() == ([], [], [])
    _cruce(veredicto="autor", via="crossref", detalle="declarado «Comon», Crossref dice «Vrabie»")
    falsa, dudosa, _ = lint.check_sources_metadata()
    assert len(falsa) == 1 and dudosa == [] and "Vrabie" in falsa[0][1]
    _cruce(veredicto="anio", via="crossref", detalle="1994 vs 1995",
           encontrado={"year": 1995})
    falsa, dudosa, _ = lint.check_sources_metadata()
    assert falsa == [] and len(dudosa) == 1, "±1 es online-first, no una atribución falsa"
    _cruce(veredicto="anio", via="crossref", detalle="1994 vs 1999", encontrado={"year": 1999})
    assert len(lint.check_sources_metadata()[0]) == 1, "≥2 sí bloquea"
    _cruce(veredicto="autor", via="pdf", detalle="la primera página no trae el apellido")
    falsa, dudosa, _ = lint.check_sources_metadata()
    assert falsa == [] and len(dudosa) == 1, "el PDF no bloquea: no trae el apellido en 14 de 52"
    # y lo declarado que cambió desde el cruce vuelve a ser dudoso, no un veredicto viejo
    _cruce(veredicto="ok", via="crossref")
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                         "sources": [{**decl, "author": "Otro"}]}})
    assert "lo declarado cambió" in lint.check_sources_metadata()[1][0][1]


def test_la_firma_de_catalogo_equivocado_baja_el_bloqueante_a_declarado(toy_vault):
    # @inv INV-159
    """#463 — cuando el equivocado es el CATÁLOGO, las tres salidas que prescribía el mensaje
    piden publicar una atribución FALSA (medido: `2012Naik`, cuyo registro de Crossref trae
    `given: Ganesh, family: R.` y perdió «Naik»). La cuarta salida es la firma versionada.

    Los cuatro estados piden acciones distintas y por eso se prueban los cuatro: sin firma bloquea;
    firmada baja a declarado (categoría APARTE, AUD-207); la firma que quedó VIEJA —el catálogo se
    corrigió, o alguien cambió lo declarado— vuelve a bloquear nombrando qué se movió; y la firma
    ROTA no se ignora en silencio."""
    def _tema(item):
        write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods",
                                             "source": "local-pdfs", "sources": [item]}})
    decl = {"key": "2012Naik", "pdf": "x.pdf", "via": "usuario", "motivo": "m",
            "author": "Naik", "year": 2012, "title": "Introduction: ICA"}
    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "fuentes_chequeadas": {"2012Naik": {
        "fecha": "2026-09-13", "via": "crossref", "veredicto": "autor",
        "detalle": "declarado «Naik», Crossref dice «R.»",
        "declarado": {"author": "Naik", "year": 2012, "title": "Introduction: ICA"},
        "encontrado": {"family": "R.", "year": 2012}}}})
    _tema(decl)
    falsa, _, firmada = lint.check_sources_metadata()
    assert len(falsa) == 1 and firmada == []
    assert "--firmar 2012Naik --campo author" in falsa[0][1], "el bloqueante nombra su cuarta salida (#436)"

    firma = {"campo": "author", "declarado": "Naik", "catalogo": "R.",
             "motivo": "InTech cargó `given: Ganesh, family: R.` y perdió el apellido",
             "fecha": "2026-09-14"}
    _tema({**decl, "metadata_revisada": [firma]})
    falsa, _, firmada = lint.check_sources_metadata()
    assert falsa == [] and len(firmada) == 1 and "InTech" in firmada[0][1]

    # el catálogo se corrigió: la firma cubre un estado, no una categoría
    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "fuentes_chequeadas": {"2012Naik": {
        "fecha": "2026-10-01", "via": "crossref", "veredicto": "autor",
        "detalle": "declarado «Naik», Crossref dice «Vrabie»",
        "declarado": {"author": "Naik", "year": 2012, "title": "Introduction: ICA"},
        "encontrado": {"family": "Vrabie", "year": 2012}}}})
    falsa, _, firmada = lint.check_sources_metadata()
    assert len(falsa) == 1 and firmada == [] and "hoy devuelve «Vrabie»" in falsa[0][1]

    # la firma rota (typo en `campo`) NO se ignora: bloquea nombrando el vocabulario
    _tema({**decl, "metadata_revisada": [{**firma, "campo": "autor"}]})
    falsa, _, firmada = lint.check_sources_metadata()
    assert len(falsa) == 1 and firmada == [] and "fuera del vocabulario" in falsa[0][1]

    # y la firma sin motivo tampoco cubre nada
    _tema({**decl, "metadata_revisada": [{**firma, "motivo": ""}]})
    assert "no declara ['motivo']" in lint.check_sources_metadata()[0][0][1]


def test_AUD429_la_firma_vencida_no_escala_la_severidad_del_hallazgo(toy_vault):
    """AUD-429 — la firma vieja o rota sobre un hallazgo que SIN firma es backlog (título, año a ±1)
    lo escalaba a BLOQUEANTE `fuente_metadata_falsa`, cuyo rótulo afirma un autor o un año que
    Crossref DESMIENTE: firmar y que el catálogo cambie dejaba al sujeto peor que no firmar. Queda
    en la severidad que tendría sin firma, con la firma vencida nombrada (como el gemelo `bibtex`)."""
    decl = {"key": "2012Naik", "pdf": "x.pdf", "via": "usuario", "motivo": "m",
            "author": "Naik", "year": 2012, "title": "Introduction: ICA"}
    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "fuentes_chequeadas": {"2012Naik": {
        "fecha": "2026-10-01", "via": "crossref", "veredicto": "titulo", "detalle": "título ≠",
        "declarado": {"author": "Naik", "year": 2012, "title": "Introduction: ICA"},
        "encontrado": {"family": "Naik", "year": 2012, "title": "Otro título"}}}})
    firma = {"campo": "title", "declarado": "Introduction: ICA", "catalogo": "Título viejo",
             "motivo": "m", "fecha": "2026-09-14"}
    for rota in (False, True):
        _f = {**firma, "campo": "titulo"} if rota else firma
        write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                             "sources": [{**decl, "metadata_revisada": [_f]}]}})
        falsa, dudosa, firmada = lint.check_sources_metadata()
        assert falsa == [] and firmada == [], (rota, falsa)
        [(_k, msg)] = dudosa
        assert "NO cubre" in msg and ("fuera del vocabulario" if rota else "Título viejo") in msg, msg


def test_AUD472_la_firma_se_lee_aunque_el_cruce_de_hoy_de_ok(toy_vault):
    """AUD-472 — `metadata_review` sólo se llamaba dentro de la rama del desacuerdo: una firma rota,
    o una vieja sobre un item cuyo cruce hoy da `ok`, no la leía nadie — y CLAUDE.md promete que
    «la firma vieja o rota no se ignora». Sale nombrada (backlog), como las huérfanas de #433."""
    decl = {"key": "2012Naik", "pdf": "x.pdf", "via": "usuario", "motivo": "m",
            "author": "Naik", "year": 2012, "title": "ICA"}
    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "fuentes_chequeadas": {"2012Naik": {
        "fecha": "2026-10-01", "via": "crossref", "veredicto": "ok",
        "declarado": {"author": "Naik", "year": 2012, "title": "ICA"}}}})
    firma = {"campo": "author", "declarado": "Naik", "catalogo": "R.", "motivo": "m",
             "fecha": "2026-09-14"}
    for entrada, espera in ((firma, "ningún hallazgo"), ({**firma, "motivo": ""}, "no declara"),
                            ("no soy un mapa", "no es un mapa")):
        write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                             "sources": [{**decl, "metadata_revisada": [entrada]}]}})
        falsa, dudosa, _ = lint.check_sources_metadata()
        assert falsa == [], falsa
        assert len(dudosa) == 1 and espera in dudosa[0][1], (entrada, dudosa)
    # y el mapa suelto en vez de lista tampoco entra mudo (`as_list` lo volvía `[]`)
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                         "sources": [{**decl, "metadata_revisada": firma}]}})
    assert "no es una lista" in lint.check_sources_metadata()[1][0][1]
    # sin firma y con cruce ok: nada que decir
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                         "sources": [decl]}})
    assert lint.check_sources_metadata() == ([], [], [])


def test_AUD472_la_firma_de_la_nota_se_lee_aunque_no_haya_drift(toy_vault):
    """AUD-472, gemelo `bibtex` (#483): la firma en la nota sin drift que cubrir sale nombrada."""
    firma = {"campo": "year", "declarado": "2011", "catalogo": "2020", "motivo": "m",
             "fecha": "2026-09-16"}
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads", "year": 2020,
                                  "doi": "10.1/ok", "title": "Un titulo", "metadata_revisada": [firma]})
    [(_s, msg)] = lint.collect().por_clave("bibtex_drift").items
    assert "ningún hallazgo" in msg, msg
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads", "year": 2020,
                                  "doi": "10.1/ok", "title": "Un titulo",
                                  "metadata_revisada": [{**firma, "campo": "anio"}]})
    [(_s, msg)] = lint.collect().por_clave("bibtex_drift").items
    assert "fuera del vocabulario" in msg, msg

# ── #396 · los dos barridos: `build/*/ads.json` y el registro versionado ─────────────────────────

def _ads_json(slug, **data):
    d = cfg.ROOT / "build" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps({"slug": slug, **data}), encoding="utf-8")
    return cfg.as_map(json.loads((d / "ads.json").read_text(encoding="utf-8")))


def test_check_gate_vocabulary_saltea_el_record_que_no_es_un_mapa(toy_vault):
    """#396/AUD-283 — `puertas` es vocabulario cerrado (#126) y un valor fuera de la lista no es
    otra política: es un typo que `triage --prioridad` agrupa como si fuera una. La guarda que
    sobrevivía es la del `records` con un elemento que no es mapa (edición a mano, artefacto de
    red): sin ella el chequeo revienta en `.get` sobre un string."""
    data = _ads_json("ica", records=["no soy un mapa", 3,
                                     {"bibcode": "2001ok", "puertas": ["fundacional", "manual"]}])
    assert lint.check_gate_vocabulary("ica", data) == []
    data = _ads_json("ica", records=[{"bibcode": "2001typo", "puertas": ["fundacionl"]}])
    filas = lint.check_gate_vocabulary("ica", data)
    assert len(filas) == 1 and "2001typo" in filas[0][1] and "fundacionl" in filas[0][1]


def test_check_truncated_corpus_y_glyph_son_dos_chequeos_distintos(toy_vault):
    """#396 — el mismo acumulador, dos hechos distintos: la query directa que trajo menos de lo que
    ADS reporta, y el RESCATE POR GLIFO cortado (#43/#28), donde el corte top-por-citas pasa ANTES
    del filtro client-side. La guarda que sobrevivía es la del `truncated_glyph` con un elemento
    que no es mapa: `as_list` lo deja pasar y el `.get` reventaba."""
    data = _ads_json("ica", truncated={"num_found": 900, "rows": 200})
    filas = lint.check_truncated_corpus("ica", data)
    assert len(filas) == 1 and "900" in filas[0][1] and "segunda pasada" not in filas[0][1]
    data = _ads_json("ica", truncated={"num_found": 900, "rows": 200, "recent": 30})
    assert "segunda pasada" in lint.check_truncated_corpus("ica", data)[0][1]
    assert lint.check_truncated_corpus("ica", _ads_json("ica")) == []

    assert lint.check_truncated_glyph("ica", _ads_json("ica", truncated_glyph=["x", 3])) == []
    data = _ads_json("ica", truncated_glyph=[{"constellations": ["Eri"], "num_found": 9, "rows": 2}])
    filas = lint.check_truncated_glyph("ica", data)
    assert len(filas) == 1 and "Eri" in filas[0][1] and "glifo" in filas[0][1]


def test_check_triage_pending_cuenta_los_candidatos_netos(toy_vault):
    """#396/#55 — se cuentan los que no tienen decisión (#712, `cfg.pending_candidates`). El paso con
    más juicio de la operación era el único sin red: un ingest cerraba con lint 0 y cientos de
    candidatos pendientes."""
    assert lint.check_triage_pending("ica", _ads_json("ica")) == []
    assert lint.check_triage_pending("ica", _ads_json("ica", candidates=["no mapa"])) == []
    data = _ads_json("ica", candidates=[{"bibcode": f"200{i}X"} for i in range(5)])
    filas = lint.check_triage_pending("ica", data)
    assert len(filas) == 1 and "5 candidato(s)" in filas[0][1] and "…" in filas[0][1]


def test_check_chain_incomplete_es_solo_de_estrellas_y_separa_no_consta_de_cortada(toy_vault):
    """#396/D-57/AUD-149/INV-44 — las dos guardas que ningún test separaba: el chequeo es de
    ESTRELLAS (el orden de un tema depende de su `source`, así que compararlo inventaría cortes), y
    «no consta» ≠ «se cortó en X» — devolver `None` sobre el sujeto sin traza lo sacaba por la
    puerta del verde.  @inv INV-44"""
    write_yaml(cfg.REGISTRO / "test_star.yaml", {"slug": "test_star"})
    assert lint.check_chain_incomplete("test_star", set()) == [], "un tema no se compara"
    filas = lint.check_chain_incomplete("test_star", {"test_star"})
    assert len(filas) == 1 and "no consta" in filas[0][1]

    write_yaml(cfg.REGISTRO / "test_star.yaml",
               {"slug": "test_star", "cadena": [{"paso": cfg.CADENA_ESTRELLA[0],
                                                 "fecha": "2026-03-01"}]})
    filas = lint.check_chain_incomplete("test_star", {"test_star"})
    assert len(filas) == 1 and "se cortó en" in filas[0][1] and "no consta" not in filas[0][1]

    write_yaml(cfg.REGISTRO / "test_star.yaml",
               {"slug": "test_star", "cadena": [{"paso": p, "fecha": "2026-03-01"}
                                                for p in cfg.CADENA_ESTRELLA]})
    assert lint.check_chain_incomplete("test_star", {"test_star"}) == []


def test_check_registro_unreadable_y_decisions_shape(toy_vault):
    """#396/AUD-131/#h12 — el registro es el ÚNICO artefacto no regenerable: mientras no parsee, la
    curación entera queda revertida en silencio. Y una decisión que no es un mapa `load_decisiones`
    la filtra callada, con su docstring prometiendo que EL LINT la reporta."""
    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica"})
    assert lint.check_registro_unreadable("ica") == []
    (cfg.REGISTRO / "roto.yaml").write_text("a: [1,\nb: : :\n", encoding="utf-8")
    filas = lint.check_registro_unreadable("roto")
    assert len(filas) == 1 and "TODA la curación" in filas[0][1]

    assert lint.check_decisions_shape("ica", {"decisiones": "no es un mapa"}) == []
    assert lint.check_decisions_shape("ica", {"decisiones": {"2001X": {"decision": "drop"}}}) == []
    filas = lint.check_decisions_shape("ica", {"decisiones": {"2001X": "descartado"}})
    assert len(filas) == 1 and "no es un mapa" in filas[0][1] and "2001X" in filas[0][1]


def test_check_lens_desync_nombra_POR_QUE_el_diff_offline_no_puede(toy_vault):
    """#396/D-49/#106 — las dos guardas que sobrevivían son las que eligen el MOTIVO, y elegir mal
    es la regla de método nº 4: hasta #106 el mensaje decía siempre «la nota no guarda `doctype`»,
    que sobre un cambio de umbral es la explicación de otro caso."""
    lente = cfg.lens_shape(cfg.as_map(cfg.load_objective().get("relevance")))
    def _reg(**lente_extra):
        write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "busquedas": [
            {"fecha": "2026-03-01", "lente": {**lente, **lente_extra}}]})
    def _tema(**extra):
        write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                             "query": "abs:x", "facet": "ica", **extra}})

    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "busquedas": [{"fecha": "2026-03-01"}]})
    assert "no evaluado" in lint.check_lens_desync("ica")[0][1], "sin `lente` no hay contra qué comparar"

    _tema(fundacional_min_citas=2000)
    _reg(regla_tema={"facet": "ica", "umbral": 100})
    filas = lint.check_lens_desync("ica")
    # ⚠ el substring tiene que ser DISTINTIVO: el mensaje «mezcla …» también dice «es la puerta 2»,
    # así que asertar eso dejaba pasar la rama equivocada (lo cazó `mutar --guardas`).
    assert len(filas) == 1 and "no un cambio textual" in filas[0][1], filas

    _tema()
    _reg(noise_doctypes=["abstract"], regla_tema={"facet": "ica"})
    filas = lint.check_lens_desync("ica")
    assert len(filas) == 1 and "no guarda `doctype`" in filas[0][1], filas

    _tema(fundacional_min_citas=2000)
    _reg(noise_doctypes=["abstract"], regla_tema={"facet": "ica", "umbral": 100})
    filas = lint.check_lens_desync("ica")
    assert len(filas) == 1 and "mezcla cambios no evaluables" in filas[0][1], filas

    _tema()
    _reg(facets={**lente["facets"], "nueva": "algo"}, regla_tema={"facet": "ica"})
    filas = lint.check_lens_desync("ica")
    assert len(filas) == 1 and "saldrían" in filas[0][1], filas


def test_check_gate2_desync_distingue_sus_tres_poblaciones(toy_vault):
    """#396/#106/INV-104 — la puerta 2 es la única metadata que cambia SOLA, y esto ve la mitad
    «editaste el umbral». Las cuatro guardas que sobrevivían son las tres poblaciones del reporte
    —entran, salen y las notas SIN `citation_count`— más el caso normal: un `entran: 0` sobre notas
    que nadie pudo evaluar se lee como «no cambia nada», y ése es el cero inventado."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "abs:x", "facet": "ica",
                                         "fundacional_min_citas": 2000}})
    def _reg(umbral):
        write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "busquedas": [
            {"fecha": "2026-03-01", "lente": {"regla_tema": {"facet": "ica", "umbral": umbral}}}]})
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["concept"], "name": "ICA"})
    mk_note(cfg.PAPERS, "2001Alto", {"tags": ["paper"], "bibcode": "2001Alto",
                                     "thesis_links": ["ica"], "citation_count": 5000})
    mk_note(cfg.PAPERS, "2003Medio", {"tags": ["paper"], "bibcode": "2003Medio",
                                      "thesis_links": ["ica"], "citation_count": 500})
    _reg(2000)
    assert lint.check_gate2_desync("ica") == [], "umbral sin mover: el caso normal es gratis"
    _reg(9000)
    filas = lint.check_gate2_desync("ica")
    assert len(filas) == 1 and "+1 entrarían" in filas[0][1] and "2001Alto" in filas[0][1]
    _reg(100)
    assert "−1 saldrían" in lint.check_gate2_desync("ica")[0][1], "el que era core y ya no"

    mk_note(cfg.PAPERS, "2002Sin", {"tags": ["paper"], "bibcode": "2002Sin",
                                    "thesis_links": ["ica"]})
    _reg(9000)
    assert "1 nota(s) sin `citation_count`" in lint.check_gate2_desync("ica")[0][1]

    # y `sin_dato` SOLO —nadie entra, nadie sale, nadie se pudo evaluar— tiene que hablar igual:
    # un «+0 / −0» callado sobre notas que nadie midió es el cero inventado que D-43 prohíbe
    for stem in ("2001Alto", "2003Medio"):
        (cfg.PAPERS / f"{stem}.md").unlink()
    filas = lint.check_gate2_desync("ica")
    assert len(filas) == 1 and "+0 entrarían" in filas[0][1] and "1 nota(s) sin" in filas[0][1]


def test_check_registro_fallback_reporta_el_snapshot_CON_su_fecha(toy_vault):
    """#396/#51/#64 — post-clone, en otra máquina o tras limpiar el scratch, los chequeos vivos
    reportaban 0 sin haber mirado nada: un «limpio» que no significaba limpio. El snapshot no es la
    verdad viva, así que se reporta CON su fecha y diciendo que falta el scratch."""
    assert lint.check_registro_fallback("ica", {}) == ([], [])
    reg = {"busquedas": [{"fecha": "2026-03-01", "n_candidates": 7, "truncated": True,
                          "n_found": 900, "rows": 200, "truncated_glyph": 2}]}
    tp, tc = lint.check_registro_fallback("ica", reg)
    assert len(tp) == 1 and "7 candidato(s)" in tp[0][1] and "2026-03-01" in tp[0][1]
    assert len(tc) == 2 and any("glifo" in m for _s, m in tc)


def test_check_registro_sweep_saltea__red_y_el_sujeto_con_build_vivo(toy_vault):
    """#396 — el driver. Tres decisiones suyas, no de los chequeos: `_red.yaml` no es un sujeto
    (D-46), el registro ilegible SALTEA el resto (chequear contra una curación que se sabe
    revertida sería peor que el bug original), y el sujeto cuya verdad viva ya reportó
    `check_build_snapshots` no se vuelve a contar desde el snapshot."""
    write_yaml(cfg.REGISTRO / "_red.yaml", {"ultima_pasada_red": {"fecha": "2026-03-01"}})
    reg = {"slug": "ica", "busquedas": [{"fecha": "2026-03-01", "n_candidates": 4}]}
    write_yaml(cfg.REGISTRO / "ica.yaml", reg)
    (ileg, cad, bd, lente, tp, tc) = lint.check_registro_sweep(set(), set())
    assert [s for s, _m in tp] == ["ica"], "sin build/ contesta el registro"
    assert ileg == [] and cad == [] and bd == []

    *_, tp2, _tc2 = lint.check_registro_sweep(set(), {"ica"})
    assert tp2 == [], "con build/ presente ya se reportó la verdad viva"

    (cfg.REGISTRO / "roto.yaml").write_text("a: [1,\nb: : :\n", encoding="utf-8")
    (ileg, _cad, _bd, _lente, tp, _tc) = lint.check_registro_sweep(set(), set())
    assert [s for s, _m in ileg] == ["roto"] and [s for s, _m in tp] == ["ica"]


# ── #396 · las closures que subieron a módulo y la región del recorte de lectura ─────────────────

def test_alias_index_cache_construye_UNA_vez_por_corrida(toy_vault, monkeypatch):
    """#396/#245 — factory y no caché de módulo. Las dos mitades: el índice se arma UNA vez por
    corrida (`concept_alias_index` lee todas las notas de `concepts/`, así que llamarlo por
    indicador vuelve O(notas × conceptos) un chequeo barato) y **no** sobrevive a la corrida — una
    caché de módulo haría que el lint contestara sobre una bóveda que ya cambió."""
    n = [0]
    def _contado(devuelve):
        def _f():
            n[0] += 1
            return devuelve
        return _f

    monkeypatch.setattr(cfg, "concept_alias_index", _contado({"bis": "bisector"}))
    cached = lint.alias_index_cache()
    assert cached() == cached() == {"bis": "bisector"}
    cached()
    assert n[0] == 1, "tres llamadas, UNA lectura del disco"
    lint.alias_index_cache()()
    assert n[0] == 2, "otra corrida vuelve a leer: la caché no cruza corridas"

    # la bóveda SIN alias también se cachea: sin el centinela `__vacio__` el `if not _alias_idx`
    # sería verdadero para siempre y el índice se re-construiría en cada llamada
    monkeypatch.setattr(cfg, "concept_alias_index", _contado({}))
    c2 = lint.alias_index_cache()
    c2(); c2(); c2()
    assert n[0] == 3, "el `{__vacio__}` es lo que hace que el vacío también se cachee"


def test_is_dangling_resuelve_por_stem_Y_por_alias(toy_vault):
    """#396/#243/#245/#348 — UNA regla para las dos categorías dangling: difieren en SEVERIDAD,
    nunca en qué cuenta como destino, y dos copias de la regla ya divergieron una vez. Un nombre
    tiene destino si lo reclama un stem (por clave normalizada) o un `aliases` de concepto."""
    mk_note(cfg.CONCEPTS / "methods", "pca", {"tags": ["concept"], "name": "PCA",
                                              "aliases": ["principal component analysis"]})
    stems = cfg.name_index({"pca"})
    idx = lint.alias_index_cache()
    assert not lint.is_dangling("pca", stems, idx)
    assert not lint.is_dangling("PCA", stems, idx), "la clave es normalizada (#243)"
    assert not lint.is_dangling("principal component analysis", stems, idx), "y los alias (#245)"
    assert lint.is_dangling("sysrem", stems, idx)


def test_check_orphans_excluye_papers_estrellas_matrices_y_navegacion(toy_vault):
    """#396/INV-43 — huérfano es una nota-concepto sin links entrantes. Papers y estrellas se
    acceden por el índice, no por wikilink; las matrices son estructurales y el `index.md` es
    `merge=ours`, así que una instancia puede no linkearlas. Y el orden es `sorted` a propósito:
    `incoming` se arma sobre un set de strings, cuyo orden Python randomiza POR PROCESO."""
    incoming = {"zeta": 0, "alfa": 0, "unpaper": 0, "unastar": 0, "unamatriz": 0,
                "index": 0, "linkeada": 3}
    kinds = {"unpaper": ["paper"], "unastar": ["star"], "unamatriz": ["matrix"],
             "zeta": ["concept"], "alfa": ["concept"], "linkeada": ["concept"]}
    assert lint.check_orphans(incoming, kinds, set()) == ["alfa", "zeta"]
    assert lint.check_orphans(incoming, kinds, {"alfa"}) == ["zeta"], "lo referenciado no es huérfano"


def test_check_star_without_ground_truth_es_backlog_no_bloqueante(toy_vault):
    """#396 — el barrido del espejo lo maneja el JSON, así que una ficha SIN archivo no la miraba
    nadie: se le podían inventar `teff_K`, `P_rot_days` o planetas enteros con el lint en verde."""
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"})
    assert lint.check_star_without_ground_truth({"test_star"}) == []
    filas = lint.check_star_without_ground_truth(set())
    assert len(filas) == 1 and "fetch_ground_truth.py test_star" in filas[0][1]


def test_check_unsynthesized_exige_MOTIVO_y_no_acepta_la_marca_pelada(toy_vault):
    """#396/#75/INV-45 — el modo de falla es OMISIÓN, que no deja rastro. La escotilla es
    `no_sintetizado: <motivo>`, y las dos guardas que sobrevivían son las que impiden cerrar el
    hallazgo con una marca sin contenido: el string vacío y el `true` pelado. Un motivo es TEXTO;
    cualquier otra cosa es la marca que la doc dice seguir reportando.  @inv INV-45"""
    S = lint._SIN_MARCA
    assert lint.check_unsynthesized([("2001X", S)], {"2001X"}) == [], "citado ⇒ sintetizado"
    filas = lint.check_unsynthesized([("2001X", S)], set())
    assert len(filas) == 1 and "no está citado" in filas[0][1]
    assert lint.check_unsynthesized([("2001X", [{"sujeto": "X", "motivo": "regla de poda"}])],
                                    set()) == []
    for motivo in ("", "   ", True, 3, ["x"], "true", "sí", "SI", "yes"):
        filas = lint.check_unsynthesized([("2001X", [{"sujeto": "X", "motivo": motivo}])], set())
        assert len(filas) == 1 and "sin `sujeto` o sin motivo" in filas[0][1], (motivo, filas)
    for marca in ([], ["x"], [{"motivo": "poda"}]):
        filas = lint.check_unsynthesized([("2001X", marca)], set())
        assert len(filas) == 1 and "sin `sujeto` o sin motivo" in filas[0][1], (marca, filas)


def test_553_no_sintetizado_escalar_es_fm_broken_y_BLOQUEA(toy_vault, capsys):
    """#553 — el motivo que escribió un sujeto regía para todos los que comparten el paper (medido:
    15 de 52 notas con la escotilla tenían ≥2 sujetos). Sin lector tolerante: el escalar bloquea en
    `fm_broken`, igual que la lista de strings (#669: ya no es una fila de schema retirado)."""
    paper_extraido(toy_vault, no_sintetizado="tangencial")
    rc, _out = run_lint(capsys)
    rotos = lint.collect().por_clave("fm_broken").items
    assert rc == 1 and any(s == "2020ext....1E" and "`no_sintetizado` no es una lista" in m
                           for s, m in rotos), rotos


def _entity_bodies() -> dict:
    """The `anchor_bodies` `collect` builds: every note outside `papers/`, by path."""
    return {f: Path(f).read_text(encoding="utf-8") for f in lint.note_files()
            if not lint.in_dir(f, "papers")}


def test_check_contraste_pendiente_solo_donde_el_contraste_es_POSIBLE(toy_vault):
    """#396/#101 — el paso 3b no deja producto si falta, así que la red es la fila vacía de la
    plantilla. Sólo se pide con ≥2 papers extraídos citados: con uno no hay contra qué contrastar y
    el hallazgo sería ruido fijo. Y la sección BORRADA es la escotilla declarada, no un hallazgo."""
    plantilla = (f"\n{lint.INVENTARIO_HEADER}\n\n| Eje | Paper | Dice | Método |\n"
                 "|---|---|---|---|\n|  |  |  |  |\n")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            plantilla + "\n[[2001X]] y [[2002Y]]\n")
    # #667 · lo que `collect` ya leyó, a la MISMA profundidad que el glob viejo (`CONCEPTS/*/*.md`)
    mk_note(cfg.CONCEPTS / "methods" / "sub", "hondo", {"tags": ["concept"]},
            plantilla + "\n[[2001X]] y [[2002Y]]\n")
    extracted = [("2001X", lint._SIN_MARCA), ("2002Y", lint._SIN_MARCA)]
    filas = lint.check_contraste_pendiente(extracted, _entity_bodies())
    assert len(filas) == 1 and "2 paper(s) extraídos" in filas[0][1], filas
    assert lint.check_contraste_pendiente([("2001X", lint._SIN_MARCA)], _entity_bodies()) == [], \
        "con uno, no"
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            "\n[[2001X]] y [[2002Y]]\n")
    assert lint.check_contraste_pendiente(extracted, _entity_bodies()) == [], \
        "sección borrada = escotilla declarada"


def test_notacion_cruda_en_el_inventario_se_reporta_y_la_cita_no(toy_vault):
    """#525 — `contrast --filas` copia la extracción literal, así que `10^-3` fuera de `$…$` llega a
    la ficha y Obsidian lo muestra tal cual. Dentro de «…» es texto de la fuente y no se toca; el
    `$…$` bien escrito no es hallazgo, ni la `## Vista` (copia de una extracción inmutable)."""
    inv = (f"\n{lint.INVENTARIO_HEADER}\n\n| Eje | Paper | Dice | Método |\n|---|---|---|---|\n"
           "| FAP | [[2008X]] | FAP < 10^−3 | GLS |\n"
           "| FAP | [[2009Y]] | «FAP < 10^-3» y $10^{-4}$ | $\\sigma$ |\n")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"}, inv)
    mk_note(cfg.PAPERS, "2008X", {"tags": ["paper"]},
            "\n## Vista — Estrella Test\n\n| que | valor |\n|---|---|\n| FAP | 10^-3 |\n")
    filas = lint.check_inventory_notation(_entity_bodies())
    assert len(filas) == 1 and filas[0][0] == "test_star" and "10^−" in filas[0][1], filas


def test_575_rol_regimen_cruza_la_tabla_ENTERA_y_sólo_Régimen(toy_vault):
    """#575 — `contrast --preflight` (#490) sólo ve filas AGREGADAS; esto cruza toda la tabla de
    `## Régimen de validez` con el mismo lector (`contrast.role_mismatches`). Otras tablas con
    `Fuente`/`Rol` no son esta categoría, y la tilde no es discrepancia."""
    mk_note(cfg.PAPERS, "2013Voss", {"tags": ["paper"], "role": ["fundacional"]}, "\n")
    tabla = "| Afirmación | Fuente | Rol |\n|---|---|---|\n"
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["concept"]},
            "\n## Régimen de validez\n\n" + tabla + "| x | [[2013Voss]] | aplicacion |\n"
            "| y | [[2013Voss]] | Fundacional |\n\n## Otra\n\n" + tabla
            + "| z | [[2013Voss]] | arbitro |\n")
    filas = lint.check_regimen_roles(_entity_bodies())
    assert len(filas) == 1 and filas[0][0] == "ica", filas
    assert "`aplicacion` a [[2013Voss]]" in filas[0][1] and "role: [fundacional]" in filas[0][1]
    assert lint.collect().por_clave("rol_regimen").severidad == lint.SEV_BACKLOG


def test_las_dos_categorias_dangling_comparten_la_regla_y_difieren_en_SEVERIDAD(toy_vault):
    """#396/#243/#348 — `check_dangling_thesis` bloquea y `check_dangling_methods` es backlog, y la
    asimetría es real: un `thesis_links` nombra un concepto que `ingest-theme` CREA en la misma
    operación que lo siembra, mientras que `methods` lo puebla la extracción de `ingest-star`, que
    no crea conceptos. Lo que NO difiere es qué cuenta como destino: las dos reciben el MISMO
    predicado."""
    refs = {"shift-vs-shape": {"2001X", "2002Y", "2003Z", "2004W"}}
    ninguno = lambda _n: True          # noqa: E731 — el predicado, explícito
    filas = lint.check_dangling_thesis(refs, ninguno)
    assert len(filas) == 1 and "usado en 4 paper(s)" in filas[0][1] and "…" in filas[0][1]
    filas = lint.check_dangling_methods(refs, ninguno)
    assert len(filas) == 1 and "sin nota en `concepts/`" in filas[0][1]
    assert lint.check_dangling_thesis(refs, lambda _n: False) == []
    assert lint.check_dangling_methods(refs, lambda _n: False) == []


def test_check_alias_collisions_reporta_y_no_resuelve(toy_vault):
    """#396/#245 — cuál concepto denota un nombre es curación: elegir en silencio decide por el
    usuario (regla de método 5). El roll-up resuelve al primero alfabético y eso se DICE."""
    assert lint.check_alias_collisions() == []
    mk_note(cfg.CONCEPTS / "methods", "pca", {"tags": ["concept"], "name": "PCA",
                                              "aliases": ["descomposicion"]})
    mk_note(cfg.CONCEPTS / "methods", "ica", {"tags": ["concept"], "name": "ICA",
                                              "aliases": ["descomposicion"]})
    filas = lint.check_alias_collisions()
    assert len(filas) == 1 and "ica, pca" in filas[0][0] and "decidí cuál lo denota" in filas[0][1]


def test_628_dangling_methods_es_UN_item_por_clave_con_sus_grafias(toy_vault):
    """#628 · #243 — el mismo método escrito de varias maneras es UNA deuda: un ítem por
    `cfg.method_key`, con TODAS las grafías y la UNIÓN de los papers (absorbe a `methods_colision`).
    ⛔ Los SINÓNIMOS no se juntan: eso es juicio, y a veces son cosas distintas."""
    todas = lambda _n: True          # noqa: E731
    filas = lint.check_dangling_methods({"SysRem": {"a"}, "sysrem": {"b"}, "SYSREM": {"c"}}, todas)
    assert len(filas) == 1 and "usado en 3 paper(s)" in filas[0][1], filas
    assert all(g in filas[0][0] + filas[0][1] for g in ("SysRem", "sysrem", "SYSREM"))
    assert len(lint.check_dangling_methods({"gls": {"a"}, "periodograma-gls": {"b"}}, todas)) == 2, \
        "sinónimos: distinta clave, y juntarlos sería juicio"
    assert "methods_colision" not in {c.clave for c in lint.collect().categorias}


def test_check_dangling_disputes_pide_que_el_ref_sea_una_NOTA_DE_PAPER(toy_vault):
    """#396 — el bibcode que sostiene una posición tiene que existir COMO NOTA DE PAPER: si no, la
    disputa no es trazable. Que exista una nota con ese nombre no alcanza — tiene que ser un paper,
    o la posición apunta a un concepto y la cita no lleva a ninguna fuente."""
    refs = [("test_star", "P_rot", "2001X")]
    assert lint.check_dangling_disputes(refs, {"2001X"}, {"2001X": ["paper"]}) == []
    filas = lint.check_dangling_disputes(refs, set(), {})
    assert len(filas) == 1 and "ref `2001X` sin nota de paper" in filas[0][1]
    assert len(lint.check_dangling_disputes(refs, {"2001X"}, {"2001X": ["concept"]})) == 1


def test_check_objective_placeholder_calla_si_el_objetivo_no_se_pudo_LEER(toy_vault):
    """#396/INV-57 — la guarda que sobrevivía: con el objetivo ILEGIBLE no se opina. `not obj_err`
    separa «el objetivo sigue siendo el del template» de «no se pudo leer», que es `not_evaluated`
    (D-43) — un WARN sobre un archivo que nadie pudo abrir es un veredicto inventado.  @inv INV-57"""
    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "name": "Mi bóveda de verdad"})
    assert lint.check_objective_placeholder(None) == []
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "name": cfg.DEFAULT_OBJECTIVE_NAME})
    filas = lint.check_objective_placeholder(None)
    assert len(filas) == 1 and "placeholder del template" in filas[0][1]
    assert lint.check_objective_placeholder("el YAML no parsea") == []


# ── #396 · las doce categorías del bloque de verificación ────────────────────────────────────────

def _ruta_nota(stem="nota-verif"):
    return cfg.CONCEPTS / "methods" / f"{stem}.md"


def test_check_verification_pairs_saltea_la_nota_en_sus_DOS_casos(toy_vault):
    """#396/#344/#669 — el driver. Dos motivos para dejar de mirar una nota, los dos del par
    nota↔hermano (INV-148, `verif_sin_hermano`, bloqueante): el hermano que NO EXISTE (la cabecera
    afirma pares que nadie puede evaluar) y el hermano sin las columnas `Ancla`/`Hash fuente`
    (`filas is None`, que **no** es «cero pares»). En los dos no se puede decir nada más de esa
    nota, así que el barrido sigue.  @inv INV-148"""
    _con_ancla(toy_vault, CUERPO)
    ruta = _ruta_nota()
    anchor = {("nota-verif", ruta.read_text(encoding="utf-8"), ruta)}
    sin_hash = lambda _b, _k: None      # noqa: E731
    r = lint.check_verification_pairs(anchor, {ruta: lb.verif_rows(ruta)}, sin_hash)
    assert r[5] == [], "la nota sana no dispara ningún salto"

    # (1) el hermano desaparece
    _hermano(toy_vault).unlink()
    texto = ruta.read_text(encoding="utf-8")
    r = lint.check_verification_pairs({("nota-verif", texto, ruta)}, {ruta: lb.verif_rows(ruta)}, sin_hash)
    assert len(r[5]) == 1 and "no existe su hermano" in r[5][0][1]

    # (2) hermano sin `Ancla` / `Hash fuente`
    _con_ancla(toy_vault, CUERPO)
    h = _hermano(toy_vault)
    h.write_text("| # | Afirmación (extracto) | Fuente | Veredicto |\n|---|---|---|---|\n"
                 "| 1 | x | [[2020citC...1..1C]] | soportada |\n", encoding="utf-8")
    r = lint.check_verification_pairs({("nota-verif", texto, ruta)}, {ruta: lb.verif_rows(ruta)}, sin_hash)
    assert len(r[5]) == 1 and "no tiene las columnas `Ancla` / `Hash fuente`" in r[5][0][1]
    assert r[0] == [], "no es «cero pares»: es que no se puede evaluar ninguno"


def test_check_verif_structure_pide_las_tres_subsecciones_y_la_cabecera(toy_vault):
    """#396/#232/#344/INV-148 — la estructura del bloque, que nadie miraba más allá de la tabla.
    Las tres sub-secciones van **aunque digan «ninguna»**: son el único lugar donde queda escrito
    el triage de la corrida, y la diferencia entre «no hubo» y «nadie miró» es lo que este
    framework persigue.  @inv INV-148"""
    _con_ancla(toy_vault, CUERPO)
    ruta = _ruta_nota()
    texto = ruta.read_text(encoding="utf-8")
    filas = lb.verif_rows(ruta)
    est, cab = lint.check_verif_structure("nota-verif", texto, ruta, filas)
    assert len(est) == 1 and "de las tres sub-secciones" in est[0][1]
    assert len(cab) == 1 and lb.verif_summary(filas) in cab[0][1]

    # la nota que SÍ publica la cabecera canónica y las tres sub-secciones con SU conteo
    # (INV-81: los números los da el mismo código que lee la tabla, nunca la prosa)
    _fm = cfg.frontmatter_span(texto)
    frags = lb.verif_subsection_lines(filas, cfg.solo_prosa(_fm[1] if _fm else texto))
    completo = (texto + "\n" + lb.verif_summary(filas) + "\n"
                + "".join(f"\n{s} {frags.get(s, '')}: ninguna\n" for s in lb.VERIF_SUBSECCIONES))
    est, cab = lint.check_verif_structure("nota-verif", completo, ruta, filas)
    assert est == [] and cab == [], (est, cab)


def test_641_una_fila_huerfana_no_le_roba_el_par_a_las_que_siguen():
    """#641 — emparejando en UNA pasada, la fila sin par exacto consumía como «movido» el par
    exacto de la fila siguiente, que robaba el de la otra: en una nota de paper (todos los pares con
    el bibcode propio, #635) una huérfana daba N «por edición». Medido: 308 filas sin par → 1957
    avisos."""
    bloques = [f"afirmación {i} [[2020X]]" for i in range(4)]
    filas = [lb.Row(str(i), p.block.text, p.bibcode, "soportada", p.anchor, "abc", source_kind="pdf",
                    evidence="p. 1")
             for i, p in enumerate(lb.pairs_of("\n\n".join(bloques)), 1)]
    stale = lint.check_verif_row_pairs("n", "\n\n".join(bloques[1:]), filas, lambda b, k: "abc")[0]
    assert len(stale) == 1 and "huérfana" in stale[0][1], stale


def test_check_verif_row_pairs_no_inventa_hallazgos_sobre_la_fila_correcta(toy_vault):
    """#396 — las tres guardas del bucle de filas que ningún test distinguía, y las tres apagan un
    falso positivo sobre una fila que está BIEN:

    · la condición VACÍA no es «condición sin clasificar» (#221) — sólo se pide clasificar la que
      está escrita;
    · el localizador que CASA con el archivo vigilado no es el cruce de #122 — se reporta cuando
      la fila cita una página y vigila el `.txt`, no cuando coinciden;
    · el veredicto `no verificable por extracción` exime de declarar archivo SÓLO si la fila no lo
      declara (#223): la que sí lo declara se sigue evaluando contra el disco.

    ⛔ El `_locs and` que precedía a `_locs != {source_kind} and len(_locs) == 1` se SACÓ: la
    tercera cláusula ya implica que no está vacío (red 8).
    """
    ft = _con_ancla(toy_vault, CUERPO)
    ruta = _ruta_nota()
    texto = ruta.read_text(encoding="utf-8")
    vigente = lambda _b, k: lb.source_hash(ft) if k == "txt" else None   # noqa: E731

    filas = lb.verif_rows(ruta)
    r = lint.check_verif_row_pairs("nota-verif", texto, filas, vigente)
    # ⚠ `verif_sin_localizador` (índice 4) SÍ sale: la tabla base no tiene columna `Evidencia`, así
    # que el cruce de #122 declara que no se pudo evaluar — que es su trabajo (#226), no un falso
    # positivo. Los otros seis tienen que callar.
    assert [x for i, x in enumerate(r) if i != 4] == [[]] * 6, r
    # la condición vacía no se reporta como sin clasificar, ni escrita como «—» ni en blanco
    assert r[6] == []
    _editar_tabla(toy_vault, "| — |", "|  |")
    assert lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)[6] == [], \
        "la celda EN BLANCO tampoco: no hay condición que clasificar"
    _editar_tabla(toy_vault, "|  |", "| bajo SNR alto |")
    r = lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)
    assert len(r[6]) == 1 and "acota:" in r[6][0][1], "la condición ESCRITA sí se pide clasificar"

    # el localizador que casa con el archivo vigilado no es hallazgo de #122
    _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (`.txt` L1)')
    r = lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)
    assert r[2] == [], "línea + `txt:` casan: no hay contradicción que reportar"
    _con_ancla(toy_vault, CUERPO)
    _con_evidencia(toy_vault, '"la cita" (p. 628)')
    r = lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)
    assert len(r[2]) == 1 and "cita una PÁGINA" in r[2][0][1]

    # #223 — el veredicto sin archivo exime a la fila que NO declara archivo; la que declara uno
    # sigue midiéndose contra el disco
    _con_ancla(toy_vault, CUERPO, kind=None, verdict="no verificable por extracción")
    r = lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)
    assert r[1] == [], "sin archivo declarado y con ese veredicto: no hay qué hashear (#223)"
    _con_ancla(toy_vault, CUERPO, kind="pdf", verdict="no verificable por extracción")
    r = lint.check_verif_row_pairs("nota-verif", texto, lb.verif_rows(ruta), vigente)
    assert r[1] != [], "si la fila DECLARA un archivo, se evalúa contra el disco igual"


# ── #396 · el espejo de NEA y el recorte de lectura ──────────────────────────────────────────────

def test_check_extraccion_no_declarada_tiene_DOS_severidades_sobre_el_mismo_hecho(toy_vault):
    """#396/D-15/INV-83 — leer un subconjunto del core va a ser el caso normal (≈6M tokens por
    estrella si no), así que el problema no es recortar: es recortar EN SILENCIO. Sin `criterio`
    declarado es hallazgo con señal; con criterio es backlog normal. Y `--extraccion todos` con
    core sin leer NO silencia: una declaración que no se cumple es peor que no declarar nada, porque
    apaga el chequeo que la habría desmentido.  @inv INV-83"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "abs:x"}})
    assert lint.check_extraccion_no_declarada({}) == [], "sin pendientes no hay nada que declarar"
    pend = {cfg.method_key("ica"): {"2001X", "2002Y"}}
    filas = lint.check_extraccion_no_declarada(pend)
    assert len(filas) == 1 and "no declaró" in filas[0][1] and "2 paper(s)" in filas[0][1]

    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "extraccion": {
        "criterio": "los que hablan del blanqueo", "fecha": "2026-03-01", "subconjunto": True}})
    assert lint.check_extraccion_no_declarada(pend) == [], "el subconjunto declarado sí silencia"

    write_yaml(cfg.REGISTRO / "ica.yaml", {"slug": "ica", "extraccion": {
        "criterio": "todos los core", "fecha": "2026-03-01"}})
    filas = lint.check_extraccion_no_declarada(pend)
    assert len(filas) == 1 and "declara `extraccion: todos los core`" in filas[0][1]


def test_check_ground_truth_mirror_no_inventa_hallazgos_sobre_lo_que_NEA_no_trae(toy_vault):
    """#396/#70/AUD-155/INV-10 — los `null` de NEA son el caso NORMAL (`pl_rvamp` y `pl_orbeccen`
    faltan seguido) y no son errores de la bóveda. Las cuatro guardas que sobrevivían son las que
    separan «el espejo discrepa» de «NEA no trae el dato»:

    · `host` ausente no es `host` malformado;
    · sin `mass_earth` no se pide la m·sini implícita (no hay contra qué compararla);
    · con `mass_earth` y sin `K_ms` se DECLARA qué campo falta, que es distinto de callarse;
    · y sin `mass_earth` no hay masa sospechosa que reportar.

    ⛔ El `chk is None and` se SACÓ: `faltan` sólo sale no vacío cuando alguno de los tres insumos
    es `None`, y ahí `msini_earth` ya devolvió `None` (red 8). Lo que decide es `faltan`.
    @inv INV-10"""
    from fetch_ground_truth import msini_earth
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                     "planets": [{"letter": "b"}]})

    # NEA sin `host` y sin ningún dato del planeta: silencio, no hallazgos inventados
    (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(
        {"slug": "test_star", "planets": [{"letter": "b", "status": "confirmed"}]}),
        encoding="utf-8")
    contra, masa, vistos, _p, inc = lint.check_ground_truth_mirror(msini_earth)
    assert vistos == {"test_star"} and masa == []
    assert not any("host" in m for _s, m in contra), contra
    assert not any("K_ms" in m for _s, m in inc), "sin `mass_earth` no se pide la m·sini"

    # `mass_earth` sin `K_ms`: se DECLARA el campo que falta
    write_gt(toy_vault, [gt_planet(mass=1.0) | {"K_ms": None}])
    *_x, inc = lint.check_ground_truth_mirror(msini_earth)
    assert any("K_ms" in m for _s, m in inc), inc

    # `K_ms`/`P_days` presentes y `mass_earth` ausente: no hay masa sospechosa que reportar
    write_gt(toy_vault, [gt_planet(mass=None)])
    _c, masa, *_x = lint.check_ground_truth_mirror(msini_earth)
    assert masa == [], "sin `mass_earth` no hay con qué comparar la m·sini"

    # y el espejo consistente calla, mientras que el inconsistente habla
    write_gt(toy_vault, [gt_planet(mass=1.0)])
    _c, masa, *_x = lint.check_ground_truth_mirror(msini_earth)
    assert masa == []
    write_gt(toy_vault, [gt_planet(mass=lint.MASA_FACTOR_SOSPECHA * 2)])
    _c, masa, *_x = lint.check_ground_truth_mirror(msini_earth)
    assert len(masa) == 1 and "m·sini implícita" in masa[0][1]

    # el `host` que llega malformado sí es hallazgo: si no, el espejo #70 deja de vigilar los
    # cuatro campos estelares sin decir nada
    (cfg.GROUND_TRUTH / "test_star.json").write_text(json.dumps(
        {"slug": "test_star", "host": "no soy un mapa", "planets": []}), encoding="utf-8")
    contra, *_x = lint.check_ground_truth_mirror(msini_earth)
    assert any("`host` del ground-truth no es un mapa" in m for _s, m in contra), contra


def test_el_gitattributes_ilegible_sale_NO_EVALUADO_y_no_tumba_el_lint(toy_vault, monkeypatch):
    """El `.gitattributes` que no se deja leer es el ÚNICO caso donde `merge_ours_driver_risk`
    devuelve motivo, y ahí `collect` moría con `UnboundLocalError`: appendeaba a `not_evaluated`
    dieciséis líneas ANTES de su propia declaración. O sea que la compuerta de CI **se caía** justo
    en el camino que D-43 existe para que no se caiga — un chequeo que no pudo correr lo DICE, no
    se lleva puesto al lint entero.

    Encontrado leyendo el orden de asignaciones por AST durante #396; ninguna suite lo veía porque
    el poblador no dispara nunca sobre un `.gitattributes` sano.  @inv INV-87"""
    monkeypatch.setattr(lint, "merge_ours_patterns",
                        lambda: ([], "`.gitattributes` ilegible (PermissionError)"))
    res = lint.collect()          # ⛔ antes de la corrección esto levantaba UnboundLocalError
    motivos = dict(res.por_clave("not_evaluated").items)
    assert "driver de `merge=ours`" in motivos, motivos
    assert "ilegible" in motivos["driver de `merge=ours`"]


# ── #396 · los seis primeros chequeos del BARRIDO PRINCIPAL de notas ─────────────────────────────

def test_check_hypothesis_note_solo_habla_de_hipotesis_LEGIBLES(toy_vault):
    """#396/D-37/INV-46 — las tres guardas que ningún test distinguía. El chequeo es de
    `concepts/hypotheses/` y de nada más; una nota cuyo frontmatter NO PARSEA se saltea (ya la
    reporta la categoría bloqueante que corresponde, y opinar sobre un `status` que no se pudo leer
    sería inventar); y `status` ausente no es `status` fuera del vocabulario — el campo es opcional
    y lo que se prohíbe es la prosa libre.  @inv INV-46"""
    ruta = cfg.CONCEPTS / "hypotheses" / "h.md"
    otra = cfg.CONCEPTS / "methods" / "m.md"
    vacio = ([], [], [], [])
    assert lint.check_hypothesis_note("m", otra, {"status": "inventado"}, "", None) == vacio, \
        "una nota que no es hipótesis no entra"
    assert lint.check_hypothesis_note("h", ruta, {"status": "inventado"}, "", "fm rota") == vacio, \
        "con el frontmatter roto no se opina"
    assert lint.check_hypothesis_note("h", ruta, {}, "", None)[2] == [], \
        "`status` ausente no es `status` fuera del vocabulario"
    bad = lint.check_hypothesis_note("h", ruta, {"status": "inventado"}, "", None)[2]
    assert len(bad) == 1 and "fuera del vocabulario" in bad[0][1]
    assert lint.check_hypothesis_note("h", ruta, {"status": "abierta"}, "", None)[2] == []


def test_check_star_note_calla_donde_NEA_o_la_prosa_ya_contestaron(toy_vault):
    """#396 — las cuatro guardas que apagan un falso positivo sobre una ficha correcta: el `P_rot`
    que NEA sí trae, el indicador cuya clave normalizada queda vacía, el que YA es una nota (por eso
    se compara contra `names`, no sólo contra `concepts/`), y el planeta sin letra, que no se puede
    ni nombrar en la prosa."""
    idx = lint.alias_index_cache()
    fm = {"P_rot_days": 34.0, "activity_indicators_expected": ["S-index"], "planets": []}
    def _prot(f_, texto=""):
        return [m for _s, m in lint.check_star_note("s", f_, texto, ["star"], {"s-index"}, idx)[0]
                if "P_rot" in m]
    assert _prot(fm) == [], "con `P_rot_days` de NEA no hay hueco"
    assert len(_prot({**fm, "P_rot_days": None})) == 1
    assert _prot({**fm, "P_rot_days": None}, "El P_rot es de 34 días [[2020X]].") == [], \
        "documentado en la prosa con su cita: ya no es hueco"

    # el indicador que tiene nota (por stem) no es hallazgo; el que no la tiene, sí
    fm_ind = {**fm, "activity_indicators_expected": ["S-index"]}
    _i, dest = lint.check_star_note("s", fm_ind, "", ["star"], {"s-index"}, idx)
    assert dest == [], "el indicador que YA es una nota no tiene destino faltante"
    _i, dest = lint.check_star_note("s", fm_ind, "", ["star"], set(), idx)
    assert len(dest) == 1 and "S-index" in dest[0][1]
    _i, dest = lint.check_star_note("s", {**fm, "activity_indicators_expected": ["", "  "]},
                                    "", ["star"], set(), idx)  # claves vacías
    assert dest == [], "un indicador cuya clave queda vacía no se puede buscar"

    # el planeta SIN letra no se puede nombrar en la prosa: no se le exige que esté
    def _pl(planets):
        inc = lint.check_star_note("s", {**fm, "planets": planets}, "", ["star"],
                                   {"s-index"}, idx)[0]
        return [m for _s, m in inc if "P_rot" not in m and "indicators" not in m]
    assert _pl([{"letter": "  "}]) == [], "un planeta sin letra no se puede nombrar en la prosa"
    assert len(_pl([{"letter": "b"}])) == 1, "el planeta con letra sí se exige discutido"


def _nota_huecos(alcance: str, stem="ficha"):
    """Ficha con `## Huecos` de un bullet y el blockquote de alcance que el test quiera."""
    return (f"# {stem}\n\n## Huecos\n\n{alcance}\n- falta medir el P_rot con TESS\n")


def test_check_gaps_scope_recorre_la_escalera_de_estados(toy_vault):
    """#396/#342/D-34 — un hueco es una afirmación NEGATIVA y no lleva `[[bibcode]]`, así que no la
    mira ninguna capa: `verify-citations` va claim↔su fuente y `find-contradictions` claim↔claim, y
    las dos parten de una cita. El alcance vuelve *acotada verdadera* una universal falsa.

    Los cuatro peldaños que ningún test separaba —`sin_slugs`, `sin_n`, `slug_fantasma` y la nota
    que no es ficha ni concepto— piden acciones distintas, y colapsarlos manda a arreglar otra cosa."""
    ruta = cfg.STARS / "ficha.md"
    otra = cfg.PAPERS / "2020X.md"
    n = [0]
    assert lint.check_gaps_scope("2020X", otra, _nota_huecos(""), n) == ([], []), \
        "un paper no declara alcance de huecos"

    hue, _w = lint.check_gaps_scope("ficha", ruta, _nota_huecos(""), n)
    assert len(hue) == 1 and "sin `> Alcance" in hue[0][1]

    hue, _w = lint.check_gaps_scope(
        "ficha", ruta, _nota_huecos("> Alcance 2026-01-01 · 5 papers"), n)
    assert len(hue) == 1 and "no nombra ningún slug" in hue[0][1]

    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2001A.txt").write_text("x", encoding="utf-8")
    hue, _w = lint.check_gaps_scope(
        "ficha", ruta, _nota_huecos("> Alcance 2026-01-01 · temas: [ica]"), n)
    assert len(hue) == 1 and "no declara" in hue[0][1] and "N papers" in hue[0][1]

    hue, _w = lint.check_gaps_scope(
        "ficha", ruta, _nota_huecos("> Alcance 2026-01-01 · temas: [fantasma] · 5 papers"), n)
    assert len(hue) == 1 and "sin fulltext en disco" in hue[0][1]

    hue, _w = lint.check_gaps_scope(
        "ficha", ruta, _nota_huecos("> Alcance 2026-01-01 · temas: [ica] · 1 papers"), n)
    assert hue == [], "alcance completo y al día: silencio"


@pytest.mark.parametrize("alcance", [
    "> Alcance 2026-01-01 · 5 papers",                                    # sin_slugs
    "> Alcance 2026-01-01 · temas: [ica]",                                # sin_n
    "> Alcance 2026-01-01 · temas: [fantasma] · 5 papers",                # slug_fantasma
    "> Alcance 2026-01-01 · temas: [ica(5)] · 5 papers",                  # parcial_imposible
    "> Alcance 2026-01-01 · temas: [ica] · 1 papers · [[2020X]]",         # wikilink
])
def test_679_el_alcance_de_hipotesis_y_de_huecos_dice_lo_mismo(toy_vault, alcance):
    """#679 (B4) — los cuatro estados de `scope_state` cuya salida es la misma en los dos consumidores,
    y el wikilink, se escriben UNA vez: sólo cambia de qué alcance se habla. `sin_declarar` y
    `quedo_corto` conservan texto propio (receta y conteo de bullets distintos)."""
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2001A.txt").write_text("x", encoding="utf-8")
    hip, _w_h, _v, _s = lint.check_hypothesis_note(
        "h", cfg.CONCEPTS / "hypotheses" / "h.md", {}, f"# h\n\n{alcance}\n\nX.\n", None)
    hue, _w_g = lint.check_gaps_scope("ficha", cfg.STARS / "ficha.md", _nota_huecos(alcance), [0])
    de_hip = [m.replace("del veredicto", "·") for _s, m in hip + _w_h]
    de_hue = [m.replace("de `## Huecos`", "·") for _s, m in hue + _w_g]
    assert len(de_hip) == 1 and de_hip == de_hue, (de_hip, de_hue)


def test_check_paper_salvedades_separa_la_chequeada_de_la_que_es_juicio(toy_vault):
    """#396/#213/#234 — las cinco guardas del bloque. Una salvedad sobre el ARTEFACTO no lleva
    `[[bibcode]]`, así que `verify-citations` la deja afuera POR CONSTRUCCIÓN: o es decidible y la
    chequea un script, o se publica marcada NO VERIFICADAS. Publicarla al mismo nivel visual que una
    fila chequeada es lo que dejó leer un defecto inventado como un hecho medido."""
    pap, otra = cfg.PAPERS / "2020X.md", cfg.STARS / "s.md"
    assert lint.check_paper_salvedades("s", otra, "**Salvedades:** x") == ([], []), \
        "sólo las notas de paper"
    assert lint.check_paper_salvedades("2020X", pap, "sin salvedades acá") == ([], []), \
        "sin el bloque no hay nada que mirar"

    _d, sin = lint.check_paper_salvedades("2020X", pap, "**Salvedades:**\n- el .txt perdió √\n")
    assert len(sin) == 1 and "sin la marca de #213" in sin[0][1]
    _d, sin = lint.check_paper_salvedades(
        "2020X", pap, "**Salvedades:**\n- x\n\n## Vista — b\n\n"
                      "**Salvedades (⚠ NO VERIFICADAS — juicio del extractor):**\n- x\n")
    assert len(sin) == 1, "#641 — la marca de OTRA vista no tapa el bloque pelado de ésta"
    _d, sin = lint.check_paper_salvedades(
        "2020X", pap, "**Salvedades:** verificadas contra el archivo\n- ok\n")
    assert sin == [], "con la marca de chequeadas, no falta nada"
    _d, sin = lint.check_paper_salvedades(
        "2020X", pap, "**Salvedades:** ⚠ NO VERIFICADAS — juicio del extractor\n- x\n")
    assert sin == []

    # la salvedad DECIDIBLE en prosa se propone estructurada…
    juicio = cfg.SALVEDAD_MARCAS[1] + "\n"       # #697: el bloque es el de `lb.in_caveats`
    dec, _s = lint.check_paper_salvedades(
        "2020X", pap, juicio + "- el .txt perdió el símbolo √ en la ecuación 3\n")
    assert len(dec) == 1 and "podría decidir" in dec[0][1]
    # …y las dos guardas que la acotan, que ningún test distinguía:
    #   (a) el bloque de juicio TERMINA en el próximo `## ` — lo de después es otra sección
    dec, _s = lint.check_paper_salvedades(
        "2020X", pap, juicio + "\n## Vista — x\n\n- el .txt perdió el símbolo √ en la ecuación 3\n")
    assert dec == [], "pasado el próximo encabezado ya no es una salvedad"
    #   (b) sólo la línea que es BULLET: la prosa suelta del bloque no es una salvedad enumerada
    dec, _s = lint.check_paper_salvedades(
        "2020X", pap, juicio + "el .txt perdió el símbolo √ en la ecuación 3\n")
    assert dec == [], "sin viñeta no es una salvedad de la lista"


def test_check_log_quotes_no_evalua_lo_que_no_tiene_txt(toy_vault):
    """#396/#220/#391 — la bitácora es el único lugar de `vault/wiki/` que ninguna capa audita, y
    medido, una entrada publicó como cita textual CON PÁGINA una frase que invierte lo que dice el
    paper. La guarda que sobrevivía es la de #205 aplicada acá: sin `.txt` chequeable la cita **no
    es evaluable**, y eso NO es un hallazgo — el silencio del corpus no acusa a nadie."""
    cita = "esta frase larga no aparece en ningún archivo del corpus, y se afirma igual"
    cuerpo = f'## 2026-03-01 — ingest: x\n\n- El paper dice «{cita}» [[2020X]].\n'
    # `sources_for` devuelve `({bibcode: [textos]}, [opacas])` — el mismo contrato que la closure
    # real de `collect`, para que el doble no esconda el bug en la diferencia (regla de método 2)
    def _fuente(*textos):
        return lambda _b: ({"2020X": list(textos)}, [])

    assert lint.check_log_quotes("otra", cuerpo, _fuente("texto cualquiera")) == [], \
        "sólo se mira `log.md`: en una nota la cita la cubren el fan-out y las anclas"
    assert lint.check_log_quotes("log", cuerpo, lambda _b: ({}, [])) == [], \
        "sin `.txt` chequeable la cita NO es evaluable, y eso no es un hallazgo (#205)"
    hall = lint.check_log_quotes("log", cuerpo, _fuente("texto cualquiera"))
    assert len(hall) == 1 and "no afirma citas textuales" in hall[0][1], hall
    assert lint.check_log_quotes("log", cuerpo, _fuente(f"bla bla {cita} bla")) == [], \
        "si el `.txt` la trae, la cita es verdadera"
    # y la MENCIÓN en blockquote está exenta por estructura, no por olfatear el string (#387)
    en_quote = f'## 2026-03-01 — x\n\n> El paper dice «{cita}» [[2020X]].\n'
    assert lint.check_log_quotes("log", en_quote, _fuente("texto cualquiera")) == []


# ── #396 · citas, disputas, cabecera de estado, destino y radios ─────────────────────────────────

def test_check_note_quotes_rutea_cada_veredicto_a_SU_categoria(toy_vault, monkeypatch):
    """#396/#324 — `quote_verdict` decide UNA vez (y por eso vive en `lib_quotes`); lo que este
    chequeo hace es **rutear** su veredicto a la categoría que corresponde, y cada una pide una
    acción distinta: el índice degradado no se toca, la extracción que discrepa manda al PDF, y sólo
    la evidencia POSITIVA de alteración bloquea. Colapsarlas manda a hacer el trabajo equivocado.

    El doble devuelve `(veredicto, detalle)`, el contrato real de `quote_verdict`, con las claves
    que cada rama consume — no una tupla a ojo (regla de método 2).

    ⛔ El `if not _citas: continue` se SACÓ: el `for` de abajo no itera igual (red 8)."""
    ruta = cfg.CONCEPTS / "methods" / "m.md"
    cita = "esta frase larga y distintiva se afirma como textual en la prosa de la nota"
    texto = f'# m\n\nEl paper dice «{cita}» [[2020X]].\n'
    fuentes = lambda _b: ({"2020X": ["texto cualquiera"]}, [])   # noqa: E731

    def _con(ver, det=None):
        monkeypatch.setattr(cfg, "quote_verdict", lambda *_a, **_k: (ver, det or {}))
        return lint.check_note_quotes("m", ruta, {}, texto, fuentes, [0])

    inv, nov, opa, deg, dis, rev, hue = _con("en_su_txt")
    assert (inv, nov, opa, deg, dis, rev, hue) == ([],) * 7, "en su `.txt`: no hay nada que decir"

    *_x, deg, _d, _r, _h = _con("txt_degradado", {"en_extraccion": ["2020X"]})
    assert len(deg) == 1 and "defecto es del índice" in deg[0][1]

    *_x, dis, _r, _h = _con("txt_acusa", {"bib": "2020X", "cola_txt": "aaa", "cola_cita": "bbb"})
    assert len(dis) == 1 and lint.VERIFICAR_PDF_MARK in dis[0][1]

    *_x, deg, _d, _r, _h = _con("txt_parte")
    assert len(deg) == 1 and "el `.txt` la parte" in deg[0][1]

    inv, *_x = _con("alterada", {"otro_bib": ["2019Y"]})
    assert len(inv) == 1 and "fuente equivocada" in inv[0][1]
    inv, *_x = _con("alterada", {"otro_bib": []})
    assert len(inv) == 1 and "se completó al copiar" in inv[0][1]

    _i, nov, *_x = _con("no_verbatim")
    assert len(nov) == 1 and "confirmala en el PDF" in nov[0][1]

    # ⛔ `en_su_txt` CORTA: una fuente opaca en el mismo bloque no convierte en hallazgo una cita
    # que su propio `.txt` ya confirmó
    monkeypatch.setattr(cfg, "quote_verdict", lambda *_a, **_k: ("en_su_txt", {}))
    assert lint.check_note_quotes(
        "m", ruta, {}, texto,
        lambda _b: ({"2020X": ["x"]}, [("2019Y", "sin `.txt` en disco")]), [0]) \
        == ([],) * 7

    # y la fuente OPACA: no se puede chequear, que no es lo mismo que estar mal
    monkeypatch.setattr(cfg, "quote_verdict", lambda *_a, **_k: ("no_evaluable", {}))
    _i, _n, opa, *_x = lint.check_note_quotes(
        "m", ruta, {}, texto, lambda _b: ({}, [("2020X", "sin `.txt` en disco")]), [0])
    assert len(opa) == 1 and "no se puede chequear" in opa[0][1]

    # #394 — en una nota de PAPER el bibcode es la NOTA, no un link: se SUMA a los candidatos.
    # Sin eso, una transcripción de su propia `## Vista` se juzgaba contra el `.txt` del vecino.
    vistos = []
    monkeypatch.setattr(cfg, "quote_verdict",
                        lambda _c, _bc, nb, *_a, **_k: (vistos.append(sorted(nb)), ("en_su_txt", {}))[1])
    # ⛔ el bibcode PROPIO tiene que ser uno que el bloque NO linkea, o el test pasaría por el link
    pap = cfg.PAPERS / "2019Own.md"
    lint.check_note_quotes("2019Own", pap, {"bibcode": "2019Own"}, texto, fuentes, [0])
    assert vistos == [["2019Own", "2020X"]], vistos
    # ⛔ y SUMA, nunca reemplaza ni ensucia: una nota que no es de paper no tiene bibcode propio y
    # el conjunto sigue siendo sólo el de los links (un `None` adentro reventaría al ordenarlo)
    vistos.clear()
    lint.check_note_quotes("m", ruta, {}, texto, fuentes, [0])
    assert vistos == [["2020X"]], vistos

    # un bloque SIN comillas no llega ni a preguntar
    vistos.clear()
    lint.check_note_quotes("m", ruta, {}, "# m\n\nprosa sin comillas [[2020X]].\n", fuentes, [0])
    assert vistos == [], "sin cita no hay veredicto que pedir"

    # la población efectiva se cuenta donde el chequeo OCURRE (#275): un `(0)` sobre población
    # cero se leía como «miré y está limpio»
    n = [0]
    _con2 = monkeypatch.setattr(cfg, "quote_verdict", lambda *_a, **_k: ("en_su_txt", {}))
    lint.check_note_quotes("m", ruta, {}, texto, fuentes, n)
    assert n[0] == 1, "la cita con fuente chequeable SUMA a la población"
    lint.check_note_quotes("m", ruta, {}, texto, lambda _b: ({}, []), n)
    assert n[0] == 1, "la que no tiene fuente NO suma: nadie la evaluó"


def test_check_note_disputes_cubre_forma_ref_y_las_citas_del_frontmatter(toy_vault):
    """#396/#71/INV-12 — un desacuerdo se taguea, no se sobreescribe, y cada posición dice QUIÉN la
    sostiene: eso es lo que distingue «hay autoridad y dice X» de «la bóveda no sabe». Las cuatro
    guardas que sobrevivían son las de FORMA, y cada una deja la disputa muda de otra manera.
    @inv INV-12"""
    def _d(disputes):
        return lint.check_note_disputes("n", {"disputes": disputes})

    ok = [{"field": "P_rot", "posiciones": [{"ref": "2020X", "value": 34},
                                            {"source": "ground_truth", "value": 35}]}]
    bad, refs = _d(ok)
    assert bad == [] and refs == [("n", "P_rot", "2020X")]

    assert any("al menos dos" in m for _s, m in
               _d([{"field": "P_rot", "posiciones": [{"ref": "2020X", "value": 1}]}])[0])
    assert any("no es un mapa" in m for _s, m in
               _d([{"field": "P_rot", "posiciones": ["x", {"ref": "2020X"}]}])[0])
    assert any("fuera del vocabulario" in m for _s, m in
               _d([{"field": "P_rot", "posiciones": [{"source": "inventado", "value": 1},
                                                     {"ref": "2020X", "value": 2}]}])[0])
    assert any("`ref` Y `source`" in m for _s, m in
               _d([{"field": "P_rot", "posiciones": [{"ref": "2020X", "source": "ground_truth"},
                                                     {"ref": "2019Y"}]}])[0])
    assert any("sin `ref` ni `source`" in m for _s, m in
               _d([{"field": "P_rot", "posiciones": [{"value": 1}, {"ref": "2020X"}]}])[0])

    # #633 — las citas van con las del cuerpo (`check_note_quotes`, una sola firma): acá se mira
    # el generador. La del `note` y la del `value` se chequean contra SU fuente.
    def _m(fm, fuentes):
        return list(lint.dispute_quote_misses(fm, fuentes))

    nov = _m(
        {"disputes": [{"field": "P_rot", "note": "«una cita bien larga y distintiva que no está en ningún texto»",
                            "posiciones": [{"ref": "2020X"}, {"ref": "2019Y"}]}]},
        lambda _bs: ({b: ["otra cosa"] for b in _bs}, []))
    assert len(nov) == 1 and nov[0][0] == "`disputes[P_rot].note`" and nov[0][3]

    # sin `.txt` en disco la misma cita no es «no verbatim»: es OPACA, que pide otra cosa
    [(_w, _c, _rs, leg, opa)] = _m(
        {"disputes": [{"field": "P_rot", "note": "«una cita bien larga y distintiva que no "
                            "está en ningún texto»",
                            "posiciones": [{"ref": "2020X"}, {"ref": "2019Y"}]}]},
        lambda _bs: ({}, [(b, "sin `.txt` en disco") for b in _bs]))
    assert leg == {} and len(opa) == 2

    # y el `value` de una posición se chequea contra SU PROPIA `ref`: juntar los refs de la nota
    # fabricaría la atribución cruzada que este framework persigue como modo de falla dominante
    nov = _m(
        {"disputes": [{"field": "P_rot", "posiciones": [
            {"ref": "2020X", "value": "«una cita bien larga y distintiva del valor declarado»"},
            {"ref": "2019Y", "value": 35}]}]},
        lambda _bs: ({b: ["otra cosa"] for b in _bs}, []))
    assert len(nov) == 1 and "posiciones[].value" in nov[0][0] and nov[0][2] == ["2020X"]
    nov = _m(
        {"disputes": [{"field": "P_rot", "posiciones": [{"ref": "2020X", "value": 34},
                                                             {"ref": "2019Y", "value": 35}]}]},
        lambda _bs: ({b: ["otra cosa"] for b in _bs}, []))
    assert nov == [], "un `value` numérico no tiene cita que chequear"


def test_check_state_header_solo_habla_de_la_nota_que_YA_publica_una(toy_vault):
    """#396/D-12/INV-82 — el hallazgo es el DESFASE, no la ausencia. Una nota que nunca tuvo la
    línea es el caso de #69 (cabecera no estampable) y marcarla acá duplicaría el hallazgo en dos
    categorías con severidades distintas, que es cómo una de las dos se deja de mirar. Medido: sin
    ese recorte, un corpus sintético limpio reportaba 4 fichas que nunca pasaron por el estampador.

    ⚠ Las dos cláusulas de `if slug_ent and GENERATOR_LINE in text:` sobreviven a
    `mutar --guardas` y **se quedan**: no cambian el resultado —el `if _quiere and _hay:` de adentro
    ya las subsume— pero evitan una llamada a `mn.estado_line`, que LEE EL REGISTRO del disco por
    nota. Atajo con costo real detrás, no red 8."""
    # el estampador necesita algo que estampar: una búsqueda en el registro
    write_yaml(cfg.REGISTRO / "test_star.yaml",
               {"slug": "test_star", "busquedas": [{"fecha": "2026-03-01", "n_found": 40,
                                                    "n_core": 12, "bibcodes": ["2020X"]}]})
    ruta = cfg.STARS / "test_star.md"
    assert mn.estado_line("test_star", ruta), "sin línea que estampar el test no probaría nada"
    assert lint.check_state_header("test_star", ruta, "sin generator", "test_star") == []
    assert lint.check_state_header("test_star", ruta,
                                   f"{lint.GENERATOR_LINE}\ncuerpo\n", None) == [], \
        "sin slug de entidad no hay contra qué comparar"
    assert lint.check_state_header("test_star", ruta,
                                   f"{lint.GENERATOR_LINE}\ncuerpo sin línea de estado\n",
                                   "test_star") == [], "la ausencia la reporta #69, no esta categoría"
    texto = f"{lint.GENERATOR_LINE}\n{lint.ESTADO_PREFIJO} mentira\n"
    filas = lint.check_state_header("test_star", ruta, texto, "test_star")
    assert len(filas) == 1 and "no es la que el estampador da hoy" in filas[0][1]
    # …y con el registro VACÍO no hay línea que estampar: la nota publica una y no se la contradice
    # con la nada — comparar contra `""` diría siempre «desfasada»
    write_yaml(cfg.REGISTRO / "test_star.yaml", {"slug": "test_star"})
    assert lint.check_state_header("test_star", ruta, texto, "test_star") == [], \
        "sin nada que estampar no hay desfase que declarar"


def test_check_paper_destination_y_radio_sin_link(toy_vault):
    """#396/D-23/INV-94/#235 — dos chequeos chicos con guardas que ningún test distinguía.

    Un paper sin NINGUNO de `stars`/`thesis_links`/`methods` no entra en ningún roll-up: es
    extracción ya pagada vuelta invisible, y la salida es poblar el campo, nunca borrar la nota. Y
    un hub que nombra un radio entre backticks en vez de linkearlo lo deja fuera del grafo — pero
    sólo si ese slug EXISTE como concepto y no es la nota misma.

    ⚠ Declarado: el `concept_slugs` de `if concept_slugs and str(f).startswith(…)` sobrevive — el
    `_slug in concept_slugs` de adentro ya lo subsume. Red 8, código anterior a #396.  @inv INV-94"""
    pap, otra = cfg.PAPERS / "2020X.md", cfg.STARS / "s.md"
    assert lint.check_paper_destination("s", otra, {}, None) == [], "sólo notas de paper"
    assert lint.check_paper_destination("2020X", pap, {}, "fm rota") == [], \
        "con el frontmatter roto no se opina"
    sin = lint.check_paper_destination("2020X", pap, {}, None)
    assert len(sin) == 1 and "sin destino" in sin[0][1], sin
    assert lint.check_paper_destination("2020X", pap, {"stars": ["tau Cet"]}, None) == []

    hub = cfg.CONCEPTS / "methods" / "hub.md"
    cuerpo = "# hub\n\nel radio `gp-kernels` profundiza el kernel.\n"
    assert lint.check_radio_without_link("hub", hub, cuerpo, set()) == [], \
        "sin conceptos declarados no hay radio que reconocer"
    assert lint.check_radio_without_link("hub", cfg.STARS / "s.md", cuerpo,
                                         {"gp-kernels"}) == [], "sólo dentro de `concepts/`"
    filas = lint.check_radio_without_link("hub", hub, cuerpo, {"gp-kernels"})
    assert len(filas) == 1 and "gp-kernels" in filas[0][1]
    assert lint.check_radio_without_link(
        "hub", hub, cuerpo + "\n[[gp-kernels]]\n", {"gp-kernels"}) == [], "linkeado: no es hallazgo"
    assert lint.check_radio_without_link(
        "gp-kernels", hub, "el radio `gp-kernels` …", {"gp-kernels"}) == [], \
        "una nota no se linkea a sí misma"
    assert lint.check_radio_without_link("hub", hub, cuerpo, {"otra-cosa"}) == [], \
        "lo que no es un concepto declarado no es un radio: sería exigir link a la nada"


# ── #396 · los ocho chequeos del sub-bloque de PAPER ─────────────────────────────────────────────

def test_check_paper_retractions_saltea_la_correccion_con_forma_invalida(toy_vault):
    """#396/#52/D-47 — una retractación invalida la fuente y BLOQUEA; una corrección no la invalida
    —el paper sigue citable— pero es la señal que más directamente ENVEJECE un número ya extraído.
    La guarda que sobrevivía: una entrada de `corrections` que no es un mapa se saltea en vez de
    reventar el lint entero con un `.get` sobre un string."""
    assert lint.check_paper_retractions("2020X", {}) == ([], [])
    ret, _c = lint.check_paper_retractions("2020X", {"retracted": True, "retraction": {}})
    assert len(ret) == 1
    _r, cor = lint.check_paper_retractions("2020X", {"corrections": ["no soy un mapa", 3]})
    assert cor == [], "una corrección con forma inválida no se puede leer: se saltea"
    _r, cor = lint.check_paper_retractions(
        "2020X", {"corrections": [{"type": "erratum", "notice_doi": "10.1/x"}]})
    assert len(cor) == 1 and "erratum" in cor[0][1]


def test_check_paper_reading_aids_pide_conclusiones_solo_donde_TIENE_SENTIDO(toy_vault):
    """#396/#124/#277 — las dos guardas que sobrevivían acotan `## Conclusiones` a la población
    donde existe: hace falta el PDF en disco (sin él la nota no pudo leerlas) y que la sección NO
    esté ya escrita. Un documento largo o una vista hecha sólo del abstract quedan excluidos por
    construcción, no por umbral de largo."""
    base = {"vistas": [{"sujeto": "x", "fuente": "pdf"}]}
    cuerpo = f"## Abstract\nx\n{mn.AVISO_LLM_MARCA}\n"
    def _sc(fm, texto=cuerpo, disco=("2020X",)):
        return lint.check_paper_reading_aids("2020X", fm, texto, texto,
                                             {s: "x.pdf" for s in disco})[1]
    assert len(_sc(base)) == 1, "con PDF y sin la sección, se pide"
    assert _sc(base, disco=()) == [], "sin PDF en disco la nota no pudo leer conclusiones"
    assert _sc(base, cuerpo + "\n## Conclusiones\ny\n") == [], "ya está escrita"
    assert _sc({**base, "unidad_cita": "pagina"}) == [], "un documento largo no las tiene (#80)"
    assert _sc({"vistas": [{"sujeto": "x", "fuente": "abstract"}]}) == [], \
        "una vista hecha del abstract tampoco (#207)"
    # y la escotilla declarada exige MOTIVO, como el `--reason` del triage: con motivo baja a
    # «declarado y resuelto», sin motivo sigue siendo deuda
    def _ok(fm):
        return lint.check_paper_reading_aids("2020X", fm, cuerpo, cuerpo, {"2020X": "x.pdf"})[2]
    assert _sc({**base, "sin_conclusiones": "es un libro"}) == []
    assert len(_ok({**base, "sin_conclusiones": "es un libro"})) == 1
    assert len(_sc({**base, "sin_conclusiones": ""})) == 1 and _ok({**base, "sin_conclusiones": ""}) == []


def test_check_paper_citation_unit_y_pdf_source_contra(toy_vault):
    """#396/#80/#383 — las cuatro guardas que sobrevivían, dos por chequeo.

    Una fuente LARGA declara `unidad_cita` y `alcance`; la que se cita por LÍNEA (el default) no
    debe nada, y la que ya declaró su alcance tampoco. Y `pdf_source` de editor con
    `eprint_version` es la contradicción de #383: la nota manda a re-verificar contra el documento
    equivocado — pero un `eprint` CON versión es lo correcto, y un editor SIN versión también."""
    def _u(fm):
        return lint.check_paper_citation_unit("2020X", fm)
    assert _u({}) == ([], [], [])
    assert _u({"unidad_cita": "linea"})[1] == [], "la línea es el default: no debe `alcance`"
    assert len(_u({"unidad_cita": "pagina"})[1]) == 1
    assert _u({"unidad_cita": "pagina", "alcance": "caps. 1-3"})[1] == []
    assert len(_u({"unidad_cita": "inventada"})[0]) == 1, "vocabulario cerrado"

    assert _u({"pdf_source": "eprint", "eprint_version": "v1"})[2] == [], \
        "un preprint CON su versión es exactamente lo correcto"
    assert _u({"pdf_source": "publisher"})[2] == [], "un publicado sin `eprint_version` también"
    assert len(_u({"pdf_source": "publisher", "eprint_version": "v1"})[2]) == 1


def test_check_paper_bibtex_no_inventa_drift_donde_falta_un_lado(toy_vault):
    """#396/#397/#400 — las dos guardas que sobrevivían. Lo que una de las dos fuentes NO DICE no es
    una discrepancia: comparar contra el vacío reportaría drift sobre toda nota incompleta. Y el
    `title` TRUNCADO es su propia categoría —el frontmatter empieza igual y se corta— porque «uno de
    los dos está mal» ahí es no decir nada; el corte no es un `[:N]` fijo (medido: 84, 80 y 71)."""
    bib = ("@ARTICLE{2020X,\n  title = {Un titulo largo y completo del trabajo},\n"
           "  year = {2020},\n  doi = {10.1/ok},\n}")
    base = {"bibtex": bib, "bibtex_source": "ads"}
    def _b(fm):
        return lint.check_paper_bibtex("2020X", fm)
    assert _b({**base, "year": 2020, "doi": "10.1/ok",
               "title": "Un titulo largo y completo del trabajo"})[1] == []
    assert _b(base)[1] == [], "el frontmatter que no declara nada no contradice a nadie"
    # …y al revés: el campo que el frontmatter SÍ trae y la exportación NO tampoco es drift —
    # comparar contra el vacío reportaría discrepancia sobre toda entrada incompleta
    solo_year = "@ARTICLE{2020X,\n  year = {2020},\n}"
    assert _b({"bibtex": solo_year, "bibtex_source": "ads", "doi": "10.1/ok"})[1] == []
    assert _b({**base, "year": 2019})[1], "el año que difiere sí es drift"

    truncado = _b({**base, "title": "Un titulo largo y completo del"})[1]
    assert len(truncado) == 1 and "TRUNCADO" in truncado[0][1]
    # …y el mismo prefijo en OTRO campo no es «truncado»: es drift normal
    otro = _b({**base, "doi": "10.1/"})[1]
    assert len(otro) == 1 and "TRUNCADO" not in otro[0][1]

    assert len(_b({"bibtex": bib})[0]) == 1, "sin `bibtex_source` bloquea (#397)"
    assert _b({})[0] == [], "sin `bibtex` no hay procedencia que pedir"


def test_check_paper_role_no_se_lo_pide_al_que_ya_lo_tiene(toy_vault):
    """#396/#73 — sin `role`, «contrastar dos papers» no está definido: fundacional↔aplicación NO es
    contraste sino instanciación, y tratarlo como desacuerdo FABRICA disputas. La guarda que
    sobrevivía es la obvia y la que más importa que no falle: al que YA declara rol no se le pide."""
    tr, mr = {}, {}
    assert lint.check_paper_role("2020X", {}, tr, mr) == ([], [])
    _b, inc = lint.check_paper_role("2020X", {"methods": ["PCA"]}, tr, mr)
    assert len(inc) == 1 and "sin `role`" in inc[0][1]
    _b, inc = lint.check_paper_role("2020X", {"methods": ["PCA"], "role": ["fundacional"]},
                                    tr, mr)
    assert inc == [], "con rol declarado no se pide"
    bad, _i = lint.check_paper_role("2020X", {"role": ["inventado"]}, tr, mr)
    assert len(bad) == 1 and "no está en el vocabulario" in bad[0][1]
    # y los dos índices que la nota alimenta
    lint.check_paper_role("2020X", {"thesis_links": ["ica"], "methods": ["PCA"],
                                    "role": ["aplicacion"]}, tr, mr)
    assert "ica" in tr and "PCA" in mr


def test_check_paper_pdf_link_solo_pide_cabecera_donde_hay_PDF(toy_vault):
    """#396 — la guarda que sobrevivía: la cabecera DESPLAZADA se reporta sobre la nota que tiene
    PDF. Sin PDF el hallazgo sería otro (la nota que nunca pasó por el estampador), y mezclarlos
    manda a arreglar la cosa equivocada."""
    sin_cab = lambda _t: None                       # noqa: E731
    con_cab = lambda _t: 1                          # noqa: E731
    # el PDF tiene que EXISTIR: `pdf_ok` es verdad de disco, no del frontmatter
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "s" / "2020X.pdf").write_bytes(b"%PDF-1.4\n")
    disco = {"2020X": cfg.PDFS / "s" / "2020X.pdf"}
    fm = {"pdf": "../../raw/pdfs/s/2020X.pdf"}
    _f, pi = lint.check_paper_pdf_link("2020X", fm, "cuerpo", disco, sin_cab)
    assert any("cabecera" in m for _s, m in pi), pi
    _f, pi = lint.check_paper_pdf_link("2020X", fm, "cuerpo", disco, con_cab)
    assert not any("DESPLAZADA" in m for _s, m in pi), pi
    _f, pi = lint.check_paper_pdf_link("2020X", {}, "cuerpo", {}, sin_cab)
    assert not any("cabecera" in m for _s, m in pi), \
        "sin PDF no se pide cabecera de ninguna de las dos formas: el hallazgo es otro"


# ── #396 · la cobertura del paper y las doce categorías de `vistas[]` ────────────────────────────

def test_check_paper_coverage_separa_las_DOS_situaciones_opuestas(toy_vault):
    """#396/#90/#268/INV-112 — «bajado y nadie lo leyó» y «nunca se pudo bajar» salían con el MISMO
    mensaje y piden cosas opuestas: una es trabajo del agente, la otra es la cola del usuario. Las
    cuatro guardas que sobrevivían son las que hacen esa partición, más la escotilla `no_vista`, que
    hasta #268 decidía sobre UNA sola categoría mientras las otras contaban la nota como deuda.

    ⛔ **Pregunta abierta del issue.** Adentro había un `if str(sujeto) in no_vista: continue`
    INALCANZABLE —la rama entera cuelga de `… and not no_vista`, así que al entrar el mapa está
    vacío—. Se SACÓ sin cambiar comportamiento (red 8: el código afirmaba dos reglas a la vez), y
    este test fija la VIGENTE. Lo que queda decidido por nadie es cuál de las dos corresponde: la de
    afuera saltea la nota ENTERA si cualquier sujeto está declarado; la de adentro saltearía sólo
    ESE sujeto y seguiría contando los demás, que es lo que `CLAUDE.md` describe cuando dice que el
    motivo es «por sujeto»."""
    def _c(fm, ft=(), pdf=()):
        return lint.check_paper_coverage("2020X", fm, {s: "x" for s in pdf},
                                         {s: "x" for s in ft}, {}, [])
    assert _c({"methods": ["PCA"]})[0] == [], "con `methods` ya se extrajo"
    assert _c({"no_vista": [{"sujeto": "x", "motivo": "es una tabla VizieR"}]})[0] == [], \
        "la escotilla declarada silencia las cuatro redes (#268)"

    # las tres puertas del «sin extraer»: `.txt`, PDF o `pending_source` declarado
    for kw in ({"ft": ("2020X",)}, {"pdf": ("2020X",)}):
        inc, *_x = _c({}, **kw)
        assert len(inc) == 1 and "sin extraer" in inc[0][1], (kw, inc)
    inc, *_x = _c({"pending_source": "paywall"})
    assert len(inc) == 1 and "sin extraer" in inc[0][1]
    inc, *_x = _c({})
    assert len(inc) == 1 and "sin extraer" not in inc[0][1], \
        "sin artefacto ni `pending` el hallazgo es el OPUESTO: nunca se pudo conseguir"

    # el paper sin extraer anota SU SUJETO por clave normalizada (#348), y el que declaró
    # `no_vista` no anota nada: no es deuda de extracción (#268)
    idx: dict = {}
    lint.check_paper_coverage("2020X", {"thesis_links": ["PCA"]}, {}, {"2020X": "x"},
                              idx, [])
    assert idx == {cfg.method_key("PCA"): {"2020X"}}, idx
    idx2: dict = {}
    lint.check_paper_coverage("2020X", {"thesis_links": ["PCA"],
                                        "no_vista": [{"sujeto": "PCA", "motivo": "tabla"}]},
                              {}, {"2020X": "x"}, idx2, [])
    assert idx2 == {}, "el sujeto con `no_vista` declarado no es deuda de extracción (#268)"

    # y `no_vista` vuelve para el bloque de vistas, que es el dueño del campo
    _i, nv, err = _c({"no_vista": [{"sujeto": "x", "motivo": "m"}]})
    assert nv == {"x": "m"} and err is None
    _i, nv, err = _c({"no_vista": "no soy una lista"})
    assert nv == {} and err is not None, "la forma inválida VIAJA, no se traga acá"


def test_check_paper_views_no_pide_lo_que_no_se_puede_evaluar(toy_vault):
    """#396/#188/#360/INV-146 — `stars`/`thesis_links`/`methods` son RECLAMOS y `vistas[]` son
    LECTURAS; sin esa distinción el silencio de la nota sobre un eje es indistinguible de «se miró y
    no hay nada». Las guardas que sobrevivían son todas del mismo tipo: no pedirle a una vista lo
    que sobre ella NO SE PUEDE decidir.

    · sin lente declarada o sin fecha no hay ejes contra qué comparar;
    · con el tema sin `ejes:` la lente es la GLOBAL, o sea el conjunto equivocado: **no evaluable**,
      que es distinto de un cero limpio (D-43);
    · el sujeto con `no_vista` declarado no es un reclamo sin vista: es una escotilla firmada;
    · y una vista sin sujeto no se puede buscar en el cuerpo.

    ⛔ Tres guardas se SACARON por no decidir nada (red 8): `_tm is not None`
    (`theme_inherited_axes(None)` devuelve `None`), `not _suj` y el `vistas or` de `if vistas or fm.get("vistas") is not None` (con `vistas` no
    vacío el campo tampoco es `None`). La que NO se sacó es `not _lente`, porque sí decide: con
    lente vacía y fecha puesta, sin ella el bloque llegaría a reportar «no evaluable» sobre una
    vista que no declara ningún eje. Está probada abajo."""
    def _v(fm, text="", nv=None, ti=None, tps=None):
        return lint.check_paper_views("2020X", fm, text, nv or {}, None, ti or {}, tps or {})

    assert _v({}) == ([],) * 14, "una nota sin `vistas[]` ni reclamos no dispara nada"

    # (a) ejes: sin lente o sin fecha no se compara; con el tema sin `ejes:` es NO EVALUABLE
    sin_fecha = {"vistas": [{"sujeto": "ica", "tipo": "theme", "lente": ["rv"]}],
                 "thesis_links": ["ica"]}
    assert _v(sin_fecha)[6] == [], "sin fecha la lectura no ocurrió: no hay ejes que exigir"
    con_lente = {"vistas": [{"sujeto": "ica", "tipo": "theme", "lente": ["rv"],
                             "fecha": "2026-03-01"}], "thesis_links": ["ica"]}
    faltan = _v(con_lente)[6]
    assert len(faltan) == 1 and "no contesta `rv`" in faltan[0][1], faltan
    # el eje se contesta en el CUERPO, en el bloque `**Ejes:**` de su `## Vista` (#270)
    cuerpo = "## Vista — ica\n\n**Ejes:**\n\n- **rv:** lo que el paper dice del eje\n"
    assert _v(con_lente, cuerpo)[6] == [], "el eje contestado no es hueco"
    # …y con el tema SIN `ejes:` la lente es la GLOBAL: no evaluable, que no es un cero limpio
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "abs:x", "facet": "ica"}})
    _tm = cfg.load_themes()["ica"]
    no_eval = _v(con_lente, tps={"ica": _tm})[6]
    assert len(no_eval) == 1 and "no evaluable" in no_eval[0][1], no_eval

    # (b) el reclamo con `no_vista` declarado sale por su propia categoría, no como deuda
    reclamo = {"thesis_links": ["ica"],
               "vistas": [{"sujeto": "ica", "tipo": "theme"}]}   # sin `fecha`: reclamada, sin leer
    r = _v(reclamo, nv={"ica": "es una tabla VizieR"})
    assert r[8] and "VizieR" in r[8][0][1], r[8]
    assert not any("ica" in m for _s, m in r[7]), "declarado ≠ pendiente"

    # (d) la forma inválida de `vistas[]` cae en `fm_broken`, que es el bloqueante del campo
    assert _v({"vistas": "no soy una lista"})[0], "un escalar en `vistas[]` bloquea"

    # (e) la vista con lente VACÍA tampoco se compara: no hay ejes declarados que exigir. ⛔ Y la
    # guarda decide de verdad — con el tema en el índice y SIN `ejes:`, sin ella el bloque
    # reportaría «no evaluable» sobre una vista que no declara ningún eje
    sin_lente = {"vistas": [{"sujeto": "ica", "tipo": "theme", "fecha": "2026-03-01",
                             "lente": []}], "thesis_links": ["ica"]}
    assert _v(sin_lente)[6] == [], "sin lente declarada no hay contra qué comparar"
    assert _v(sin_lente, tps={"ica": _tm})[6] == [], \
        "…ni siquiera con el tema en el índice: sin lente no hay nada que evaluar"

    # (f) el sujeto declarado `no_vista` cuya vista SÍ tiene fecha se leyó: no es una escotilla
    leida = {"thesis_links": ["ica"],
             "vistas": [{"sujeto": "ica", "tipo": "theme", "fecha": "2026-03-01"}]}
    assert _v(leida, nv={"ica": "tabla VizieR"})[8] == [], \
        "con fecha la lectura ocurrió: la escotilla ya no aplica"

    # (g) la vista FECHADA sin fuente en disco es su propia categoría — y con la fuente, calla
    assert _v(leida)[4], "vista fechada y sin PDF ni `.txt`: nadie puede re-contrastarla"
    (cfg.PDFS / "s").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "s" / "2020X.pdf").write_bytes(b"%PDF-1.4\n")
    assert _v(leida)[4] == [], "con el PDF en disco la vista se puede contrastar"

    # (h) `vistas: []` o sin la clave: el reclamo se sigue pidiendo (#669)
    assert _v({"thesis_links": ["ica"], "vistas": []})[7], \
        "declarar la lista vacía no borra el reclamo"
    assert _v({"thesis_links": ["ica"]})[7], "sin la clave tampoco (#669)"


# ── #396 · los cinco chequeos chicos que quedaban en el barrido ──────────────────────────────────

def test_check_impl_leaks_no_mira_lo_que_escribe_la_MAQUINA(toy_vault):
    """#396/regla #0/#214 — la fuga de implementación es WARN de alta señal, y el recorte que la
    mantiene así: no se miran las `SECCIONES_ESTAMPADAS`, porque un detector que mide lo que la
    máquina misma escribe siempre da el resultado que su propia existencia produce. ⛔ La exención
    NO alcanza a `## Vista — <sujeto>`: eso lo escribe el extractor, así que ahí la fuga es real."""
    import re as _re
    pat = [(_re.compile(r"(?i)pipeline"), "habla del pipeline de otro repo")]
    assert lint.check_impl_leaks("n", "prosa limpia\n", 0, pat, False) == [], \
        "con el scan apagado no se opina"
    filas = lint.check_impl_leaks("n", "esto va al pipeline del repo X\n", 0, pat, True)
    assert len(filas) == 1 and "L1" in filas[0][1]
    estampada = f"{next(iter(lint.SECCIONES_ESTAMPADAS))}\nesto va al pipeline\n"
    assert lint.check_impl_leaks("n", estampada, 0, pat, True) == [], \
        "lo que escribe la máquina no cuenta como fuga (#214)"
    vista = "## Vista — tau Cet\nesto va al pipeline\n"
    assert lint.check_impl_leaks("n", vista, 0, pat, True), \
        "en una `## Vista` sí: la escribe el extractor, no la máquina"


def test_check_headerless_pide_cabecera_a_fichas_conceptos_y_papers(toy_vault):
    """#396 — los estampadores de cabecera se enganchan de la línea `_Generado con Almagesto v…_`,
    así que sin ella ninguno pudo actuar. La guarda acota la población a la que `--restamp-headers`
    barre: `stars/`, `concepts/` y —#631, 353 sin cabecera en una bóveda real— `papers/`; no el `log`."""
    assert len(lint.check_headerless("2020X", str(cfg.PAPERS / "2020X.md"),
                                     f"sin línea {mn.AVISO_LLM_MARCA}", True)) == 1, \
        "la nota de paper también lleva cabecera (#247, #631)"
    assert lint.check_headerless("log", str(cfg.WIKI / "log.md"), "sin línea", False) == []
    filas = lint.check_headerless("test_star", str(cfg.STARS / "test_star.md"), "sin línea",
                                  False)
    assert len(filas) == 1 and "--restamp-headers" in filas[0][1]
    assert lint.check_headerless("test_star", str(cfg.STARS / "test_star.md"),
                                 f"{cfg.AVISO_DATO_AJENO}\n{lint.GENERATOR_LINE}\n", False) == []


def test_709_headerless_pide_el_aviso_de_dato_ajeno_tambien_en_queries(toy_vault):
    """#709 — sin el aviso, el lector de «según X» no sabe que hay que abrir el original."""
    for f in (cfg.STARS / "s.md", cfg.CONCEPTS / "methods" / "m.md", cfg.QUERIES / "q.md"):
        filas = lint.check_headerless(f.stem, str(f), f"{lint.GENERATOR_LINE}1._\n", False)
        assert len(filas) == 1 and "dato de otro trabajo" in filas[0][1], f
        assert lint.check_headerless(f.stem, str(f), f"{cfg.AVISO_DATO_AJENO}\n>\n"
                                     f"{lint.GENERATOR_LINE}1._\n", False) == [], f


def test_710_el_dueño_que_leyo_el_juez_pide_que_el_bloque_lo_nombre():
    """#710 — sin marca de la extracción ni literal compartido: alcanza con que el juez haya leído el
    dueño en la fuente. Se cierra nombrándolo, diciendo «segunda mano» o con la firma; `propio`, la
    celda vacía y el par que no está `soportada` no son hallazgo."""
    nota, bib = str(cfg.STARS / "gj_1.md"), "2013Bon"
    fms = {bib: {"first_author": "Bonfils, X."}, "2007Lee": {"first_author": "van Leeuwen, F."}}

    def corre(prosa, duenio="van Leeuwen (2007)", verd="soportada", firma=None):
        texto = f"# GJ 1\n\n{prosa}\n"
        filas = [lb.Row("1", "c", p.bibcode, verd, p.anchor, "x", second_hand=duenio)
                 for p in lb.pairs_of(texto) if p.bibcode == bib]
        assert filas
        return lint.check_second_hand_lifted({nota: texto}, {}, fms, {"gj_1": firma or {}}, {Path(nota): filas})

    pelada = f"El movimiento propio es alto [[{bib}]]."
    hall, pares, _r, _h = corre(pelada)
    assert pares == 1 and len(hall) == 1 and "van Leeuwen (2007)" in hall[0][1]
    for prosa in (f"Según van Leeuwen, el movimiento propio es alto [[{bib}]].",
                  f"El movimiento propio es alto [[{bib}]], de [[2007Lee]].",
                  f"El movimiento propio es alto (segunda mano) [[{bib}]]."):
        assert corre(prosa)[0] == [], prosa
    # sólo cuenta el dueño, no el «qué» («FAP» está en el bloque y no nombra a nadie); de varios, el que falta
    assert corre(f"El FAP es alto [[{bib}]].", "Zechmeister et al. (2009): FAP")[0]
    hall = corre(f"Según van Leeuwen [[{bib}]].", "van Leeuwen (2007): paralaje; Turon (1993): pm")[0]
    assert "(Turon (1993))" in hall[0][1] and "Leeuwen" not in hall[0][1]
    assert corre(pelada, "propio")[0] == corre(pelada, "")[0] == corre(pelada, verd="no-soportada")[0] == []
    firma = {"segunda_mano_revisada": [{"ref": bib, "que": "van Leeuwen (2007)",
                                        "motivo": "el juez leyó mal: la tabla es de Bonfils"}]}
    hall, _p, rev, huer = corre(pelada, firma=firma)
    assert hall == huer == [] and len(rev) == 1
    assert len(corre(pelada, "propio", firma=firma)[3]) == 1


def test_709_segunda_mano_mira_las_queries(toy_vault):
    """#709 — una query archivada levanta valores ajenos igual que una ficha."""
    sm, fms = {"2020X": [("P_rot", "34.5", "Baliunas 1995")]}, {"2020X": {"bibcode": "2020X"}}
    q = {str(cfg.QUERIES / "q.md"): "El período de rotación es de 34.5 días [[2020X]].\n"}
    hall, pares, _r, _h = lint.check_second_hand_lifted(q, sm, fms, {})
    assert pares == 1 and len(hall) == 1


def test_check_headerless_distingue_paper_con_y_sin_aviso_de_capa_llm(toy_vault):
    """AUD-727 — the tier-0 pair: with the generator line in place, the ONLY thing that decides is
    the LLM-layer notice in the body. Neutralizing that clause (every paper reported) survived the
    whole tier 0; only the populated vault caught it. And the notice in the FRONTMATTER does not
    count (AUD-135): the stamper reads the same place.
    @inv INV-18"""
    paper = str(cfg.PAPERS / "2020X.md")
    con = f"---\ntags: [paper]\n---\n# 2020X\n\n> ⚠ **{mn.AVISO_LLM_MARCA}:** x\n>\n{cfg.AVISO_DATO_AJENO}\n>\n" \
          f"{lint.GENERATOR_LINE}1.0._\n"
    sin = f"---\ntags: [paper]\n# {mn.AVISO_LLM_MARCA} en un comentario\n---\n# 2020X\n\n{cfg.AVISO_DATO_AJENO}\n>\n" \
          f"{lint.GENERATOR_LINE}1.0._\n"
    assert lint.check_headerless("2020X", paper, con, True) == []
    filas = lint.check_headerless("2020X", paper, sin, True)
    assert len(filas) == 1 and "capa LLM" in filas[0][1] and "Generado" not in filas[0][1]


def test_check_inferences_without_premises_exige_al_menos_un_bibcode(toy_vault):
    """#396/D-42/INV-86 — una `inferencia` es una afirmación que la bóveda sostiene y que NINGUNA
    fuente dice: sale de combinar dos o más que sí. Se escribe NOMBRANDO sus premisas, para que el
    consumidor la pese distinto; sin al menos un `[[bibcode]]` es una afirmación sin respaldo.
    @inv INV-86"""
    assert lint.check_inferences_without_premises("n", "---\nfm: 1\n---\nprosa.\n") == []
    assert lint.check_inferences_without_premises(
        "n", "---\nfm: 1\n---\nX (inferencia de [[2020A]], [[2019B]]).\n") == []
    filas = lint.check_inferences_without_premises("n", "---\nfm: 1\n---\nX (inferencia).\n")
    assert len(filas) == 1 and "sin premisas" in filas[0][1]


# ── #396 · los tres últimos chequeos del barrido ─────────────────────────────────────────────────

def test_check_schema_completeness_solo_pide_lo_que_el_TIPO_declara(toy_vault):
    """#396/INV-63 — PRESENCIA, no valor: el campo ausente y el campo vacío NO se leen igual, y el
    segundo es una decisión declarada. La guarda que sobrevivía acota la población al tipo: una nota
    que no es paper, ficha ni concepto no tiene schema que incumplir.

    ⛔ El `_tipo and` se SACÓ: `missing_schema_fields("", fm)` devuelve `[]` (red 8).
    @inv INV-63"""
    otra = str(cfg.QUERIES / "q.md")
    assert lint.check_schema_completeness("q", otra, {"tags": ["query"]}, set()) == [], \
        "una query no declara schema por tipo"
    pap = str(cfg.PAPERS / "2020X.md")
    filas = lint.check_schema_completeness("2020X", pap, {"tags": ["paper"]}, set())
    assert len(filas) == 1 and "sin" in filas[0][1] and "schema" in filas[0][1]
    assert lint.check_schema_completeness("2020X", pap, {"tags": ["paper"]}, {"2020X"}) == [], \
        "una nota de `raw/refs/` no se juzga por el schema de la bóveda"
    conc = str(cfg.CONCEPTS / "methods" / "c.md")
    assert lint.check_schema_completeness("c", conc, {}, set()) == [], \
        "sin frontmatter no hay schema que incumplir: eso lo reporta `fm_broken`"


def test_check_note_links_reparte_cada_wikilink_a_su_indice(toy_vault):
    """#396/INV-02/INV-03/#249 — el barrido de `[[wikilink]]` de una nota alimenta tres cosas que se
    consumen aparte: los rotos (bloqueante), las citas sin `.txt` (no chequeables) y los índices
    `incoming` / `cited_in_entity`. Las guardas que sobrevivían son las que deciden QUÉ es un link:

    · los de `LINK_SKIP` son placeholders; `[[carpeta/nota]]` resuelve por su stem (#720);
    · una cita sin `.txt` sólo es hallazgo en una nota VERIFICABLE;
    · ⛔ el `index.md` NO cuenta como link entrante (#249): desde que se ESTAMPA, un link desde ahí
      es metadata derivada, y si contara ninguna nota podría volver a ser huérfana;
    · y `cited_in_entity` se puebla desde la PROSA de una ficha, no desde cualquier link.

    ⛔ Dos guardas se SACARON (red 8): la de placeholders del PRIMER bucle —el `BIBCODE_RE.match`
    de la línea siguiente ya la subsume, y en el SEGUNDO bucle la misma guarda SÍ decide y está
    probada acá— y el `in_entity_note and`, porque `prosa_links` ya sale vacío cuando la nota no es
    de entidad."""
    mk_note(cfg.PAPERS, "2020X", {"tags": ["paper"], "bibcode": "2020X"})
    inc: dict = {"2020X": 0}
    cite: set = set()
    def _l(text, stem="c", f=None, ft=None, ent=True, ver=True):
        return lint.check_note_links(stem, f or str(cfg.CONCEPTS / "methods" / "c.md"), text,
                                     {"2020X"}, ft or {}, inc, cite, ent, ver)

    bk, uv, n = _l("cita [[2020X]] en prosa.\n")
    assert bk == [] and n == 1 and inc["2020X"] == 1 and cite == {"2020X"}
    assert len(uv) == 1 and "sin fulltext" in uv[0][1], "sin `.txt` no es chequeable (INV-03)"
    assert _l("cita [[2020X]].\n", ft={"2020X": "x"})[1] == [], "con `.txt` sí lo es"
    assert _l("cita [[2020X]].\n", ver=False)[1] == [], \
        "en una nota no verificable la cita sin `.txt` no es hallazgo"

    inc.clear(); inc["2020X"] = 0
    bk, _u, n = _l("ver [[carpeta/2020X]] y [[" + next(iter(lint.LINK_SKIP)) + "]].\n")
    assert n == 0 and inc == {"2020X": 1}, "la ruta resuelve; el ejemplo no es un link"
    assert bk == [], "…y tampoco se reportan como ROTOS: no apuntan a nada porque no son links"

    inc.clear(); inc["2020X"] = 0
    _l("cita [[2020X]].\n", stem="index", f=str(cfg.WIKI / "index.md"))
    assert inc["2020X"] == 0, "#249 — el índice estampado NO cuenta como link entrante"

    cite.clear()
    _l("cita [[2020X]].\n", ent=False)
    assert cite == set(), "`cited_in_entity` se puebla desde una ficha, no desde cualquier nota"
    cite.clear()
    _l(f"# c\n\n{next(iter(lint.SECCIONES_ESTAMPADAS))}\n[[2020X]]\n")
    assert cite == set(), \
        "y desde la PROSA: un link en una sección estampada es metadata, no una síntesis"

    bk, *_x = _l("link a [[fantasma]].\n")
    assert len(bk) == 1 and "fantasma" in bk[0][1]


def test_check_verification_coverage_parte_sobre_las_citas_que_la_nota_TIENE(toy_vault):
    """#396/D-5 — la nota nace 100 % verificada, así que «citas sin bloque» no es deuda vieja: es
    que la operación no terminó. Las tres guardas que sobrevivían acotan cada población: la
    cobertura CERO se le pide a `concepts/` (una ficha de estrella afirma sobre ground-truth, que no
    se cita), y el bloque se indexa para TODA nota con bloque salvo la navegación."""
    conc = str(cfg.CONCEPTS / "methods" / "c.md")
    anchors: list = []
    cov: list = []
    def _v(text, stem="c", f=conc, nbib=0, ver=True):
        return lint.check_verification_coverage(stem, f, text, nbib, ver, anchors, cov)

    _v("prosa sin citas\n")
    assert len(cov) == 1 and "sin citas" in cov[0][1]
    cov.clear()
    _v("prosa sin citas\n", f=str(cfg.STARS / "s.md"), stem="s")
    assert cov == [], "una ficha de estrella afirma sobre ground-truth: no se cita"
    _v("cita [[2020X]]\n", nbib=1)
    assert cov == [], "con citas la cobertura no es cero"

    un, vb = _v("cita [[2020X]]\n", nbib=1)
    assert len(un) == 1 and "sin bloque" in un[0][1].lower() or un, un
    assert _v("cita [[2020X]]\n", nbib=1, ver=False)[0] == [], \
        "a una nota no verificable no se le pide bloque"

    anchors.clear()
    con_bloque = "cita [[2020X]]\n\n## Verificación de citas (2026-01-01)\n\n| # |\n"
    _v(con_bloque, nbib=1)
    assert anchors and anchors[0][0] == "c", anchors
    anchors.clear()
    _v(con_bloque, stem="log", f=str(cfg.LOG))
    assert anchors == [], "la navegación no se indexa como nota anclada"


# ── #396 · alias contra SIMBAD, facetas muertas y los tres chequeos de tema ──────────────────────

def test_check_simbad_aliases_es_PROPUESTA_y_tiene_escotilla_del_NO(toy_vault):
    """#396/#82/#252 — el lado «de menos» degrada los TRES mecanismos de recall a la vez y su modo
    de falla es silencioso: un paper que nunca aparece. Es PROPUESTA, no adopción — SIMBAD devuelve
    identificadores que no sirven para buscar texto (Gaia DR3, 2MASS J…) junto a los que sí.

    Las guardas que sobrevivían son las que acotan la población: sin `_unresolved_aliases` el
    snapshot es anterior a #82 y no hay nada que decir, y sin `stars.yaml` legible no se opina.

    Las tres guardas que faltaban probar SÍ deciden, y por eso se quedan: el ground-truth que no
    es un mapa (un `.get` ahí levanta), el snapshot sin `_unresolved_aliases` —que es anterior a
    #82 y sobre el que no hay nada que decir— y la entrada de `stars.yaml` que no es un mapa."""
    cfg.GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    def _gt(**extra):
        (cfg.GROUND_TRUTH / "test_star.json").write_text(
            json.dumps({"slug": "test_star", **extra}), encoding="utf-8")
    _gt()
    assert lint.check_simbad_aliases() == ([], [], []), \
        "snapshot pre-#82: sin `_unresolved_aliases` no hay nada que decir"
    _gt(_unresolved_aliases=["HD 99999"])
    *_x, ajenos = lint.check_simbad_aliases()
    assert len(ajenos) == 1 and "HD 99999" in ajenos[0][1] and "OTRO objeto" in ajenos[0][1]

    # ⛔ `null` (SIMBAD no contestó) ≠ `[]` (contestó y no hay más): el primero es NO EVALUADO
    _gt(_unresolved_aliases=[], _simbad_aliases=None)
    faltan, *_x = lint.check_simbad_aliases()
    assert len(faltan) == 1 and "NO EVALUADO" in faltan[0][1]
    _gt(_unresolved_aliases=[], _simbad_aliases=[])
    assert lint.check_simbad_aliases()[0] == [], "contestó y no hay más: silencio"

    _gt(_unresolved_aliases=[], _simbad_aliases=["HD 12345", "Gaia DR3 999"])
    faltan, rech, _a = lint.check_simbad_aliases()
    assert len(faltan) == 1 and "Gaia DR3 999" in faltan[0][1]
    assert "HD 12345" not in faltan[0][1], "ya declarado en `stars.yaml` del fixture"
    assert rech == []

    # y el identificador CONSIDERADO Y RECHAZADO no es deuda: es la escotilla del NO (#252)
    stars = cfg.load_stars()
    stars["Estrella Test"]["aliases_descartados"] = [
        {"id": "Gaia DR3 999", "motivo": "catálogo-máquina: no sirve para buscar texto"}]
    write_yaml(cfg.STARS_YAML, stars)
    faltan2, rech2, _a = lint.check_simbad_aliases()
    assert faltan2 == [] and len(rech2) == 1 and "catálogo-máquina" in rech2[0][1]

    # ⛔ y los alias se buscan en la estrella de ESE ground-truth, no en cualquiera: con dos
    # estrellas declaradas, los alias de la otra no cuentan como declarados acá
    stars["Otra Estrella"] = {"slug": "otra", "aliases": ["HD 77777"]}
    write_yaml(cfg.STARS_YAML, stars)
    _gt(_unresolved_aliases=[], _simbad_aliases=["HD 77777"])
    faltan3, *_x = lint.check_simbad_aliases()
    assert len(faltan3) == 1 and "HD 77777" in faltan3[0][1], \
        "el alias de OTRA estrella no está declarado para ésta"

    # ⛔ las tres guardas de forma, que SÍ deciden (y por eso no se sacaron con las de red 8):
    #   (a) el ground-truth que no es un mapa — un `in`/`.get` ahí levanta
    (cfg.GROUND_TRUTH / "test_star.json").write_text("5", encoding="utf-8")
    assert lint.check_simbad_aliases() == ([], [], []), "un JSON escalar se saltea, no revienta"
    #   (b) el snapshot SIN `_unresolved_aliases` es anterior a #82: no hay nada que decir, ni
    #       siquiera si trae `_simbad_aliases` con identificadores no declarados
    (cfg.GROUND_TRUTH / "test_star.json").write_text(
        json.dumps({"slug": "test_star", "_simbad_aliases": ["HD 88888"]}), encoding="utf-8")
    assert lint.check_simbad_aliases() == ([], [], []), "snapshot pre-#82: no se opina"
    #   (c) la entrada de `stars.yaml` que no es un mapa — `_m.get` ahí levanta
    stars["Rota"] = "no soy un mapa"
    write_yaml(cfg.STARS_YAML, stars)
    _gt(_unresolved_aliases=[], _simbad_aliases=["HD 77777"])
    assert lint.check_simbad_aliases()[0], "la estrella malformada se saltea, no tumba el chequeo"


def test_check_dead_facets_declara_cuando_NO_PUEDE_evaluar(toy_vault):
    """#396/D-43 — una faceta que no matchea nada no es una regla estricta: es una regla que nadie
    puede distinguir de un typo. Pero con la bóveda SIN notas de paper el chequeo **no se puede
    correr**, y eso se DICE en vez de contarse como faceta muerta — que es el cero inventado."""
    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {"facets": {"rv": "radial velocit"}}})
    filas = lint.check_dead_facets({})
    assert len(filas) == 1 and "no evaluable" in filas[0][1] and "población 0" in filas[0][1]
    filas = lint.check_dead_facets({"2020X": "un paper de radial velocity"})
    assert not any("no evaluable" in m for _s, m in filas), filas
    muerta = lint.check_dead_facets({"2020X": "un paper de otra cosa"})
    assert muerta and not any("no evaluable" in m for _s, m in muerta), muerta

    # y el tema SIN `facet:` propia no tiene faceta que medir: se saltea, no se reporta muerta
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "query": "abs:x"}})
    assert not any("tema" in s for s, _m in lint.check_dead_facets({"2020X": "x"})), \
        "sin `facet:` propia no hay nada que medir en el tema"


def test_los_tres_chequeos_de_tema_avisan_lo_que_se_HEREDA(toy_vault):
    """#396/#351/#360/#361 — los tres miran lo mismo desde ángulos distintos: qué se está heredando
    sin declarar. El `fq` heredado cierra la puerta 2 para siempre (medido en `ica`: 0 papers contra
    2 sin él); los `ejes` heredados hacen que a un tema de método se le pregunten los ejes de una
    bóveda astro; y la cascada que nunca corrió deja todos los verdes leyéndose como exhaustivos.

    ⛔ Un `null` DECLARADO calla los avisos: un null declarado es una decisión, y no se lee igual
    que no declarar nada."""
    base = {"title": "ICA", "area": "methods", "concept": "ica", "query": "abs:x",
            "facet": "ica", "fundacional_min_citas": 2000}
    def _t(**extra):
        write_yaml(cfg.THEMES_YAML, {"ica": {**base, **extra}})

    _t()
    assert lint.check_theme_inherited_fq(), "sin `search_fq` el tema hereda y la puerta 2 no abre"
    _t(search_fq=None)
    assert lint.check_theme_inherited_fq() == [], "un `null` declarado es una decisión"
    _t(search_fq="database:general")
    assert lint.check_theme_inherited_fq() == []

    _t()
    assert lint.check_theme_inherited_axes()[0], "sin `ejes:` se preguntan los del objetivo"
    _t(ejes=[])
    assert lint.check_theme_inherited_axes()[0] == [], "`ejes: []` declarado calla el aviso"

    _t(source="local-pdfs")
    assert lint.check_cascade_not_run(), "un tema off-ADS cuya cascada no consta"
    _t()
    assert lint.check_cascade_not_run() == [], "un tema ADS puro no corre la cascada"


def test_corpus_declarado_sin_probe_en_el_registro(toy_vault):
    """#524 — `query: null` + `extra_core` recortado de un probe guardaba sólo lo elegido. Sin
    `probes:` en el registro es backlog; con él sale; `corpus_sin_probe: <motivo>` lo declara y va
    aparte (AUD-207). Un tema con `query:` o off-ADS no es corpus declarado (#384)."""
    base = {"title": "D", "area": "methods", "concept": "d", "source": "ads", "query": None,
            "extra_core": [{"bibcode": "2020a....1A", "via": "usuario", "motivo": "m"}]}
    def _t(**extra):
        write_yaml(cfg.THEMES_YAML, {"d": {**base, **extra}})

    _t()
    sin, decl = lint.check_declared_corpus_probe()
    assert len(sin) == 1 and "--registrar" in sin[0][1] and decl == []
    _t(corpus_sin_probe="lista del director")
    assert lint.check_declared_corpus_probe() == ([], [("tema `d`", "corpus_sin_probe: lista del director")])
    _t(query="abs:x")
    assert lint.check_declared_corpus_probe() == ([], [])
    _t(source="local-pdfs")
    assert lint.check_declared_corpus_probe() == ([], [])
    _t()
    cfg.save_probe("d", {"fecha": "2026-09-24", "query": "abs:x", "criterio": "c"})
    assert lint.check_declared_corpus_probe() == ([], [])


# ── #396 · test DIRECTO para cada `check_*` que sólo se alcanzaba por el barrido ─────────────────
#
# «Todas mueren bajo `mutar --dirigida`» no es lo mismo que «todas tienen test propio»: la primera
# se satisface con que la nota entera pase por `collect`, y entonces el test que las cubre habla de
# otra cosa. Estas catorce eran las que faltaban, y el test que lo VIGILA está al final del bloque.

def test_check_second_hand_lifted_pide_la_marca_de_SEGUNDA_MANO(toy_vault):
    """#279/#350 — #103 pide marcar el valor que la fuente atribuye a OTRO trabajo (el mecanismo de
    error nº 1 medido), y nada chequeaba que la marca sobreviviera a la ficha. Medido en una nota
    real: 4 valores la perdieron, uno usado como corroboración INDEPENDIENTE de sí mismo."""
    sm = {"2020X": [("P_rot", "34.5", "Baliunas 1995")]}
    fms = {"2020X": {"bibcode": "2020X"}}
    hall, pares, rev, huer = lint.check_second_hand_lifted({}, sm, fms, {})
    assert (hall, pares, rev, huer) == ([], 0, [], []), "sin prosa que lo levante no hay hallazgo"
    # ⚠ la clave es la RUTA: el chequeo sólo mira prosa de `stars/` y `concepts/`
    nota = str(cfg.STARS / "test_star.md")
    cuerpo = {nota: "El período de rotación es de 34.5 días [[2020X]].\n"}
    hall, pares, _r, _h = lint.check_second_hand_lifted(cuerpo, sm, fms, {})
    assert pares == 1 and hall, (hall, pares)
    assert lint.check_second_hand_lifted({str(cfg.PAPERS / "2020X.md"): cuerpo[nota]},
                                         sm, fms, {}) == ([], 0, [], []), \
        "en una nota de paper no aplica: el hallazgo es sobre la SÍNTESIS"
    con_marca = {nota: "El período es de 34.5 días (segunda mano, cita a Baliunas 1995) "
                       "[[2020X]].\n"}
    hall2, _p, _r, _h = lint.check_second_hand_lifted(con_marca, sm, fms, {})
    assert len(hall2) < len(hall), "con la marca puesta deja de ser hallazgo"
    # ⚠ y la marca alcanza SIN nombrar al dueño: es la mitad de la escotilla que el crédito por
    # `attribution_terms` (#433) no cubre —ahí hace falta el nombre—, y sin este caso ningún test
    # distingue la rama (la de arriba nombra a Baliunas, así que la acreditaría igual)
    pelada = {nota: "El período es de 34.5 días (de segunda mano) [[2020X]].\n"}
    assert lint.check_second_hand_lifted(pelada, sm, fms, {})[0] == [], \
        "la nota que DICE que el valor es de segunda mano ya cumple lo que el hallazgo pide"
    # ⚠ y `concepts/` cuenta igual que `stars/`: la síntesis de un método levanta valores de
    # segunda mano tanto como una ficha (sin esto, la mitad `concepts` de la rama no la mata nadie)
    en_concepto = {str(cfg.CONCEPTS / "methods" / "gls.md"): cuerpo[nota]}
    hall_c, pares_c, _r, _h = lint.check_second_hand_lifted(en_concepto, sm, fms, {})
    assert pares_c == 1 and hall_c, (hall_c, pares_c)
    # #433 — la escotilla firmada sale de la deuda y entra en su propia lista, con el motivo
    firmado = {"test_star": {"segunda_mano_revisada": [
        {"ref": "2020X", "que": "P_rot", "motivo": "coincidencia: el valor es del propio paper"}]}}
    hall3, _p, rev3, huer3 = lint.check_second_hand_lifted(cuerpo, sm, fms, firmado)
    assert hall3 == [] and huer3 == [] and len(rev3) == 1 and "coincidencia" in rev3[0][1], rev3


def test_check_depaginated_extractions_ve_la_marca_de_un_PDF_reemplazado(toy_vault):
    """#436 — `replace_pdf` marca la extracción cuando se cambia el PDF (el preprint por el
    publicado), porque `raw/extraccion/**` es versionado y no regenerable (#311): la cita textual
    sigue bien —medido, 0 alteraciones en las cinco notas tocadas— y **todos los localizadores
    apuntan a un documento que ya no está**, porque la copia del editor pagina por volumen.

    ⛔ Ninguna otra capa lo ve, y es la razón de que exista: `verify-citations` chequea que la fuente
    lo DIGA y `contrast --validar` que la cadena no esté ALTERADA; las dos cosas son ciertas con la
    página apuntando a la nada.  @inv INV-147"""
    import json as _j
    (cfg.EXTRACCION / "gj_581").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "gj_581" / "2010D.json").write_text(
        _j.dumps({"bibcode": "2010D", "ground_truth": [{"que": "P", "linea": "p. 5"}]}),
        encoding="utf-8")
    hall, pob = lint.check_depaginated_extractions()
    assert (hall, pob) == ([], 1), "una extracción normal NO es hallazgo, y la población se declara"
    (cfg.EXTRACCION / "gj_581" / "2011X.json").write_text(
        _j.dumps({"bibcode": "2011X", "_paginacion": {"reemplazo": "2026-09-11",
                                                      "motivo": "versión del editor"}}),
        encoding="utf-8")
    hall, pob = lint.check_depaginated_extractions()
    assert pob == 2 and len(hall) == 1
    assert hall[0][0] == "gj_581/2011X" and "versión del editor" in hall[0][1], hall
    assert "documento ANTERIOR" in hall[0][1]
    # #437 — las dos mitades del mismo evento: sin `pdf_reemplazo` en la nota, el reemplazo se hizo
    # a mano y la nota (lo que viaja) no dice que el PDF cambió ni por qué
    assert "NO lo declara en `pdf_reemplazo`" in hall[0][1]
    mk_note(cfg.PAPERS, "2011X", {"bibcode": "2011X", "tags": ["paper"],
                                  "pdf_reemplazo": [{"fecha": "2026-09-11", "source": "publisher",
                                                     "sha_anterior": "a" * 10, "sha": "b" * 10,
                                                     "motivo": "versión del editor"}]},
            "# p\n\n## Abstract\n\nx\n")
    hall, _p = lint.check_depaginated_extractions()
    assert len(hall) == 1 and "pdf_reemplazo" not in hall[0][1], "firmado: la mitad de la nota cierra"
    # el JSON ilegible y el que no es mapa tienen sus propios detectores: acá no cuentan ni suman
    (cfg.EXTRACCION / "gj_581" / "roto.json").write_text("{no", encoding="utf-8")
    (cfg.EXTRACCION / "gj_581" / "lista.json").write_text("[1]", encoding="utf-8")
    assert lint.check_depaginated_extractions()[1] == 2
    # ⛔ #494 — la deuda se CIERRA releyendo: con `_repaginado` la extracción sale de la categoría…
    (cfg.EXTRACCION / "gj_581" / "2011X.json").write_text(
        _j.dumps({"bibcode": "2011X", "_repaginado": {"fecha": "2026-09-21", "pdf_sha": "b" * 10}}),
        encoding="utf-8")
    assert lint.check_depaginated_extractions()[0] == []
    # …y la ronda PARCIAL sigue contando, nombrando cuántos localizadores quedaron sin releer: una
    # deuda a medio cerrar es deuda, y sin el número no se sabe cuánta
    (cfg.EXTRACCION / "gj_581" / "2011X.json").write_text(
        _j.dumps({"bibcode": "2011X", "_repaginado_parcial": {
            "reemplazo": "2026-09-11", "motivo": "versión del editor",
            "pendientes": ["ground_truth[3].linea", "salvedades[1]#2"]}}),
        encoding="utf-8")
    hall, _p = lint.check_depaginated_extractions()
    assert len(hall) == 1 and "PARCIAL" in hall[0][1] and "2 localizador(es)" in hall[0][1], hall
    assert "repaginate.py 2011X" in hall[0][1], "el backlog nombra el comando que lo cierra"


def test_check_prosa_retractada_exige_la_marca_en_LINEA(toy_vault):
    """D-47/INV-93 — una afirmación apoyada en una fuente retractada NO se borra (puede ser cierta
    por otra vía): se MARCA en línea. Sin la marca bloquea; un `(retractada)` pelado daría falso
    positivo con cualquier mención en prosa.  @inv INV-93"""
    fms = {"2020X": {"bibcode": "2020X", "retracted": True}}
    assert lint.check_prosa_retractada({}, fms) == ([], [])
    sin, con = lint.check_prosa_retractada({"n.md": "X afirma esto [[2020X]].\n"}, fms)
    assert len(sin) == 1 and con == []
    sin, con = lint.check_prosa_retractada({"n.md": "X afirma esto [[2020X]] ⛔retractada.\n"}, fms)
    assert sin == [] and len(con) == 1, "marcada: visible, y ya no bloquea"
    assert lint.check_prosa_retractada({"n.md": "X [[2020X]].\n"},
                                       {"2020X": {"bibcode": "2020X"}}) == ([], []), \
        "un paper NO retractado no tiene nada que marcar"


def test_check_identidad_duplicada_bloquea_el_mismo_trabajo_con_dos_notas(toy_vault):
    """D-19/INV-84 — el preprint y el publicado son bibcodes distintos del MISMO paper: dos notas
    ahí son doble conteo, dos fuentes donde hay una, y un falso positivo permanente de #75. Hay UNA
    nota canónica y los bibcodes viejos viven en `versions[]`.  @inv INV-84"""
    uno = {"2020arXiv1A": {"bibcode": "2020arXiv1A", "doi": "10.1/x"},
           "2021ApJ..1A": {"bibcode": "2021ApJ..1A", "doi": "10.1/x"}}
    dup, alias_nota, alias, ya, _inc = lint.check_identidad_duplicada(uno, {}, [])
    assert len(dup) == 1 and "10.1/x" in dup[0][1].lower() or dup, dup
    solo = {"2021ApJ..1A": {"bibcode": "2021ApJ..1A", "doi": "10.1/x"}}
    assert lint.check_identidad_duplicada(solo, {}, [])[0] == [], "una sola nota no es duplicado"
    # ⛔ #229 — el bibcode declarado ALIAS en `versions[]` no puede tener su propia nota
    con_alias = {"2021ApJ..1A": {"bibcode": "2021ApJ..1A", "doi": "10.1/x",
                                 "versions": [{"bibcode": "2020arXiv1A"}]},
                 "2020arXiv1A": {"bibcode": "2020arXiv1A", "doi": "10.2/y"}}
    _d, alias_nota, alias, _y, _i = lint.check_identidad_duplicada(con_alias, {}, [])
    assert alias_nota and "2020arXiv1A" in alias_nota[0][0] + alias_nota[0][1]
    assert "2020arXiv1A" in alias


def test_check_papers_table_stale_compara_el_roll_up_contra_el_DISCO(toy_vault):
    """D-10 — los tres roll-ups se ESTAMPAN, no son Dataview: un bloque ```dataview``` le muestra al
    agente que abre el `.md` la query, NO sus resultados. El detector compara la tabla estampada
    contra la verdad de frontmatter y NOMBRA los stems que faltan."""
    stale, no_eval = lint.check_papers_table_stale({})
    assert stale == [] and isinstance(no_eval, list), "bóveda vacía: nada que comparar"
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            "\n## Papers\n\n| Bibcode | Año |\n|---|---|\n")
    mk_note(cfg.PAPERS, "2020X", {"tags": ["paper"], "bibcode": "2020X",
                                  "stars": ["Estrella Test"]})
    stale, _n = lint.check_papers_table_stale(
        {"2020X": {"bibcode": "2020X", "stars": ["Estrella Test"]}})
    assert stale and any("2020X" in m for _s, m in stale), stale


def test_stamped_section_diff_nombra_encabezado_faltan_sobran_y_filas_cambiadas():
    """#563 — matriz de ramas del comparador de sección entera."""
    hdr = "## Papers que tocan este tema (auto) ({} · {} sintetizados en este concepto)"
    fila = "| [[{}]] | 2014 | thesis_links | {} |"
    vista = "\n".join([hdr.format(3, 2), "", fila.format("2014S", "sin extraer"), fila.format("A", "x")])
    nueva = "\n".join([hdr.format(3, 3), "", fila.format("2014S", "sintetizado"), fila.format("B", "x")])
    assert lint.stamped_section_diff(vista, vista + "\n\n") is None, "igual módulo blancos"
    d = lint.stamped_section_diff(vista, nueva)
    assert "(3 · 2 sintetizados" in d and "(3 · 3 sintetizados" in d, d
    assert "faltan B" in d and "sobran A" in d and "cambió la fila de 2014S" in d, d
    assert lint.stamped_section_diff("## X\n\ntexto", "## X\n\notro") == \
        "el cuerpo difiere del re-render", "sin filas: no se queda mudo"
    assert "(+2)" in lint._cap(list("abcdefghij")), "el corte se declara"


def test_check_papers_table_stale_ve_el_ESTADO_y_las_tablas_de_ficha(toy_vault):
    """#563 — el caso del issue: un paper que cambia de `Estado` sin entrar ni salir del universo
    dejaba la tabla y el «N · M sintetizados» mintiendo con el lint en 0. Y `## Planetas` (D-11),
    que no tenía detector."""
    mk_note(cfg.PAPERS, "2020X", {"tags": ["paper"], "bibcode": "2020X",
                                  "stars": ["Estrella Test"]})
    fms = {"2020X": {"bibcode": "2020X", "stars": ["Estrella Test"]}}
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test",
                                     "planets": [{"letter": "b", "P_days": 3.0}]},
            "\n## Papers\n\n## Planetas (ground-truth NASA Exoplanet Archive)\n\n")
    dest = cfg.STARS / "test_star.md"
    for _ in range(2):
        mn.stamp_papers_table("test_star", dest, "star")
        mn.stamp_star_rollups("test_star", dest)
    assert lint.check_papers_table_stale(fms)[0] == [], "recién estampada: silencio"
    texto = dest.read_text(encoding="utf-8")
    fila = next(ln for ln in texto.split("\n") if ln.startswith("| [[2020X]]"))
    dest.write_text(texto.replace(fila, fila.rsplit("|", 2)[0] + "| sintetizado |")
                    .replace("| b | 3.0 |", "| b | 4.0 |"), encoding="utf-8")
    stale = [m for _s, m in lint.check_papers_table_stale(fms)[0]]
    assert any("`## Papers`" in m and "cambió la fila de 2020X" in m for m in stale), stale
    assert any("## Planetas" in m and "cambió la fila de b" in m for m in stale), stale


def test_check_build_snapshots_junta_los_cuatro_veredictos_del_scratch(toy_vault):
    """#396 — el driver del scratch. `vistos` no es un hallazgo: es qué sujetos ya contestaron con
    su verdad viva, y cruza a `check_registro_sweep` para decidir cuándo contesta el registro."""
    tp, tc, bd, vistos, no_eval = lint.check_build_snapshots()
    assert (tp, tc, bd, vistos, no_eval) == ([], [], [], set(), []), "sin `build/` no hay nada que leer"
    d = cfg.ROOT / "build" / "ica"
    d.mkdir(parents=True)
    (d / "ads.json").write_text(json.dumps({
        "slug": "ica", "truncated": {"num_found": 900, "rows": 200},
        "candidates": [{"bibcode": "2001X"}],
        "records": [{"bibcode": "2001X", "puertas": ["fantasma"]}]}), encoding="utf-8")
    tp, tc, bd, vistos, no_eval = lint.check_build_snapshots()
    assert vistos == {"ica"} and len(tp) == 1 and len(tc) == 1 and len(bd) == 1 and not no_eval
    (d / "ads.json").write_text("no es json", encoding="utf-8")
    tp, tc, bd, vistos, no_eval = lint.check_build_snapshots()
    assert (tp, tc, bd, vistos, len(no_eval)) == ([], [], [], {"ica"}, 1), \
        "un JSON roto no tumba la compuerta de CI ni se lee como cero: es ⛔ no evaluado (#683)"


def test_check_verif_sidecar_missing_nombra_el_hermano_ausente(toy_vault):
    """#344 — el salto por hermano ausente, probado en su función y no sólo a través del driver: la
    cabecera afirma pares que nadie puede evaluar.  @inv INV-148"""
    _con_ancla(toy_vault, CUERPO)
    ruta = cfg.CONCEPTS / "methods" / "nota-verif.md"
    assert lint.check_verif_sidecar_missing("nota-verif", ruta) == []
    huerfana = lint.check_verif_sidecar_missing("otra", cfg.CONCEPTS / "methods" / "otra.md")
    assert len(huerfana) == 1 and "no existe su hermano" in huerfana[0][1]


def test_check_table_shape_y_verificar_pdf_mark_cuentan_la_LINEA_real(toy_vault):
    """#227/#225 — los dos reportan por número de línea, y el `offset` es lo que hace que ese número
    sea el del ARCHIVO y no el del cuerpo sin frontmatter. Una fila con más celdas que su encabezado
    NO se renderiza: una afirmación citada y verificada se vuelve invisible mientras el lint cuenta
    su fila.  @inv INV-149"""
    ok = "| a | b |\n|---|---|\n| 1 | 2 |\n"
    assert lint.check_table_shape("n", ok, 0) == ([], [])
    rota, _sosp = lint.check_table_shape("n", "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n", 0)
    assert len(rota) == 1 and "L3" in rota[0][1]
    rota, _s = lint.check_table_shape("n", "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n", 10)
    assert "L13" in rota[0][1], "el `offset` lleva la línea del cuerpo a la del ARCHIVO"

    assert lint.check_verificar_pdf_mark("n", "prosa sin marcas\n", 0) == []
    marca = lint.check_verificar_pdf_mark("n", f"algo {lint.VERIFICAR_PDF_MARK} (dudé, 2026)\n", 4)
    assert len(marca) == 1 and "L5" in marca[0][1]
    assert lint.check_verificar_pdf_mark("log", f"{lint.VERIFICAR_PDF_MARK}\n", 0) == [], \
        "la navegación no lleva marcas de auditoría"


def test_pending_es_vocabulario_cerrado_con_motivo(toy_vault):
    """#80/#298 — `pending` es vocabulario CERRADO con motivo OBLIGATORIO: en seis meses sirve el
    motivo, no la categoría, y un typo entraba mudo."""
    ver, pend, bad, _acep = lint.check_paper_pending("2020X", {})
    assert (ver, pend, bad, _acep) == ([], [], [], [])
    ver, _p, _b, _a = lint.check_paper_pending("2020X", {"versions_disponible": "2021ApJ..1A"})
    assert len(ver) == 1 and "--rename-paper" in ver[0][1]
    _v, pend, _b, _a = lint.check_paper_pending("2020X", {"pending_source": "paywall",
                                                      "pending_motivo": "detrás del muro"})
    assert len(pend) == 1 and "detrás del muro" in pend[0][1]
    _v, _p2, bad, _a = lint.check_paper_pending("2020X", {"pending_source": "inventado",
                                                      "pending_motivo": "x"})
    assert bad, "`pending` fuera del vocabulario cerrado"
    _v, pend2, _b, _a = lint.check_paper_pending("2020X", {"pending_source": "paywall"})
    assert any("motivo" in m for _s, m in pend2 + _b), "el motivo es obligatorio"


def test_check_stale_verif_compara_la_edicion_contra_la_fecha_del_bloque(toy_vault):
    """D-4 — editar una nota después de que el fan-out corrió deja la cabecera afirmando pares que
    nadie chequeó contra lo que la nota dice HOY."""
    bloques = [("wiki/concepts/methods/c.md", "2026-01-01")]
    assert lint.check_stale_verif(bloques, {}) == [], "sin fecha de edición no hay con qué comparar"
    assert lint.check_stale_verif(bloques, {"wiki/concepts/methods/c.md": "2025-12-01"}) == [], \
        "editada ANTES del verify: el bloque sigue vigente"
    filas = lint.check_stale_verif(bloques, {"wiki/concepts/methods/c.md": "2026-03-01"})
    assert len(filas) == 1 and "verify-citations" in filas[0][1]
    sin_fecha = lint.check_stale_verif([("x.md", None)], {"x.md": "2026-03-01"})
    assert len(sin_fecha) == 1 and "sin fecha" in sin_fecha[0][1], \
        "un bloque SIN fecha no se compara: se pide fecharlo, que es otro hallazgo"


def test_check_facet_boundary_caza_el_token_corto_SIN_frontera(toy_vault):
    """#236 — un token alfabético corto sin `\\b` matchea DENTRO de otra palabra. Medido: `expres`
    entraba por «Venus Express» y `neid` por el apellido «Schneider»; con `require: [rv]` esa era la
    única puerta y **4 de 32 papers vivos eran core por accidente**. El falso positivo de una faceta
    NO DEJA RASTRO: el paper entra, se baja, se lee y se sintetiza."""
    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {"facets": {"rv": r"\bradial velocit"}}})
    assert lint.check_facet_boundary() == [], "con `\\b` la faceta no matchea dentro de otra palabra"
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {"facets": {"instr": "expres"}}})
    filas = lint.check_facet_boundary()
    assert len(filas) == 1 and "expres" in filas[0][1] and "palabra" in filas[0][1]


def test_toda_funcion_check_tiene_UN_TEST_DIRECTO(toy_vault):
    """⛔ La red de este bloque, y la que evita que la próxima extracción vuelva a quedar cubierta
    «de rebote».

    «Todas mueren bajo `mutar --dirigida`» NO es lo mismo que «todas tienen test propio»: la primera
    se satisface con que la nota entera pase por `collect`, y entonces el test que las mata habla de
    otra cosa —el protocolo de #396 lo dice en su paso 5, «no vale *ya lo cubre el barrido*»—.
    Medido al cerrar #396: de 94 funciones `check_*`, **14** no aparecían nombradas en ningún test.

    Se chequea por NOMBRE llamado (`lint.<fn>(`) y no por cobertura de líneas: lo que este test
    fija es que exista un test que le hable A ELLA."""
    import pathlib as _pl
    fuente = _pl.Path(lint.__file__).read_text(encoding="utf-8")
    checks = [n.split("(")[0].strip() for n in fuente.split("\ndef ")[1:]
              if n.startswith("check_")]
    assert len(checks) >= 90, f"sólo {len(checks)} funciones `check_*`: ¿cambió el prefijo?"
    tests = "\n".join(p.read_text(encoding="utf-8")
                      for p in _pl.Path(__file__).parent.rglob("*.py"))
    sin_directo = sorted(c for c in checks if f"lint.{c}(" not in tests)
    assert not sin_directo, (
        f"{len(sin_directo)} función(es) `check_*` sin un test que las llame por su nombre "
        f"(el paso 5 del protocolo de #396): " + ", ".join(sin_directo))


# ── #406 / #408 · los dos WARN que miran la PROSA entre las citas ───────────────────────────────

def test_check_unit_seams_caza_la_unidad_separada_de_su_numero(toy_vault):
    """#406 — la firma mecánica de un empalme mal hecho: «2 puntos m/s» donde el `m/s` pertenecía al
    `1,70` de la frase anterior. Los tres filtros son los que la medición fue agregando (53 → 19 →
    3 hits sobre 224 notas): número antes, cuantificador antes, preposición antes, y la
    unidad-anotación (seguida de coma). Lo que queda se revisa a mano (WARN), como la fuga."""
    def _c(texto):
        return [m for _s, m in lint.check_unit_seams("nota", texto, 0)]
    assert _c("la amplitud es 1,70 m/s y el rms 2.5 m/s.") == [], "número antes: es una medida"
    assert _c("señales de few m/s y de sub m/s; unos pocos km/s") == [], "cuantificador antes"
    assert _c("expresado en m/s y medido por km/s") == [], "preposición antes"
    assert _c("| a | puntos m/s |") == [] and _c("> puntos m/s") == [], "tablas y blockquotes no"
    assert _c("columnas: rms m/s, rms before m/s, N") == [], "unidad-anotación: nombra una columna"
    assert _c("la unidad, m/s en este caso, es la de siempre") == [], \
        "y el token ANTERIOR que termina en coma tampoco mide nada: es un inciso"
    hit = _c("«is not meaningful» por apoyarse en 2 puntos m/s. La mejora la desautoriza el paper.")
    assert len(hit) == 1 and "puntos m/s" in hit[0] and "L1" in hit[0], hit
    assert len(_c("x\ny\nel push m/s velocimetry")) == 1 and "L3" in _c("x\ny\nel push m/s velocimetry")[0], \
        "el falso positivo medido se reporta igual: WARN es revisar a mano, no adivinar"
    assert lint.check_unit_seams("log", "2 puntos m/s", 0) == [], "la navegación no se mira"


def test_check_unit_seams_no_confunde_CASTELLANO_ni_astronomia_con_unidades(toy_vault):
    """#411 — las tres causas que hacían el 76 % de la categoría (407 de 533 hits en la bóveda real)
    y que el prototipo medido de #406 no tenía. No son casos de borde: `mas` solo era el 64 % de la
    categoría entera."""
    def _c(texto):
        return [m for _s, m in lint.check_unit_seams("nota", texto, 0)]
    assert _c("pero mas de tres papers lo dicen; no mas que un indicador") == [], \
        "`mas` es castellano sin tilde, no milliarcsec — y la prosa de la bóveda va en castellano"
    assert _c("la línea Ca II K y las enanas K de la muestra") == [], \
        "`K` en astronomía es tipo espectral y nombre de línea mucho antes que Kelvin"
    assert _c("un valor de $83$ m/s y otro de **1,70** m/s") == [], \
        "cierre de matemática o de adorno: el número ESTÁ, sólo que no es el último carácter"
    assert len(_c("deriva medida en 12 puntos mas/yr")) == 1, \
        "`mas/yr` se queda: no es ambiguo, y sacarlo tiraría la detección con el ruido"
    assert _c("una deriva de 3 mas/yr") == []


def test_check_unit_seams_ve_el_numero_DEBAJO_del_markup(toy_vault):
    """#411, 2.ª pasada — el token previo llega con el markup pegado, y la guarda exigía que el
    dígito fuera el ÚLTIMO carácter. Es la 4.ª reaparición de la ceguera al markup de la regla de
    método nº 4: `150^{+28}_{-25}$ km/s` es una medida con su número a la vista."""
    def _c(texto):
        return [m for _s, m in lint.check_unit_seams("nota", texto, 0)]
    assert _c("de $150^{+28}_{-25}$ km/s y de 1,7·10⁻⁵ días") == [], "cierre de llave y superíndice"
    assert _c("expresado (en ppm) y también (in ppm)") == [], "preposición con su paréntesis"
    assert _c("durante ocho días y for ten days") == [], "número en palabras y `durante`/`for`"


def test_check_block_facts_marca_el_bloque_arriba_del_p90(toy_vault):
    """#408 — medido sobre 672 bloques con cita: p90 968 caracteres y 5 hechos citados, y los tres
    bloques donde nacieron los defectos al CORREGIR estaban en el p90 o arriba. Un bloque largo
    tiene costuras, y las costuras es donde el empalme rompe (#406). WARN: la resolución es PARTIR,
    que `apply_fixes` soporta desde #408. Los techos son constantes con nombre y motivo."""
    corto = "Una afirmación con su cita «texto de la fuente» (p. 3) [[2020X]].\n"
    assert lint.check_block_facts("nota", corto, 0) == []
    largo = "Prosa " * 200 + "[[2020X]]\n"
    hit = lint.check_block_facts("nota", largo, 0)
    assert len(hit) == 1 and "1 hecho" not in hit[0][1] and str(lint.BLOQUE_MAX_CHARS) in hit[0][1]
    muchos = " ".join(f"«hecho número {i} de la fuente» (p. {i})" for i in range(6)) + " [[2020X]]\n"
    hit = lint.check_block_facts("nota", muchos, 4)
    assert len(hit) == 1 and "12 hecho(s)" in hit[0][1] and "L5" in hit[0][1], hit
    assert lint.check_block_facts("nota", "Prosa " * 200 + "sin cita\n", 0) == [], \
        "un bloque sin `[[bibcode]]` no afirma con fuente: no es esta categoría"
    assert lint.check_block_facts("index", largo, 0) == [], "la navegación no se mira"


def test_check_data_availability_pide_lo_que_hace_al_puntero_USABLE(toy_vault):
    """#424 — el campo es el puntero PÚBLICO y citable a los datos de un paper (el DOI del CDS que
    la fuente declara en su *Data availability*), y existe porque arreglar #421 abre el hueco: con
    el catálogo VizieR fuera del core —correctamente: es la tabla, no un paper— el puntero
    desaparece del corpus, y hasta entonces existía POR ACCIDENTE.

    Tres cosas lo vuelven inusable y las tres son decidibles: sin `doi|url` no hay qué seguir, sin
    `que` es un link y no un dato, y sin `localizador` la afirmación no se puede chequear contra la
    fuente que la hace — que es lo que la mantiene dentro de la frontera dura. Backlog, no
    bloqueante: un puntero incompleto vale más que ninguno."""
    ok = {"doi": "10.26093/cds/vizier.36880112", "que": "250 RVs HARPS",
          "localizador": "p. 4, Data availability"}
    assert lint.check_data_availability("b", {"data_availability": [ok]}) == []
    assert lint.check_data_availability("b", {}) == [], "el campo ausente no es deuda"
    assert lint.check_data_availability("b", {"data_availability": [{**ok, "doi": None,
                                                                    "url": "https://x/y"}]}) == []
    for falta in ("doi", "que", "localizador"):
        filas = lint.check_data_availability("b", {"data_availability": [{**ok, falta: ""}]})
        assert len(filas) == 1 and (falta if falta != "doi" else "doi|url") in filas[0][1], (falta, filas)
    filas = lint.check_data_availability("b", {"data_availability": ["10.1/a"]})
    assert len(filas) == 1 and "no es un mapa" in filas[0][1], "el escalar no se lee como entrada"


def test_check_verif_structure_lee_el_fragmento_NORMALIZADO(toy_vault):
    """#430 — el chequeo que mecaniza INV-81 un nivel abajo comparaba el fragmento como substring
    CRUDO, así que una sub-sección cuyo fragmento un fan-out puso en negrita se reportaba como
    desincronizada para siempre: ninguna edición la cierra, porque el conteo ES el correcto. Regla
    de método nº 4 (cf. #168, #276, #283, #309)."""
    filas = [lb.Row(n="1", claim="c", bibcode="2020A", verdict="soportada",
                     anchor="a" * 10, source_hash="b" * 10, condition="acota: x",
                     source_kind="pdf")]
    frag = lb.verif_subsection_lines(filas, "")["Condiciones perdidas"]
    base = ("## Verificación de citas (2026-03-01)\n\nInferencias declaradas — 0 marcas en el "
            "cuerpo: ninguna.\n\nOmisiones en transcripciones: ninguna.\n\n")
    plano = base + f"Condiciones perdidas {frag}: la `acota` se resolvió.\n"
    adornado = base + (f"**Condiciones perdidas (afirmaciones sobre-generalizadas)** "
                       f"{frag.replace('`acota`', '**`acota`**')}: la `acota` se resolvió.\n")
    for texto in (plano, adornado):
        estructura, _cab = lint.check_verif_structure("n", texto, Path("n.md"), filas)
        assert not [m for _s, m in estructura if "no publica el conteo" in m], texto[-90:]
    # y el conteo que SÍ derivó sigue reportándose
    malo = base + "Condiciones perdidas — 9 con condición: 9 `acota` (0 resueltas) / 0 " \
                  "`contextualiza` / 0 sin clasificar: derivado.\n"
    estructura, _cab = lint.check_verif_structure("n", malo, Path("n.md"), filas)
    assert [m for _s, m in estructura if "no publica el conteo" in m]


def test_check_verif_row_pairs_reporta_la_clase_DUPLICADA_de_la_condicion():
    """#427 — la celda con la clase escrita dos veces cae en `cond_sin_clasificar` por el mismo
    motivo que la que no la declara: para `condition_resolved` es igual de muda, así que la fila se
    resuelve, la celda lo dice, y el conteo la sigue contando como pendiente para siempre. Hasta
    1.250.0 tenía clase, así que ningún detector la miraba."""
    texto = "cuerpo con una afirmación [[2020A]]\n"
    par = lb.pairs_of(texto)[0]

    def _fila(cond):
        return lb.Row(n="1", claim="c", bibcode=par.bibcode, verdict="soportada",
                      anchor=par.anchor, source_hash="b" * 10, condition=cond,
                      source_kind="pdf", evidence="«x» (p. 1)")
    for cond, espera in (("acota: acota→resuelta: x", "DOS veces"),
                         ("contextualiza: contextualiza: y", "DOS veces"),
                         ("la muestra es de 12", "no declara si")):
        _r = lint.check_verif_row_pairs("n", texto, [_fila(cond)], lambda *_a: None)
        assert [m for _s, m in _r[6] if espera in m], f"{cond}: {_r[6]}"
    for cond in ("acota: SNR > 50", "acota→resuelta: fila", "acota: contextualiza: x", "—"):
        assert lint.check_verif_row_pairs("n", texto, [_fila(cond)], lambda *_a: None)[6] == [], cond


def test_576_cond_destino_cruza_regimen_contra_la_tabla_y_el_vocabulario_contra_el_vigente(
        toy_vault, monkeypatch):
    """#576 — `acota→resuelta: <dónde>` afirma algo sobre la nota. `regimen` exige una fila de
    `## Régimen de validez` que linkee el bibcode del par (en TODO eslabón: el viejo también lo
    afirma); fuera de vocabulario sólo se reporta en el eslabón vigente (el que `--resolver`
    re-declara); `bloque` sólo se valida."""
    texto = ("cuerpo [[2020A]]\n\n## Régimen de validez\n\n| Afirmación | Vale bajo | Fuente | Rol |\n"
             "|---|---|---|---|\n| x | SNR | [[2020A\\|A]] | aplicacion |\n\n## Huecos\n\n"
             "| h | [[2021B]] |\n|---|---|\n| i | [[2021B]] |\n")
    filas_por_caso = {
        "a": ("2020A", "acota→resuelta: regimen · SNR"),                     # fila con el bib: ok
        "b": ("2021B", "acota→resuelta: regimen — fila Z · SNR"),            # sólo fuera de Régimen
        "c": ("2021B", "acota→resuelta: bloque · SNR"),                      # bloque: sólo vocab
        "d": ("2021B", "acota→resuelta: en la prosa · SNR"),                 # libre, vigente
        "e": ("2021B", "acota→resuelta: en la prosa · S ⟂ acota: T"),        # libre, eslabón viejo
        "f": ("2021B", "acota→resuelta: regimen · S ⟂ acota: T"),            # regimen viejo sin fila
        "g": ("2021B", "acota: SNR"),                                        # pendiente: no es esto
        "h": ("2021B", "acota→resuelta: inventario · SNR"),                  # sin la sección
        "i": ("2021B", "acota→resuelta: huecos · SNR"),                      # huecos: sólo vocab
    }
    rows = [lb.Row(n=n, claim="c", bibcode=b, verdict="soportada", anchor="a" * 10,
                   source_hash="b" * 10, condition=c, source_kind="pdf", evidence="«x» (p. 1)")
            for n, (b, c) in filas_por_caso.items()]
    out = lint.check_condition_destinations([("n", texto, Path("n.md"))], {Path("n.md"): rows})
    por_par = {m.split("par ")[1].split(":")[0]: m for _s, m in out}
    assert sorted(por_par) == ["b", "d", "f", "h"], out
    assert "ninguna fila" in por_par["b"] and "ninguna fila" in por_par["f"]
    assert "## Inventario por eje" in por_par["h"]
    assert "no nombra un destino" in por_par["d"]
    con_inv = texto + "\n## Inventario por eje\n\n| Eje | Paper |\n|---|---|\n| e | [[2021B]] |\n"
    assert lint.check_condition_destinations([("n", con_inv, Path("n.md"))], {Path("n.md"): rows}) == \
        [x for x in out if "par h" not in x[1]], "con la fila del inventario, `inventario` se sostiene"
    assert not lint.regimen_rows_citing(texto.replace("## Régimen", "## Otra") + "| [[2020A]] |",
                                        "2020A"), "sin la sección no hay fila"
    monkeypatch.undo()
    assert lint.collect().por_clave("cond_destino").severidad == lint.SEV_BACKLOG
# ── #429 · la matriz método × estrella desactualizada ────────────────────────────────────────────

def _matriz_y_dos_papers(toy_vault):
    """Una bóveda con matriz, dos estrellas y dos papers que declaran métodos."""
    write_yaml(toy_vault.STARS_YAML, {
        "Estrella Test": {"slug": "test_star", "simbad": "tst Star", "ads_object": "Test Star",
                          "aliases": [], "data_local": None},
        "Otra Test": {"slug": "otra_star", "simbad": "otr Star", "ads_object": "Otra Star",
                      "aliases": [], "data_local": None}})
    for slug, name in (("test_star", "Estrella Test"), ("otra_star", "Otra Test")):
        mk_note(toy_vault.STARS, slug, {"tags": ["star"], "name": name, "slug": slug}, "")
    mk_note(toy_vault.PAPERS, "2020aaa...1..1A",
            {"tags": ["paper"], "bibcode": "2020aaa...1..1A", "stars": ["Estrella Test"],
             "methods": ["gp"]}, "")
    mk_note(toy_vault.PAPERS, "2021bbb...2..2B",
            {"tags": ["paper"], "bibcode": "2021bbb...2..2B", "stars": ["Otra Test"],
             "methods": ["mcmc"]}, "")
    dest = toy_vault.MATRICES / "method_star.md"
    dest.write_text("---\ntags: [matrix]\n---\n\n# Matriz\n\nprosa\n", encoding="utf-8")
    return dest


def test_la_matriz_desactualizada_es_backlog_y_NOMBRA_el_metodo_que_falta(toy_vault):
    """#429 — mismo criterio que las otras tres tablas estampadas (D-10): la matriz que no refleja
    su universo es **backlog**, y el reporte **nombra** lo que falta en vez de una diferencia de
    conteos. Sin esto, el paso de bookkeeping de `ingest-star` mandaba «tocar la matriz» sobre un
    artefacto que nadie podía escribir y ningún chequeo miraba — la misma familia que el `index.md`
    100 % Dataview de #237."""
    dest = _matriz_y_dos_papers(toy_vault)
    cat = lint.collect().por_clave("matriz_vieja")
    assert cat is not None and cat.severidad == lint.SEV_BACKLOG
    assert len(cat) == 1, f"la matriz sin estampar tiene que reportar: {cat.items}"
    assert "--restamp-matrix" in cat.items[0][1], "el hallazgo no dice cómo se cierra"

    # estampada: el hallazgo se cierra
    mn.restamp_matrix()
    assert lint.collect().por_clave("matriz_vieja").items == (), \
        "la matriz recién estampada sigue reportando: el detector no compara contra lo mismo"

    # llega un paper nuevo con un método que la matriz no tiene → vuelve a reportar, NOMBRÁNDOLO
    mk_note(toy_vault.PAPERS, "2022ccc...3..3C",
            {"tags": ["paper"], "bibcode": "2022ccc...3..3C", "stars": ["Estrella Test"],
             "methods": ["sysrem"]}, "")
    cat = lint.collect().por_clave("matriz_vieja")
    assert len(cat) == 1, "el método nuevo no movió la matriz"
    assert "sysrem" in cat.items[0][1], \
        f"el hallazgo no nombra el método que falta: {cat.items[0][1]}"

    # y la fecha del alcance NO cuenta como desactualización (se mueve sola)
    texto = dest.read_text(encoding="utf-8")
    dest.write_text(texto.replace("> Alcance 2", "> Alcance 1999-01-01 · viejo · 2"),
                    encoding="utf-8")
    cat = lint.collect().por_clave("matriz_vieja")
    assert "sysrem" in cat.items[0][1], "cambiar la línea de alcance cambió el veredicto"


def test_sin_archivo_de_matriz_el_detector_calla(toy_vault):
    """Una bóveda que no tiene matriz no tiene nada que pueda estar desactualizado: reportarla sería
    inventar deuda sobre un artefacto que la instancia decidió no llevar.

    ⛔ Llama a `lint.check_matrix_stale` POR SU NOMBRE (paso 5 del protocolo de #396): que la nota
    entera pase por `collect` no es lo mismo que tener un test que le hable a ella."""
    _matriz_y_dos_papers(toy_vault)
    assert len(lint.check_matrix_stale({})) == 1, "con matriz sin estampar tiene que reportar"
    (toy_vault.MATRICES / "method_star.md").unlink()
    assert lint.check_matrix_stale({}) == []
    assert lint.collect().por_clave("matriz_vieja").items == ()


def test_la_matriz_estampada_no_cuenta_como_link_entrante(toy_vault):
    """#249 aplicado a la matriz: desde que se ESTAMPA por verdad de disco linkea todo método que
    tenga nota, así que un concepto **huérfano** dejaría de serlo por metadata derivada — y
    `orphans` BLOQUEA. Metadata derivada no es evidencia de que alguien catalogó la nota."""
    _matriz_y_dos_papers(toy_vault)
    mk_note(toy_vault.CONCEPTS / "methods", "gp", {"tags": ["concept"], "name": "gp"}, "")
    mn.restamp_matrix()
    assert "[[gp]]" in (toy_vault.MATRICES / "method_star.md").read_text(encoding="utf-8"), \
        "la matriz no llegó a linkear el concepto: el test no prueba lo que dice"
    assert "gp" in [s for s, _ in lint.collect().por_clave("orphans").items], \
        "la matriz estampada tapó un huérfano — metadata derivada no es un link entrante (#249)"


def test_449_la_categoria_levanta_la_prosa_que_los_testigos_desmienten(toy_vault, capsys):
    """#449 — backlog, no bloqueante: cuál mitad está mal (la prosa o el campo) lo decide quien
    lea, y en el caso 44 medido era el CAMPO el equivocado."""
    cuerpo = ("# p\n\n## Abstract\n\nx\n\n## Vista — Estrella Test\n\n"
              "El PDF en disco es el PREPRINT de arXiv, coherente con `pdf_source: eprint`.\n")
    mk_note(cfg.PAPERS, "2010Reemplazado",
            {"bibcode": "2010Reemplazado", "tags": ["paper"], "stars": ["Estrella Test"],
             "pdf_source": "publisher",
             "pdf_reemplazo": [{"fecha": "2026-09-11", "source": "publisher", "sha": "a",
                                "sha_anterior": "b", "paginas": "33 → 7", "motivo": "m"}]},
            cuerpo)
    mk_note(cfg.PAPERS, "2010Coherente",
            {"bibcode": "2010Coherente", "tags": ["paper"], "stars": ["Estrella Test"],
             "pdf_source": "eprint"}, cuerpo)
    (cfg.PDFS / "test_star").mkdir(parents=True, exist_ok=True)
    for stem in ("2010Reemplazado", "2010Coherente"):          # #645: sin PDF no hay testigos
        (cfg.PDFS / "test_star" / f"{stem}.pdf").write_bytes(b"%PDF")
    _rc, out = run_lint(capsys)
    assert "2010Reemplazado" in out and "los testigos" in out
    assert "2010Coherente" not in out.split("QUÉ DOCUMENTO")[-1].split("\n\n")[0]


# ── #467 · el hueco de `bibtex` deja de ser mudo ────────────────────────────────────────────────

def test_la_nota_SIN_bibtex_tiene_superficie_en_el_lint(toy_vault):
    """#467 — las dos categorías de #397 miran notas que YA tienen `bibtex`, así que la nota sin
    entrada no aparecía en ningún reporte: el lint daba **rc 0** con ella adentro (medido: 17 de
    272, y `bibtex_accessed` poblado en 0 de las 17). Es el lado ciego de D-43/INV-40 — ni siquiera
    había un `(0)` que mirar.

    Y el hueco DECLARADO va aparte del mudo (AUD-207): uno es una decisión registrada con su
    motivo, el otro es indistinguible de «nadie preguntó»."""
    _, _, _, declarado, mudo, _, _ = lint.check_paper_bibtex("2019Pfister", {"title": "X"})
    assert declarado == [] and len(mudo) == 1
    assert "nadie preguntó" in mudo[0][1] and "fetch_bibtex.py --paper 2019Pfister" in mudo[0][1]

    _, _, _, declarado, mudo, _, _ = lint.check_paper_bibtex(
        "2019Pfister", {"title": "X", "sin_bibtex": "JMLR no deposita en Crossref",
                        "bibtex_accessed": "2026-09-15"})
    assert mudo == [] and len(declarado) == 1
    assert "JMLR" in declarado[0][1] and "2026-09-15" in declarado[0][1]

    # con entrada, ninguna de las dos: es la población de las categorías de #397
    _, _, _, declarado, mudo, _, _ = lint.check_paper_bibtex(
        "2019Pfister", {"title": "X", "bibtex": "@article{x}", "bibtex_source": "doi"})
    assert declarado == [] and mudo == []


def test_el_hueco_declarado_sin_fecha_lo_DICE(toy_vault):
    """La fecha es de qué intento produjo ESE motivo (#34): sin ella el campo no puede afirmar un
    snapshot, así que se publica `s/f` en vez de la de hoy."""
    _, _, _, declarado, _, _, _ = lint.check_paper_bibtex("X", {"sin_bibtex": "es una tesis doctoral"})
    assert "s/f" in declarado[0][1]


# ── #471 · el `bibtex` con la revista como macro de AASTeX ─────────────────────────────────────

_BTX_MACRO = ("@ARTICLE{2020aaa...1..1A,\n       author = {{Autor}, A.},\n"
              "      journal = {\\mnras},\n         year = 2020,\n}\n")


def test_el_bibtex_con_macro_de_revista_es_backlog_y_nombra_el_comando(toy_vault, capsys):
    """#471 — sin `aas_macros.sty` el campo compila VACÍO, así que el bloque no se pega y no está
    cerrado (medido: 126 de 219 bloques `ads` en una instancia). Backlog, no bloqueante: la cita
    sigue siendo la oficial, y la salida es re-correr `fetch_bibtex`, que lo cuenta como pendiente
    con la MISMA función."""
    pend, res = lint.check_bibtex_no_pegable("2020aaa...1..1A", {"bibtex": _BTX_MACRO})
    assert [s for s, _ in pend] == ["2020aaa...1..1A"] and res == []
    assert "\\mnras" in pend[0][1]
    assert lint.check_bibtex_no_pegable("x", {"bibtex": _BTX_OK}) == ([], [])
    assert lint.check_bibtex_no_pegable("x", {}) == ([], [])

    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_MACRO, "bibtex_source": "ads", "year": 2020})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "backlog, no frena"
    sec = _seccion(rep, "NO se pega tal cual")
    assert "2020aaa" in sec and "fetch_bibtex.py --paper 2020aaa...1..1A" in sec, rep


# ── #475 · el campo lleno y su hueco declarado no conviven ────────────────────────────────────

def test_bibtex_Y_sin_bibtex_a_la_vez_BLOQUEA(toy_vault, capsys):
    # @inv INV-158
    """#475 — son dos afirmaciones contradictorias sobre el mismo campo, y ninguna de las dos
    categorías vecinas lo veía: «hueco declarado» exige `bibtex` vacío y «no pegable» sólo mira el
    bloque, así que la nota salía en **rc 0** contándose en la categoría equivocada. Lo produce un
    borrado que rehusó con su retorno ignorado (el defecto de #475) y también una edición a mano.
    """
    _, _, _, declarado, mudo, contradictorio, _ = lint.check_paper_bibtex(
        "X", {"bibtex": _BTX_OK, "bibtex_source": "ads", "sin_bibtex": "es una tesis doctoral"})
    assert [s for s, _ in contradictorio] == ["X"]
    assert declarado == [] and mudo == [], "no se cuenta dos veces"
    assert "fetch_bibtex.py --paper X" in contradictorio[0][1]
    assert lint.check_paper_bibtex("X", {"bibtex": _BTX_OK, "bibtex_source": "ads"})[5] == []

    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "ads",
                                  "sin_bibtex": "es una tesis doctoral", "year": 2020})
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0, "bloqueante: un consumidor no puede saber cuál rige"
    assert "2020aaa" in _seccion(rep, "`bibtex` Y `sin_bibtex`"), rep


# ── #473 · las otras dos formas de no pegarse, y la clave repetida ─────────────────────────────

_BTX_CASCARON = ('@book{2010,\n        ISBN = {9780123747266},\n         DOI = {10.1016/b},\n'
                 '   publisher = {Elsevier},\n        year = {2010},\n}\n')
_BTX_MES = ('@article{Yang_2007, title={Un titulo}, author={Yang, F.}, month=July, '
            'year={2007}}\n')


def test_el_cascaron_sin_autor_ni_titulo_es_backlog_QUE_SE_CIERRA_re_corriendo(toy_vault, capsys):
    """#473 — `bibtex` dice `empty author and editor` · `empty title` · `to sort, need author,
    editor, or key`, y la cita se imprime VACÍA. Va a la categoría que re-correr la cadena cierra,
    porque la salida es preguntar de nuevo (y terminar en el hueco declarado si nadie contesta con
    una referencia), no reescribir el bloque acá."""
    pend, res = lint.check_bibtex_no_pegable("2020aaa...1..1A", {"bibtex": _BTX_CASCARON})
    assert res == [] and len(pend) == 1
    assert "sin_autor_ni_titulo" in pend[0][1] and "VACÍA" in pend[0][1]

    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_CASCARON, "bibtex_source": "crossref"})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0, "backlog, no frena"
    assert "2020aaa" in _seccion(rep, "NO se pega tal cual"), rep


def test_el_mes_no_estandar_va_a_la_categoria_que_NO_es_deuda(toy_vault, capsys):
    """#473 — `month=July` hace que `bibtex` avise `string name "july" is undefined` y el mes se
    pierda, pero es lo que Crossref exporta: re-bajarlo devuelve lo mismo. Si contara como
    pendiente, la nota se re-bajaría en cada pasada y su línea quedaría en pantalla para siempre
    —el backlog permanente que #435 midió—, así que va a la categoría que el reporte titula «no es
    deuda» y NOMBRA cómo se pega."""
    pend, res = lint.check_bibtex_no_pegable("2020aaa...1..1A", {"bibtex": _BTX_MES})
    assert pend == [] and len(res) == 1
    assert "mes_no_estandar" in res[0][1] and "@string{july" in res[0][1]

    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_MES, "bibtex_source": "crossref"})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0
    assert "2020aaa" in _seccion(rep, "LO QUE LA FUENTE DA"), rep
    assert "2020aaa" not in _seccion(rep, "NO se pega tal cual"), "no se re-baja: sería un no-op"


def test_la_clave_de_cita_repetida_se_NOMBRA_de_los_dos_lados():
    """#473 — en un `.bib` `bibtex` saltea la segunda entrada y esa referencia NO se imprime
    (medido: 257 `\\bibitem` sobre 259). Se nombra a las DOS notas, porque cuál renombrar lo decide
    quien pega; una clave usada una sola vez no es hallazgo."""
    hall = lint.check_bibtex_claves_repetidas({"Hyv_rinen_1998": ["1998Hyvarinen",
                                                                 "1998HyvarinenICANN"],
                                               "Mayor_1995": ["1995Natur.378..355M"]})
    assert sorted(s for s, _ in hall) == ["1998Hyvarinen", "1998HyvarinenICANN"]
    assert "1998HyvarinenICANN" in dict(hall)["1998Hyvarinen"]
    assert lint.check_bibtex_claves_repetidas({}) == []


def test_498_ground_truth_sin_su_ficha_es_el_espejo_INVERSO_de_70(toy_vault):
    """⛔ #498 — el barrido de #70 va ficha→GT, así que un `raw/ground_truth/<slug>.json` colgado
    —la estrella se borró, o el ingest quedó a medias— no lo mira NADIE: es un snapshot de NEA que
    nadie publica y que ninguna nota cita.

    Vivía como un `xfail(strict=True)` del tier 2 sobre el hueco de la bóveda SEMILLA (`ds_tuc`),
    o sea un hecho de UNA bóveda codificado en el gate que corre contra OTRA: en una instancia sana
    el test pasaba y el tier 2 se ponía rojo **por haberse arreglado** (XPASS strict). Acá viaja y
    se mide donde esté, con su población declarada (INV-40)."""
    import json as _j
    cfg.GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    cfg.STARS.mkdir(parents=True, exist_ok=True)
    (cfg.GROUND_TRUTH / "gj_581.json").write_text(_j.dumps({"slug": "gj_581"}), encoding="utf-8")
    mk_note(cfg.STARS, "gj_581", {"name": "GJ 581", "slug": "gj_581", "tags": ["star"]}, "# x\n")
    assert lint.check_gt_without_star() == ([], 1), "con su ficha NO es hallazgo, y la población se declara"
    (cfg.GROUND_TRUTH / "ds_tuc.json").write_text(_j.dumps({"slug": "ds_tuc"}), encoding="utf-8")
    hall, pob = lint.check_gt_without_star()
    assert pob == 2 and [h[0] for h in hall] == ["ds_tuc"], hall
    assert "make_notes.py ds_tuc" in hall[0][1], "el backlog nombra la salida ejecutable"


def test_503_institucional_es_vocabulario_y_como_venue_exige_bibtex_url(toy_vault, capsys):
    """#503 — la exportación que publica la INSTITUCIÓN de los autores (Pure, DSpace, la página del
    laboratorio) es un carril propio, no `venue`: declararla `venue` publica una procedencia falsa.
    La pega una persona, así que lleva el contrato de `venue`: sin `bibtex_url` bloquea."""
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "institucional"})
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "bibtex_url" in _seccion(rep, "sin `bibtex_source`"), rep
    assert "bibtex_source" not in _seccion(rep, "Valor fuera de un vocabulario CERRADO"), rep
    _paper_con_bibtex(toy_vault, {"bibtex": _BTX_OK, "bibtex_source": "institucional",
                                  "bibtex_url": "https://research.aalto.fi/en/publications/x"})
    rc, rep = run_lint_reporte(capsys)
    assert rc == 0 and "2020aaa" not in _seccion(rep, "sin `bibtex_source`"), rep


def test_502_la_WARN_revisada_se_FIRMA_por_bloque_y_vuelve_si_el_bloque_cambia(toy_vault, capsys):
    # @inv INV-167
    """#502 — una WARN «se revisa a mano» tiene que tener dónde firmarse la revisión: si no, el hit
    revisado y descartado se lista igual que el que nadie miró (medido: 25 de 25 fugas eran el
    parámetro del propio paper, citado con página). La firma es `(categoria, ancla)` y el ancla
    hashea el BLOQUE: si la prosa cambia, la firma deja de cubrir y el hit vuelve."""
    import re as _re
    cuerpo = "La perilla ξ de la ec. 33 regula el peso de las variables.\n"
    mk_note(toy_vault.CONCEPTS / "methods", "nota", {"tags": ["methods"]}, cuerpo)
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    fuga = _seccion(rep, "Fuga de implementación")
    m = _re.search(r"ancla `([0-9a-f]{10})`", fuga)
    assert m, fuga
    firma = [{"categoria": "impl_leaks", "ancla": m.group(1),
              "motivo": "la perilla es el parámetro ξ del paper, citado con página"}]
    mk_note(toy_vault.CONCEPTS / "methods", "nota",
            {"tags": ["methods"], "warn_revisada": firma}, cuerpo)
    rc, rep = run_lint_reporte(capsys)
    assert "perilla" not in _seccion(rep, "Fuga de implementación"), rep
    assert "parámetro ξ" in _seccion(rep, "REVISADO y firmado"), rep
    # la prosa cambia → la firma ya no cubre, el hit vuelve y la firma se nombra huérfana
    mk_note(toy_vault.CONCEPTS / "methods", "nota",
            {"tags": ["methods"], "warn_revisada": firma},
            "La perilla del pipeline se ajusta así.\n")
    rc, rep = run_lint_reporte(capsys)
    assert "perilla" in _seccion(rep, "Fuga de implementación"), rep
    assert m.group(1) in _seccion(rep, "`warn_revisada` que no corresponde"), rep


def test_502_warn_revisada_sin_motivo_o_con_categoria_ajena_NO_exime(toy_vault, capsys):
    # @inv INV-167
    """#502 — forma dura (D-58, como `segunda_mano_revisada`): sin `motivo`, o con una categoría que
    no es una de las tres WARN de juicio, la firma no exime nada y la nota se reporta."""
    mk_note(toy_vault.CONCEPTS / "methods", "nota",
            {"tags": ["methods"],
             "warn_revisada": [{"categoria": "wikilinks_rotos", "ancla": "abcdef0123",
                                "motivo": "x"}]},
            "La perilla del contraste.\n")
    link_from_log(toy_vault, "nota")
    rc, rep = run_lint_reporte(capsys)
    assert "perilla" in _seccion(rep, "Fuga de implementación"), rep
    assert "wikilinks_rotos" in rep, rep


def test_AUD411_min_facets_mayor_que_las_facetas_es_lente_rota(toy_vault):
    """AUD-411 — `min_facets: 3` sobre 2 facetas: ningún paper puede ser core. `combination_rule`
    ya lo sabía (AUD-143) y el lint no lo llamaba, así que cerraba limpio offline.
    @inv INV-150"""
    obj = cfg.load_objective()
    write_yaml(cfg.OBJECTIVE_YAML, {**obj, "relevance": {
        "facets": {"rv": "radial velocit", "act": "activity"}, "min_facets": 3}})
    filas = lint.check_lens_broken(None)
    assert len(filas) == 1 and "min_facets" in filas[0][1], filas


def test_AUD412_vistas_nulo_declara_el_campo(toy_vault):
    """AUD-412 — `vistas:` sin valor DECLARA el campo (INV-153): no puede apagar el chequeo de
    reclamos que `vistas: []` sí mantiene. @inv INV-153"""
    def _reclamos(fm):
        return lint.check_paper_views("p", fm, "", {}, None, {}, {})[7]
    assert _reclamos({"stars": ["tau Cet"], "vistas": []}), "control: la lista vacía reporta"
    assert _reclamos({"stars": ["tau Cet"], "vistas": None}), "`vistas:` nulo también"
    assert _reclamos({"stars": ["tau Cet"]}), "y la clave AUSENTE también (#669)"


# ── AUD-443 · lo que quedaba inline en `collect`, con su test directo (paso 5 de #396) ───────────

def _sweep(**over):
    """A minimal `NoteSweep` over the toy vault (the lookups empty unless overridden)."""
    base = dict(names=set(), fulltext=set(), refs_dir=str(cfg.RAW / "refs"), refs_stems=set(),
                leak_patterns=lint.IMPL_LEAK_RE, concept_slugs=set(),
                alias_idx=lint.alias_index_cache(), pdf_on_disk={},
                theme_index=lint.theme_lookups()[0], themes_by_subject={},
                sources_for=lint.source_lookup({}), incoming={})
    return lint.NoteSweep(**{**base, **over})


def test_check_merge_ours_driver_un_hallazgo_por_clon_y_el_ilegible_NO_EVALUADO(monkeypatch):
    """#390 — el driver registrado es UNA decisión del clon: un hallazgo nombrando los patrones, no
    uno por patrón; y el `.gitattributes` ilegible es *no evaluado* (D-43), nunca un cero."""
    monkeypatch.setattr(lint, "merge_ours_driver_risk", lambda: (["a.md", "b.md"], None))
    hallazgos, no_eval = lint.check_merge_ours_driver()
    assert len(hallazgos) == 1 and hallazgos[0][0] == "merge.ours.driver" and no_eval == []
    assert "2 patrón(es)" in hallazgos[0][1]
    monkeypatch.setattr(lint, "merge_ours_driver_risk", lambda: ([], "ilegible"))
    assert lint.check_merge_ours_driver() == ([], [("driver de `merge=ours`", "ilegible")])
    monkeypatch.setattr(lint, "merge_ours_driver_risk", lambda: ([], None))
    assert lint.check_merge_ours_driver() == ([], [])


def test_check_pdf_provenance_nombra_el_carril_o_dice_que_no_hay(toy_vault, monkeypatch):
    """#479 — sólo el PDF EN DISCO con `pdf_source` vacío es hallazgo, y el mensaje depende de si
    hay un carril de config donde declararlo."""
    disco = {"2020X": "/x.pdf"}
    assert lint.check_pdf_provenance("2020X", {}, {}) == [], "sin PDF en disco no hay qué declarar"
    assert lint.check_pdf_provenance("2020X", {"pdf_source": "eprint"}, disco) == []
    monkeypatch.setattr(cfg, "config_rail", lambda k: None)
    assert "sin item de config" in lint.check_pdf_provenance("2020X", {}, disco)[0][1]
    monkeypatch.setattr(cfg, "config_rail", lambda k: "RIEL")
    assert "declaralo en RIEL" in lint.check_pdf_provenance("2020X", {"pdf_source": " "}, disco)[0][1]


def test_check_stale_verification_sin_git_es_NO_EVALUADO_solo_para_los_fechados(monkeypatch):
    """D-43/#56 — sin git, el bloque fechado no se puede comparar y se DICE; el gate es fino: sin
    bloques fechados el chequeo es evaluable y no le pregunta a git."""
    monkeypatch.setattr(lint, "git_out", lambda *a: None)
    stale, no_eval, evaluable = lint.check_stale_verification([("n.md", "2026-01-01")])
    assert (stale, evaluable) == ([], False) and "1 nota(s)" in no_eval[0][0]
    stale, no_eval, evaluable = lint.check_stale_verification([("n.md", None)])
    assert evaluable and no_eval == [] and stale, "el bloque sin fecha se reporta igual"
    monkeypatch.setattr(lint, "git_out", lambda *a: ".git")
    monkeypatch.setattr(lint, "last_change_dates", lambda fs: {"n.md": "2026-03-01"})
    stale, no_eval, evaluable = lint.check_stale_verification([("n.md", "2026-01-01")])
    assert evaluable and no_eval == [] and len(stale) == 1


def test_check_note_devuelve_por_clave_y_alimenta_los_indices(toy_vault):
    """AUD-443 — el barrido de UNA nota devuelve `{clave: hallazgos}` y alimenta los índices
    cruzados de `sweep`; la ref de diseño corta después del schema (sus links son ejemplos)."""
    sw = _sweep()
    papel = str(cfg.PAPERS / "2020X.md")
    out = lint.check_note("2020X", papel, "---\ntitle: x\n---\n# x\n", {"title": "x"}, sw)
    assert any("sin `tags: [paper]`" in m for _s, m in out["fm_broken"]), out.get("fm_broken")
    assert sw.kinds["2020X"] == []
    conc = str(cfg.CONCEPTS / "methods" / "c.md")
    out = lint.check_note("c", conc, "---\ntags: [concept]\n---\n# c\n\nprosa\n",
                          {"tags": ["concept"]}, sw)
    assert out["coverage"] and "sin citas" in out["coverage"][0][1]
    ref = str(cfg.RAW / "refs" / "r.md")
    out = lint.check_note("r", ref, "---\ntags: [x]\n---\n[[roto]]\n", {"tags": ["x"]}, sw)
    assert "broken" not in out, "las refs de diseño no cuentan sus links salientes"


def test_check_paper_note_hallazgos_del_paper_e_indice_de_claves(toy_vault):
    """AUD-443 — lo propio de una nota de paper: la retracción, la procedencia del PDF en disco, y
    la clave de cita que alimenta el índice cruzado de #473."""
    sw = _sweep(pdf_on_disk={"2020X": "/x.pdf"})
    fm = {"tags": ["paper"], "retracted": True, "bibtex": "@article{Clave_2020,\n title={t}\n}",
          "bibtex_source": "ads"}
    out = lint.check_paper_note("2020X", str(cfg.PAPERS / "2020X.md"), fm, "# x\n", "# x\n", sw)
    assert out["retracted"] and out["pdf_sin_procedencia"]
    assert sw.bibtex_por_clave == {"Clave_2020": ["2020X"]}


def test_scan_fulltext_separa_el_ilegible_y_hashea_una_vez(toy_vault):
    """AUD-443 — una sola lectura por `.txt`: el casi vacío sale ilegible, el sano no, y los dos
    entran al índice de verificabilidad y al hash de fuente (D-20)."""
    d = cfg.RAW / "fulltext" / "s"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020V.txt").write_text("", encoding="utf-8")
    (d / "2020S.txt").write_text("Una prosa legible de sobra. " * 200, encoding="utf-8")
    files, stems, illegible, hashes, divergent, _covers = lint.scan_fulltext()
    assert stems == {"2020V", "2020S"} and set(hashes) == stems and divergent == []
    assert [p for p, _why in illegible] == ["fulltext/s/2020V.txt"]


def test_suppressed_keys_cada_config_ilegible_suprime_lo_suyo(monkeypatch):
    """D-43/INV-87 — con una config ilegible, sus categorías no muestran un cero que nadie midió;
    cada config suprime SÓLO las que dependen de ella. #628 — por CLAVE, no por prefijo de título:
    un prefijo («Áreas de `concepts/` no declaradas») ya no matcheaba nada."""
    for f in ("stars_error", "themes_error", "objective_error"):
        monkeypatch.setattr(cfg, f, lambda: None)
    assert lint.suppressed_keys(True) == set()
    assert lint.suppressed_keys(False) == {"stale_verif"}
    monkeypatch.setattr(cfg, "themes_error", lambda: "roto")
    assert "cadena_incompleta" in lint.suppressed_keys(True)
    monkeypatch.setattr(cfg, "themes_error", lambda: None)
    monkeypatch.setattr(cfg, "objective_error", lambda: "roto")
    assert lint.suppressed_keys(True) == {"objective_warn", "undeclared_areas", "lente_desync",
                                          "lente_rota", "faceta_sin_frontera"}


def test_628_toda_clave_suprimible_es_una_categoria(toy_vault, monkeypatch):
    """#628 — una clave suprimida que no existe es un no-evaluado que nadie ve: `collect` rehúsa."""
    for f in ("stars_error", "themes_error", "objective_error"):
        monkeypatch.setattr(cfg, f, lambda: "roto")
    claves = {c.clave for c in lint.collect().categorias}
    assert lint.suppressed_keys(False) <= claves
    monkeypatch.setattr(lint, "suppressed_keys", lambda _e: {"no_existe"})
    with pytest.raises(RuntimeError, match="no_existe"):
        lint.collect()


def test_collect_rehusa_el_hallazgo_bajo_una_clave_sin_categoria(toy_vault, monkeypatch):
    """AUD-443 — los hallazgos se juntan por `Categoria.clave`: una clave que ninguna categoría
    declara se vaciaría en silencio, así que `collect` la nombra y no publica."""
    mk_note(cfg.CONCEPTS / "methods", "c", {"tags": ["concept"]}, "# c\n")
    monkeypatch.setattr(lint, "check_note", lambda *a: {"coverage": [("c", "m")]})
    assert lint.collect().por_clave("coverage").items == (("c", "m"),), "control: clave declarada"
    monkeypatch.setattr(lint, "check_note", lambda *a: {"clave_inexistente": [("c", "m")]})
    with pytest.raises(RuntimeError, match="clave_inexistente"):
        lint.collect()


def test_vistas_en_cuerpo_no_confunde_sujetos_prefijo():
    """#506: `ica` e `ica-ruido` son dos sujetos. El lector del lint no pasa por `section_start` y
    ya los separaba; esto lo fija, para que `vistas[] ↔ cuerpo` vea la vista de `ica` que falta."""
    t = "# X\n\n## Vista — ica-ruido\n\nprosa\n"
    assert lint.vistas_en_cuerpo(t, {"ica"}) == {"ica-ruido"}
    assert lint.vistas_en_cuerpo(t + "\n## Vista — ica (2026-08-27)\n\nmás\n",
                                 {"ica"}) == {"ica", "ica-ruido"}


# ── #512 · el preprint aceptado se reporta APARTE ────────────────────────────
def test_512_eprint_aceptado_sale_aparte_y_no_como_deuda(toy_vault):
    """El `eprint` sobre bibcode publicado CON `acepta_preprint` es una decisión registrada: va a
    su propia categoría (AUD-207), no a la deuda de #298; sin aceptación, el hallazgo nombra las dos
    salidas (reemplazar por el editor o aceptar)."""
    paper_extraido(toy_vault, "2014MNRAS.437.3540F", pdf_source="eprint")
    paper_extraido(toy_vault, "2014ApJ...793L..24R", pdf_source="eprint")
    r = lint.collect()
    deuda = dict(r.por_clave("version_publicada").items)
    assert "--acepta-preprint 2014MNRAS.437.3540F" in deuda["2014MNRAS.437.3540F"]
    assert "replace_pdf.py 2014MNRAS.437.3540F" in deuda["2014MNRAS.437.3540F"]

    stars = yaml.safe_load(toy_vault.STARS_YAML.read_text(encoding="utf-8"))
    stars["Estrella Test"]["acepta_preprint"] = [
        {"bibcode": "2014MNRAS.437.3540F", "motivo": "OUP 403", "fecha": "2026-09-23"}]
    write_yaml(toy_vault.STARS_YAML, stars)
    r = lint.collect()
    assert set(dict(r.por_clave("version_publicada").items)) == {"2014ApJ...793L..24R"}
    [(stem, msg)] = r.por_clave("preprint_aceptado").items
    assert stem == "2014MNRAS.437.3540F" and "`test_star`" in msg
    assert r.por_clave("preprint_aceptado").severidad == lint.SEV_BACKLOG


def test_512_acepta_preprint_mal_formado_no_tumba_el_lint(toy_vault):
    stars = yaml.safe_load(toy_vault.STARS_YAML.read_text(encoding="utf-8"))
    stars["Estrella Test"]["acepta_preprint"] = ["2014MNRAS.437.3540F"]
    write_yaml(toy_vault.STARS_YAML, stars)
    no_eval = dict(lint.collect().por_clave("not_evaluated").items)
    assert "acepta_preprint" in no_eval


def test_is_instance_es_el_remote_upstream(monkeypatch):
    # @inv INV-68 — #687: the one test that exercises `is_instance` (AUD-212 sweep)
    """#517 — la instancia se reconoce por el remote `upstream`; el template (sólo `origin`) y el
    clon sin git no lo son. Una sola lectura de remotes para #390 y #517 (`git_remotes`)."""
    for remotes, esperado in [("origin\nupstream\n", True), ("origin\n", False), (None, False)]:
        monkeypatch.setattr(lint, "git_out", lambda *a, r=remotes: r)
        assert lint.is_instance() is esperado, remotes


def test_pending_con_el_PDF_en_disco_no_pide_la_fuente(toy_vault):
    """#513 — el lint cruza `pending_source` contra el disco: la fuente que YA llegó no se pide
    de nuevo, se nombra el comando que saca la marca."""
    (toy_vault.PDFS / "gj_581").mkdir(parents=True, exist_ok=True)
    (toy_vault.PDFS / "gj_581" / "2009Z.pdf").write_bytes(b"%PDF")
    fm = {"pending_source": "adquisicion", "pending_motivo": "m", "doi": "10.1/x"}
    _, pend, _, _ = lint.check_paper_pending("2009Z", fm)
    assert "YA está en disco" in pend[0][1] and "--restamp-pdf-links" in pend[0][1]
    _, pend, _, _ = lint.check_paper_pending("2009Otro", fm)
    assert "proveer la fuente" in pend[0][1]


def test_531_el_txt_que_empieza_con_la_CARATULA_de_HAL_es_backlog(toy_vault, capsys):
    # @inv INV-168
    """#531 — la red bajo el rehúso de `replace_pdf`: un PDF que entró antes con la carátula de HAL
    deja su `.txt` empezando por ella. Sólo la PRIMERA página: HAL citado más adelante no cuenta."""
    from conftest import mk_note
    for bib, txt in (("2014S", "HAL Id: hal-01441972\nTo cite this version:\n\fA&A 1"),
                     ("2015T", "A&A 1\fReferences: archives-ouvertes.fr")):
        mk_note(toy_vault.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["Estrella Test"]},
                "## Abstract\nx\n")
        (cfg.FULLTEXT / "test_star").mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / "test_star" / f"{bib}.txt").write_text(txt, encoding="utf-8")
    rc, rep = run_lint_reporte(capsys)
    sec = _seccion(rep, "CARÁTULA de un repositorio")
    assert "2014S" in sec and "HAL Id" in sec and "2015T" not in sec, sec
    assert '--reason "' in sec, "#657 — `--reason` sin valor: argparse rechaza el comando impreso"


def test_531_check_repository_cover_lee_SOLO_la_primera_pagina_de_cada_txt(toy_vault):
    """El test directo de `check_repository_cover` (#396), sobre lo que `scan_fulltext` detecta en
    su lectura única: una línea por `.txt` con carátula, bajo cada slug donde vive, y nada si HAL
    aparece después del primer salto de página."""
    for slug in ("a", "b"):
        (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / slug / "2014S.txt").write_text("To cite this version:\n\fA&A", encoding="utf-8")
    (cfg.FULLTEXT / "a" / "2015T.txt").write_text("A&A\fHAL Id: hal-1", encoding="utf-8")
    covers = lint.scan_fulltext()[5]
    assert [m.split("`")[1] for _, m in lint.check_repository_cover(covers)] == ["a/2014S.txt",
                                                                                 "b/2014S.txt"]


def test_535_la_deuda_de_sueltos_de_un_cierre_viejo_se_reporta(toy_vault):
    """#535 — `_repaginado` sin `alcance` y con localizadores sueltos: la deuda sigue abierta para
    ellos, y el lint la lista con el comando que emite sólo los sueltos."""
    d = cfg.EXTRACCION / "gj_581"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2010V.json").write_text(json.dumps({"bibcode": "2010V", "salvedades": ["App. A (p. 33): x."],
                                              "_repaginado": {"fecha": "2026-09-01"}}), encoding="utf-8")
    (d / "2011W.json").write_text(json.dumps({"bibcode": "2011W", "salvedades": ["App. A (p. 33): x."],
                                              "_repaginado": {"fecha": "2026-09-01",
                                                              "alcance": "sueltos"}}), encoding="utf-8")
    out, poblacion = lint.check_depaginated_extractions()
    assert poblacion == 2 and [e for e, _ in out] == ["gj_581/2010V"], out
    assert "1 localizador(es) suelto(s)" in out[0][1]


def test_AUD500_un_concepto_que_solo_se_linkea_a_si_mismo_es_huerfano(toy_vault):
    """AUD-500 / INV-163 — huérfana es la nota «que ningún link alcanza»; un auto-link no la alcanza
    desde afuera, y contarlo como entrante la sacaba del bloqueante."""
    mk_note(toy_vault.CONCEPTS / "methods", "suelta", {"tags": ["concept"], "name": "suelta"},
            "ver [[suelta]]\n")
    huerfanas = [s for s, _ in lint.collect().por_clave("orphans").items]
    assert "suelta" in huerfanas, huerfanas
    assert "suelta" not in [t for _s, t in lint.collect().por_clave("broken").items], \
        "el auto-link no es un link roto"


def test_AUD502_bibtex_Y_sin_bibtex_no_se_cuenta_ademas_como_no_pegable():
    """AUD-502 / INV-158 — la contradicción bloquea «sin contarse en ninguna de las dos categorías
    vecinas»: con `sin_bibtex` al lado, el bloque no pegable ya está en `bibtex_hueco_contradictorio`
    y `fetch_bibtex --paper` resuelve las dos a la vez."""
    fm = {"bibtex": _BTX_MACRO, "bibtex_source": "ads", "sin_bibtex": "no hay exportación"}
    assert [s for s, _ in lint.check_paper_bibtex("2020aaa...1..1A", fm)[5]] == ["2020aaa...1..1A"]
    assert lint.check_bibtex_no_pegable("2020aaa...1..1A", fm) == ([], [])


# ── #556 · agregación de fuentes sin la marca `inferencia` en la prosa de la síntesis ──────────

def test_556_la_agregacion_sin_marca_ni_cita_propia_es_WARN_y_las_exenciones_son_estructurales():
    """#556 — cinco agregaciones sin marca en una ficha que declaraba «no hace lecturas propias», y
    ninguna red las miraba: el preflight de #490 sólo ve líneas que agregó un corrector. Por
    ORACIÓN: la que lleva su `[[bibcode]]` está atribuida."""
    def hits(texto):
        return [m for _s, m in lint.check_unmarked_aggregation("n", texto, 0)]
    assert len(hits("Las mediciones del corpus van de ~36 a ~40 d.\n")) == 1
    h = hits("Intro [[2020A]].\n\nDos fuentes independientes dan un ciclo de 8 años.\n")
    assert len(h) == 1 and h[0].startswith("L3:"), h
    for exento in ("Las mediciones del corpus van de 36 a 40 d [[2020A]].",       # cita propia
                   "El corpus no la sostiene. Sale de dos lecturas (inferencia de [[2020A]], "
                   "[[2021B]]).",                                                 # bloque marcado
                   "> El corpus no la sostiene.",                                  # blockquote
                   "| Eje | el corpus dice | x |",                                   # fila
                   "Lo que el corpus dice sobre su origen:",                       # introductor
                   "_Una fila por paper donde las fuentes no coinciden._"):        # plantilla
        assert hits(exento + "\n") == [], exento
    # el introductor que YA afirma la agregación no está exento (validación en la instancia: la
    # única de las cinco del issue que el chequeo no veía)
    assert len(hits("**Ciclo.** Dos fuentes independientes dan un ciclo de ~8 años:\n")) == 1
    assert hits("## Huecos\n\nEl corpus no trae nada de 2020.\n") == [], "Huecos declara su alcance"
    assert hits("## Papers\n\nel corpus entero\n") == [], "sección estampada"
    # y sólo en notas de entidad: un paper no sintetiza varias fuentes
    assert lint.warn_hits("n", "El corpus no la sostiene.\n", 0, [],
                          cfg.PAPERS / "n.md")["agregacion_sin_inferencia"] == []
    assert lint.warn_hits("n", "El corpus no la sostiene.\n", 0, [],
                          cfg.STARS / "n.md")["agregacion_sin_inferencia"]


def test_check_unsynthesized_by_subject_mide_el_PAR_con_reclamo_directo(toy_vault):
    """#559 — el paper citado en la ficha A y reclamado por B, que no lo cita ni lo declara, era
    deuda en el roll-up de B e invisible para el lint (medido: 12 pares, lint 0). Por reclamo
    DIRECTO: la pertenencia a un tema sólo por `methods` es roll-up, no prosa."""
    write_yaml(cfg.STARS_YAML, {"Estrella A": {"slug": "a"}, "Estrella B": {"slug": "b"}})
    write_yaml(cfg.THEMES_YAML, {"gls": {"title": "GLS", "concept": "gls", "area": "methods"}})
    mk_note(cfg.STARS, "a", {"tags": ["star"], "name": "Estrella A"}, "lo sintetiza [[2020P]]\n")
    mk_note(cfg.STARS, "b", {"tags": ["star"], "name": "Estrella B"}, "no lo cita\n")
    mk_note(cfg.CONCEPTS / "methods", "gls", {"tags": ["methods"]}, "tampoco\n")
    fm = {"tags": ["paper"], "bibcode": "2020P", "stars": ["Estrella A", "Estrella B"],
          "methods": ["gls"]}
    mk_note(cfg.PAPERS, "2020P", fm, "# p\n")
    fms = {"2020P": fm}
    filas, no_eval = lint.check_unsynthesized_by_subject(fms, set())
    assert no_eval == [] and len(filas) == 1 and "`Estrella B`" in filas[0][1], filas
    assert lint.check_unsynthesized_by_subject(fms, {"2020P"})[0] == [], "ya reportado por nota"
    # un sujeto declarado SIN nota todavía no tiene prosa que pueda citarlo: no es este hallazgo
    write_yaml(cfg.STARS_YAML, {"Estrella A": {"slug": "a"}, "Estrella B": {"slug": "b"},
                                "Estrella C": {"slug": "c"}})
    sin_nota = {**fm, "stars": ["Estrella A", "Estrella B", "Estrella C"]}
    assert [m.split("`")[1] for _s, m in lint.check_unsynthesized_by_subject(
        {"2020P": sin_nota}, set())[0]] == ["Estrella B"]
    declarado = {**fm, "no_sintetizado": [{"sujeto": "Estrella B", "motivo": "fila de muestra"}]}
    assert lint.check_unsynthesized_by_subject({"2020P": declarado}, set())[0] == []
    for malo in ("<motivo>", "true", "", True):     # AUD-566: sin motivo el par sigue siendo deuda
        pelado = {**fm, "no_sintetizado": [{"sujeto": "Estrella B", "motivo": malo}]}
        assert len(lint.check_unsynthesized_by_subject({"2020P": pelado}, set())[0]) == 1, malo
    # pasado el filtro barato (hay UN candidato en B), el loop sigue descartando: el sintetizado
    # en B, el que ya reportó el chequeo por nota, y el que el tema reclama sólo por `methods`
    mk_note(cfg.STARS, "b", {"tags": ["star"], "name": "Estrella B"}, "cita [[2021S]]\n")
    sint = {**fm, "bibcode": "2021S", "stars": ["Estrella B"]}
    ya_rep = {**fm, "bibcode": "2022Y", "stars": ["Estrella B"]}
    varios = {"2020P": fm, "2021S": sint, "2022Y": ya_rep}
    for st, f_ in varios.items():
        mk_note(cfg.PAPERS, st, f_, "# p\n")
    filas = lint.check_unsynthesized_by_subject(varios, {"2022Y"})[0]
    assert sorted(st for st, _m in filas) == ["2020P"], filas
    assert all("`gls`" not in m for _s, m in filas), "tema sólo por `methods`: roll-up, no prosa"
    mk_note(cfg.STARS, "b", {"tags": ["star"], "name": "Estrella B"}, "no lo cita\n")
    # por `thesis_links` el tema SÍ lo reclama directamente
    conlink = {**fm, "thesis_links": ["gls"]}
    filas = lint.check_unsynthesized_by_subject({"2020P": conlink}, set())[0]
    assert sorted(m.split("`")[1] for _s, m in filas) == ["Estrella B", "gls"], filas
    # el tema pasa el filtro por un paper con `thesis_links`; el que sólo usa el método no entra
    solo_m = {**fm, "bibcode": "2023M", "stars": []}
    mk_note(cfg.PAPERS, "2023M", solo_m, "# p\n")
    filas = lint.check_unsynthesized_by_subject({"2020P": conlink, "2023M": solo_m}, set())[0]
    assert "2023M" not in {st for st, _m in filas}, filas


def test_558_par_tema_por_methods_pide_decision_y_la_cola_se_lista_con_fecha(toy_vault):
    """#558 — el paper que llega a un tema por `methods` desde otro sujeto nacía sin decisión
    (medido: 72 pares en 4 temas). `no_sintetizado` o `cola_tema` lo cierran; la cola se ve."""
    write_yaml(cfg.STARS_YAML, {"Estrella S": {"slug": "s"}})
    write_yaml(cfg.THEMES_YAML, {"gls": {"title": "GLS", "concept": "gls", "area": "methods"}})
    mk_note(cfg.CONCEPTS / "methods", "gls", {"tags": ["methods"]}, "sin citas\n")
    fm = {"tags": ["paper"], "bibcode": "2026P", "stars": ["Estrella S"], "methods": ["gls"]}
    mk_note(cfg.PAPERS, "2026P", fm, "# p\n")
    sin, cola, ne = lint.check_theme_pairs({"2026P": fm})
    assert ne == [] and cola == [] and [s for s, _m in sin] == ["2026P"] and "`gls`" in sin[0][1]
    en_cola = {**fm, "cola_tema": [{"tema": "gls", "fecha": "2026-09-28", "motivo": "aporta"}]}
    sin, cola, _ne = lint.check_theme_pairs({"2026P": en_cola})
    assert sin == [] and cola == [("2026P", "en cola de `gls` desde 2026-09-28: aporta")]
    no_ap = {**fm, "no_sintetizado": [{"sujeto": "gls", "motivo": "sólo lo usa"}]}
    assert lint.check_theme_pairs({"2026P": no_ap})[0] == []
    # por `thesis_links` es reclamo directo: eso es #559, no esta categoría — aun cuando el tema
    # pasa el filtro barato por OTRO paper que sí llega sólo por `methods`
    otro = {**fm, "bibcode": "2027Q"}
    mk_note(cfg.PAPERS, "2027Q", otro, "# p\n")
    sin = lint.check_theme_pairs({"2026P": {**fm, "thesis_links": ["gls"]}, "2027Q": otro})[0]
    assert [s for s, _m in sin] == ["2027Q"], sin
    roto = {**fm, "cola_tema": "gls"}
    assert "forma inválida" in lint.check_theme_pairs({"2026P": roto})[1][0][1]
    # el ítem es el PAPER: `--cierre <estrella>` frena en los pares que crearon sus papers
    assert lint.collect().por_clave("par_tema_sin_decidir").severidad == lint.SEV_CIERRE


def test_check_no_sintetizado_citado_cruza_la_escotilla_contra_la_prosa(toy_vault):
    """#574 — `no_sintetizado[X]` afirma «la nota de X no sintetiza este paper»; si la nota lo cita
    en prosa, la escotilla miente y el roll-up lo resolvía a favor de la cita en silencio (medido:
    9 pares en una instancia). `no_vista[X]` + cita no es contradicción y no se reporta."""
    write_yaml(cfg.STARS_YAML, {"Estrella A": {"slug": "a"}, "Estrella B": {"slug": "b"}})
    write_yaml(cfg.THEMES_YAML, {"gls-x": {"title": "GLS", "concept": "gls", "area": "methods"}})
    mk_note(cfg.STARS, "a", {"tags": ["star"], "name": "Estrella A"}, "lo sintetiza [[2020P]]\n")
    mk_note(cfg.STARS, "b", {"tags": ["star"], "name": "Estrella B"},
            "no lo cita\n\n## Papers\n\n| [[2020P]] |\n")
    mk_note(cfg.CONCEPTS / "methods", "gls", {"tags": ["methods"]}, "ver [[2020P]]\n")

    def run(ns, **extra):
        return lint.check_no_sintetizado_citado({"2020P": {"no_sintetizado": ns, **extra}})
    filas = run([{"sujeto": "Estrella A", "motivo": "no aporta"}])
    assert [s for s, _m in filas] == ["2020P"] and "`Estrella A`" in filas[0][1], filas
    assert run([{"sujeto": "Estrella B", "motivo": "m"}]) == [], "la tabla estampada no es prosa"
    assert len(run([{"sujeto": "gls", "motivo": "m"}])) == 1, "el tema, por su `concept`"
    assert run("escalar viejo") == [], "la forma rota la reporta `fm_broken`"
    assert run(None, no_vista=[{"sujeto": "Estrella A", "motivo": "m"}]) == [], "no_vista no es esto"
    assert lint.check_no_sintetizado_citado({}) == []
    write_yaml(cfg.STARS_YAML, {"Estrella A": {"slug": "a"}, "Estrella C": {"slug": "c"}})
    assert run([{"sujeto": "Estrella C", "motivo": "m"}]) == [], "sujeto sin nota: nada que citar"


def test_574_core_con_vista_fechada_y_methods_vacio_no_es_sin_extraer(toy_vault):
    """#574 (b) — «sin extraer» es `cfg.note_has_reading`, la regla del roll-up: la vista fechada
    es lectura aunque `methods` esté vacío; el lint repetía el falso «sin extraer»."""
    fm = {"methods": [], "vistas": [{"sujeto": "x", "tipo": "star", "fecha": "2026-01-01"}]}
    extracted: list = []
    inc, *_x = lint.check_paper_coverage("2020X", fm, {}, {"2020X": "x"}, {}, extracted)
    assert inc == [] and [s for s, _m in extracted] == ["2020X"], (inc, extracted)
    inc, *_x = lint.check_paper_coverage("2020X", {"vistas": [{"sujeto": "x", "tipo": "star"}]},
                                         {}, {"2020X": "x"}, {}, [])
    assert len(inc) == 1 and "sin extraer" in inc[0][1], "el stub sin fecha no es lectura"


def test_577_la_prosa_de_la_subseccion_que_NO_CIERRA_se_reporta(toy_vault):
    """#577 — #430 garantiza que el triage no se pierda, no que esté entero. Los cuatro cierres
    medidos en la instancia (dos de `rv-doppler`, uno de `harps-drs`, uno de `ica-ruido`) se
    reportan; la sub-sección bien cerrada, el «ninguna» pelado y el pendiente, no."""
    filas = [lb.Row(n="1", claim="c", bibcode="2020A", verdict="soportada",
                     anchor="a" * 10, source_hash="b" * 10, condition="—", source_kind="pdf")]
    frags = lb.verif_subsection_lines(filas, "")

    def _bloque(inf, omi, cond):
        return ("## Verificación de citas (2026-03-01)\n\n"
                f"Inferencias declaradas {frags['Inferencias declaradas']}: {inf}\n\n"
                f"Omisiones en transcripciones: {omi}\n\n"
                f"Condiciones perdidas {frags['Condiciones perdidas']}: {cond}\n")

    def _cortadas(texto):
        est, _cab = lint.check_verif_structure("n", texto, Path("n.md"), filas)
        return [m.split("»")[0].split("«")[-1] for _s, m in est if "no cierra como frase" in m]

    assert _cortadas(_bloque("[[1996A&AS..119..373B]], [[2010ApJ...722..937D]],",
                             "la tercera (p. 5), no. Los verificadores reportaron omisiones",
                             "Las `acota`, una por una:")) == list(lb.VERIF_SUBSECCIONES)
    assert _cortadas(_bloque("la comparación", "ninguna", lb.SUBSECTION_PENDING)) \
        == ["Inferencias declaradas"]
    assert _cortadas(_bloque("cada una nombra sus premisas.", "ninguna.",
                             "resuelta en su fila ([[2020A]], p. 4)")) == []
    # el párrafo cortado en DOS líneas se lee entero: lo que cierra es la segunda
    assert _cortadas(_bloque("la comparación\nHARPS-TERRA↔MVALD que ninguna hace.", "ninguna.",
                             "ninguna.")) == []


def test_581_no_vista_que_invoca_una_lectura_sin_fecha_es_backlog(toy_vault, capsys):
    """#581 — el caso medido (`2021MNRAS.505.1699C`): el `no_vista` de `harps-drs` dice «su vista
    bajo `ica` lo cubre», y la vista de `ica` es un stub sin `fecha` declarado él mismo `no_vista`.
    Contra-casos: `ica-ruido` no es `ica`, y con la lectura nombrada fechada el motivo es cierto."""
    nv = [{"sujeto": "harps-drs", "motivo": "su vista bajo `ica` lo cubre"},
          {"sujeto": "ica", "motivo": "clasificado por título, no por lectura"}]
    vistas = [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-10-01", "fuente": "pdf"},
              {"sujeto": "ica", "tipo": "theme"}]
    paper_con_vista(toy_vault, vistas=vistas, no_vista=nv)
    r = lint.collect()
    cat = r.por_clave("no_vista_lectura_ausente")
    assert len(cat) == 1 and "**harps-drs**" in cat.items[0][1] and "**ica**" in cat.items[0][1]
    assert "no_vista_lectura_ausente" not in [c.clave for c in r.bloquean()], "backlog"
    nv[0]["motivo"] = "su vista bajo `ica-ruido` lo cubre"
    paper_con_vista(toy_vault, vistas=vistas + [{"sujeto": "ica-ruido", "tipo": "theme",
                                                "fecha": "2026-10-01", "fuente": "pdf"}],
                    no_vista=nv)
    assert lint.collect().por_clave("no_vista_lectura_ausente").items == ()


def test_581_no_vista_con_vista_fechada_del_mismo_sujeto_bloquea(toy_vault, capsys):
    """#581 — la lectura fechada y la escotilla del mismo sujeto: `load_no_vista` rehúsa y el lint
    lo publica como frontmatter inválido (bloqueante)."""
    paper_con_vista(toy_vault, vistas=[{"sujeto": "Estrella Test", "tipo": "star",
                                        "fecha": "2026-10-01", "fuente": "pdf"}],
                    no_vista=[{"sujeto": "Estrella Test", "motivo": "tangencial"}])
    r = lint.collect()
    assert any("FECHADA" in d for _s, d in r.por_clave("fm_broken").items)
    assert "fm_broken" in [c.clave for c in r.bloquean()]


def test_582_lint_reporta_el_paper_leido_fuera_del_registro_con_el_snippet_de_triage(toy_vault):
    """#582 — backlog por sujeto, nombrando los bibcodes, con el `extra_core` de `triage.py`
    (`cfg.extra_core_snippet`); el registro que no deja enumerar su universo sale no evaluado."""
    from conftest import seed_outside_registry
    fms = seed_outside_registry()
    filas, ne = lint.check_outside_registry(fms)
    assert ne == [] and sorted(s for s, _m in filas) == ["drs", "s"], filas
    # #583: la clave sintética va al carril off-ADS; el bibcode ADS, a `extra_core`
    assert "--accept-key 2023C" in dict(filas)["drs"] and "extra_core:" not in dict(filas)["drs"]
    ads = "2023ApJ...900..123X"
    filas, _ne = lint.check_outside_registry({**fms, ads: fms["2023C"]})
    assert f"extra_core:\n  - bibcode: {ads}\n    via: usuario" in dict(filas)["drs"]
    assert f"--accept-key 2023C --reason" in dict(filas)["drs"]
    assert "2026S" in dict(filas)["s"]
    cfg.save_registro("drs", {"slug": "drs", "busquedas": [{"fecha": "2026-10-01", "n_total": 5}]})
    filas, ne = lint.check_outside_registry(fms)
    assert "drs" not in dict(filas) and ne and "`drs`" in ne[0][0]
    assert lint.collect().por_clave("fuera_del_registro").severidad == lint.SEV_BACKLOG


def test_591_segunda_mano_verificada_sin_localizador_BLOQUEA(toy_vault, capsys):
    """#591 — la firma afirma que B dice el número: sin `localizador` no dice dónde (#205). Forma
    dura (D-58): cae en `fm_broken`, el bloqueante."""
    paper_con_vista(toy_vault, segunda_mano_verificada=[{"ref": "2012D", "que": "K", "motivo": "m"}])
    cat = lint.collect().por_clave("fm_broken")
    assert any("segunda_mano_verificada" in m and "localizador" in m for _s, m in cat.items), cat.items
    assert run_lint(capsys)[0] == 1


def test_592_data_availability_localizador_lista_es_incompleto(toy_vault):
    ok = {"doi": "10.1/x", "que": "RVs", "localizador": "p. 4"}
    assert lint.check_data_availability("b", {"data_availability": [ok]}) == []
    assert lint.check_data_availability("b", {"data_availability": [dict(ok, localizador=[4])]})


# ── #594 · el autor que la prosa le pega a un [[bibcode]] ────────────────────────────────────

def test_594_el_autor_sin_anio_que_no_es_el_primer_autor_de_ningun_bibcode_de_la_linea_es_WARN():
    """#594 — «Al Moulla et al.» sobre un paper de Artigau pasó verify y `lint --cierre`: ninguna
    capa miraba el autor. Con año es segunda mano legítima; sin `first_author`, no evaluable."""
    b, o = "2024AJ....168..252A", "2022A&A...664A..34A"
    fms = {b: {"first_author": "Artigau, Étienne"}, o: {"first_author": "Al Moulla, Khaled"},
           "2020A&A...600A..10A": {"first_author": "Adali, E."}}

    def hits(linea):
        return lint.check_foreign_author("n", linea + "\n", 0, fms)
    h = hits(f"Al Moulla et al. atribuyen su valor a 53,0° (Sec. 4.3, p. 8) [[{b}]].")
    assert len(h) == 1 and "Al Moulla et al." in h[0][1] and "artigau" in h[0][1], h
    for exento in (f"Al Moulla et al. lo miden [[{o}]].",                  # el autor correcto
                   f"Según Artigau et al. es alto [[{b}]].",               # prefijo en la captura
                   f"Haywood et al. 2016 lo midió [[{b}]].",               # con año: segunda mano
                   f"Haywood et al. (2016) lo midió [[{b}]].",
                   f"Haywood et al., 2016, lo midió [[{b}]].",
                   "Según Adalı et al. [[2020A&A...600A..10A]].",          # ı ↔ i del catálogo
                   "Fischer et al. [[2099Zzz...999..999Z]].",              # sin first_author
                   f"Al Moulla et al. lo dicen [[{o}]] y [[{b}]] lo usa."):  # alguno coincide
        assert hits(exento) == [], exento
    assert lint.check_foreign_author("n", f"## Papers\n\nAl Moulla et al. [[{b}]]\n", 0, fms) == []


def test_612_first_author_NOMBRE_APELLIDO_no_da_autor_ajeno_falso():
    """#612 · AUD-608 — `first_author: Gautam V. Pendse` (forma que `check_sources` acepta) hacía
    acusar «Pendse et al.» sobre su propio paper: el apellido sale de `cfg.author_surname`."""
    fms = {"2011NeuIm..55..593P": {"first_author": "Gautam V. Pendse"}}
    assert lint.check_foreign_author("n", "Pendse et al. lo proponen [[2011NeuIm..55..593P]].\n",
                                     0, fms) == []
    assert len(lint.check_foreign_author("n", "Smith et al. lo proponen [[2011NeuIm..55..593P]].\n",
                                         0, fms)) == 1


def test_690_segunda_mano_acreditada_por_bibcode_con_first_author_NOMBRE_APELLIDO(toy_vault):
    """#690 — el bloque que linkea `[[bib]]` acredita a su primer autor; con `first_author:
    Gautam V. Pendse` el conjunto `_atribuido` llevaba el nombre entero y la segunda mano atribuida
    a Pendse salía como hallazgo. El apellido sale de `cfg.author_surname` (#612)."""
    sm = {"2020X": [("sigma", "0.345", "Pendse 2011")]}
    fms = {"2020X": {"bibcode": "2020X"},
           "2011NeuIm..55..593P": {"first_author": "Gautam V. Pendse"}}
    nota = str(cfg.STARS / "test_star.md")
    acreditado = {nota: "El ruido es 0.345 [[2020X]], tomado de [[2011NeuIm..55..593P]].\n"}
    hall, pares, _r, _h = lint.check_second_hand_lifted(acreditado, sm, fms, {})
    assert pares == 1 and hall == [], hall
    # y sin el bibcode del dueño sigue siendo hallazgo (el test no pasa por vacío)
    pelado = {nota: "El ruido es 0.345 [[2020X]].\n"}
    assert lint.check_second_hand_lifted(pelado, sm, fms, {})[0]


def test_594_el_anio_que_paso_al_renglon_siguiente_sigue_siendo_segunda_mano():
    """#594 — la prosa está hard-wrapped: «según Donati et al.⏎(1997)» daba falso `autor_ajeno`
    (3 de 29 hits en la instancia). El año del renglón siguiente del MISMO bloque cuenta; el de otro
    bloque, no; y el caso real del issue sigue saliendo."""
    b = "2024AJ....168..252A"
    fms = {b: {"first_author": "Artigau, Étienne"}}

    def hits(texto):
        return lint.check_foreign_author("n", texto + "\n", 0, fms)
    assert hits(f"El valor [[{b}]] según Donati et al.\n(1997), es alto.") == []
    assert hits(f"El valor [[{b}]] según Donati et al.\n1997 es alto.") == []
    assert len(hits(f"El valor [[{b}]] según Donati et al.\n\n(1997) es otro bloque.")) == 1
    # AUD-632 — the other block WITHOUT a blank line between: only `b.last_line` keeps it out
    assert len(hits(f"El valor [[{b}]] según Donati et al.\n1997. Un ítem de lista.")) == 1
    h = hits(f"Al Moulla et al. atribuyen su valor\na 53,0° (Sec. 4.3, p. 8) [[{b}]].")
    assert h == []  # ponytail: autores por renglón — mención y [[bibcode]] en renglones distintos no se ven
    assert len(hits(f"Al Moulla et al. atribuyen 53,0° [[{b}]]\ny sigue la prosa.")) == 1


def test_594_la_firma_de_autor_ajeno_no_es_huerfana_en_el_barrido_por_nota():
    """#594 — `autor_ajeno` corre después del barrido: el `split_reviewed_warn` por nota no ve sus
    hits y no tiene que reportar su firma como huérfana."""
    fm = {"warn_revisada": [{"categoria": "autor_ajeno", "ancla": "abc", "motivo": "segunda mano"}]}
    *_, huerfanas = lint.split_reviewed_warn("n", fm, "x\n", 0, {}, lint.WARN_EN_NOTA)
    assert huerfanas == []
    *_, huerfanas = lint.split_reviewed_warn("n", fm, "x\n", 0, {}, ("autor_ajeno",))
    assert len(huerfanas) == 1


def test_608_la_firma_de_autor_ajeno_en_una_nota_de_PAPER_es_huerfana(toy_vault):
    """#608 · AUD-614 — `autor_ajeno` no corre sobre notas de paper: su `warn_revisada` no se usaba
    ni salía huérfana. Una firma que no exime nada es una afirmación falsa (#256)."""
    paper_con_vista(toy_vault, warn_revisada=[{"categoria": "autor_ajeno", "ancla": "abc",
                                               "motivo": "segunda mano"}])
    cat = lint.collect().por_clave("warn_revisada_huerfana")
    assert [s for s, m in cat.items if "autor_ajeno" in m] == ["2020vis....1V"], cat.items


def test_594_el_lint_lista_el_par_soportado_con_el_localizador_ajeno(tmp_path):
    nota = tmp_path / "n.md"
    nota.write_text("x\n", encoding="utf-8")
    filas = [lb.Row(str(i), "a", "2018A&A...620A..47D", v, f"{i}bcdef0123", "1234567890", "—",
                    "pdf", "«a» (p. 1)", loc)
             for i, (v, loc) in enumerate([("soportada", "otro_lugar: p. 4"),
                                           ("soportada", "ok"), ("soportada", ""),
                                           ("no-soportada", "sin_localizador"),
                                           ("soportada", "sin_localizador")], 1)]
    cfg.verif_sidecar(nota).write_text(f"{lb.VERIFY_HEADER}\n\n{lb.render_verif_table(filas)}\n",
                                       encoding="utf-8")
    hits = lint.check_wrong_locator([("n", "x\n", nota)], {nota: lb.verif_rows(nota)})
    assert [h.split(" par ")[1].split(":")[0] for _s, h in hits] == ["1", "5"], hits


def test_AUD566_567_607_un_motivo_que_no_es_motivo_no_abre_ninguna_escotilla():
    """AUD-566/567/607 (familia AUD-541, INV-167): `<motivo>`, `true` o `sí` no son motivo — ni en el
    filtro barato de #559, ni en las firmas que leen `motivo` con `signature_text`."""
    import lib_config as cfg
    for malo in ("<motivo>", "true", "sí", "", True):
        assert cfg.signature_text({"motivo": malo}, "motivo") == "", malo
    assert cfg.signature_text({"motivo": "segunda mano, año en la fuente"}, "motivo")
    assert cfg.signature_text({"pagina": 7}, "pagina") == "7"


def test_598_localizador_solo_pagina_cuando_la_extraccion_ubica_esa_pagina():
    # @inv INV-155
    """#598 — «(p. 4) [[b]]» cuando la extracción de b dice «§3.2, p. 4»: backlog con la propuesta.
    Sin estructural para esa página (resumen, libro sin numeración) no es deuda."""
    import lib_quotes as lq
    idx = lq.structural_index([{"bibcode": "2020A", "ground_truth": [
        {"linea": "§3.2, p. 4"}, {"linea": "p. 7"}, {"linea": "Tabla 2, pp. 8-9"}]}])
    assert idx == {"2020A": {"4": {"§3.2, p. 4"}}}

    def hits(t):
        return [m for _s, m in lint.check_page_only_locator("n", t + "\n", 0, idx)]
    assert len(h := hits("El período es 34 d (p. 4) [[2020A]].")) == 1 and "§3.2, p. 4" in h[0]
    assert "confirmá en el PDF" in h[0] and "copiá" not in h[0], "pista, no propuesta (13/20 medido)"
    muchos = {"2020A": {"4": {f"Eq. ({k}), p. 4" for k in range(1, 6)}}}
    assert "(y 2 más)" in lint.check_page_only_locator("n", "x (p. 4) [[2020A]]\n", 0, muchos)[0][1]
    assert len(hits("El período es 34 d ([[2020A]], p. 4).")) == 1
    for exento in ("34 d (§3.2, p. 4) [[2020A]].",       # ya estructural
                   "34 d (p. 7) [[2020A]].",              # la extracción tampoco tiene sección ahí
                   "34 d (p. 4) [[2099Z]].",              # sin extracción
                   "## Papers\n\n(p. 4) [[2020A]]"):      # sección estampada
        assert hits(exento) == [], exento


def test_655_una_sola_lista_de_palabras_estructurales():
    # @inv INV-141
    """⛔ #655 (AUD-661) — `STRUCTURAL_RE` (#598) y `_LOCALIZADOR_RE` (#606) tenían dos listas:
    `(p. 4, Algorithm 1) [[b]]` salía «sólo página» y el `linea` «Definition 2, p. 4» no entraba al
    índice. Una lista (`lib_quotes.STRUCTURAL_WORDS`), y las dos regex la importan."""
    import lib_quotes as lq
    for rx in (lq.STRUCTURAL_RE, lb._LOCALIZADOR_RE):
        assert lq.STRUCTURAL_WORDS in rx.pattern
    for loc in ("Algorithm 1", "Definition 2", "Corollary 1", "Remark 4", "Proposition 3",
                "Theorem 2", "Sections 3.1", "Tables 2", "Cap. 4", "Ap. 2"):
        assert lq.STRUCTURAL_RE.search(loc) and lb._LOCALIZADOR_RE.search(loc), loc
    idx = {"2020X": {"4": {"Fig. 2, p. 4"}}}
    for loc in ("Algorithm 1", "Definition 2"):
        assert lint.check_page_only_locator("n", f"El valor es 3 «x» (p. 4, {loc}) [[2020X]].\n",
                                            0, idx) == [], loc
    assert lq.structural_index([{"bibcode": "b", "ground_truth": [{"linea": "Definition 2, p. 4"}]}]) \
        == {"b": {"4": {"Definition 2, p. 4"}}}


def test_669_vocabulario_cerrado_es_UNA_categoria_con_poblacion_por_campo(toy_vault):
    """#669 (B3) · INV-46/INV-40 — los vocabularios cerrados son UNA categoría bloqueante; cada
    hallazgo nombra `[campo · población]` y el denominador es la unión de las tres poblaciones
    (papers, entidades, registros), cada una con algo adentro (AUD-674: `>= 0` no podía fallar).
    @inv INV-46"""
    mk_note(cfg.PAPERS, "2020P", {"bibcode": "2020P", "tags": ["paper"], "stars": ["tau Cet"],
                                  "role": ["fundacinal"]})
    mk_note(cfg.CONCEPTS / "hypotheses", "h", {"tags": ["hypothesis"], "status": "activa"}, "# h\n")
    write_yaml(cfg.REGISTRO / "ica.yaml", {"busquedas": [], "decisiones": {
        "2020Z": {"decision": "descartadx", "motivo": "m", "fecha": "2026-01-01"}}})
    res = lint.collect()
    cat = res.por_clave("vocabulario_cerrado")
    assert cat.severidad == lint.SEV_BLOQUEANTE and cat.poblacion == "vocabulario_cerrado"
    por_campo = {m.split("]")[0] + "]": st for st, m in cat.items}
    assert por_campo == {"[role · papers]": "2020P", "[status · entidades]": "h",
                         "[decision · registros]": "ica"}, cat.items
    n, quien = res.poblaciones["vocabulario_cerrado"]
    assert n == 1 + 1 + 1 and "1 de `papers/` · 1 de entidad · 1 registros de sujeto" in quien, quien


def test_669_planet_disputes_cualquier_forma_es_UN_motivo_por_nota():
    """#669 — `disputes` anidada en el planeta, en cualquier forma (lista, escalar, string), es un
    solo motivo de `bad_disputes` por nota, que nombra los planetas: no N disputas inventadas.
    @inv INV-13"""
    assert lint.planet_disputes({}) == [] and lint.planet_disputes({"planets": [{"letter": "b"}]}) == []
    (m,) = lint.planet_disputes({"planets": [
        {"letter": "b", "disputes": [{"field": "K", "ref": "2020X"}]},
        {"letter": "c", "disputes": 5}, {"letter": "d", "disputes": "abcdefg"}]})
    assert "(planeta b, c, d)" in m and "a nivel nota" in m
    (bad,), _refs = lint.check_note_disputes("s", {"planets": [{"letter": "b", "disputes": 5}]})
    assert bad == ("s", m.replace("b, c, d", "b"))


def test_623_cola_tema_y_no_sintetizado_en_lista_de_strings_son_fm_broken():
    """#623 · D-58 — la forma dura bloquea también en `cola_tema` (cualquier forma no-mapa) y en
    `no_sintetizado`, la lista de strings y el escalar (#669)."""
    for fm in ({"cola_tema": "tema-x"}, {"cola_tema": ["tema-x"]}, {"no_sintetizado": ["poda"]},
               {"no_sintetizado": "poda"}):
        assert lint.normalize_lists(dict(fm)), fm


def test_627_la_cita_de_una_VISTA_sin_wikilink_se_mira(toy_vault, capsys):
    """#627 — el lint recorría sólo los PARES (bloques con `[[bibcode]]`), así que la transcripción
    de una `## Vista` de nota de paper —que no lleva wikilink: el bibcode ES la nota— no la miraba
    nadie del lado del lint (medido en la Tesis: 2 215 citas contra 15 773 de `contrast`). Un solo
    recorrido, el de `contrast` (`lib_quotes.walk_quotes`)."""
    bib = "2012embc.conf..101A"
    _paper_con_txt(bib, "the artefact subspace is estimated from a clean calibration segment\n")
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Vista — ica\n\nDice «a phrase long enough to be worth checking against the "
            "source file», sin ningún wikilink.\n")
    link_from_log(toy_vault, "nota", bib)
    _rc, rep = run_lint_reporte(capsys)
    assert "2012embc" in _seccion(rep, "no está en su fuente"), rep


def test_635_la_nota_de_paper_con_VISTA_y_sin_verificar_debe_verificacion(toy_vault):
    """#635 — la vista cita a la nota sin `[[bibcode]]`, así que la nota «no tenía citas» y nunca
    debía verificación: sus pares con el bibcode propio cuentan para `unverified`."""
    bib = "2019Own"
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Vista — tau Cet\n\nEl período es de 34 días según la Tabla 2.\n")
    assert any(s == bib for s, _m in lint.collect().por_clave("unverified").items)


def test_AUD657_un_par_es_bloque_y_fuente_y_en_la_VISTA_la_fuente_es_la_nota(toy_vault):
    # @inv INV-170
    """AUD-657 — qué es un par (INV-170): (bloque, fuente), con la fuente escrita en el bloque o en
    su caption y, en la `## Vista` de una nota de paper, además el bibcode que la nota ES. La
    consecuencia que #635 midió y el usuario aceptó (decisión A, 2026-11-08): la vista sin verificar
    frena `lint --cierre` de su sujeto. La misma oración fuera de la vista no es par."""
    bib = "2019Own"
    for seccion, deudores in (("## Notas", []), ("## Vista — Estrella Test", [bib])):
        mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["Estrella Test"]},
                f"# p\n\n{seccion}\n\nEl período es de 34 días según la Tabla 2.\n")
        res = lint.collect(cierre=True, slug="test_star")
        cat = res.por_clave("unverified")
        assert cat.severidad == lint.SEV_CIERRE
        assert [s for s, *_ in res.en_alcance(cat)] == deudores, seccion
    assert cat in res.bloquean()


# ── #636 · `decisiones[].decision` es vocabulario cerrado ────────────────────────────────────────

def test_636_decision_fuera_de_vocabulario_bloquea_y_nombra_slug_y_clave(toy_vault):
    # @inv INV-46, INV-24
    """Un `decision: descartada` (typo) lo ignoran en silencio los lectores que comparan contra
    `descartado`: el paper vuelve a ser core sin que nada lo diga. Los tres valores de D-52 pasan."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text(yaml.safe_dump({"slug": "test_star", "decisiones": {
        "2020ok.....1A": {"decision": "descartado", "motivo": "ruido", "fecha": "2026-01-01"},
        "2020ok.....1B": {"decision": "aceptado", "motivo": "x", "fecha": "2026-01-01"},
        "2020ok.....1C": {"decision": "anulada", "fecha": "2026-01-01"},
        "2020typo...1D": {"decision": "descartada", "motivo": "ruido", "fecha": "2026-01-01"}}}),
        encoding="utf-8")
    cat = lint.collect().por_clave("vocabulario_cerrado")
    assert cat.severidad == lint.SEV_BLOQUEANTE
    assert [s for s, _m in cat.items] == ["test_star"], cat.items
    assert "2020typo...1D" in cat.items[0][1] and "descartada" in cat.items[0][1]
    assert lint.check_decision_vocabulary() == list(cat.items)


def test_636_save_decisiones_rehusa_un_valor_fuera_de_vocabulario(toy_vault):
    """El escritor comparte la lista con el lint: un typo no llega al registro."""
    with pytest.raises(ValueError, match="descartada"):
        cfg.save_decisiones("test_star", {"2020x......1A": {"decision": "descartada"}})


def test_647_referencia_transcripta_con_la_pagina_de_la_lista_propia():
    # @inv INV-155
    """#647 — «Título», venue, p. N con N dentro de las páginas del propio paper es la página de su
    lista de referencias. Medido en una instancia: 5 hits en 3 notas, los 5 reales. Ni el rango, ni
    la cita autor-año, ni la forma correcta (`lista de referencias, p. N` entre paréntesis), ni una
    línea fuera de la `## Vista` disparan; sin rango de páginas el candidato sale no evaluable."""
    fm = {"bibtex": "@ARTICLE{x, pages = {626--634}}"}
    cuerpo = ("# x\n\n## Vista — ica\n\n"
              "| a | [7] = P. Comon, «Independent component analysis», Signal Processing, vol. 36, p. 634. |\n"
              "| b | «Otro título», Signal Processing, vol. 36, pp. 287–314. |\n"
              "| c | «Cita», Saar & Donahue 1997, p. 630 |\n"
              "| d | «New approximations», Neural Computation, 9(7):1483-1492, 1997 (lista de referencias, p. 634) |\n"
              "| e | «Título», Proc. ICA, 1999, p. 12 |\n\n"
              "## Conclusiones\n\n«Fuera», Signal Processing, vol. 36, p. 634.\n")
    hits = lint.check_reference_own_page("1999ITNN...10..626H", fm, cuerpo, 0)
    assert [h[1].split(":")[0] for h in hits] == ["L5"] and "626–634" in hits[0][1]
    sin_rango = lint.check_reference_own_page("2099Nada", {}, cuerpo, 0)
    assert len(sin_rango) == 2 and all("no evaluable" in h[1] for h in sin_rango)


def test_655_sin_pages_el_rango_propio_es_el_IMPRESO_no_el_indice(toy_vault, monkeypatch):
    # @inv INV-155
    """⛔ #655 (AUD-654) — sin `pages` en Crossref ni en el `bibtex`, el respaldo era `(1, nº de
    páginas del PDF)`: numeración de ÍNDICE contra la `p. N` IMPRESA de la referencia. Acusaba una
    `p. 7` real y callaba la `p. 636` propia de un paper impreso 627–638. El conteo del PDF se
    traslada con la numeración que el `.txt` imprime (`printed_page_offset`); sin ella, no hay
    rango y el candidato sale no evaluable."""
    monkeypatch.setattr(cfg, "pdf_slug", lambda stem, *a, **k: "tema")
    monkeypatch.setattr(cfg, "pdf_page_count", lambda pdf: (12, None))
    cuerpo = ("# x\n\n## Vista — tema\n\n"
              "- Cita: Smith, «Fast separation of sources», Proc. ICASSP 1999, p. 7\n"
              "- Cita: Jones, «Another separation method», IEEE Trans. vol. 5, p. 636\n")
    sin_txt = lint.check_reference_own_page("2001X", {}, cuerpo, 0)
    assert len(sin_txt) == 2 and all("no evaluable" in h[1] for h in sin_txt), sin_txt
    d = cfg.FULLTEXT / "tema"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2001Y.txt").write_text("\f".join(f"IEEE proofs\n\nprosa de relleno\n\n{626 + i}"
                                          for i in range(1, 13)) + "\f", encoding="utf-8")
    assert lint.own_page_range("2001Y", {}) == (627, 638)
    [hit] = lint.check_reference_own_page("2001Y", {}, cuerpo, 0)
    assert hit[1].startswith("L6:") and "(627–638)" in hit[1], hit


def test_648_la_vista_que_compara_con_el_corpus_se_reporta():
    # @inv INV-86
    """#648 — la vista dice lo que dice ESTA fuente. Medido en una instancia: 20 de 23 hits reales
    (los falsos: dos «las otras fuentes» de BSS y el aviso «No se compara acá»). Ni la frase entre
    «…», ni el aviso, ni un `[[X]]` anterior cuyo autor la fuente nombra, ni la segunda mano disparan."""
    fms = {"2012Propio": {"year": 2012}, "2014Posterior": {"year": 2014, "first_author": "Artoni, F."},
           "2009Anterior": {"year": 2009, "first_author": "Groppe, D."}}
    lineas = [(10, "Aporta tres cosas que ninguna otra fuente da juntas."),
              (11, "El paper dice «el único método del tema que converge» (p. 3)."),
              (12, "- No se compara acá con ninguna otra fuente del corpus."),
              (13, "Es la variante sobre la que [[2014Posterior]] construye RELICA."),
              (14, "Segunda mano: el valor es de [[2014Posterior]]."),
              (15, "Es el único banco de pruebas con verdad conocida del corpus.")]
    hits = lint.check_comparative_view("2012Propio", lineas, fms)
    assert [h[1].split(":")[0] for h in hits] == ["L10", "L13", "L15"]
    assert "posterior (2014 > 2012)" in hits[1][1]


def test_648_el_bibcode_anterior_cuyo_autor_la_fuente_no_nombra_se_reporta(tmp_path, monkeypatch):
    # @inv INV-86
    """(a) por autor: un `[[X]]` anterior que la fuente no puede estar citando —su primer autor no
    aparece en el `.txt`— es la bóveda comparando. El que sí aparece (con tilde distinta) no."""
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "2012Propio.txt").write_text("as shown by Hyvarinen (1999) ...", encoding="utf-8")
    monkeypatch.setattr(lint.cfg, "FULLTEXT", tmp_path)
    monkeypatch.setattr(lint.cfg, "txt_slug", lambda stem, *a: "s")
    fms = {"2012Propio": {"year": 2012}, "2009Groppe": {"year": 2009, "first_author": "Groppe, D."},
           "1999Hyv": {"year": 1999, "first_author": "Hyvärinen, A."}}
    hits = lint.check_comparative_view("2012Propio", [(5, "el hueco que [[2009Groppe]] declara"),
                                                      (6, "el método de [[1999Hyv]]")], fms)
    assert [h[1].split(":")[0] for h in hits] == ["L5"] and "(groppe)" in hits[0][1]


def test_649_unverified_y_la_familia_del_bloque_declaran_la_poblacion_que_recorren(toy_vault):
    # @inv INV-40
    """#649 — desde #635 `unverified` lista notas de paper y la cabecera seguía diciendo «notas de
    entidad»; lo mismo las categorías que recorren las notas con bloque de verificación."""
    bib = "2019Own"
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["tau Cet"]},
            "# p\n\n## Vista — tau Cet\n\nEl período es de 34 días según la Tabla 2.\n")
    res = lint.collect()
    cat = res.por_clave("unverified")
    assert any(s == bib for s, _m in cat.items) and cat.poblacion == "verificables"
    assert res.poblaciones["verificables"][0] >= res.poblaciones["papers"][0] >= 1   # papers adentro
    assert all(res.por_clave(k).poblacion == "con_bloque" for k in
               ("stale_pairs", "verif_sin_resolver", "cond_destino", "localizador_ajeno"))


def test_651_la_acota_sin_resolver_se_lista_y_bloquea_con_cierre(toy_vault, tmp_path, monkeypatch):
    # @inv INV-79
    """La regla «una `acota` se resuelve sí o sí» no tenía red: sólo la cabecera la contaba. Con
    `--cierre` bloquea; la resuelta no sale, y la encadenada con una `acota` nueva sí (#451)."""
    import lib_blocks as lb
    from types import SimpleNamespace as NS
    filas = {"1": "acota: sólo en el régimen fotónico",
             "2": "acota→resuelta: bloque · sólo en el régimen fotónico",
             "3": "acota→resuelta: bloque · vieja ⟂ acota: nueva condición",
             "4": "contextualiza: dato al margen"}
    out = lint.check_open_bounds([("n", "x", tmp_path / "n.md")], {tmp_path / "n.md": [
        NS(n=n, condition=c, bibcode="2017ApJ...846...59D", anchor="abc123") for n, c in filas.items()]})
    assert [m.split("par ")[1].split(":")[0] for _s, m in out] == ["1", "3"]
    assert "régimen fotónico" in out[0][1] and "--resolver abc123:2017ApJ...846...59D=" in out[0][1]
    cat = lint.collect().por_clave("acota_abierta")
    assert cat.severidad == lint.SEV_CIERRE and cat.poblacion == "filas_condicion"


def test_675_el_apellido_de_pdftotext_con_dieresis_suelta_no_se_reporta(tmp_path, monkeypatch):
    """#675 (D5) — una sola forma de comparar apellidos (`cfg.fold_key`). `pdftotext` escribe
    «Hyvärinen» como `Hyv¨arinen` (la diéresis suelta antes de la vocal): el lint la convertía en
    `hyv arinen` y reportaba que la fuente no nombra a su propio autor citado."""
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "2012Propio.txt").write_text("as shown by Hyv¨arinen (1999) ...", encoding="utf-8")
    monkeypatch.setattr(lint.cfg, "FULLTEXT", tmp_path)
    monkeypatch.setattr(lint.cfg, "txt_slug", lambda stem, *a: "s")
    fms = {"2012Propio": {"year": 2012}, "1999Hyv": {"year": 1999, "first_author": "Hyvärinen, A."}}
    assert lint.check_comparative_view("2012Propio", [(6, "el método de [[1999Hyv]]")], fms) == []


@pytest.mark.parametrize("forma", sorted(ADS_ROTOS))
def test_683_ads_roto_es_no_evaluado_y_no_un_cero(toy_vault, capsys, forma):
    """#683 — the two sweeps of `build/*/ads.json` (`check_build_snapshots`, `check_facet_boundary`)
    skipped the broken file: the subject's unjudged candidates vanished from the report with rc 0.
    The subject is declared ⛔ not evaluated (D-43), which counts for the exit.  @inv INV-172"""
    d = cfg.ROOT / "build" / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps({"slug": "test_star", "records": [],
                                            "candidates": [{"bibcode": "2001X"}]}), encoding="utf-8")
    assert len(lint.check_build_snapshots()[0]) == 1          # sano: el candidato sale
    write_ads_roto("test_star", forma)
    tp, _tc, _bd, vistos, no_eval = lint.check_build_snapshots()
    assert tp == [] and vistos == {"test_star"}, "el roto no cae al registro como «sin build/»"
    assert len(no_eval) == 1 and "build/test_star/ads.json" in no_eval[0][1], no_eval
    assert lint.check_facet_boundary() is not None             # no se muere
    rc, rep = run_lint_reporte(capsys)
    assert rc != 0 and "build/test_star/ads.json" in rep


# ── #695 · el alcance de `extra_core` y el sujeto de la vista, por las funciones de #435 ────────

def test_695_alcance_desfasado_mira_tambien_extra_core(toy_vault):
    """#695 — `check_scope_desync` recorría sólo `sources[]` de los temas: el `alcance` declarado en
    `extra_core` (temas y estrellas, #382) nunca se comparaba con la nota. Las dos patas salen de
    `cfg.declared_scopes` (#435), la misma enumeración que usa `--restamp-alcance`.  @inv INV-154"""
    write_yaml(cfg.THEMES_YAML, {"libros": {"title": "L", "area": "methods", "extra_core": [
        {"bibcode": "2020ApJ...1....1A", "via": "usuario", "motivo": "m",
         "alcance": "cap. 3", "unidad_cita": "pagina"}]}})
    filas = lint.check_scope_desync({"2020ApJ...1....1A": {"alcance": "cap. 1", "unidad_cita": "pagina"}})
    assert len(filas) == 1 and "cap. 3" in filas[0][1] and "extra_core" in filas[0][1], filas


def test_695_la_vista_de_tema_resuelve_su_sujeto_con_subject_slug(toy_vault):
    """#695 — `theme_lookups` armaba su propio índice nombre→tema con `.strip().casefold()`: sin
    colapsar espacios internos, `Independent  Component Analysis` quedaba «sin tema» y la vista con
    ejes heredados se comparaba contra la lente global en vez de salir no evaluable (#360). La
    regla vive en `cfg.subject_slug` (#435).  @inv INV-154"""
    write_yaml(cfg.THEMES_YAML, _tema_ica(search_fq=None, title="Independent Component Analysis"))
    sujeto = "Independent  Component Analysis"
    fm = {"thesis_links": ["ica"], "vistas": [{"sujeto": sujeto, "tipo": "theme",
                                               "fecha": "2026-08-27", "lente": ["rv"]}]}
    cuerpo = f"## Vista — {sujeto}\n\n**Ejes:**\n- **rv:** nada.\n"
    faltantes = lint.check_paper_views("p", fm, cuerpo, {}, None, *lint.theme_lookups())[6]
    assert len(faltantes) == 1 and "no evaluable" in faltantes[0][1], faltantes
# ── #697 · copias residuales del lint (INV-154): cada regla, su función ───────────────────────────

def test_697_una_carpeta_papers_fuera_de_wiki_papers_no_hace_nota_de_paper(toy_vault):
    """#697 (#635) — `in_dir(f, "papers")` miraba CUALQUIER componente de la ruta: una nota de
    `concepts/papers/` (o una bóveda clonada bajo `~/papers/`) contaba como paper y daba bloqueantes
    falsos (`sin destino`, «nota en `papers/` sin `tags: [paper]`»). Decide `cfg.is_paper_note`.
    @inv INV-94"""
    otra = cfg.CONCEPTS / "papers" / "x.md"
    assert lint.check_paper_destination("x", otra, {"tags": ["concept"]}, None) == []
    assert lint.check_paper_salvedades("x", otra, "**Salvedades:**\n- el .txt perdió √\n") == ([], [])
    pap = cfg.PAPERS / "2020X.md"
    assert lint.check_paper_destination("2020X", pap, {}, None), "la nota de paper sigue mirada"


def test_697_no_vista_de_UN_sujeto_no_saltea_a_los_demas(toy_vault):
    """#697 (#472) — `no_vista` es por par (`make_notes._no_vista_declarada`): declarado para `a`, el
    paper sigue «sin extraer» para `b`, y `b` entra al recorte del registro.  @inv INV-83"""
    fm = {"stars": ["a", "b"], "no_vista": [{"sujeto": "a", "motivo": "fuera de foco"}]}
    por_sujeto: dict = {}
    incomplete, no_vista, _e = lint.check_paper_coverage("2020Z", fm, {}, {"2020Z": "x"},
                                                         por_sujeto, [])
    assert no_vista == {"a": "fuera de foco"}
    assert len(incomplete) == 1 and set(por_sujeto) == {cfg.method_key("b")}, (incomplete, por_sujeto)
    fm["no_vista"].append({"sujeto": "b", "motivo": "idem"})
    por_sujeto = {}
    assert lint.check_paper_coverage("2020Z", fm, {}, {"2020Z": "x"}, por_sujeto, [])[0] == []
    assert por_sujeto == {}


def test_697_la_seccion_de_vista_y_de_lente_se_reconoce_como_section_start(toy_vault):
    """#697 (#659/#506) — el sujeto de `## Vista — …` y de `### Lente — …` se reconoce con
    `cfg._header_suffix_ok`, la regla de `section_start` (la que usa `harvest_views`): `tau-ceti:
    notas` y `rv (2026-08-27)` SON esas secciones, `### Lente - ica` y un encabezado en un fence no.
    @inv INV-134"""
    t = "## Vista — tau-ceti: notas\n\nx\n\n## Vista — b(2026)\n\ny\n"
    assert lint.vistas_en_cuerpo(t, {"tau-ceti", "b"}) == {"tau-ceti", "b"}
    assert cfg.section_start(t, "## Vista — tau-ceti") == 0
    lentes = "### Lente — rv (2026-08-27)\n\nx\n### Lente - ica\n\n```\n### Lente — ejemplo\n```\n"
    assert lint.vistas_en_cuerpo(lentes, {"rv", "ica"}, cfg._LENTE_HEAD) == {"rv"}


def test_697_contraste_pendiente_cuenta_citas_de_PROSA(toy_vault):
    """#697 (#667) — los `[[bibcode]]` de la tabla estampada `## Papers` no son citas: contar la
    nota entera daba «el contraste no dejó rastro» sin ningún paper citado en prosa.  @inv INV-97"""
    plantilla = (f"\n{lint.INVENTARIO_HEADER}\n\n| Eje | Paper | Dice | Método |\n"
                 "|---|---|---|---|\n|  |  |  |  |\n")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            plantilla + "\n## Papers\n\n| Bibcode |\n|---|\n| [[2001X]] |\n| [[2002Y]] |\n")
    extracted = [("2001X", lint._SIN_MARCA), ("2002Y", lint._SIN_MARCA)]
    assert lint.check_contraste_pendiente(extracted, _entity_bodies()) == []
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            plantilla + "\n[[2001X]] y [[2002Y]]\n")
    assert len(lint.check_contraste_pendiente(extracted, _entity_bodies())) == 1, "en prosa, sí"


def test_697_salvedades_decidibles_son_las_que_in_caveats_llama_bloque(toy_vault):
    """#697 (#654) — el bloque de salvedades es el de `lb.in_caveats`: un bullet DESPUÉS de un
    párrafo de la vista no es salvedad, y uno partido por rewrap se lee con su continuación."""
    pap = cfg.PAPERS / "2020X.md"
    juicio = cfg.SALVEDAD_MARCAS[1] + "\n"
    despues = juicio + "- una salvedad de juicio\n\nUn párrafo de la vista.\n\n" \
                       "- el .txt perdió el símbolo √ en la ecuación 3\n"
    assert lint.check_paper_salvedades("2020X", pap, despues)[0] == []
    partido = juicio + "- la ecuación 3 se ve mal y el `.txt`\n  pierde el exponente\n"
    dec, _s = lint.check_paper_salvedades("2020X", pap, partido)
    assert len(dec) == 1, dec


def test_697_regimen_reconoce_toda_forma_de_wikilink(toy_vault):
    """#697 (AUD-509) — `[[bib^r1]]` es un link a `bib` (`cfg.wikilink_re`), y `[[bib\\|alias]]`
    —el escape de tabla— también: la función se extiende con la forma que la copia sí veía.
    @inv INV-84"""
    for celda in ("[[2020A^r1]]", "[[2020A\\|A]]", "[[2020A|A]]", "[[2020A#s]]", "[[2020A]]"):
        assert lint.regimen_rows_citing(f"## Régimen de validez\n\n| x | {celda} |\n", "2020A"), celda
    assert not lint.regimen_rows_citing("## Régimen de validez\n\n| x | [[2020AB]] |\n", "2020A")


def test_697_la_seccion_estampada_sangrada_sigue_estampada(toy_vault):
    """#697 (#432) — ` ## Papers` (sangrado) abre la sección estampada para `cfg.stamped_scope`;
    `check_page_only_locator` la seguía como prosa.  @inv INV-155"""
    import lib_quotes as lq
    idx = lq.structural_index([{"bibcode": "2020A", "ground_truth": [{"linea": "§3.2, p. 4"}]}])
    assert lint.check_page_only_locator("n", " ## Papers\n\nDice 34 d (p. 4) [[2020A]].\n", 0, idx) == []
    assert lint.check_page_only_locator("n", "## Otra\n\nDice 34 d (p. 4) [[2020A]].\n", 0, idx)


def test_697_pdf_y_txt_entre_slugs_resuelven_como_pdf_slug_y_txt_slug(toy_vault):
    """#697 (#305/#405) — con copias bajo `ica` e `ica-ruido`, el hash de fuente y la ruta del PDF
    salen de la copia que resuelven `cfg.pdf_slug`/`cfg.txt_slug` (`ica`), no del orden del
    filesystem ni del orden de STRING (`ica-ruido/` < `ica/`)."""
    for slug, txt in (("ica", "copia de ica " * 50), ("ica-ruido", "copia de ica-ruido " * 50)):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2020X.pdf").write_bytes(b"%PDF")
        (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / slug / "2020X.txt").write_text(txt, encoding="utf-8")
    assert Path(lint.pdfs_on_disk()["2020X"]).parent.name == cfg.pdf_slug("2020X") == "ica"
    import lib_blocks as lb
    assert lint.scan_fulltext()[3]["2020X"] == lb.sha10("copia de ica " * 50)


def test_717_el_mismo_doi_bloquea_aunque_una_sola_declare_arxiv_id(toy_vault):
    # @inv INV-84
    """#717 — the identity was ONE key with arXiv first, so these two never met. Sharing both keys
    is still one finding, and different works give none."""
    a = {"doi": "10.1051/x1", "arxiv_id": "2001.00001"}
    dup = lambda b: lint.check_identidad_duplicada({"A": a, "B": b}, {}, [])[0]
    assert [s for s, _m in dup({"doi": "https://doi.org/10.1051/X1"})] == ["A, B"]
    assert len(dup({"doi": "10.1051/x1", "arxiv_id": "2001.00001v2"})) == 1
    assert dup({"doi": "10.1051/x2", "arxiv_id": "2001.00002"}) == []


# ── #720: what the lint did not look at must not come out green ─────────────────────────────────

def test_720_el_wikilink_con_ruta_se_resuelve_por_su_stem(toy_vault):
    # @inv INV-02
    """Every target with `/` was skipped as a placeholder, so `[[papers/X]]` to nothing was green."""
    mk_note(toy_vault.PAPERS, "2020A", {"tags": ["paper"]}, "")
    toy_vault.LOG.write_text("# log\n\n[[papers/2020A]] [[papers/2099Nada]] [[wiki/papers/no.md]]\n",
                             encoding="utf-8")
    assert [t for _s, t in lint.collect().por_clave("broken").items] == ["2099Nada", "no"]


@pytest.mark.parametrize("carpeta, fm, frena", [
    ("STARS", {"name": "x"}, True), ("STARS", {"tags": ["star"]}, False),
    ("CONCEPTS", {}, True), ("CONCEPTS", {"name": "x"}, False),
    ("QUERIES", {}, True), ("QUERIES", {"tags": ["query"]}, False)])
def test_720_la_nota_que_evade_los_chequeos_de_su_carpeta_bloquea(toy_vault, carpeta, fm, frena):
    # @inv INV-63
    d = getattr(toy_vault, carpeta)
    d.mkdir(parents=True, exist_ok=True)
    if fm:
        mk_note(d, "nota", fm, "x\n")
    else:
        (d / "nota.md").write_text("# nota\n\nx\n", encoding="utf-8")
    hall = [m for s, m in lint.collect().por_clave("fm_broken").items if s == "nota"]
    assert bool(hall) is frena and all("evade" in m for m in hall)


def test_720_el_schema_de_estrella_pide_los_campos_espejo():
    # @inv INV-07
    assert {"teff_K", "P_rot_days"} <= set(cfg.missing_schema_fields("star", {"tags": ["star"]}))


@pytest.mark.parametrize("archivo, claves", [
    ("THEMES_YAML", ("bad_sources", "par_tema_sin_decidir", "alcance_desfasado",
                     "fuente_metadata_falsa", "cascada_sin_correr", "corpus_sin_probe",
                     "tema_fq_heredado")),
    ("OBJECTIVE_YAML", ("lente_rota", "faceta_sin_frontera"))])
def test_720_la_config_ilegible_no_publica_ceros(toy_vault, archivo, claves):
    # @inv INV-87
    visibles = lambda: {c.clave for c in lint.collect().categorias if not c.suprimida}
    assert set(claves) <= visibles()
    getattr(cfg, archivo).write_text("a:\n  b: mal: sin comillas\n", encoding="utf-8")
    assert not set(claves) & visibles()


def test_720_cada_categoria_declara_la_poblacion_que_recorre(toy_vault):
    # @inv INV-40
    r = lint.collect()
    assert {k: r.por_clave(k).poblacion for k in
            ("dangling_thesis", "dangling_methods", "unverifiable", "stale_verif")} == {
        "dangling_thesis": "papers", "dangling_methods": "papers",
        "unverifiable": "verificables", "stale_verif": "con_bloque"}


def test_720_un_dato_de_otro_tipo_es_un_hallazgo_y_no_un_traceback(toy_vault):
    # @inv INV-38
    mk_note(toy_vault.PAPERS, "2020A", {"tags": ["paper"], "title": 7}, "")
    write_gt(toy_vault, [{**gt_planet("b"), "mass_earth": "texto"}])
    p = toy_vault.GROUND_TRUTH / "test_star.json"
    p.write_text(json.dumps({**json.loads(p.read_text(encoding="utf-8")), "_simbad_aliases": [1]}),
                 encoding="utf-8")
    cfg.OBJECTIVE_YAML.write_text("name: x\nrelevance: texto\n", encoding="utf-8")
    assert any("mass_earth" in m for _s, m in lint.collect().por_clave("mass_issues").items)


def test_725_la_corrida_que_no_consulto_no_tapa_la_truncacion(toy_vault):
    """#725 — measured on `ica-ruido`: the run of 2026-12-29 brought only declared papers
    (`n_found: null`) and its `truncated: false` hid the 7039/2000 of the last real search."""
    real = {"fecha": "2026-11-11", "n_found": 7039, "traidos": 2000, "rows": 2000, "truncated": True,
            "truncated_glyph": 1, "n_candidates": 3}
    muda = {"fecha": "2026-12-29", "n_found": None, "truncated": False, "n_candidates": 0}
    tp, tc = lint.check_registro_fallback("ica", {"busquedas": [real, muda]})
    assert len(tp) == 1 and len(tc) == 2 and all("2026-11-11" in m for _s, m in tp + tc)
    assert lint.check_registro_fallback("ica", {"busquedas": [muda]}) == ([], [])
    sana = {"fecha": "2027-01-01", "n_found": 0, "truncated": False}
    assert lint.check_registro_fallback("ica", {"busquedas": [real, sana]}) == ([], []), \
        "una consulta que devolvió 0 sí midió"


@pytest.mark.parametrize("extracciones, deuda", [
    ([], True), ([{"role": []}], False), ([{"role": ["arbitro"]}], True), ([{}], True),
    ([{"role": []}, {"role": ["aplicacion"]}], True), ([{"bibcode": "2026PX", "role": []}], True)])
def test_727_el_role_vacio_que_el_lector_contesto_no_es_deuda(toy_vault, extracciones, deuda):
    """#727 — the stub is born with `role: []`, so only the stored extraction tells «nobody filled it»
    from «read, and none fits» (a data release, an instrument manual)."""
    d = cfg.EXTRACCION / "s"
    d.mkdir(parents=True, exist_ok=True)
    for i, data in enumerate(extracciones):      # the identity is the `bibcode` INSIDE (#374)
        (d / f"e{i}.json").write_text(json.dumps({"bibcode": "2026P", **data}), encoding="utf-8")
    mk_note(toy_vault.PAPERS, "2026P", {"tags": ["paper"], "bibcode": "2026P", "methods": ["m"], "role": []}, "")
    hall = [m for s, m in lint.collect().por_clave("incomplete").items if s == "2026P" and "sin `role`" in m]
    assert bool(hall) is deuda
