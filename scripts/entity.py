"""Borrar o renombrar una ENTIDAD (estrella / tema) sin dejar nada colgado — INV-19.

    python scripts/entity.py plan   <slug>                 # qué toca (no escribe nada)
    python scripts/entity.py rename <viejo> <nuevo> --yes  # renombrar en las ocho capas
    python scripts/entity.py delete <slug> --yes           # borrar en las ocho capas

POR QUÉ EXISTE. El contrato promete que *"después de borrar o renombrar una entidad no queda
ninguna referencia colgada **en ninguna capa** ni archivo huérfano en `raw/`"*, y hasta hoy eso era
un **procedimiento en prosa** del skill `maintain`: nueve pasos a mano, en orden, sobre ocho
lugares distintos. El único renombre con herramienta era el de un PAPER (`make_notes
--rename-paper`), que es el caso chico. Un procedimiento manual de nueve pasos no es una garantía:
es una lista de cosas que alguien puede saltear, y las que se saltean no dejan rastro —el lint
tenía red para `wiki/` (wikilinks rotos, huérfanos) y **ninguna** para el registro, los directorios
de `raw/`, la entrada del YAML ni `build/`.

LAS OCHO CAPAS de una entidad, en el orden de `CAPAS` (la lista que `plan` cuenta):

  1. `vault/config/registro/<slug>.yaml`   ← el ÚNICO artefacto no regenerable
  2. `vault/raw/ground_truth/<slug>.json`
  3. `vault/raw/pdfs/<slug>/`
  4. `vault/raw/fulltext/<slug>/`
  5. `vault/raw/extraccion/<slug>/` (#311: la extracción es el artefacto MÁS caro y vive
     versionada, no en `build/`)
  6. la nota: `vault/wiki/stars/<slug>.md` (estrella) o `concepts/<area>/<concept>.md` (tema)
  7. su hermano de auditoría `<nota>.verif.md` (#344: la tabla de verificación vive ahí)
  8. `build/<slug>/`  (scratch, pero si queda se re-propone triage de una entidad que no existe)

  …más la clave en `vault/config/stars.yaml` (o `themes.yaml`), que no es un archivo propio, y las
  **referencias**: los `[[wikilink]]` de toda la bóveda y los `stars:` / `thesis_links:` del
  frontmatter de las notas de paper.

⛔ **DESTRUCTIVO: no aplica sin `--yes`.** Sin el flag imprime el plan y sale. Es la misma doctrina
que `sweep_external` ("reporta, no aplica solo"), y acá con más razón: el registro (capa 1) no se
regenera.

⚠ **Un paper compartido NO se borra.** Una nota con `stars: [A, B]` pertenece a las dos: al borrar
A se le saca A del frontmatter y la nota queda. Si con eso se queda **sin ningún destino** (D-23)
se **avisa**, porque pasa a ser un hallazgo bloqueante del lint — y borrarla en silencio sería
decidir por el usuario sobre trabajo de extracción ya pagado.
"""
from __future__ import annotations

import argparse
import functools
import json
import re
import shlex
import shutil
import sys
from pathlib import Path

import yaml

import lib_config as cfg
import make_notes


def buscar(slug: str) -> tuple[str, str, dict] | None:
    """`(tipo, clave_yaml, meta)` o `None` si el slug no existe. `tipo` es `star` o `theme`.

    La clave del YAML **no** es el slug en los dos casos: en `stars.yaml` la clave es el nombre
    canónico (`tau Cet`) y el slug es un campo; en `themes.yaml` la clave ES el slug. Confundirlos
    es la forma más fácil de dejar la entrada del YAML colgada.

    Existe aparte de `resolver` porque hay **dos** llamadores con contratos distintos: el CLI de
    este script muere con un mensaje, y el lint (#121) tiene que poder quejarse con su propio exit
    sin que un `sys.exit` ajeno lo saque del medio."""
    for nombre, meta in cfg.load_stars().items():
        if isinstance(meta, dict) and meta.get("slug") == slug:
            return "star", nombre, meta
    themes = cfg.load_themes()
    if slug in themes:
        return "theme", slug, cfg.as_map(themes[slug])
    return None


def resolver(slug: str) -> tuple[str, str, dict]:
    """`buscar` con la queja del CLI: SystemExit si la entidad no existe."""
    hit = buscar(slug)
    if hit is None:
        sys.exit(f"entidad desconocida: {slug!r} — no está en stars.yaml ni en themes.yaml")
    return hit


def nota_de(tipo: str, slug: str, meta: dict) -> Path:
    """La nota de la entidad. Para un tema depende de `area`/`concept`, no del slug."""
    if tipo == "star":
        return cfg.STARS / f"{slug}.md"
    return cfg.CONCEPTS / str(meta.get("area") or "") / f"{(meta.get('concept') or slug)}.md"


def capas(slug: str, tipo: str, meta: dict) -> list[tuple[str, Path]]:
    """Las capas EN DISCO de la entidad, en el orden del docstring. Sólo las que existen.

    **Una sola lista de capas** para las tres operaciones y para el chequeo del lint: la cobertura
    de INV-19 se había construido por accidente, un hermano por vez (el ground-truth colgado se
    agregó porque alguien lo pisó de verdad), y de ahí que faltaran cuatro.  @inv INV-19"""
    candidatas = [
        ("registro", cfg.registro_path(slug)),
        ("ground_truth", cfg.GROUND_TRUTH / f"{slug}.json"),
        ("pdfs", cfg.PDFS / slug),
        ("fulltext", cfg.FULLTEXT / slug),
        ("extraccion", cfg.EXTRACCION / slug),     # #311
        ("nota", nota_de(tipo, slug, meta)),
        # #344 — la SÉPTIMA capa: el hermano de auditoría de la nota. Borrar la nota y dejarlo es
        # exactamente el hermano huérfano que el lint bloquea, y renombrar sin llevarlo lo deja
        # apuntando a una nota que ya no existe.
        ("verif", cfg.verif_sidecar(nota_de(tipo, slug, meta))),
        ("build", cfg.ROOT / "build" / slug),
    ]
    return [(k, p) for k, p in candidatas if p.exists()]


