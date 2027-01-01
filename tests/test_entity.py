"""entity: borrar / renombrar una ENTIDAD sin dejar nada colgado (INV-19).

Qué protege este archivo. INV-19 estaba en `HUECO (parcial)` con el diagnóstico exacto: *"no existe
herramienta: borrar y renombrar son procedimientos en prosa del skill `maintain`"*. Nueve pasos a
mano sobre siete lugares distintos no son una garantía — son una lista de cosas que se pueden
saltear, y el lint tenía red para `wiki/` y **ninguna** para el registro, `raw/`, el YAML ni
`build/`. Acá cada capa es un assert.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import entity                      # noqa: E402
import lib_config as cfg           # noqa: E402
from conftest import mk_note, write_yaml    # noqa: E402


def poblar(slug="test_star", nombre="Estrella Test"):
    """Una entidad con SUS SIETE CAPAS en disco, más una nota de paper que la referencia."""
    cfg.save_busqueda(slug, {"fecha": "2026-01-01", "query": "q", "n_total": 2})
    cfg.save_decisiones(slug, {"2020Ruido": {"decision": "descartado", "motivo": "off-topic",
                                             "fecha": "2026-01-01"}})
    (cfg.GROUND_TRUTH / f"{slug}.json").write_text(json.dumps({"host": {}, "planets": []}),
                                                   encoding="utf-8")
    (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / slug / "2020A.pdf").write_bytes(b"%PDF-1.4")
    (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / slug / "2020A.txt").write_text("texto", encoding="utf-8")
    cfg.STARS.mkdir(parents=True, exist_ok=True)
    (cfg.STARS / f"{slug}.md").write_text(
        f"---\nname: {nombre}\nslug: {slug}\ntags: [star]\n---\n# {nombre}\n", encoding="utf-8")
    (cfg.ROOT / "build" / slug).mkdir(parents=True, exist_ok=True)
    (cfg.ROOT / "build" / slug / "ads.json").write_text("{}", encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2020A.md").write_text(
        f"---\nbibcode: 2020A\nstars: [{nombre}]\nmethods: [gp]\ntags: [paper]\n---\n"
        f"# T\n\nExtracción cara.\n", encoding="utf-8")
    return slug, nombre


def run(argv):
    return entity.main(argv)


# ── plan / dry-run ──────────────────────────────────────────────────────────

def test_plan_lista_las_siete_capas_y_no_escribe(toy_vault, capsys):
    slug, nombre = poblar()
    antes = sorted(p for p in cfg.VAULT.rglob("*") if p.is_file())
    assert run(["plan", slug]) == 0
    out = capsys.readouterr().out
    for capa in ("registro", "ground_truth", "pdfs", "fulltext", "nota", "build"):
        assert capa in out, f"falta la capa {capa}: {out}"
    assert "NO REGENERABLE" in out, "el registro tiene que salir marcado"
    assert "1 nota(s) de paper" in out
    assert sorted(p for p in cfg.VAULT.rglob("*") if p.is_file()) == antes


def test_delete_sin_yes_es_dry_run(toy_vault, capsys):
    """⛔ Destructivo: el registro (capa 1) no se regenera, así que no se aplica sin pedirlo."""
    slug, _ = poblar()
    assert run(["delete", slug]) == 0
    assert "dry-run" in capsys.readouterr().out
    assert cfg.registro_path(slug).exists() and (cfg.STARS / f"{slug}.md").exists()


def test_rename_sin_yes_es_dry_run(toy_vault, capsys):
    slug, _ = poblar()
    assert run(["rename", slug, "otro_slug"]) == 0
    assert "dry-run" in capsys.readouterr().out
    assert cfg.registro_path(slug).exists()


# ── delete ──────────────────────────────────────────────────────────────────

def test_delete_borra_las_siete_capas(toy_vault, capsys):
    """INV-19: *"no queda ninguna referencia colgada en ninguna capa ni archivo huérfano en raw/"*.
    @inv INV-19"""
    slug, nombre = poblar()
    assert run(["delete", slug, "--yes"]) == 0
    assert not cfg.registro_path(slug).exists()
    assert not (cfg.GROUND_TRUTH / f"{slug}.json").exists()
    assert not (cfg.PDFS / slug).exists() and not (cfg.FULLTEXT / slug).exists()
    assert not (cfg.STARS / f"{slug}.md").exists()
    assert not (cfg.ROOT / "build" / slug).exists()
    stars = yaml.safe_load(cfg.STARS_YAML.read_text(encoding="utf-8")) or {}
    assert nombre not in stars, "la entrada del YAML es la capa que más fácil queda colgada"


def test_delete_no_borra_el_paper_compartido(toy_vault):
    """Una nota con `stars: [A, B]` pertenece a las dos: al borrar A se le saca A y la nota queda.
    Borrarla sería tirar extracción ya pagada por la otra entidad."""
    poblar()
    (cfg.PAPERS / "2020A.md").write_text(
        "---\nbibcode: 2020A\nstars: [Estrella Test, Otra]\nmethods: [gp]\ntags: [paper]\n---\n"
        "# T\n\nExtracción cara.\n", encoding="utf-8")
    run(["delete", "test_star", "--yes"])
    txt = (cfg.PAPERS / "2020A.md").read_text(encoding="utf-8")
    assert cfg.split_fm(txt)["stars"] == ["Otra"]
    assert "Extracción cara." in txt


def test_delete_avisa_del_paper_que_queda_sin_destino(toy_vault, capsys):
    """Si al sacarle la entidad la nota se queda sin ningún destino pasa a ser un hallazgo
    BLOQUEANTE del lint (D-23). Se avisa y **no** se borra: es extracción ya pagada, y decidir
    borrarla sería decidir por el usuario."""
    poblar()
    (cfg.PAPERS / "2020A.md").write_text(
        "---\nbibcode: 2020A\nstars: [Estrella Test]\nthesis_links: []\nmethods: []\n"
        "tags: [paper]\n---\n# T\n", encoding="utf-8")
    run(["delete", "test_star", "--yes"])
    out = capsys.readouterr().out
    assert "SIN destino" in out and "2020A" in out
    assert (cfg.PAPERS / "2020A.md").exists(), "no se borra sola"


def test_delete_avisa_de_los_wikilinks_que_quedan_rotos(toy_vault, capsys):
    """No se reparan solos: apuntan a una nota que ya no existe y el lint los da BLOQUEANTES.
    Repararlos automáticamente sería decidir qué decía esa frase; dejarlos rotos y visibles es la
    conducta correcta."""
    poblar()
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    (cfg.CONCEPTS / "methods" / "gp.md").write_text(
        "---\nname: gp\ntags: [concept]\n---\n# gp\n\nAplicado a [[Estrella Test]].\n",
        encoding="utf-8")
    run(["delete", "test_star", "--yes"])
    out = capsys.readouterr().out
    assert "wikilink ROTO" in out and "gp.md" in out
    assert "[[Estrella Test]]" in (cfg.CONCEPTS / "methods" / "gp.md").read_text(encoding="utf-8")


# ── rename ──────────────────────────────────────────────────────────────────

def test_rename_mueve_las_capas_y_actualiza_el_slug(toy_vault):
    """@inv INV-19 — el renombre mueve las siete capas, no la mitad."""
    slug, nombre = poblar()
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert cfg.registro_path("nuevo_slug").exists() and not cfg.registro_path(slug).exists()
    assert (cfg.FULLTEXT / "nuevo_slug" / "2020A.txt").exists()
    assert (cfg.PDFS / "nuevo_slug" / "2020A.pdf").exists()
    assert (cfg.GROUND_TRUTH / "nuevo_slug.json").exists()
    assert (cfg.STARS / "nuevo_slug.md").exists()
    assert (cfg.ROOT / "build" / "nuevo_slug").exists()
    stars = yaml.safe_load(cfg.STARS_YAML.read_text(encoding="utf-8"))
    assert stars[nombre]["slug"] == "nuevo_slug"


def test_rename_preserva_el_juicio_de_curacion(toy_vault):
    """El registro es el ÚNICO artefacto no regenerable: si el renombre lo deja atrás, el triage
    re-propone todo lo descartado **sin el motivo** — el bug que #51 cerró, por otra puerta."""
    poblar()
    run(["rename", "test_star", "nuevo_slug", "--yes"])
    dec = cfg.load_decisiones("nuevo_slug")
    assert dec["2020Ruido"]["motivo"] == "off-topic"
    assert cfg.load_busquedas("nuevo_slug")[0]["n_total"] == 2