#: Los nombres de las capas de `capas()`, en su orden. Se derivan de la función, no se re-tipean:
#: `plan` publicaba «de 6» sobre siete capas y su lista de faltantes omitía `extraccion` — dos
#: números escritos a mano que ya habían quedado atrás de la única lista que manda.
CAPAS = ("registro", "ground_truth", "pdfs", "fulltext", "extraccion", "nota", "verif", "build")


def _campo_de(tipo: str) -> str:
    """Por qué campo del frontmatter de un paper se referencia esta entidad."""
    return "stars" if tipo == "star" else "thesis_links"


def _names_subject(slug: str):
    """`claim -> bool`: does this `stars`/`thesis_links`/`methods` value name the subject `slug`?

    #695 — the rule is `cfg.subject_slug` (#435: aliases, case, a theme's `concept`/`title`), not an
    exact string: `delete` left `stars: [HD 10700]` dangling and `--cierre` missed `[hd  10700]`.
    Memoised per distinct name: a sweep asks the same few names once per note."""
    resolve = functools.cache(lambda name: cfg.subject_slug(name) == slug)
    return lambda claim: resolve(str(claim))


@cfg.config_read_once()
def referencias(slug: str, nombre: str, tipo: str) -> tuple[list, list]:
    """`(notas_de_paper_que_la_referencian, notas_con_wikilink)`.

    Se lee el frontmatter con `split_fm`, **no** con grep: `stars: [tau Cet]` en flow style y en
    bloque conviven en el mismo corpus, y el matcheo textual confunde `GJ 71` con `GJ 710`."""
    campo = _campo_de(tipo)
    es_suyo = _names_subject(slug)
    papers, wikis = [], []
    for f in sorted(cfg.WIKI.rglob("*.md")):
        texto = f.read_text(encoding="utf-8")
        if any(map(es_suyo, cfg.as_list(cfg.split_fm(texto).get(campo)))):
            papers.append(f)
        if cfg.wikilink_re(nombre).search(texto):          # AUD-509: also `#`/`^` anchors
            wikis.append(f)
    return papers, wikis


@cfg.config_read_once()
def notas_del_slug(slug: str) -> set[str] | None:
    """Los **stems de nota** que pertenecen a una entidad: su ficha/concepto y sus papers.
    `None` si el slug no existe.

    Es el alcance de `lint --cierre <slug>` (#121). Tres poblaciones, **unión**, porque ninguna
    sola cubre lo que una operación toca:
      (a) la nota de la entidad (`nota_de`: para un tema NO se llama como el slug);
      (b) los papers cuyo ARTEFACTO vive bajo el slug (`raw/fulltext/<slug>/`, `raw/pdfs/<slug>/`)
          — la población que bajó este ingest, y la única que existe antes de que se escriba
          ninguna nota;
      (c) los papers que REFERENCIAN a la entidad en su frontmatter — así entra el **retro-linkeo**
          (un paper ya extraído por otro sujeto que este tema también usa: su `.txt` vive bajo el
          slug ajeno, así que (b) no lo ve).

    En un tema se miran `thesis_links` **y** `methods` (D-24: las dos llaves viven en papers
    distintos y quedarse con una pierde la mitad), y se aceptan tanto el slug como el `concept`,
    que pueden diferir.

    @inv INV-105"""
    hit = buscar(slug)
    if hit is None:
        return None
    tipo, nombre, meta = hit
    stems = {nota_de(tipo, slug, meta).stem}
    for carpeta, suf in ((cfg.FULLTEXT / slug, ".txt"), (cfg.PDFS / slug, ".pdf")):
        if carpeta.is_dir():
            stems |= {p.name[:-len(suf)] for p in carpeta.glob("*" + suf)}
    campos = ("stars",) if tipo == "star" else ("thesis_links", "methods")
    # AUD-156 / INV-105 — sin los `aliases` el alcance perdía papers REALES: `make_notes` mergea en
    # `stars[]` el nombre con el que la entidad se nombró en ese ingest, y una bóveda usa los alias
    # todo el tiempo (`HD 10700` por `tau Ceti`). Un paper tagueado así quedaba fuera del gate de
    # cierre de su propio sujeto —o sea que `lint --cierre tau_ceti` daba verde sobre deuda suya— y
    # fuera del barrido de capas de `entity delete`.
    es_suyo = _names_subject(slug)        # #695: alias, caja, `concept`/`title` — `subject_slug`
    for f in cfg.note_paths(cfg.PAPERS):
        fm = cfg.split_fm(f.read_text(encoding="utf-8"))
        if any(map(es_suyo, (x for campo in campos for x in cfg.as_list(fm.get(campo))))):
            stems.add(f.stem)
    return stems


def _entry_span(lines: list[str], key: str) -> tuple[int, int] | None:
    """`[start, end)` of the top-level entry `key:` in `lines`: its own line plus everything up to
    the next non-blank line at column 0 that is not a compact sequence item (`- …`). A column-0
    comment ends the entry: it is the header of the NEXT one."""
    start = None
    for i, ln in enumerate(lines):
        if not ln.strip() or ln[:1] in (" ", "\t", "-"):
            continue
        if start is not None:
            return start, i
        if ln.startswith("#") or ":" not in ln:
            continue
        try:
            k = yaml.safe_load(ln.split(":", 1)[0])
        except yaml.YAMLError:
            continue
        if str(k) == str(key):
            start = i
    return (start, len(lines)) if start is not None else None