def test_rename_rehusa_si_el_destino_ya_existe(toy_vault):
    """Renombrar encima de artefactos existentes fusionaría dos entidades **en silencio**."""
    poblar()
    (cfg.FULLTEXT / "ocupado").mkdir(parents=True, exist_ok=True)
    with pytest.raises(SystemExit, match="ya hay artefactos"):
        run(["rename", "test_star", "ocupado", "--yes"])


def test_rename_de_tema_reescribe_wikilinks_y_thesis_links(toy_vault):
    """En un TEMA el slug ES la clave del YAML y aparece en `thesis_links` y en `[[wikilink]]`; en
    una estrella no (ahí lo que se referencia es el NOMBRE, que el renombre de slug no toca)."""
    write_yaml(cfg.THEMES_YAML, {"gp_viejo": {"title": "GP", "area": "methods",
                                              "concept": "procesos-gaussianos", "query": "q"}})
    cfg.save_busqueda("gp_viejo", {"fecha": "2026-01-01", "n_total": 1})
    (cfg.FULLTEXT / "gp_viejo").mkdir(parents=True, exist_ok=True)
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2020G.md").write_text(
        "---\nbibcode: 2020G\nthesis_links: [gp_viejo]\nmethods: []\ntags: [paper]\n---\n"
        "# T\n\nVer [[gp_viejo]].\n", encoding="utf-8")
    assert run(["rename", "gp_viejo", "gp_nuevo", "--yes"]) == 0
    themes = yaml.safe_load(cfg.THEMES_YAML.read_text(encoding="utf-8"))
    assert "gp_nuevo" in themes and "gp_viejo" not in themes
    txt = (cfg.PAPERS / "2020G.md").read_text(encoding="utf-8")
    assert cfg.split_fm(txt)["thesis_links"] == ["gp_nuevo"] and "[[gp_nuevo]]" in txt


def test_entidad_desconocida_no_adivina(toy_vault):
    with pytest.raises(SystemExit, match="entidad desconocida"):
        run(["plan", "no_existe"])


def test_quitar_del_frontmatter_preserva_el_cuerpo_byte_a_byte(toy_vault):
    """El docstring promete «preserva byte a byte el resto, incluida la extracción LLM».

    AUD-38: la reconstrucción era `"---" + "\\n".join(out) + "\\n---\\n" + resto.lstrip("\\n")`, que
    hacía DOS daños a la vez — metía una línea en blanco **dentro** del frontmatter (el `head` de
    `frontmatter_span` ya termina en `\\n`) y borraba la línea en blanco de después del `---`. Se
    declara de la familia de `merge_frontmatter_list`, que sí preserva; la diferencia era el
    `lstrip`. Corre en `entity.py delete` sobre CADA nota que referenciaba la entidad.

    ⚠ **La marca era `@inv INV-90` y estaba MAL ATRIBUIDA (#183).** Este test mide **preservación
    byte a byte del cuerpo** —una cirugía que toca sólo la región derivada y no destruye la prosa,
    que es INV-15— y **no** mide atomicidad: reproducido por mutación, cambiar
    `cfg.write_text_atomic` por `f.write_text` en `entity.py:218` lo deja en VERDE, con la suite
    entera en verde. Que figurara como una de las pruebas que «garantizan y miden» INV-90 le
    adjudicaba al mapa una cobertura que no existía — la regla de método #4. Quien mide INV-90 sobre
    este módulo es `test_lib_config.py::test_sin_escrituras_directas_a_vault`, cuya población se
    derivó en #137 justamente para que `entity.py` entre.  @inv INV-15
    """
    nota = toy_vault.PAPERS / "2020ref.md"
    original = ("---\ntags:\n  - paper\nstars:\n  - Estrella Test\n  - Otra\n---\n\n"
                "# 2020ref\n\n## Extracción\n\nProsa cara.\n")
    nota.write_text(original, encoding="utf-8")
    assert entity._quitar_del_frontmatter(nota, "stars", "Otra") is True
    nuevo = nota.read_text(encoding="utf-8")
    esperado = original.replace("  - Otra\n", "")
    assert nuevo == esperado, f"\n--- esperado ---\n{esperado!r}\n--- obtenido ---\n{nuevo!r}"
    assert cfg.split_fm(nuevo)["stars"] == ["Estrella Test"]