def _yaml_edited(path: Path, key: str, *, new_key: str | None = None,
                 field: tuple[str, str, str] | None = None, drop: bool = False) -> str | None:
    """The new text of a curated YAML (`themes.yaml`/`stars.yaml`) after editing ONE top-level
    entry by TEXT SURGERY, or `None` if the key is not there (#561).

    The file belongs to the person: its comments are the why of each curation decision and live
    nowhere else. A `safe_load` + `safe_dump` round-trip dropped all of them (327 → 0 in a real
    vault) and re-wrapped every long line. So only the affected lines change: the key line
    (`new_key`), one `field: old` line inside the entry (`field = (name, old, new)`), or the whole
    entry (`drop`). The result is re-parsed and must equal the semantic edit, key order included;
    if the entry has a shape the surgery does not understand (flow style, a column-0 comment
    inside it) this REFUSES — before anything is written — instead of falling back to a dump."""
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict) or key not in data:
        return None
    expected = {}
    for k, v in data.items():
        if k != key:
            expected[k] = v
        elif not drop:
            if field and isinstance(v, dict):
                v = {**v, field[0]: field[2]}
            expected[key if new_key is None else new_key] = v
    lines = text.splitlines(keepends=True)
    span = _entry_span(lines, key)
    if span is not None:
        i, j = span
        if drop:
            del lines[i:j]
        else:
            if new_key is not None and new_key != key:
                lines[i] = new_key + lines[i][lines[i].index(":"):]
            if field:
                rx = re.compile(rf"^(\s+{re.escape(field[0])}:[ \t]*)([^#\s][^#\n]*?)([ \t]*(?:#.*)?)$")
                for n in range(i + 1, j):
                    m = rx.match(lines[n].rstrip("\r\n"))
                    if m and str(yaml.safe_load(m.group(2))) == field[1]:
                        eol = lines[n][len(lines[n].rstrip("\r\n")):]
                        lines[n] = m.group(1) + field[2] + m.group(3) + eol
                        break
    new_text = "".join(lines)
    try:
        got = yaml.safe_load(new_text) or {}
    except yaml.YAMLError:
        got = None
    if not (isinstance(got, dict) and got == expected and list(got) == list(expected)):
        sys.exit(f"no pude editar la entrada {key!r} de {path.name} sin reescribir el archivo "
                 f"entero (tiene una forma que la cirugía de texto no entiende: flow style, un "
                 f"comentario en la columna 0 dentro de la entrada…). Reescribirlo con un dump "
                 f"borraría los comentarios de curación (#561), así que NO se tocó nada: editá esa "
                 f"entrada a mano y repetí.")
    return new_text


def _header_comments(path: Path, key: str) -> list[int]:
    """1-based line numbers of the column-0 comment block glued right above `key:` — what a
    `drop` leaves behind without its entry. Kept (it may also say something else) but NAMED."""
    lines = path.read_text(encoding="utf-8").splitlines()
    span = _entry_span([ln + "\n" for ln in lines], key)
    out, i = [], (span[0] - 1 if span else -1)
    while i >= 0 and lines[i].startswith("#"):
        out.insert(0, i + 1)
        i -= 1
    return out


def _quitar_del_frontmatter(f: Path, campo: str, valor: str) -> bool:
    """Drop `valor` from the frontmatter list `campo`; True when the note changed.

    #677 — the surgery is `cfg.edit_fm_list`: the list is read PARSED (a quoted or comma-bearing
    item is found, a wrapped flow list is read, #306) and the rest of the note is kept byte for
    byte. An absent field or value is nothing to do, and mute; a note it COULD NOT edit is said."""
    return _edit_list(f, campo, lambda cur: [x for x in cur if x != valor])


def _renombrar_en_frontmatter(f: Path, campo: str, viejo: str, nuevo: str) -> bool:
    """Rename `viejo` to `nuevo` in the frontmatter list `campo`; True when the note changed.

    Same surgery as `_quitar_del_frontmatter`. The rename walks EVERY paper, so an absent field or
    value is mute; a refusal is said (the note would keep naming the old slug). A claim is compared
    as `subject_slug` compares it (#700): `[ICA]` names the slug `ica`, and kept as written it would
    name nothing after the rename. Aliases and `title` survive the rename, so they stay."""
    return _edit_list(f, campo, lambda cur: [nuevo if cfg.norm_text(x) == cfg.norm_text(viejo)
                                             else x for x in cur])


def _edit_list(f: Path, campo: str, fn) -> bool:
    """`cfg.edit_fm_list` with its refusal printed: `False` only when there was nothing to do."""
    ok, motivo = cfg.edit_fm_list(f, campo, fn)
    if ok is None:
        cfg.print_seguro(f"  ⚠ {f.relative_to(cfg.VAULT)}: `{campo}` NO se editó ({motivo}) — "
                         f"editalo a mano")
    return bool(ok)


def _mentions(slug: str) -> list[str]:
    """`file:line` of every text that still names `slug` after a rename (#562), NOT rewritten.

    A slug is also a word (`pca`): a blind replace would rewrite a `motivo`, a salvedad or prose
    that means something else. So it is LISTED, like the rest of what the rename does not do
    alone. Scope: the notes and their siblings (minus `log.md`, which is history), the config and
    the extractions — the places a slug lives as data. Bounded by a non-word, non-dash edge."""
    rx = re.compile(rf"(?<![\w-]){re.escape(slug)}(?![\w-])")
    files = [f for f in cfg.WIKI.rglob("*.md") if f.name != "log.md"]
    files += list((cfg.VAULT / "config").rglob("*.yaml")) + list(cfg.EXTRACCION.rglob("*.json"))
    out = []
    for f in sorted(files):
        for n, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if rx.search(ln):
                out.append(f"{f.relative_to(cfg.VAULT)}:{n}")
    return out