def test_rename_de_tema_no_toca_el_nombre_de_la_nota(toy_vault, capsys):
    """Issue #169 — la capa `nota` se renombraba por SUBSTRING ciego (`p.name.replace(viejo, nuevo,
    1)`), y el guard `if p.name == destino.name: continue` sólo cubría el caso en que el slug no
    aparece en el nombre. Si el `concept` CONTIENE al slug —`ica` → `ica-bss`, la forma normal— la
    nota se movía y `themes.yaml` seguía apuntando al nombre viejo: la entidad quedaba **sin nota
    alcanzable** y los `[[wikilink]]` rotos, mientras el script imprimía que había renombrado y
    cerraba con *"cerrá con `lint --cierre` (tiene que dar 0)"*.

    La nota de un TEMA se llama por `concept`, que es un campo aparte: renombrar el slug no la
    toca. Es lo que INV-19 exige — *"que no quede ninguna referencia colgada en ninguna capa"*."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica-bss"}})
    cfg.save_busqueda("ica", {"fecha": "2026-01-01", "n_total": 1})
    nota = cfg.CONCEPTS / "methods" / "ica-bss.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\nname: ICA\ntags: [methods]\n---\n\n# ICA\n", encoding="utf-8")
    assert run(["rename", "ica", "componentes-independientes", "--yes"]) == 0
    assert nota.exists(), "la nota del tema NO se renombra: se llama por `concept`, no por slug"
    assert not (cfg.CONCEPTS / "methods" / "componentes-independientes-bss.md").exists()
    _, meta = cfg.theme_by_slug("componentes-independientes")
    assert entity.nota_de("theme", "componentes-independientes", meta) == nota, \
        "y la config sigue resolviendo a la nota que existe"


# ── la guarda anti-fusión mira LAS SIETE capas, no dos (auditoría 2026-08-28) ────────────────────


def _stars_yaml(*entradas):
    cfg.STARS_YAML.write_text(
        "".join(f"{n}:\n  slug: {s}\n" for n, s in entradas), encoding="utf-8")


def test_rename_no_pisa_el_ground_truth_ni_la_ficha_del_destino(toy_vault, capsys):
    """La guarda miraba `registro` y `fulltext` — 2 de 7. Con el destino teniendo sólo
    ground-truth y ficha, `Path.rename` los **pisaba** (POSIX sobreescribe) y el script salía con
    0 y mensaje de éxito. El daño es invisible después: el espejo #70 compara la ficha nueva
    contra el JSON nuevo y da consistente.  @inv INV-19"""
    poblar("gj_71", "GJ 71")
    # el destino existe con DOS capas que la guarda vieja no miraba
    (cfg.GROUND_TRUTH / "gj_710.json").write_text(
        json.dumps({"slug": "gj_710", "host": {"teff_K": 4200}, "planets": [{"letter": "b"}]}),
        encoding="utf-8")
    (cfg.STARS / "gj_710.md").write_text("---\nname: GJ 710\nslug: gj_710\ntags: [star]\n---\n"
                                         "# GJ 710\n\nFICHA B — síntesis cara del LLM.\n",
                                         encoding="utf-8")
    _stars_yaml(("GJ 71", "gj_71"), ("GJ 710", "gj_710"))

    with pytest.raises(SystemExit):
        run(["rename", "gj_71", "gj_710", "--yes"])

    gt = json.loads((cfg.GROUND_TRUTH / "gj_710.json").read_text(encoding="utf-8"))
    assert gt["host"] == {"teff_K": 4200}, "pisó el ground-truth del destino"
    assert "FICHA B" in (cfg.STARS / "gj_710.md").read_text(encoding="utf-8"), "pisó la ficha destino"


def test_la_guarda_nombra_las_capas_ocupadas(toy_vault, capsys):
    """Un mensaje que sólo dice «ya hay artefactos» manda a buscar a ciegas cuál."""
    poblar("gj_71", "GJ 71")
    (cfg.GROUND_TRUTH / "gj_710.json").write_text("{}", encoding="utf-8")
    (cfg.PDFS / "gj_710").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "gj_710" / "x.pdf").write_bytes(b"%PDF")
    _stars_yaml(("GJ 71", "gj_71"))
    with pytest.raises(SystemExit) as e:
        run(["rename", "gj_71", "gj_710", "--yes"])
    assert "ground_truth" in str(e.value) and "pdfs" in str(e.value)


def test_rename_a_un_slug_libre_sigue_funcionando(toy_vault):
    """La otra mitad: la guarda no puede volverse un bloqueo permanente."""
    poblar("gj_71", "GJ 71")
    _stars_yaml(("GJ 71", "gj_71"))
    assert run(["rename", "gj_71", "gj_9999", "--yes"]) == 0
    assert (cfg.GROUND_TRUTH / "gj_9999.json").exists()
    assert not (cfg.GROUND_TRUTH / "gj_71.json").exists()


def test_el_alcance_del_slug_incluye_los_ALIASES(toy_vault):
    """AUD-156 / INV-105 — sin los `aliases` el alcance perdía papers reales.

    `make_notes` mergea en `stars[]` el nombre con el que la entidad se nombró en ESE ingest, y una
    bóveda usa los alias todo el tiempo (`HD 10700` por `tau Ceti`). Un paper tagueado así quedaba
    fuera del gate de cierre de su propio sujeto —`lint --cierre <slug>` daba verde sobre deuda
    suya— y fuera del barrido de capas de `entity delete`."""
    bib = "2020aliasA...1..1A"
    mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": ["HD 12345"]}, "")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"}, "prosa\n")
    stems = entity.notas_del_slug("test_star")
    assert bib in stems, "el paper tagueado con el ALIAS quedó fuera del alcance del sujeto"


# ── #344 · la OCTAVA capa: el hermano de auditoría ───────────────────────────────────────────────

def _con_hermano(slug="test_star"):
    """Le pone a la ficha su `<nota>.verif.md`, que es donde vive la tabla desde #344."""
    h = cfg.verif_sidecar(cfg.STARS / f"{slug}.md")
    h.write_text("# Rastro\n\n## Verificación de citas\n\n| # |\n|---|\n", encoding="utf-8")
    return h