def _rewrite_note_pointers(nota: Path, viejo: str, nuevo: str) -> None:
    """The moved note and its sidecar name each other by FILE: the pointer `[<x>.verif.md](…)` of
    the note and the title + `<x>.md` of the sidecar (#570). Exact strings, built like their writer
    (`lib_blocks.render_verif_sidecar`)."""
    pares = ((nota, ((f"{viejo}.verif.md", f"{nuevo}.verif.md"),)),
             (cfg.verif_sidecar(nota), ((f"# Rastro de verificación — {viejo}\n",
                                         f"# Rastro de verificación — {nuevo}\n"),
                                        (f"`{viejo}.md`", f"`{nuevo}.md`"))))
    for f, reps in pares:
        if f.exists():
            t = f.read_text(encoding="utf-8")
            n = t
            for a, b in reps:
                n = n.replace(a, b)
            if n != t:
                cfg.write_text_atomic(f, n)


#: The list may span two lines of the blockquote (#579): `[^\]]` crosses the newline, and
#: `_rename_scope_list` compares each item without its `>` and its `(N)`.
_ALCANCE_RX = {campo: re.compile(rf"({campo}:[ \t]*\[)([^\]]*)(\])") for campo in ("temas", "estrellas")}


def _rename_scope_list(m: re.Match, viejo: str, nuevo: str) -> str:
    """`[a, viejo(15),\n> b]` → `[a, nuevo(15),\n> b]`: the slug as an ELEMENT (`cfg.scope_item`,
    #579), never as a substring, keeping the `(N)` of a declared subset and the layout of the list
    untouched. Also renames the flow-style `refuta: [...]` items (#212)."""
    items = m.group(2).split(",")
    out = []
    for raw in items:
        if cfg.scope_item(re.sub(r"(?m)^[ \t]*>[ \t]?", "", raw))[0] == viejo:
            raw = re.sub(rf"(?<![\w-]){re.escape(viejo)}(?![\w-])", nuevo, raw, count=1)
        out.append(raw)
    return m.group(1) + ",".join(out) + m.group(3)


def _rename_refuta(head: str, viejo: str, nuevo: str) -> str:
    """The items `<viejo>` of every `refuta:` list in a frontmatter (#212), block or flow style."""
    out, dentro = [], None
    for ln in head.split("\n"):
        ind = len(ln) - len(ln.lstrip())
        if dentro is not None and not (ln.lstrip().startswith("- ") and ind >= dentro):
            dentro = None
        if dentro is not None and ln.strip()[2:].strip() == viejo:
            ln = ln[:ind] + "- " + nuevo
        m = re.match(r"^(\s*)refuta:[ \t]*(.*)$", ln)
        if m:
            if m.group(2).startswith("["):
                ln = re.sub(r"(refuta:[ \t]*\[)([^\]\n]*)(\])",
                            lambda mm: _rename_scope_list(mm, viejo, nuevo), ln)
            elif not m.group(2):
                dentro = len(m.group(1))
        out.append(ln)
    return "\n".join(out)