def test_delete_borra_el_hermano_de_verificacion(toy_vault):
    """#344 — dejarlo produce el hermano HUÉRFANO que el lint bloquea: un rastro de auditoría cuya
    nota ya no existe, o sea que no se puede cerrar contra nada.  @inv INV-148"""
    slug, _ = poblar()
    h = _con_hermano(slug)
    assert run(["delete", slug, "--yes"]) == 0
    assert not h.exists(), "la séptima capa (el hermano) quedó colgada"


def test_rename_mueve_el_hermano_de_verificacion(toy_vault):
    """La otra mitad: si el hermano se queda con el nombre viejo, la nota renombrada pierde su
    tabla y el hermano queda huérfano — las dos categorías bloqueantes a la vez.  @inv INV-148"""
    slug, _ = poblar()
    _con_hermano(slug)
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert (cfg.STARS / "nuevo_slug.verif.md").exists()
    assert not (cfg.STARS / f"{slug}.verif.md").exists()


def test_plan_declara_las_ocho_capas_sin_re_tipear_el_numero(toy_vault, capsys):
    """El conteo y la lista de faltantes salen de `entity.CAPAS`, no de un número escrito a mano:
    `plan` publicaba «de 6» sobre siete capas y su lista omitía `extraccion`."""
    slug, _ = poblar()
    _con_hermano(slug)
    assert run(["plan", slug]) == 0
    out = capsys.readouterr().out
    assert f"de {len(entity.CAPAS)}" in out and "verif" in out


def test_rename_de_tema_SI_mueve_las_capas_que_no_son_la_nota(toy_vault):
    """El simétrico de #169, que faltaba: la excepción es de la nota **y su hermano** (#344), no de
    la operación. Con la excepción abierta de más, renombrar un tema no movía NADA —el registro, que
    es el único artefacto no regenerable, quedaba bajo el slug viejo— y el script igual imprimía que
    había renombrado.  @inv INV-19"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica-bss"}})
    cfg.save_busqueda("ica", {"fecha": "2026-01-01", "n_total": 1})
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2020A.txt").write_text("t", encoding="utf-8")
    nota = cfg.CONCEPTS / "methods" / "ica-bss.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\nname: ICA\ntags: [methods]\n---\n\n# ICA\n", encoding="utf-8")
    hermano = cfg.verif_sidecar(nota)
    hermano.write_text("# Rastro\n", encoding="utf-8")
    assert run(["rename", "ica", "componentes-independientes", "--yes"]) == 0
    assert cfg.registro_path("componentes-independientes").exists()
    assert (cfg.FULLTEXT / "componentes-independientes" / "2020A.txt").exists()
    assert nota.exists() and hermano.exists(), "la nota del tema y su hermano NO se renombran"


# ── Auditoría 2026-09-04 · tests rojos (xfail estricto) ─────────────────────────────────────────

# ── #561 — the curated YAML keeps its comments and its line wrapping ─────────────────────────────

THEMES_COMENTADO = """\
# Cabecera del archivo: el porqué de la bóveda.

# ─── gp · el tema de procesos gaussianos ───
gp_viejo:
  title: GP   # título corto
  area: methods
  concept: procesos-gaussianos
  # umbral medido el 2026-09-10, no tocar
  query: (abs:"gaussian process" OR title:"gaussian process") AND year:2000-2026 AND property:refereed AND doctype:article
  ejes:
  - kernel
  - hiperparametros

# ─── ica ───
ica:
  title: ICA
  area: methods
  concept: ica-bss