def _rewrite_subject_layers(viejo: str, nuevo: str, *, theme: bool) -> tuple[list, int, list]:
    """The layers that carry the slug as DATA, rewritten exactly (#570) — `(notes, n_jsons, untouched)`.
    @inv INV-19 @inv INV-160

    Each rewrite matches the slug as a whole VALUE in a known place, never as a word: `pca` is also
    a method and a word in prose (#562), and those keep going to `_mentions`.
      · paper notes: the path segment `raw/pdfs|fulltext/<viejo>/` (frontmatter `pdf:`/`fulltext:`,
        the `[📄 PDF]` link, the off-ADS blockquote) and `txt: <viejo>` of `vistas[]` — the dirs
        just moved, so the pointers resolve; for a THEME also `sujeto: <viejo>` (`vistas[]`,
        `no_vista`, `no_sintetizado`), `tema: <viejo>` (`cola_tema`, #558), the `refuta` items of a
        vista, the heading `## Vista — <viejo>` and its status line. A star's `sujeto`/`refuta`
        carry its NAME, which did not change.
      · every note: `config/registro/<viejo>.yaml` (the Estado line) and the element `<viejo>` of an
        alcance `temas: […]` / `estrellas: […]` (D-34: the lint re-counts it against `raw/fulltext/`).
      · extractions: `vista.txt` (and for a theme `vista.sujeto`, `thesis_links`, `refuta` and
        `temas[].tema`, the #558 decision that `theme_decision_proposals` re-proposes), rewritten by
        TEXT surgery and written only when the result parses to the same edit done on the parsed
        JSON — otherwise it is listed.
    A frontmatter that stops parsing is not written (#222)."""
    v = re.escape(viejo)
    claves = "sujeto|txt|tema" if theme else "txt"
    fm_rx = re.compile(rf"(?m)^(\s*(?:- )?(?:{claves}):[ \t]*)(['\"]?){v}\2([ \t]*)$")
    flow_rx = re.compile(rf"([{{,][ \t]*(?:{claves}):[ \t]*)(['\"]?){v}\2(?=[ \t]*[,}}])")
    body_reps = [(re.compile(rf"(raw/(?:pdfs|fulltext)/){v}/"), rf"\g<1>{nuevo}/"),
                 (re.compile(rf"(config/registro/){v}(\.yaml)"), rf"\g<1>{nuevo}\g<2>")]
    if theme:
        body_reps += [(re.compile(rf"(?m)^(## Vista — ){v}(?=[ \t(]|$)"), rf"\g<1>{nuevo}"),   # #506/#176
                      (re.compile(rf"(_Reclamado por `){v}`"), rf"\g<1>{nuevo}`")]
    notas, sin_tocar = [], []
    for f in cfg.note_paths(cfg.WIKI, "**/*.md"):
        # #601 — `log.md` is append-only history: the slug's paths and data in a dated entry stay
        # as they were (as in `_mentions`). Its `[[wikilinks]]` are another matter: those are link
        # resolution, and `cfg.rewrite_wikilinks` / `--rename-paper` do rewrite them.
        if f.name == "log.md":
            continue
        t = f.read_text(encoding="utf-8")
        lim = cfg.fm_bounds(t)
        head, body = (t[:lim[1]], t[lim[1]:]) if lim else ("", t)
        if lim:
            head = fm_rx.sub(lambda m: f"{m.group(1)}{m.group(2)}{nuevo}{m.group(2)}{m.group(3)}", head)
            # the FLOW form `- {tema: <viejo>, …}` is what `theme_decision_proposals` prints to paste
            head = flow_rx.sub(lambda m: f"{m.group(1)}{m.group(2)}{nuevo}{m.group(2)}", head)
            if theme:
                head = _rename_refuta(head, viejo, nuevo)
            head = body_reps[0][0].sub(body_reps[0][1], head)
        for rx, rep in body_reps:
            body = rx.sub(rep, body)
        body = _ALCANCE_RX["temas" if theme else "estrellas"].sub(
            lambda m: _rename_scope_list(m, viejo, nuevo), body)
        n = head + body
        if n == t:
            continue
        # AUD-594: `split_fm` returns `{}` for «does not parse», so compare against BEFORE (#244/#222)
        if lim and cfg.split_fm(t) and not cfg.split_fm(n):
            sin_tocar.append((f, "el frontmatter dejaría de parsear"))
            continue
        cfg.write_text_atomic(f, n)
        notas.append(f)
    n_json = 0
    for f in sorted(cfg.EXTRACCION.rglob("*.json")):
        t = f.read_text(encoding="utf-8")
        if f'"{viejo}"' not in t:
            continue
        try:
            data = json.loads(t)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        vista = data.get("vista") if isinstance(data.get("vista"), dict) else {}
        cambio = False
        for k in (("sujeto", "txt") if theme else ("txt",)):
            if vista.get(k) == viejo:
                vista[k], cambio = nuevo, True
        for lista in (("thesis_links", "refuta") if theme else ()):
            if isinstance(data.get(lista), list) and viejo in data[lista]:
                data[lista] = [nuevo if x == viejo else x for x in data[lista]]
                cambio = True
        for t_ in (data.get("temas") if theme and isinstance(data.get("temas"), list) else []):
            if isinstance(t_, dict) and t_.get("tema") == viejo:       # #570: the #558 decision
                t_["tema"], cambio = nuevo, True
        if not cambio:
            continue
        # By TEXT, like `_yaml_edited` (#561): the extractions come in several hand-made layouts
        # and a dump would reformat the whole file. The result must equal the semantic edit.
        q = json.dumps(viejo)
        n = re.sub(rf'("(?:{"sujeto|txt|tema" if theme else "txt"})"\s*:\s*){re.escape(q)}',
                   lambda m: m.group(1) + json.dumps(nuevo), t)
        if theme:
            n = re.sub(r'("(?:thesis_links|refuta)"\s*:\s*\[)([^\]]*)', lambda m: m.group(1) + re.sub(
                rf"(?<=[\[,\s]){re.escape(q)}|^{re.escape(q)}", json.dumps(nuevo), m.group(2)), n)
        try:
            ok = json.loads(n) == data
        except json.JSONDecodeError:
            ok = False
        if not ok:
            sin_tocar.append((f, "la cirugía de texto no reproduce la edición"))
            continue
        cfg.write_text_atomic(f, n)
        n_json += 1
    return notas, n_json, sin_tocar


def plan(slug: str) -> int:
    """Imprime qué tocaría una operación sobre esta entidad. No escribe nada."""
    tipo, nombre, meta = resolver(slug)
    cfg.print_seguro(f"{slug} — {tipo}, clave en YAML: {nombre!r}")
    cs = capas(slug, tipo, meta)
    cfg.print_seguro(f"\ncapas en disco ({len(cs)} de {len(CAPAS)}):")
    for k, p in cs:
        marca = "  ⚠ NO REGENERABLE" if k == "registro" else ""
        cfg.print_seguro(f"  · {k:<12} {p}{marca}")
    faltan = set(CAPAS) - {k for k, _ in cs}
    if faltan:
        cfg.print_seguro(f"  (no existen: {', '.join(sorted(faltan))})")
    papers, wikis = referencias(slug, nombre, tipo)
    cfg.print_seguro(f"\nreferencias: {len(papers)} nota(s) de paper con `{_campo_de(tipo)}: "
                     f"{nombre}` · {len(wikis)} nota(s) con `[[{nombre}]]`")
    for f in papers[:10]:
        cfg.print_seguro(f"  · {f.relative_to(cfg.WIKI)}")
    if len(papers) > 10:
        cfg.print_seguro(f"  · … y {len(papers) - 10} más")
    return 0