"""


def test_561_rename_de_tema_conserva_comentarios_y_lineas(toy_vault):
    """El round-trip `safe_load`+`safe_dump` borraba los 327 comentarios de `themes.yaml` de la
    instancia y re-envolvía las líneas largas, con rc 0. La cirugía cambia UNA línea."""
    cfg.THEMES_YAML.write_text(THEMES_COMENTADO, encoding="utf-8")
    assert run(["rename", "gp_viejo", "gp_nuevo", "--yes"]) == 0
    assert cfg.THEMES_YAML.read_text(encoding="utf-8") == THEMES_COMENTADO.replace(
        "\ngp_viejo:", "\ngp_nuevo:")


def test_561_delete_de_tema_saca_solo_su_entrada_y_nombra_la_cabecera(toy_vault, capsys):
    cfg.THEMES_YAML.write_text(THEMES_COMENTADO, encoding="utf-8")
    assert run(["delete", "gp_viejo", "--yes"]) == 0
    txt = cfg.THEMES_YAML.read_text(encoding="utf-8")
    assert txt == THEMES_COMENTADO[:THEMES_COMENTADO.index("gp_viejo:")] + \
        THEMES_COMENTADO[THEMES_COMENTADO.index("# ─── ica"):]
    assert "themes.yaml:3-3" in capsys.readouterr().out, "la cabecera huérfana se NOMBRA"


def test_561_rename_de_estrella_cambia_solo_la_linea_del_slug(toy_vault):
    slug, nombre = poblar()
    original = (f"# estrellas curadas\n{nombre}:\n  slug: {slug}   # no cambiar a mano\n"
                f"  aliases: [HD 1]  # el alias que resuelve SIMBAD\n")
    cfg.STARS_YAML.write_text(original, encoding="utf-8")
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert cfg.STARS_YAML.read_text(encoding="utf-8") == original.replace(
        f"slug: {slug}", "slug: nuevo_slug")


def test_561_forma_no_entendida_rehusa_antes_de_tocar_nada(toy_vault):
    """Si la cirugía no reproduce la edición semántica, rehúsa — nunca cae a un dump."""
    texto = "gp_viejo:\n  title: GP\n# comentario en columna 0\n  area: methods\n"
    cfg.THEMES_YAML.write_text(texto, encoding="utf-8")
    cfg.save_busqueda("gp_viejo", {"fecha": "2026-01-01", "n_total": 1})
    with pytest.raises(SystemExit, match="cirugía de texto"):
        run(["delete", "gp_viejo", "--yes"])
    assert cfg.THEMES_YAML.read_text(encoding="utf-8") == texto
    assert cfg.registro_path("gp_viejo").exists(), "nada se borró"


def test_561_yaml_edited_matriz(toy_vault):
    p = cfg.THEMES_YAML
    p.write_text("a:\n  x: 1\nb:\n  x: 2\n", encoding="utf-8")
    assert entity._yaml_edited(p, "zz", drop=True) is None, "clave ausente: no hay edición"
    assert entity._yaml_edited(p, "b", drop=True) == "a:\n  x: 1\n", "última entrada"
    assert entity._yaml_edited(p, "a", new_key="c") == "c:\n  x: 1\nb:\n  x: 2\n"
    p.write_text("a:\n  x: p  # c\nb:\n  x: p\n", encoding="utf-8")
    assert entity._yaml_edited(p, "a", field=("x", "p", "q")) == "a:\n  x: q  # c\nb:\n  x: p\n"
    p.write_text("a: {x: p}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="cirugía de texto"):
        entity._yaml_edited(p, "a", field=("x", "p", "q"))          # flow style: no se entiende
    assert entity._yaml_edited(p, "a", drop=True) == "", "pero borrarla entera sí"
    p.write_text("a:\n- 1\n- 2\nb: 3\n", encoding="utf-8")
    assert entity._yaml_edited(p, "a", drop=True) == "b: 3\n", "secuencia compacta en col 0"


# ── #562 — rc 0 means a coherent vault, or the rename refuses naming the case ────────────────────

@pytest.mark.parametrize("concept", ["  concept: pca\n", ""], ids=["concept==slug", "sin concept"])
def test_570_rename_de_tema_con_concept_igual_al_slug_lleva_la_nota_y_las_capas_del_slug(
        toy_vault, concept, capsys):
    """#562 rehusaba este caso, pero es el NORMAL (10 de 10 temas en la instancia): no había con
    qué renombrar ningún tema. Ahora la nota y su hermano son capas del slug, y lo que lleva el slug
    como DATO se reescribe exacto; `methods` y la prosa no (`pca` también es un método)."""
    cfg.THEMES_YAML.write_text(f"# curación\npca:\n  title: PCA  # c\n  area: methods\n{concept}"
                               f"  sources:\n  - key: 2020P\n    pdf: vault/raw/pdfs/pca/2020P.pdf\n",
                               encoding="utf-8")
    cfg.save_busqueda("pca", {"fecha": "2026-01-01", "n_total": 1})
    for base, ext in ((cfg.PDFS, "pdf"), (cfg.FULLTEXT, "txt")):
        (base / "pca").mkdir(parents=True, exist_ok=True)
        (base / "pca" / f"2020P.{ext}").write_text("x", encoding="utf-8")
    nota = cfg.CONCEPTS / "methods" / "pca.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\nname: PCA\n---\n# PCA\n\n> Alcance 2026 · temas: [ica, pca] · 1 paper\n\n"
                    "> registro en `config/registro/pca.yaml`.\n\n"
                    "> ⬇ vive en el hermano [`pca.verif.md`](pca.verif.md) (#344).\n", encoding="utf-8")
    cfg.verif_sidecar(nota).write_text("# Rastro de verificación — pca\n\n> _Hermano de auditoría de "
                                       "`pca.md` (#344)._\n", encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    paper = cfg.PAPERS / "2020P.md"
    paper.write_text("---\nbibcode: 2020P\nthesis_links: [pca]\nmethods: [pca, ica]\n"
                     "pdf: ../../raw/pdfs/pca/2020P.pdf\nfulltext: ../../raw/fulltext/pca/2020P.txt\n"
                     "vistas:\n- sujeto: pca\n  tipo: theme\n  txt: pca\n  refuta:\n  - pca\n"
                     "cola_tema:\n- tema: pca\n  fecha: '2026-01-01'\n  motivo: m\n---\n"
                     "· [[pca]] · [📄 PDF](../../raw/pdfs/pca/2020P.pdf)\n\nUsa pca como herramienta.\n\n"
                     "## Vista — pca\n\n- dato\n", encoding="utf-8")
    cfg.EXTRACCION.joinpath("pca").mkdir(parents=True, exist_ok=True)
    ext = cfg.EXTRACCION / "pca" / "2020P.json"
    ext.write_text('{"bibcode":"2020P",\n "vista":{"sujeto":"pca","tipo":"theme","txt":"pca"},\n'
                   ' "methods":["pca"],\n "thesis_links":["ica", "pca"],\n "refuta":["pca"],\n'
                   ' "temas":[{"tema": "pca", "aporta": false, "motivo": "pca de pasada"}]}\n', encoding="utf-8")
    assert run(["rename", "pca", "pca-clasico", "--yes"]) == 0
    nueva = cfg.CONCEPTS / "methods" / "pca-clasico.md"
    assert nueva.exists() and not nota.exists() and cfg.verif_sidecar(nueva).exists()
    _, meta = cfg.theme_by_slug("pca-clasico")
    assert entity.nota_de("theme", "pca-clasico", meta) == nueva, "la config resuelve a la nota movida"
    yml = cfg.THEMES_YAML.read_text(encoding="utf-8")
    assert yml.startswith("# curación\npca-clasico:\n  title: PCA  # c\n"), "comentarios intactos (#561)"
    assert "vault/raw/pdfs/pca-clasico/2020P.pdf" in yml
    t = nueva.read_text(encoding="utf-8")
    assert "temas: [ica, pca-clasico]" in t and "config/registro/pca-clasico.yaml" in t
    assert "(pca-clasico.verif.md)" in t
    side = cfg.verif_sidecar(nueva).read_text(encoding="utf-8")
    assert "— pca-clasico\n" in side and "`pca-clasico.md`" in side
    p = paper.read_text(encoding="utf-8")
    fm = cfg.split_fm(p)
    assert fm["thesis_links"] == ["pca-clasico"] and fm["methods"] == ["pca", "ica"]
    assert fm["vistas"][0]["sujeto"] == fm["vistas"][0]["txt"] == "pca-clasico"
    assert fm["vistas"][0]["refuta"] == ["pca-clasico"] and fm["cola_tema"][0]["tema"] == "pca-clasico"
    assert fm["pdf"] == "../../raw/pdfs/pca-clasico/2020P.pdf" and "/fulltext/pca-clasico/" in fm["fulltext"]
    assert "[[pca-clasico]]" in p and "(../../raw/pdfs/pca-clasico/2020P.pdf)" in p
    assert "## Vista — pca-clasico\n" in p and "Usa pca como herramienta." in p
    d = json.loads((cfg.EXTRACCION / "pca-clasico" / "2020P.json").read_text(encoding="utf-8"))
    assert d["vista"]["sujeto"] == d["vista"]["txt"] == "pca-clasico"
    assert d["thesis_links"] == ["ica", "pca-clasico"] and d["methods"] == ["pca"]
    assert d["refuta"] == ["pca-clasico"], "#212: la retractación es del par (paper, sujeto)"
    assert d["temas"] == [{"tema": "pca-clasico", "aporta": False, "motivo": "pca de pasada"}], \
        "#570: la decisión #558 bajo el slug muerto se re-proponía"
    assert (cfg.EXTRACCION / "pca-clasico" / "2020P.json").read_text(encoding="utf-8").startswith(
        '{"bibcode":"2020P",\n "vista":'), "por texto: el formato a mano no se re-serializa"
    assert "write_verif_sidecar.py" in capsys.readouterr().out, "propone re-anclar lo verificado"


def test_570_la_forma_FLOW_que_se_pega_tambien_se_reescribe(toy_vault):
    """`theme_decision_proposals` imprime `- {tema: <slug>, fecha: …, motivo: …}` para pegar: el
    validador sembró esa forma y quedaba el slug viejo (la regex sólo veía la forma block)."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    f = cfg.PAPERS / "2020F.md"
    f.write_text('---\nbibcode: 2020F\ncola_tema:\n- {tema: pca, fecha: "2026-10-04", motivo: "pca x"}\n'
                 "no_sintetizado:\n- {sujeto: 'pca', motivo: m}\nvistas: [{sujeto: pcax, txt: pca}]\n---\n",
                 encoding="utf-8")
    entity._rewrite_subject_layers("pca", "nuevo", theme=True)
    fm = cfg.split_fm(f.read_text(encoding="utf-8"))
    assert fm["cola_tema"] == [{"tema": "nuevo", "fecha": "2026-10-04", "motivo": "pca x"}]
    assert fm["no_sintetizado"] == [{"sujeto": "nuevo", "motivo": "m"}]
    assert fm["vistas"] == [{"sujeto": "pcax", "txt": "nuevo"}], "el slug como VALOR, no como prefijo"


def test_570_rename_de_tema_rehusa_si_la_nota_destino_existe(toy_vault):
    write_yaml(cfg.THEMES_YAML, {"pca": {"title": "PCA", "area": "methods"}})
    cfg.save_busqueda("pca", {"fecha": "2026-01-01", "n_total": 1})
    for stem in ("pca", "pca-clasico"):
        f = cfg.CONCEPTS / "methods" / f"{stem}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"---\nname: {stem}\n---\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="nota"):
        run(["rename", "pca", "pca-clasico", "--yes"])
    assert cfg.registro_path("pca").exists()


def test_570_extraccion_que_la_cirugia_no_reproduce_se_lista_y_no_se_escribe(toy_vault):
    cfg.EXTRACCION.joinpath("s").mkdir(parents=True, exist_ok=True)
    f = cfg.EXTRACCION / "s" / "1.json"
    texto = '{"vista": {"sujeto": "pca", "txt": "pca"}, "x": {"sujeto": "pca"}}'
    f.write_text(texto, encoding="utf-8")
    _, n, sin_tocar = entity._rewrite_subject_layers("pca", "nuevo", theme=True)
    assert n == 0 and sin_tocar == [(f, "la cirugía de texto no reproduce la edición")]
    assert f.read_text(encoding="utf-8") == texto


def test_562_rename_reescribe_el_slug_interno_del_registro(toy_vault):
    """`registro/<nuevo>.yaml` quedaba con `slug: <viejo>` para siempre: los `save_*` hacen
    `setdefault("slug", …)`, que conserva el valor viejo."""
    slug, _ = poblar()
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert cfg.load_registro("nuevo_slug")["slug"] == "nuevo_slug"
    cfg.save_paso("nuevo_slug", "fetch_pdf")                  # un escritor posterior no lo revierte
    assert cfg.load_registro("nuevo_slug")["slug"] == "nuevo_slug"