def _rescue_shared_artifacts(slug: str, papers: list) -> tuple:
    """Move the PDF/`.txt` that lives ONLY under `slug` to another subject of the same paper (#728).

    `delete` removes `raw/{pdfs,fulltext}/<slug>` whole, and a paper claimed by two subjects often has
    its single copy under the one that ingested it first. `(moved, stems left without a copy)`. Runs
    after the claim of the deleted subject left the note, so whoever remains is another subject."""
    movidos, sin_copia = [], []
    for f in papers:
        fm = cfg.split_fm(f.read_text(encoding="utf-8"))
        otros = [s for c in ("stars", "thesis_links", "methods") for n in cfg.as_list(fm.get(c))
                 if (s := cfg.subject_slug(str(n))) and s != slug]
        for base, ext in ((cfg.PDFS, "pdf"), (cfg.FULLTEXT, "txt")):
            propia = base / slug / f"{f.stem}.{ext}"
            if not propia.exists() or len(cfg.copies(base, f.stem, ext)) > 1:
                continue
            if not otros:
                sin_copia.append(f.stem)
                continue
            (base / otros[0]).mkdir(parents=True, exist_ok=True)
            propia.rename(base / otros[0] / propia.name)
            movidos.append(f"{otros[0]}/{propia.name}")
    return movidos, sorted(set(sin_copia))


def delete(slug: str, yes: bool) -> int:
    """Borra la entidad en las ocho capas. Dry-run sin `--yes`.  @inv INV-19"""
    tipo, nombre, meta = resolver(slug)
    cs = capas(slug, tipo, meta)
    papers, wikis = referencias(slug, nombre, tipo)
    if not yes:
        plan(slug)
        cfg.print_seguro("\n⛔ dry-run: no se borró nada. Repetí con `--yes` para aplicar.\n"
                         "   (el registro NO es regenerable: guardá una copia si dudás)")
        return 0
    yaml_path = cfg.STARS_YAML if tipo == "star" else cfg.THEMES_YAML
    # #561 — computed BEFORE touching anything: if the surgery refuses, nothing was deleted.
    yaml_nuevo = _yaml_edited(yaml_path, nombre, drop=True)
    cabecera = _header_comments(yaml_path, nombre) if yaml_nuevo is not None else []
    campo = _campo_de(tipo)
    huerfanos = []
    es_suyo = _names_subject(slug)
    for f in papers:
        for valor in filter(es_suyo, cfg.as_list(cfg.split_fm(f.read_text(encoding="utf-8")).get(campo))):
            _quitar_del_frontmatter(f, campo, valor)          # #695: every name it is claimed by
        fm = cfg.split_fm(f.read_text(encoding="utf-8"))
        if not cfg.has_destination(fm):
            huerfanos.append(f.stem)
    movidos, sin_copia = _rescue_shared_artifacts(slug, [f for f in papers if f.stem not in huerfanos])
    for k, p in cs:
        if k in ("pdfs", "fulltext") and not p.exists():
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()
        cfg.print_seguro(f"  ✗ {k}: {p}")
    if yaml_nuevo is not None:
        cfg.write_text_atomic(yaml_path, yaml_nuevo)
    cfg.print_seguro(f"  ✗ entrada {nombre!r} de {yaml_path.name}")
    if cabecera:
        cfg.print_seguro(f"  ⚠ quedó el comentario de cabecera de la entrada borrada "
                         f"({yaml_path.name}:{cabecera[0]}-{cabecera[-1]}): no se borra porque "
                         f"puede decir algo más — revisalo a mano.")
    cfg.print_seguro(f"\n{slug} borrado. {len(papers)} nota(s) de paper perdieron `{campo}: {nombre}`.")
    if wikis:
        # No se tocan los `[[wikilink]]`: apuntan a una nota que ya no existe y el lint los reporta
        # como BLOQUEANTES. Repararlos automáticamente sería decidir por el usuario qué decía esa
        # frase; dejarlos rotos y visibles es la conducta correcta.
        cfg.print_seguro(f"⚠ {len(wikis)} nota(s) tienen `[[{nombre}]]`, que ahora es un wikilink "
                         f"ROTO (bloqueante en el lint): repará o quitá cada uno —")
        for f in wikis[:10]:
            cfg.print_seguro(f"    · {f.relative_to(cfg.WIKI)}")
    if huerfanos:
        cfg.print_seguro(f"⚠ {len(huerfanos)} nota(s) de paper quedaron SIN destino (D-23, "
                         f"bloqueante): {', '.join(huerfanos[:8])}"
                         + (" …" if len(huerfanos) > 8 else "")
                         + "\n    No se borran: son extracción ya pagada. Reasignalas o borralas a mano.")
    for f in papers:
        make_notes.retarget_artifacts(f.stem)
    if movidos:
        cfg.print_seguro(f"→ {len(movidos)} artefacto(s) de papers compartidos eran la única copia y pasaron al "
                         f"slug de otro de sus sujetos: {', '.join(movidos[:6])}" + (" …" if len(movidos) > 6 else ""))
    if sin_copia:
        cfg.print_seguro(f"⚠ {len(sin_copia)} nota(s) siguen y se quedaron SIN su PDF o su `.txt`: ningún otro "
                         f"sujeto suyo tiene slug ({', '.join(sin_copia[:8])})")
    vistas = [f.stem for f in papers if any(es_suyo(s) for s in cfg.read_subjects(
        cfg.split_fm(f.read_text(encoding="utf-8"))))]
    if vistas:
        cfg.print_seguro(f"⚠ {len(vistas)} nota(s) conservan la `## Vista` de {nombre!r}: la lectura ocurrió y no "
                         f"se borra ({', '.join(vistas[:8])})")
    cfg.print_seguro("→ cerrá con `python scripts/lint.py --cierre` (tiene que dar 0)")
    return 0