def test_562_rename_lista_el_texto_libre_con_el_slug_viejo_sin_reescribirlo(toy_vault, capsys):
    write_yaml(cfg.THEMES_YAML, {"gp_viejo": {"title": "GP", "area": "methods",
                                              "concept": "procesos-gaussianos"}})
    cfg.save_busqueda("gp_viejo", {"fecha": "2026-01-01", "n_total": 1})
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    f = cfg.PAPERS / "2020G.md"
    f.write_text("---\nbibcode: 2020G\nthesis_links: [gp_viejo]\nno_vista:\n"
                 "- sujeto: x\n  motivo: ya está en la nota gp_viejo\n---\n"
                 "Un gp_viejos no es el slug.\n", encoding="utf-8")
    (cfg.WIKI / "log.md").write_text("## 2026 — ingest gp_viejo\n", encoding="utf-8")
    assert run(["rename", "gp_viejo", "gp_nuevo", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "1 línea(s) todavía nombran 'gp_viejo'" in out and "wiki/papers/2020G.md:6" in out
    assert "ya está en la nota gp_viejo" in f.read_text(encoding="utf-8"), "no se reescribe"
    assert "wiki/log.md" not in out, "el log es historia, no se lista"


def test_601_rename_no_reescribe_las_entradas_fechadas_del_log(toy_vault):
    # @inv INV-19
    """#601 — `log.md` es append-only: las rutas y alcances del slug viejo en una entrada fechada
    son historia. Sin la exclusión quedaba `raw/pdfs/nuevo_slug/` en una entrada de enero."""
    slug, _ = poblar()
    log = cfg.WIKI / "log.md"
    viejo = (f"## 2026-01-01 — ingest\n- `raw/pdfs/{slug}/2020A.pdf`, "
             f"`config/registro/{slug}.yaml`\n> Alcance 2026-01-01 · estrellas: [{slug}] · 1 papers\n")
    log.write_text(viejo, encoding="utf-8")
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert log.read_text(encoding="utf-8") == viejo


def test_562_mentions_matriz(toy_vault):
    cfg.WIKI.mkdir(parents=True, exist_ok=True)
    (cfg.WIKI / "a.md").write_text("pca\npca-x\nxpca\nraw/pdfs/pca/1.pdf\n", encoding="utf-8")
    cfg.EXTRACCION.mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "b.json").write_text('{"sujeto": "pca"}\n', encoding="utf-8")
    assert entity._mentions("pca") == ["raw/extraccion/b.json:1", "wiki/a.md:1", "wiki/a.md:4"]


def test_562_rename_de_estrella_lleva_wikilinks_y_slug_del_ground_truth_y_la_ficha(toy_vault):
    """La ficha es `stars/<slug>.md`: un `[[<slug>]]` es un link a ella y quedaba roto (63 en la
    instancia), y el `slug` del JSON de ground-truth quedaba viejo — «renombre a medias»,
    bloqueante en el lint. Los `stars:` llevan el NOMBRE y no se tocan."""
    slug, nombre = poblar()
    (cfg.GROUND_TRUTH / f"{slug}.json").write_text(
        json.dumps({"star": nombre, "slug": slug, "planets": []}, indent=2), encoding="utf-8")
    (cfg.PAPERS / "2020B.md").write_text(f"---\nbibcode: 2020B\nstars: [{nombre}]\n---\n"
                                         f"Ver [[{slug}]] y [[{slug}_b]].\n", encoding="utf-8")
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert json.loads((cfg.GROUND_TRUTH / "nuevo_slug.json").read_text())["slug"] == "nuevo_slug"
    assert cfg.split_fm((cfg.STARS / "nuevo_slug.md").read_text())["slug"] == "nuevo_slug"
    txt = (cfg.PAPERS / "2020B.md").read_text(encoding="utf-8")
    assert "[[nuevo_slug]]" in txt and f"[[{slug}_b]]" in txt and f"stars: [{nombre}]" in txt


def test_renombrar_slug_en_alcance_con_subconjunto_y_dos_renglones():
    """#579 — el alcance admite `slug(N)` y una lista partida en dos renglones del blockquote; el
    renombre compara el ELEMENTO por `cfg.scope_item` (el mismo parser que el lint), conserva el
    `(N)` y el `>` del renglón, y no toca un slug que sólo contiene al viejo como substring."""
    t = ("> Alcance 2026-10-06 · estrellas: [tau_ceti(15), tau_ceti_b,\n"
         "> kapteyn] · 58 papers")
    rx = entity._ALCANCE_RX["estrellas"]
    assert rx.sub(lambda m: entity._rename_scope_list(m, "tau_ceti", "tc"), t) == (
        "> Alcance 2026-10-06 · estrellas: [tc(15), tau_ceti_b,\n> kapteyn] · 58 papers")
    assert rx.sub(lambda m: entity._rename_scope_list(m, "kapteyn", "gj191"), t) == (
        "> Alcance 2026-10-06 · estrellas: [tau_ceti(15), tau_ceti_b,\n> gj191] · 58 papers")


def test_AUD594_el_rename_que_romperia_el_frontmatter_no_escribe(toy_vault):
    """AUD-594 — la guarda #222 preguntaba `isinstance(split_fm(n), dict)`, siempre True (`{}` = no
    parsea): un slug nuevo que rompe el YAML dejaba la nota rota. Se compara contra el ANTES."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    f = cfg.PAPERS / "2020F.md"
    antes = "---\nbibcode: 2020F\ncola_tema:\n- {tema: pca, fecha: x, motivo: m}\n---\n"
    f.write_text(antes, encoding="utf-8")
    _, _, sin_tocar = entity._rewrite_subject_layers("pca", "pca: x", theme=True)
    assert f.read_text(encoding="utf-8") == antes and [p.name for p, _ in sin_tocar] == ["2020F.md"]


def test_list_surgery_reads_the_list_as_YAML_not_by_commas(toy_vault):
    """#677 — `entity` edited `stars`/`thesis_links` splitting the flow text on `,` and comparing
    RAW items: a quoted item (`"Otra"`) was never found, a flow list wrapped over two lines (#306)
    was not even read, and both returned a mute `False` — the paper kept naming a deleted or
    renamed subject. Through `cfg.edit_fm_list` the list is the parsed one and the re-emission is
    the dumper's (AUD-145).  @inv INV-147"""
    nota = toy_vault.PAPERS / "2020ref.md"
    nota.write_text('---\nstars: ["Otra", "Tau, Ceti"]\nthesis_links: [aa,\n  gp]\n---\n\n'
                    "Prosa cara.\n", encoding="utf-8")
    assert entity._quitar_del_frontmatter(nota, "stars", "Otra") is True
    assert entity._renombrar_en_frontmatter(nota, "thesis_links", "gp", "gp2") is True
    fm = cfg.split_fm(nota.read_text(encoding="utf-8"))
    assert fm["stars"] == ["Tau, Ceti"] and fm["thesis_links"] == ["aa", "gp2"]
    assert nota.read_text(encoding="utf-8").endswith("\n\nProsa cara.\n")
    # absent field or absent value: nothing to do, and mute (rename walks EVERY paper)
    assert entity._renombrar_en_frontmatter(nota, "methods", "gp", "gp2") is False
    assert entity._quitar_del_frontmatter(nota, "stars", "Nadie") is False


@pytest.mark.parametrize("op,linea", [(["rename", "gp_viejo", "gp_nuevo"], "  - gp_nuevo\n"),
                                      (["delete", "gp_viejo"], "")])
def test_685_rename_y_delete_conservan_el_comentario_a_mano_de_la_lista(toy_vault, op, linea):
    """#685 / AUD-708 — sacar o renombrar el ítem de una lista en bloque borraba el comentario
    escrito a mano entre ése y el siguiente, sin aviso. La nota difiere sólo en la línea del ítem.
    @inv INV-173"""
    write_yaml(cfg.THEMES_YAML, {"gp_viejo": {"title": "GP", "area": "methods",
                                              "concept": "procesos-gaussianos", "query": "q"}})
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    nota = cfg.PAPERS / "2020G.md"
    antes = ("---\nbibcode: 2020G\nthesis_links:\n  - gp_viejo\n  # pca: dudoso, ver p. 4\n"
             "  - pca\nstars: [X]\n---\n# T\n")
    nota.write_text(antes, encoding="utf-8")
    assert run(op + ["--yes"]) == 0
    assert nota.read_text(encoding="utf-8") == antes.replace("  - gp_viejo\n", linea)


# ── #695 · el reclamo se resuelve a su sujeto con `subject_slug` (#435) ─────────────────────────

def test_695_delete_y_el_cierre_resuelven_el_reclamo_por_ALIAS_caja_y_concept(toy_vault):
    """#695 — `referencias` (delete/plan) y `notas_del_slug` (alcance de `--cierre`) cruzaban el
    reclamo con el sujeto por igualdad EXACTA: `delete` dejaba colgado `stars: [HD 12345]` (alias) y
    `[hd  12345]` (otra caja/espacios) quedaba fuera del gate de cierre de su propio sujeto. Y en un
    tema `thesis_links` lleva el `concept`: `delete` buscaba el slug y no le quitaba nada a nadie.
    La regla vive en `cfg.subject_slug` (#435).  @inv INV-19, INV-105"""
    slug, _ = poblar()
    for bib, valor in (("2020alias", "HD 12345"), ("2020caja", "hd  12345")):
        mk_note(cfg.PAPERS, bib, {"bibcode": bib, "tags": ["paper"], "stars": [valor, "Otra"]}, "")
    assert {"2020alias", "2020caja"} <= entity.notas_del_slug(slug)
    assert run(["delete", slug, "--yes"]) == 0
    for bib in ("2020alias", "2020caja"):
        assert cfg.split_fm((cfg.PAPERS / f"{bib}.md").read_text(encoding="utf-8"))["stars"] == ["Otra"]

    write_yaml(cfg.THEMES_YAML, {"pca": {"title": "PCA", "concept": "pca-hub", "area": "methods"}})
    mk_note(cfg.PAPERS, "2021tema", {"bibcode": "2021tema", "tags": ["paper"],
                                     "thesis_links": ["pca-hub", "ica"]}, "")
    assert "2021tema" in entity.notas_del_slug("pca")
    assert run(["delete", "pca", "--yes"]) == 0
    assert cfg.split_fm((cfg.PAPERS / "2021tema.md").read_text(encoding="utf-8"))["thesis_links"] == ["ica"]
def test_697_rename_reescribe_el_slug_de_la_ficha_aunque_vaya_entre_comillas(toy_vault):
    # @inv INV-154
    """#697 (#436) — el `slug:` de la ficha se reescribía con una regex sobre el texto entero: con
    comillas o un comentario al final no matcheaba y el renombre quedaba a medias. El escritor de una
    clave del frontmatter es `set_fm_scalar`."""
    slug, nombre = poblar()
    f = cfg.STARS / f"{slug}.md"
    f.write_text(f.read_text(encoding="utf-8").replace(f"slug: {slug}", f'slug: "{slug}"  # canónico'),
                 encoding="utf-8")
    assert run(["rename", slug, "nuevo_slug", "--yes"]) == 0
    assert cfg.split_fm((cfg.STARS / "nuevo_slug.md").read_text(encoding="utf-8"))["slug"] == "nuevo_slug"


def test_un_escalar_suelto_es_destino_para_delete_como_para_el_lint(toy_vault, capsys):
    """#700 — D-23 — `entity.delete` leía `as_list(methods: pca)` = `[]` y avisaba «sin destino» un paper
    que el lint (`fm.get`) no reporta. @inv INV-94"""
    write_yaml(cfg.STARS_YAML, {"Estrella": {"slug": "est"}})
    mk_note(cfg.PAPERS, "2020E", {"bibcode": "2020E", "tags": ["paper"], "stars": ["Estrella"],
                                  "methods": "pca"}, "")
    assert entity.main(["delete", "est", "--yes"]) == 0
    assert "SIN destino" not in capsys.readouterr().out


def test_rename_reescribe_el_reclamo_con_otra_caja(toy_vault):
    """#700 — `thesis_links: [ICA]` nombra al slug `ica` (`subject_slug`); igualdad exacta lo dejaba colgado."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "query": "q"}})
    mk_note(cfg.PAPERS, "2020I", {"bibcode": "2020I", "tags": ["paper"],
                                  "thesis_links": ["ICA", "otro"]}, "")
    assert entity.main(["rename", "ica", "bss", "--yes"]) == 0
    fm = cfg.split_fm((cfg.PAPERS / "2020I.md").read_text(encoding="utf-8"))
    assert fm["thesis_links"] == ["bss", "otro"]


def test_728_delete_conserva_la_unica_copia_de_un_paper_compartido(toy_vault, capsys):
    # @inv INV-19, INV-20
    """#728 — the paper is also another subject's and its only PDF lived under the deleted slug: it was
    gone, the note kept pointing at it, and the lint passed."""
    slug, nombre = poblar()
    write_yaml(cfg.STARS_YAML, {**cfg.load_stars(), "Otra": {"slug": "otra", "simbad": "Otra"}})
    nota = cfg.PAPERS / "2020A.md"
    nota.write_text(f"---\nbibcode: 2020A\nstars: [{nombre}, Otra]\nmethods: [gp]\ntags: [paper]\n"
                    f"pdf: ../../raw/pdfs/{slug}/2020A.pdf\nfulltext: ../../raw/fulltext/{slug}/2020A.txt\n"
                    f"fulltext_source: pdftotext\n---\n# T\n", encoding="utf-8")
    assert run(["delete", slug, "--yes"]) == 0
    assert (cfg.PDFS / "otra" / "2020A.pdf").exists() and (cfg.FULLTEXT / "otra" / "2020A.txt").exists()
    fm = cfg.split_fm(nota.read_text(encoding="utf-8"))
    assert fm["pdf"].endswith("pdfs/otra/2020A.pdf") and fm["fulltext"].endswith("fulltext/otra/2020A.txt")
    assert "2 artefacto(s) de papers compartidos" in capsys.readouterr().out


def test_728_delete_dice_cual_paper_se_queda_sin_copia(toy_vault, capsys):
    """Only `methods: [gp]` remains, which is no declared subject: there is no slug to move it to."""
    slug, _n = poblar()
    assert run(["delete", slug, "--yes"]) == 0
    assert "se quedaron SIN su PDF" in capsys.readouterr().out
    assert cfg.split_fm((cfg.PAPERS / "2020A.md").read_text(encoding="utf-8")).get("pdf") is None


def test_728_rename_a_un_slug_ya_declarado_rehusa_sin_tocar_nada(toy_vault):
    # @inv INV-19
    """#728 — declared and not ingested has no layer on disk, so the guard let it through: two
    entries with one slug, and one lost its config."""
    slug, _n = poblar()
    write_yaml(cfg.STARS_YAML, {**cfg.load_stars(), "Otra": {"slug": "otra", "simbad": "Otra"}})
    antes = cfg.STARS_YAML.read_bytes()
    with pytest.raises(SystemExit, match="ya está declarado"):
        run(["rename", slug, "otra", "--yes"])
    assert cfg.STARS_YAML.read_bytes() == antes and (cfg.STARS / f"{slug}.md").exists()