def rename(viejo: str, nuevo: str, yes: bool) -> int:
    """Renombra el slug en las ocho capas. Dry-run sin `--yes`.  @inv INV-19"""
    tipo, nombre, meta = resolver(viejo)
    # #570 — with `concept == slug` (or no `concept`) the note is named like the slug, so it is a
    # layer of the slug and moves with it. #562 refused this case, but it is the NORMAL one (10 of
    # 10 themes in a real vault): a refusal there left no tool to rename any theme.
    mueve_nota = tipo != "star" and str(meta.get("concept") or viejo) == viejo
    if (ya := buscar(nuevo)):      # #728: declared and not ingested has no layer on disk to collide
        sys.exit(f"el slug {nuevo!r} ya está declarado ({ya[0]}, clave {ya[1]!r}) — renombrar encima deja dos "
                 f"entradas con el mismo slug y una pierde su config. Elegí otro, o borrá ésa primero.")
    if not yes:
        plan(viejo)
        cfg.print_seguro(f"\n⛔ dry-run: no se renombró nada. Repetí con `--yes` para aplicar "
                         f"({viejo} → {nuevo}).")
        return 0
    # ⛔ La guarda mira LAS OCHO CAPAS, con la misma lista que usan las tres operaciones. Miraba
    # dos (`registro` y `fulltext`), así que renombrar sobre un slug con ground-truth y ficha los
    # **pisaba**: `Path.rename` sobreescribe en POSIX, y el script salía con 0 y mensaje de éxito.
    # Reproducido en la pasada `/auditar` del 2026-08-28: la síntesis cara del LLM de la ficha
    # destino desapareció, `stars.yaml` quedó con dos entradas con el mismo slug, y el daño es
    # **invisible después** — el espejo #70 compara la ficha nueva contra el JSON nuevo y da
    # consistente. Es exactamente lo que el mensaje de abajo dice que no puede pasar.
    # La capa `nota` de un TEMA se excluye porque el rename no la toca (#169: se llama por
    # `concept`, no por slug), así que su existencia no es una colisión.
    meta_nuevo = {**meta, "concept": nuevo} if mueve_nota else meta
    ocupadas = [k for k, _ in capas(nuevo, tipo, meta_nuevo)
                if not (k in ("nota", "verif") and tipo != "star" and not mueve_nota)]
    if ocupadas:
        sys.exit(f"ya hay artefactos bajo el slug {nuevo!r} ({', '.join(ocupadas)}) — renombrar "
                 f"encima fusionaría dos entidades en silencio y PISARÍA esas capas. Elegí otro "
                 f"slug o borrá la que sobra primero (`entity.py delete {nuevo}`).")
    # #561 — the curated YAML is edited by text surgery, computed BEFORE moving anything: if the
    # entry has a shape the surgery does not understand it refuses, and nothing was moved.
    if tipo == "star":
        # In `stars.yaml` the key is the canonical NAME and the slug is a field: the field is renamed
        # and the key stays (renaming the star is another operation).
        yaml_path, yaml_nuevo = cfg.STARS_YAML, _yaml_edited(
            cfg.STARS_YAML, nombre, field=("slug", viejo, nuevo))
    else:
        concepto = ("concept", viejo, nuevo) if mueve_nota and meta.get("concept") else None
        yaml_path, yaml_nuevo = cfg.THEMES_YAML, _yaml_edited(cfg.THEMES_YAML, viejo, new_key=nuevo,
                                                              field=concepto)
    # #562 — the registro carries its own `slug:` and every `save_*` does `setdefault("slug", …)`,
    # which KEEPS a stale one forever. Rewritten here, before moving: if it cannot be read,
    # `save_registro` refuses and nothing moved yet.
    if cfg.registro_path(viejo).exists():
        reg = cfg.load_registro(viejo)
        reg["slug"] = nuevo
        cfg.save_registro(viejo, reg)
    if tipo == "star":
        # #562 — the ground-truth JSON and the ficha carry the slug inside too: the JSON's stale
        # `slug` is a BLOCKING «renombre a medias» in the lint. The JSON's one exact line by text;
        # the ficha's key by the frontmatter key writer (#697: a regex missed `slug: "x"`).
        gt_json = cfg.GROUND_TRUTH / f"{viejo}.json"
        if gt_json.exists():
            t = gt_json.read_text(encoding="utf-8")
            n = t.replace(f'"slug": {json.dumps(viejo)}', f'"slug": {json.dumps(nuevo)}', 1)
            if n != t:
                cfg.write_text_atomic(gt_json, n)
        ficha = cfg.STARS / f"{viejo}.md"
        if ficha.exists() and cfg.split_fm(ficha.read_text(encoding="utf-8")).get("slug") == viejo:
            cfg.set_fm_scalar(ficha, "slug", cfg.yaml_scalar(nuevo), crear=False)
    for capa, p in capas(viejo, tipo, meta):
        if capa in ("nota", "verif") and tipo != "star" and mueve_nota:
            destino = p.parent / (nuevo + p.name[len(viejo):])     # `<viejo>.md`, `<viejo>.verif.md`
            p.rename(destino)
            cfg.print_seguro(f"  → {p.name} → {destino.name}")
            continue
        if capa in ("nota", "verif") and tipo != "star":
            # ⛔ #169. La nota de un TEMA se llama por `concept`, un campo APARTE del slug: renombrar
            # el slug no la toca. Acá había un `p.name.replace(viejo, nuevo, 1)` con un guard
            # `if p.name == destino.name: continue`, que sólo cubre el caso en que el slug NO aparece
            # en el nombre. Con `ica` → nota `ica-bss.md` —la forma normal— la nota se movía y
            # `themes.yaml` seguía apuntando a `ica-bss`: la entidad quedaba SIN NOTA ALCANZABLE y
            # los `[[wikilink]]` rotos, mientras el script imprimía que había renombrado.
            # ⚠ Su hermano de verificación (#344) va con ella: mover uno sin el otro rompe el par.
            continue
        destino = p.parent / p.name.replace(viejo, nuevo, 1)
        if p.name == destino.name:
            continue                       # nada que mover en esta capa
        p.rename(destino)
        cfg.print_seguro(f"  → {p.name} → {destino.name}")
    if yaml_nuevo is not None:
        # #570 — a `sources:`/`extra_core` item may point at `raw/pdfs/<viejo>/…`, a dir that just
        # moved: the path SEGMENT is rewritten (exact, the dir is the slug), nothing else.
        yaml_nuevo = re.sub(rf"(raw/(?:pdfs|fulltext)/){re.escape(viejo)}/", rf"\g<1>{nuevo}/",
                            yaml_nuevo)
        cfg.write_text_atomic(yaml_path, yaml_nuevo)
    if tipo == "star":
        # #562 — the `stars:` of the papers carry the NAME, which did not change; but the ficha is
        # `stars/<slug>.md`, so a `[[<slug>]]` IS a link to it and moves with it (measured: 63
        # broken wikilinks in a real vault when this branch skipped them).
        tocadas = cfg.rewrite_wikilinks(viejo, nuevo)
        n_links = len(tocadas)              # AUD-579: the moved ficha is not a rewritten wikilink
        _rewrite_note_pointers(cfg.STARS / f"{nuevo}.md", viejo, nuevo)      # #570: moved with its sidecar
        tocadas.append(cfg.STARS / f"{nuevo}.md")
        cfg.print_seguro(f"  → stars.yaml: {nombre!r} ahora tiene slug {nuevo!r} · "
                         f"{n_links} nota(s) con wikilinks reescritos (los `stars:` llevan el NOMBRE, "
                         f"que no cambió)")
    else:
        n_fm = sum(_renombrar_en_frontmatter(f, "thesis_links", viejo, nuevo)
                   for f in cfg.note_paths(cfg.PAPERS))
        tocadas = cfg.rewrite_wikilinks(viejo, nuevo)
        cfg.print_seguro(f"  → themes.yaml: {viejo!r} → {nuevo!r} · {n_fm} frontmatter(s) · "
                         f"{len(tocadas)} nota(s) con wikilinks reescritos")
        if mueve_nota:
            nota = nota_de(tipo, nuevo, meta_nuevo)
            _rewrite_note_pointers(nota, viejo, nuevo)
            tocadas.append(nota)
    notas, n_json, sin_tocar = _rewrite_subject_layers(viejo, nuevo, theme=tipo != "star")
    cfg.print_seguro(f"  → {len(notas)} nota(s) con `vistas[]`/`## Vista`/`pdf:`/`fulltext:`/alcances "
                     f"re-apuntados · {n_json} extracción(es) con `vista`/`thesis_links` reescritos")
    for f, motivo in sin_tocar:
        cfg.print_seguro(f"  ⚠ {f.relative_to(cfg.VAULT)}: NO reescrito ({motivo}) — editalo a mano")
    quedan = _mentions(viejo)
    if quedan:
        cfg.print_seguro(f"⚠ {len(quedan)} línea(s) todavía nombran {viejo!r} (texto libre, rutas, "
                         f"`methods`): NO se reescriben a ciegas — revisalas a mano:")
        for m in quedan[:40]:
            cfg.print_seguro(f"    · {m}")
        if len(quedan) > 40:
            cfg.print_seguro(f"    · … y {len(quedan) - 40} más")
    cfg.print_seguro(f"→ re-estampá lo que apunta a las rutas viejas: `make_notes.py {nuevo}"
                     f"{'' if tipo == 'star' else ' --theme'}`, `make_notes.py --restamp-pdf-links`, "
                     f"`--restamp-index` y `--restamp-matrix`")
    # #570 — rewriting a slug inside a verified block moves its anchor (D-4) while nothing the
    # claim says changed: a correction DERIVED from the operation, which is re-anchored (#282/#480),
    # not re-verified. Proposed, not run: the writer of the sidecar is `write_verif_sidecar`.
    reanclar = sorted({f for f in tocadas + notas if cfg.verif_sidecar(f).exists()})
    if reanclar:
        cfg.print_seguro(f"→ DESPUÉS de re-estampar, re-anclá ({len(reanclar)} nota(s) verificadas con "
                         f"el slug reescrito dentro de un bloque; nada de lo que afirman cambió, #480):")
        for f in reanclar:
            cfg.print_seguro(f"    python scripts/write_verif_sidecar.py "
                             f"{shlex.quote(str(f.relative_to(cfg.ROOT)))} --reanclar")
    cfg.print_seguro(f"→ anotá el renombre en `log.md` (el lint lo pide) y cerrá con "
                     f"`python scripts/lint.py --cierre {nuevo}` (tiene que dar 0)")
    return 0


def main(argv=None) -> int:
    cfg.stdout_tolerante()
    ap = argparse.ArgumentParser(
        description="Borrar o renombrar una ENTIDAD (estrella/tema) en sus ocho capas (INV-19). "
                    "Destructivo: sin --yes sólo imprime el plan.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_plan = sub.add_parser("plan", help="qué tocaría (no escribe nada)")
    p_plan.add_argument("slug")
    p_del = sub.add_parser("delete", help="borrar la entidad en las ocho capas")
    p_del.add_argument("slug")
    p_del.add_argument("--yes", action="store_true", help="aplicar (sin esto es dry-run)")
    p_ren = sub.add_parser("rename", help="renombrar el slug de la entidad")
    p_ren.add_argument("viejo")
    p_ren.add_argument("nuevo")
    p_ren.add_argument("--yes", action="store_true", help="aplicar (sin esto es dry-run)")
    args = ap.parse_args(argv if argv is not None else sys.argv[1:])
    if args.cmd == "plan":
        return plan(args.slug)
    if args.cmd == "delete":
        return delete(args.slug, args.yes)
    return rename(args.viejo, args.nuevo, args.yes)


if __name__ == "__main__":
    cfg.cli_exit(main)
