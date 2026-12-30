"""contrast.py — el lector de extracciones del paso 3c (#314/#317).

Qué protege este archivo, en una línea: **la herramienta que evita el error tiene que existir, o el
error se comete** (INV-100 aplicado al único eslabón que no tenía tooling). El defecto medido fue un
digest ad-hoc con `valor[:200]` que cortó dentro de una cita textual y el modelo la completó con lo
plausible — 2 citas fabricadas sobre 139 pares, las dos en el carácter exacto del corte.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import contrast as ct  # noqa: E402
import lib_config as cfg  # noqa: E402

LARGA = ("which requires the latent signals to be whitened before the model can be identified, "
         "and that condition is not the same as knowing the noise covariance")


def _txt(slug: str, bib: str, texto: str = "prosa del paper que no dice la cita"):
    """El `.txt` de la fuente. Sin él la cita **no es evaluable** (#324): la extracción es selectiva,
    así que sin poder mirar el índice de su propio paper no se puede afirmar que la cita se movió."""
    (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / slug / f"{bib}.txt").write_text(texto, encoding="utf-8")


def _extraccion(slug: str, bib: str, **cambios):
    d = {"bibcode": bib, "ejes": {"identificabilidad": "hace falta Sigma conocida"},
         "ground_truth": [{"que": "blanqueo", "valor": LARGA, "linea": "p. 4",
                           "regimen": "ruido gaussiano", "segunda_mano": None}]}
    d.update(cambios)
    (cfg.EXTRACCION / slug).mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / slug / f"{bib}.json").write_text(json.dumps(d), encoding="utf-8")


def test_por_default_NO_trunca_la_cita(toy_vault, capsys):
    """La garantía dura de #314: cualquier recorte del `valor` cae dentro de una cita textual, y el
    modelo la completa con lo plausible. Si no entra, el remedio es filtrar menos filas."""
    _extraccion("ica_ruido", "2013Voss")
    assert ct.main(["ica_ruido"]) == 0
    out = capsys.readouterr().out
    assert LARGA in out, "la cita entera o nada"
    assert "CORTADO" not in out


@pytest.mark.parametrize("flag", [["--corto"], ["--limite", "40"]])
def test_el_corte_por_flag_esta_RETIRADO(toy_vault, flag):
    """AUD-287: `--corto`/`--limite` eran el opt-in que reintroducía el corte medido en #314 (2
    citas fabricadas en el carácter exacto del corte) y ningún skill ni doc lo usaba. El parser
    los rechaza: la única forma de que entre menos texto es filtrar menos filas."""
    _extraccion("ica_ruido", "2013Voss")
    with pytest.raises(SystemExit) as exc:
        ct.main(["ica_ruido", *flag])
    assert exc.value.code == 2


def test_la_procedencia_viaja_con_cada_valor(toy_vault, capsys):
    """Los seis errores de atribución de la corrida medida salieron de un digest que tenía el
    `linea` y el `segunda_mano` en el JSON y no los imprimía."""
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "dureza", "valor": "the issues become significantly more complicated",
         "linea": "p. 2", "segunda_mano": "según Hyvärinen 1998"}])
    ct.main(["ica_ruido"])
    out = capsys.readouterr().out
    assert "p. 2" in out and "SEGUNDA MANO" in out


def test_filtrar_por_campo_grep_y_eje(toy_vault, capsys):
    """Contrastar es FILTRAR, no leer 32 archivos de 25 KB."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2015Voss", ground_truth=[
        {"que": "otra cosa", "valor": "nada que ver con el eje", "linea": "p. 9"}])
    ct.main(["ica_ruido", "--grep", "whitened"])
    out = capsys.readouterr().out
    assert "2013Voss" in out and "2015Voss" not in out
    ct.main(["ica_ruido", "--eje"])
    out = capsys.readouterr().out
    assert "eje `identificabilidad`" in out


def test_las_filas_llevan_UNA_sola_fuente_y_la_CITA_ADENTRO(toy_vault, capsys):
    """Agrupar bibcodes bajo una glosa compartida es cómo se fabrican atribuciones (6 medidas): que
    agrupar sea una decisión explícita y no la salida natural.

    #322 — y la fila sale **con la cita adentro**, entre comillas y con su localizador: los 12
    verdaderos positivos del gate eran errores de **copiado** (6 de atribución, 6 de cola alterada),
    o sea de mover una cadena de un archivo a otro. Si el sintetizador no re-tipea, esas dos clases
    desaparecen por construcción."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies")
    ct.main(["ica_ruido", "--filas"])
    salida = capsys.readouterr().out
    filas = [l for l in salida.splitlines() if l.startswith("| ")]
    assert len(filas) == 2
    assert all(l.count("[[") == 1 for l in filas), "una fila, una fuente"
    assert all(LARGA in l for l in filas), "la cadena ENTERA, del JSON, no un esqueleto"
    # ⛔ #330 — y sin comillas puestas por el script: `LARGA` no las trae, así que la fila no puede
    # presentarla como verbatim (ver los tests por forma, más abajo).
    assert all("«" not in l.split("|")[3] for l in filas)
    assert all("(p. 4)" in l for l in filas), "el localizador viaja pegado a la cita"
    assert all(ct.GLOSA in l for l in filas), "el único hueco es la glosa, y es visible"
    assert "no la re-tipees" in salida


def test_validar_caza_la_cita_ATRIBUIDA_A_LA_FUENTE_EQUIVOCADA(toy_vault, capsys):
    """#317/#321 — la mitad más frecuente de los verdaderos positivos (6 de 12): la frase está
    verbatim, pero en la extracción de OTRO paper citado por la nota. Eso es evidencia positiva de
    que la cita se movió, y no admite la excusa del `.txt` degradado."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    f"Dice «{LARGA}» [[2004Davies]], y lo discute [[2013Voss]].\n",
                    encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 1
    out = capsys.readouterr().out
    assert "2013Voss" in out and "atribuida a la fuente equivocada" in out


def test_validar_caza_la_cita_COMPLETADA_al_copiar(toy_vault, capsys):
    """#314/#321 — la otra mitad (6 de 12): el arranque coincide con la extracción y la cola
    diverge. Es la firma del digest truncado que el modelo completó con lo plausible."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    f"Dice «{LARGA[:80]} y por lo tanto el problema es mucho más difícil» "
                    f"[[2013Voss]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 1
    assert "la cola diverge" in capsys.readouterr().out


def test_el_SILENCIO_de_la_extraccion_no_bloquea(toy_vault, capsys):
    """#321 — la extracción es una transcripción **selectiva y lenteada** (#188) y el framework manda
    citar del PDF (#205): su silencio no prueba fabricación. Medido, sólo 12 de 32 hits eran reales
    y entre los otros 20 había una cita que #315 usa como ejemplo de cita CORRECTA. Se declara como
    no evaluable (D-43), nunca como hallazgo."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    "El método «una frase legítima leída del PDF y no transcripta» "
                    "[[2013Voss]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 0
    out = capsys.readouterr().out
    assert "la transcripción es SELECTIVA" in out and "1 no evaluable" in out


def test_validar_437_la_extraccion_de_un_PDF_REEMPLAZADO_marca_y_no_bloquea(toy_vault, capsys):
    """⛔ #437 — después de reemplazar el preprint por el publicado, la cita corregida a la redacción
    publicada era «alterada»: el gate comparaba contra la extracción, que es la lectura del
    PREPRINT (23 pares medidos, la nota correcta bloqueaba). Con `_paginacion` la extracción no es
    juez del documento en disco: si el `.txt` nuevo calla, sale con la marca `⚠verificar en el PDF`
    (rc 0); si el `.txt` nuevo trae el arranque y sigue distinto, sí bloquea (rc 1)."""
    _extraccion("ica_ruido", "2013Voss", _paginacion={"reemplazo": "2026-09-10", "motivo": "editor"})
    _txt("ica_ruido", "2013Voss")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    f"Dice «{LARGA[:80]} y por lo tanto el problema es mucho más difícil» "
                    f"[[2013Voss]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 0, "la lectura vieja no acusa sola"
    out = capsys.readouterr().out
    assert "PDF REEMPLAZADO" in out and cfg.VERIFICAR_PDF_MARK.split("(")[0].strip() in out, out
    assert "1 con el `.txt` en contra" in out or "discrepan" in out.lower() or "⚠" in out


def test_validar_437_el_txt_NUEVO_que_sigue_distinto_BLOQUEA(toy_vault, capsys):
    """La otra mitad de #437: el `.txt` del PDF nuevo trae el arranque y sigue distinto → contra el
    documento en disco la cita SÍ está alterada. Bloquea, y el mensaje nombra al testigo nuevo."""
    _extraccion("ica_ruido", "2013Voss", _paginacion={"reemplazo": "2026-09-10", "motivo": "editor"})
    _txt("ica_ruido", "2013Voss", f"prosa. {LARGA[:80]} and the published wording goes elsewhere. fin.")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    f"Dice «{LARGA[:80]} y por lo tanto el problema es mucho más difícil» "
                    f"[[2013Voss]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 1
    assert "`.txt` NUEVO" in capsys.readouterr().out


def test_validar_calla_cuando_la_nota_es_FIEL_a_la_extraccion(toy_vault, capsys):
    """El control, y la diferencia con #220: la cita puede no estar en el `.txt` (degradado) y estar
    en la extracción — ahí la nota está bien y no hay nada que reportar."""
    _extraccion("ica_ruido", "2013Voss")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    f"Dice «{LARGA}» [[2013Voss]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "0 cita(s) con evidencia positiva de alteración" in capsys.readouterr().out


def test_la_nota_de_filas_sale_SOLO_con_filas(toy_vault, capsys):
    """El aviso existe para que agrupar sea una decisión consciente; sin filas que mostrar sería
    ruido, y un aviso que se imprime siempre se deja de leer."""
    _extraccion("ica_ruido", "2013Voss")
    ct.main(["ica_ruido", "--filas", "--grep", "nada-que-matchee"])
    assert "ESQUELETO" not in capsys.readouterr().out
    ct.main(["ica_ruido"])                       # sin --filas tampoco
    assert "ESQUELETO" not in capsys.readouterr().out


def test_validar_no_inventa_sobre_una_fuente_SIN_extraccion(toy_vault, capsys):
    """Sin extracción de esa fuente el chequeo **no es evaluable**, y decir «la inventaste» sería el
    veredicto fabricado que D-43 prohíbe."""
    _extraccion("ica_ruido", "2013Voss")
    nota = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [concept]\n---\n\n# ICA ruidosa\n\n"
                    "Dice «una cita larga de una fuente que no tiene extracción en disco» "
                    "[[2099Nadie]].\n",
                    encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "sin `.txt` ni extracción en disco" in capsys.readouterr().out


def test_sin_extracciones_rehusa_en_vez_de_imprimir_cero(toy_vault, capsys):
    """D-43: un `0 valores` sobre un directorio que no existe se lee como «no hay nada que
    contrastar», que es lo contrario de «el fan-out todavía no corrió»."""
    assert ct.main(["ica_ruido"]) == 2
    assert "no hay extracciones" in capsys.readouterr().out


def test_un_json_ROTO_se_declara(toy_vault, capsys):
    """El artefacto más caro de la cadena no se saltea en silencio."""
    (cfg.EXTRACCION / "ica_ruido").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica_ruido" / "roto.json").write_text("{no json", encoding="utf-8")
    ct.main(["ica_ruido"])
    assert "no parsea" in capsys.readouterr().out


def test_693_un_json_que_NO_es_un_objeto_se_declara_y_no_voltea_el_gate(toy_vault, capsys):
    """  @inv INV-103
    #693 — `extracciones` recorría por su cuenta y pasaba un `[1, 2]` a `extraction_identity`:
    `AttributeError` y `contrast --validar` caído en toda la bóveda. Recorre `cfg.iter_extractions`."""
    (cfg.EXTRACCION / "ica_ruido").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica_ruido" / "lista.json").write_text("[1, 2]", encoding="utf-8")
    assert ct.extracciones("ica_ruido") == []
    assert "lista.json" in capsys.readouterr().out


def test_la_atribucion_viaja_pegada_a_la_cita(toy_vault, capsys):
    """#322 — la clase medida más frecuente (6 de 12): la frase de un paper puesta bajo otro
    bibcode. Con la cita y el `[[bibcode]]` saliendo juntos del mismo JSON, elegir mal deja de ser
    posible: no hay elección."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "blanqueo", "valor": "lo que dice Voss 2013", "linea": "p. 4"}])
    _extraccion("ica_ruido", "2015Voss", ground_truth=[
        {"que": "blanqueo", "valor": "lo que dice el OTRO Voss", "linea": "p. 7"}])
    ct.main(["ica_ruido", "--filas"])
    filas = [l for l in capsys.readouterr().out.splitlines() if l.startswith("| ")]
    por_bib = {l.split("[[")[1].split("]]")[0]: l for l in filas}
    assert "lo que dice Voss 2013 (p. 4)" in por_bib["2013Voss"]
    assert "lo que dice el OTRO Voss (p. 7)" in por_bib["2015Voss"]


def test_la_celda_de_la_fila_escapa_la_barra(toy_vault, capsys):
    """#240 — un `|` crudo en la cita PARTE la fila, y la afirmación queda invisible para el lector
    mientras el lint la sigue contando. Lo hace la máquina, que es el punto de #322."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "norma", "valor": "el operador |x| de la ecuación", "linea": "p. 2"}])
    ct.main(["ica_ruido", "--filas"])
    fila = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("| "))
    assert r"\|x\|" in fila, "el `|` de la cita sale escapado"
    # Cuatro celdas: el `|` escapado no cuenta como separador, así que GFM no parte la fila.
    assert fila.replace(r"\|", "").count("|") == 5


def _nota_323(nombre: str, cuerpo: str):
    f = cfg.CONCEPTS / "methods" / f"{nombre}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"---\ntags: [concept]\n---\n\n# {nombre}\n\n{cuerpo}\n", encoding="utf-8")
    return f


def test_el_barrido_declara_su_POBLACION(toy_vault, capsys):
    """INV-40 — un `0` sin denominador no distingue «miré todo» de «no miré nada», y acá el segundo
    caso pasa de verdad: sin extracciones la población es cero."""
    _extraccion("ica_ruido", "2013Voss")
    _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "nota(s) de toda la bóveda" in out and "1 cita(s)" in out
    assert "0 cita(s) con evidencia POSITIVA de alteración ✅" in out


def test_el_barrido_sin_UNA_cita_mirada_sale_NO_EVALUADO(toy_vault, capsys):
    """D-43 — sin extracciones el barrido no puede mirar nada. Un cero silencioso ahí se lee como
    veredicto: es el falso limpio que el framework persigue."""
    _nota_323("sin-citas", "Prosa sin ninguna cita textual.")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "NO EVALUADO" in out and "ninguna cita mirada" in out


def test_el_barrido_es_un_GATE(toy_vault, capsys):
    """exit ≠ 0 con hallazgos bloqueantes, para que sirva en CI y en el cierre de la operación."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    _nota_323("ica-ruido", f"Dice «{LARGA}» [[2004Davies]], y lo discute [[2013Voss]].")
    assert ct.main(["--validar"]) == 1
    assert "atribuida a la fuente equivocada" in capsys.readouterr().out


def test_el_barrido_por_SUJETO_acota_la_poblacion(toy_vault, capsys):
    """#121 — con el slug el alcance son las notas del sujeto (la entidad y los papers con extracción
    ahí). Sin slug, toda la bóveda."""
    _extraccion("ica_ruido", "2013Voss")
    _nota_323("ica_ruido", f"Dice «{LARGA}» [[2013Voss]].")
    _nota_323("otro-tema", "Prosa de otro tema.")
    ct.main(["ica_ruido", "--validar"])
    acotado = capsys.readouterr().out
    ct.main(["--validar"])
    entero = capsys.readouterr().out
    assert "notas de `ica_ruido`" in acotado
    assert int(acotado.split("> sobre ")[1].split(" ")[0]) < int(entero.split("> sobre ")[1].split(" ")[0])


def test_la_cita_que_SU_txt_dice_no_es_atribucion_equivocada(toy_vault, capsys):
    """#324 — el falso positivo medido, y el que más iba a doler: `--validar` es paso de cierre
    con exit ≠ 0 desde #323, así que un falso positivo **frena operaciones**.

    Boilerplate de A&A («only available in electronic form at the CDS») que está verbatim en el
    `.txt` del paper que la nota cita, que la extracción **selectiva** (#188) de ese paper no
    transcribió, y que la extracción de otro paper del corpus sí. El lint no lo marcaba porque prueba
    contra el `.txt` de su fuente **primero**; `contrast` iba derecho a comparar extracciones."""
    BOILER = "only available in electronic form at the CDS via anonymous ftp"
    _extraccion("ica_ruido", "2016Diaz", ground_truth=[
        {"que": "otra cosa", "valor": "lo que este paper sí aporta", "linea": "p. 3"}])
    _extraccion("ica_ruido", "2009Nunez", ground_truth=[
        {"que": "tablas", "valor": BOILER, "linea": "p. 1"}])
    _txt("ica_ruido", "2016Diaz", f"prosa del paper. {BOILER}. más prosa.")
    _txt("ica_ruido", "2009Nunez")
    nota = _nota_323("ica-ruido", f"Las tablas están «{BOILER}» [[2016Diaz]].\n\n"
                                  f"El blanqueo lo trata [[2009Nunez]].")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "atribuida a la fuente equivocada" not in capsys.readouterr().out
    # Y no sale por ninguna otra puerta: la cita está en el `.txt` de SU fuente, así que no hay NADA
    # que decir — ni «se movió» ni «el `.txt` la parte». Es el paso 1 del orden, y es el que muere si
    # alguien lo saltea.
    import lint as lt
    lt.main([])
    assert BOILER[:40] not in capsys.readouterr().out


def test_PARIDAD_con_el_lint_sobre_el_mismo_insumo(toy_vault, capsys):
    """Regla de método nº 2 y #222 — las dos implementaciones de la misma regla ya divergían (13 vs
    12 sobre el mismo corpus el mismo día). Lo que se compara son **las dos salidas sobre el mismo
    insumo**, no las dos constantes: que el número estuviera duplicado es justo lo que no se
    detectaba, y comparar constantes no habría cazado la divergencia de orden que produjo el falso
    positivo."""
    import lint as lt
    BOILER = "only available in electronic form at the CDS via anonymous ftp"
    _extraccion("ica_ruido", "2016Diaz", ground_truth=[
        {"que": "otra", "valor": "otra cosa", "linea": "p. 3"}])
    _extraccion("ica_ruido", "2009Nunez", ground_truth=[
        {"que": "tablas", "valor": BOILER, "linea": "p. 1"}])
    _txt("ica_ruido", "2016Diaz", f"prosa del paper. {BOILER}. más prosa.")
    _txt("ica_ruido", "2009Nunez")
    nota = _nota_323("ica-ruido",
                     f"Las tablas están «{BOILER}» [[2016Diaz]].\n\n"
                     f"Y además dice «{LARGA}» [[2009Nunez]].")
    lt.main([])
    reporte = capsys.readouterr().out
    de_contrast = ct.validar(nota, mostrar=False)["alteradas"]
    # ninguno de los dos marca el boilerplate: está en el `.txt` de SU fuente (#324)
    assert BOILER[:40] not in reporte
    assert not [m for _ln, m in de_contrast if BOILER[:40] in m]
    # y ninguno de los dos lo llama alterado: la extracción calla, y el silencio no es evidencia
    assert "atribuida a la fuente equivocada" not in reporte
    assert not de_contrast


# ── #385 · el copiado sin re-tipear existía sólo para el INVENTARIO ──

def test_cita_emite_el_fragmento_pegable_en_PROSA(toy_vault, capsys):
    """#385 — `--filas` emite una fila de tabla, que sirve sólo al inventario. La síntesis es
    PROSA, y en una ficha real es donde vive la mayoría de las citas: 33 de 43 en la medida. Para
    ésas no había ningún comando que emitiera el fragmento, así que se transcribían a mano — el
    gesto que #322 declara inseguro, y el que produjo el defecto que abrió el issue («methods would
    produce» donde la fuente dice «methods of measurements would produce»).

    Tres cosas que un LLM transcribiendo se come y el fragmento tiene que traer: la cadena tal
    cual, el localizador, y el `[[bibcode]]` PEGADO (#325)."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "blanqueo", "valor": f"«{LARGA}»", "linea": "p. 4", "segunda_mano": None}])
    ct.main(["ica_ruido", "--cita", "--grep", "latent"])
    out = capsys.readouterr().out
    assert f"«{LARGA}» (p. 4) [[2013Voss]]" in out, out


def test_cita_respeta_las_TRES_formas_de_comillas(toy_vault, capsys):
    """#330 — las comillas son las del EXTRACTOR: `valor` llega entre «» (verbatim), con «» adentro
    (glosa con la cita adentro) o sin «» (dato de tabla o prosa, que NO es verbatim). Emitir «» en el
    tercer caso publicaría como palabras del paper lo que no lo es."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "a", "valor": f"«{LARGA}»", "linea": "p. 1"},
        {"que": "b", "valor": f"el extractor glosa: «{LARGA[:50]}» y sigue", "linea": "p. 2"},
        {"que": "c", "valor": "K = 2.5 m/s, valor de tabla sin comillas", "linea": "p. 3"}])
    ct.main(["ica_ruido", "--cita"])
    out = capsys.readouterr().out
    assert f"«{LARGA}» (p. 1) [[2013Voss]]" in out                       # verbatim: tal cual
    assert f"el extractor glosa: «{LARGA[:50]}» y sigue (p. 2) [[2013Voss]]" in out   # la glosa, sin envolver
    assert "K = 2.5 m/s, valor de tabla sin comillas (p. 3) [[2013Voss]]" in out
    assert "«K = 2.5" not in out, "el script no agrega comillas: no sabe qué es verbatim"


def test_cita_arrastra_la_marca_de_SEGUNDA_MANO(toy_vault, capsys):
    """El valor que la fuente atribuye a otro trabajo no es de esa fuente (#103, el mecanismo de
    error nº 1 medido): la prosa que pegue el fragmento no puede perder la marca."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "a", "valor": f"«{LARGA}»", "linea": "p. 4", "segunda_mano": "Comon 1994"}])
    ct.main(["ica_ruido", "--cita"])
    assert "SEGUNDA MANO: Comon 1994" in capsys.readouterr().out


# ── #373 · las citas de `## Vista` no las miraba NINGUNA capa ──

def _nota_paper(bib: str, cuerpo: str):
    """Una nota de paper con su `## Vista`: ahí el bibcode es la NOTA, no un link adyacente."""
    f = cfg.PAPERS / f"{bib}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"---\nbibcode: {bib}\ntags: [paper]\n---\n\n# {bib}\n\n"
                 f"## Vista — ica_ruido\n\n{cuerpo}\n", encoding="utf-8")
    return f


def test_una_cita_de_la_VISTA_distinta_de_SU_extraccion_se_reporta_y_NO_bloquea(toy_vault, capsys):
    """#373 — el 99,7 % de las transcripciones directas del PDF no las contrastaba nadie: medido en
    una bóveda real, **3838** citas de ≥40 caracteres en las `## Vista` de 159 notas de paper, de
    las cuales el fan-out de verify veía **11**.

    Son dos capas fallando a la vez: `verify-citations` empareja `(afirmación, [[bibcode]])` y ahí
    el bibcode es la NOTA, no un link, así que no hay par; y el gate de #323 trata el silencio de la
    extracción como *no evaluable* (#318, correcto) — pero acá la extracción **es el original de la
    cita**, así que una divergencia nota↔extracción es justo el caso que debe acusar.

    ⛔ #634 corrige la mitad que acusaba: la extracción es el ORIGINAL de la copia, así que no es
    testigo ni para aprobarla ni para acusarla — corregir la vista contra el PDF la deja distinta de
    su JSON a propósito, y bloqueaba (1995BellSejnowski, en una bóveda viva). En `contrast` sale
    contada como no evaluable (el lint la lista como la que el `.txt` no confirma), nunca `alterada`."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    _nota_paper("2013Voss", f"Dice «{LARGA[:80]} y de ahí sale todo lo demás».")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "la cola diverge" not in out and "1 no evaluable(s)" in out, out


def test_la_cita_FIEL_de_la_vista_no_se_reporta(toy_vault, capsys):
    """El control: la misma cita, sin alterar, no es un hallazgo."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    _nota_paper("2013Voss", f"Dice «{LARGA}».")
    assert ct.main(["--validar"]) == 0, capsys.readouterr().out


def test_el_SILENCIO_de_la_extraccion_sobre_la_vista_NO_bloquea(toy_vault, capsys):
    """#318 no se afloja: la extracción es una transcripción **selectiva** (#188) y se cita del PDF
    (#205), así que lo que no transcribió no prueba nada."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    _nota_paper("2013Voss", "Dice «una frase que la extracción nunca transcribió, larga y distinta».")
    assert ct.main(["--validar"]) == 0, capsys.readouterr().out


def test_el_bibcode_de_la_nota_SE_SUMA_al_adyacente(toy_vault, capsys):
    """El recorte, y lo midió la bóveda real: una fila de la vista cita a su propio paper y menciona
    OTRO en una celda vecina. Con «el adyacente gana», esa mención le roba la atribución —5
    hallazgos, los 5 falsos, y el mensaje nombraba la fuente correcta—, que es el modo de falla de
    #325 dentro de una tabla. Con la UNIÓN no hay acusación falsa en ninguna dirección."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": LARGA, "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies"); _txt("ica_ruido", "2013Voss")
    _nota_paper("2013Voss", f"Comparado con [[2004Davies]], que dice «{LARGA}».")
    assert ct.main(["--validar"]) == 0, capsys.readouterr().out


# ── #374 · la identidad de una extracción es su `bibcode`, no el nombre del archivo ──

def _segunda_lente(slug: str, bib: str, valor: str, sufijo: str = "__orden"):
    """La extracción de una SEGUNDA lente (#239/#308): mismo `bibcode`, otro archivo.

    Es el caso que #308 construyó y que destapó el defecto: mientras el nombre del archivo ES el
    bibcode, las dos identidades coinciden y la divergencia es invisible."""
    d = {"bibcode": bib, "ejes": {"cuantas_se_piden": "por criterio de orden"},
         "vista": {"sujeto": slug, "tipo": "theme", "txt": slug, "fuente": "abstract"},
         "ground_truth": [{"que": "orden", "valor": valor, "linea": "p. 7"}]}
    (cfg.EXTRACCION / slug).mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / slug / f"{bib}{sufijo}.json").write_text(json.dumps(d), encoding="utf-8")


def test_la_extraccion_se_identifica_por_su_BIBCODE(toy_vault):
    """#374 — `contrast` la identificaba por `f.stem` y `harvest_views` por `data["bibcode"]`: dos
    consumidores del MISMO directorio con dos identidades. Es el defecto que #228 ya pagó una vez en
    el otro sentido, y la conclusión de entonces fue mapear por el campo de adentro.  @inv INV-103"""
    _segunda_lente("ica_ruido", "2013Voss", LARGA)
    assert [b for b, _ in ct.extracciones("ica_ruido")] == ["2013Voss"]


def test_la_segunda_lente_ENTRA_en_la_poblacion_del_gate(toy_vault, capsys):
    """El falso limpio que el defecto producía: las citas de la segunda lente caían **todas** en «no
    evaluable» y `--validar` daba `rc 0` sobre citas que no había mirado. Medido en una bóveda
    real: 309 citas nuevas, 309 no evaluables, rc 0 (#374).

    Acá la nota altera la cola de una cita que la segunda lente sí tiene: tiene que BLOQUEAR."""
    _segunda_lente("ica_ruido", "2013Voss", LARGA)
    _txt("ica_ruido", "2013Voss")
    _nota_323("ica-ruido", f"Dice «{LARGA[:80]} y por eso el problema se vuelve trivial» "
                           f"[[2013Voss]].")
    assert ct.main(["--validar"]) == 1
    assert "la cola diverge" in capsys.readouterr().out


def test_un_bibcode_con_VARIAS_lentes_se_cruza_contra_TODAS(toy_vault, capsys):
    """El corolario: un bibcode puede tener N extracciones (una por lente), y la cita respaldada por
    cualquiera de ellas es correcta. Cruzar contra una sola convertiría una cita fiel en hallazgo."""
    _extraccion("ica_ruido", "2013Voss")                       # primera lente
    _segunda_lente("ica_ruido", "2013Voss", "el orden se elige por el criterio de estabilidad")
    _txt("ica_ruido", "2013Voss")
    _nota_323("ica-ruido", "Dice «el orden se elige por el criterio de estabilidad» [[2013Voss]].")
    assert ct.main(["--validar"]) == 0
    # ⛔ El `rc 0` no alcanza: con el defecto vivo también daba 0, por SILENCIO (la cita no estaba en
    # la extracción que el stem le hacía ver). La diferencia es que ahora la mira y la respalda.
    assert "0 no evaluable(s)" in capsys.readouterr().out


def test_las_filas_emiten_el_BIBCODE_como_wikilink(toy_vault, capsys):
    """#322 manda pegar la fila sin re-tipearla, así que un wikilink al nombre del archivo se
    llevaba puesto el inventario: `[[2001Levine__orden]]` no resuelve, y un wikilink roto es
    **bloqueante**. Medido: 13 identificadores que no resolvían."""
    _segunda_lente("ica_ruido", "2013Voss", LARGA)
    ct.main(["ica_ruido", "--filas"])
    out = capsys.readouterr().out
    assert "[[2013Voss]]" in out and "__orden" not in out


def test_la_poblacion_del_sujeto_sale_del_BIBCODE(toy_vault, capsys):
    """La otra mitad del mismo `f.stem`: con el archivo renombrado, la nota del paper quedaba fuera
    de la población del barrido acotado. Medido: 32 stems de extracción, 13 sin ninguna nota."""
    _segunda_lente("ica_ruido", "2013Voss", LARGA)
    (cfg.PAPERS).mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2013Voss.md").write_text("---\ntags: [paper]\n---\n\n# V\n", encoding="utf-8")
    assert cfg.PAPERS / "2013Voss.md" in ct._notes_of("ica_ruido")


def test_698_la_poblacion_del_sujeto_usa_note_stem_y_la_nota_del_concepto(toy_vault):
    """#698 — `_notes_of` filtraba por `f.stem in {bibcode, slug}`: un bibcode con `/` (su nota es
    `astro-ph_9605059.md`, `cfg.note_stem`) y un concepto cuya nota no se llama como el slug
    (`concept:` de `themes.yaml`, `cfg.entity_note`) quedaban fuera del barrido acotado.

    @inv INV-103"""
    import yaml
    cfg.THEMES_YAML.write_text(yaml.safe_dump({"ica_ruido": {
        "title": "ICA", "concept": "ica-con-ruido", "area": "methods"}}), encoding="utf-8")
    (cfg.EXTRACCION / "ica_ruido").mkdir(parents=True, exist_ok=True)
    (cfg.EXTRACCION / "ica_ruido" / "astro-ph_9605059.json").write_text(
        json.dumps({"bibcode": "astro-ph/9605059"}), encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    paper = cfg.PAPERS / "astro-ph_9605059.md"
    paper.write_text("---\ntags: [paper]\n---\n\n# V\n", encoding="utf-8")
    (cfg.CONCEPTS / "methods").mkdir(parents=True, exist_ok=True)
    concepto = cfg.CONCEPTS / "methods" / "ica-con-ruido.md"
    concepto.write_text("---\ntags: [methods]\n---\n\n# ICA\n", encoding="utf-8")
    pob = ct._notes_of("ica_ruido")
    assert paper in pob and concepto in pob, pob


def test_PARIDAD_de_identidad_entre_los_consumidores_de_extraccion(toy_vault):
    """Regla de método nº 2 sobre dos LECTORES del mismo artefacto: o comparten la función, o
    divergen. Hoy son dos (`contrast` y `harvest_views`) y ya habían divergido; lo que se compara es
    la resolución sobre el mismo archivo, no las dos constantes."""
    import harvest_views as hv
    _segunda_lente("ica_ruido", "2013Voss", LARGA)
    (cfg.PAPERS).mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2013Voss.md").write_text("---\ntags: [paper]\n---\n\n# V\n", encoding="utf-8")
    # los TRES lectores sobre el mismo archivo: el que lista, el que indexa para el gate, y el
    # cosechador — que resuelve la nota destino y por eso su respuesta se ve en el disco.
    assert [b for b, _ in ct.extracciones("ica_ruido")] == ["2013Voss"]
    assert cfg._extraction_index().get("2013Voss")
    assert hv.harvest("ica_ruido", theme=True)["cosechadas"] == 1
    # el cosechador resolvió `2013Voss__orden.json` → `2013Voss.md`: la vista quedó en ESA nota
    assert "sujeto: ica_ruido" in (cfg.PAPERS / "2013Voss.md").read_text(encoding="utf-8")


# ── #386/#387 · el `log` es append-only, así que su corrección es una MARCA y no una edición ──

def _log(cuerpo: str):
    """El `log.md` de la bóveda: append-only por contrato, y por eso corregible sólo por marca."""
    cfg.LOG.parent.mkdir(parents=True, exist_ok=True)
    cfg.LOG.write_text(f"# Log\n\n{cuerpo}\n", encoding="utf-8")
    return cfg.LOG


def test_la_marca_del_log_YA_NO_exime_en_contrast(toy_vault, capsys):
    """⛔ #391 — la marca `⚠ corregido` dejó de eximir, acá y en el lint, y por el mismo motivo: era
    una convención en TEXTO LIBRE que decidía un chequeo. Existía porque el `log` llevaba una cita
    textual —una afirmación chequeable por máquina en el único lugar que ninguna capa de
    verificación audita—, así que la salida fue sacar la cita del log, no mejorar la marca.

    La paridad con el lint sigue siendo el punto (INV-141): las dos salidas se mueven juntas porque
    la regla vive en UNA función.  @inv INV-141"""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    _log(f"## 2026-08-31 — nota vieja\n\n"
         f"- Dice «{LARGA}» [[2004Davies]], y lo discute [[2013Voss]].\n"
         f"  ⚠ corregido 2026-09-01 → entrada «corrección» del 2026-09-01: la atribución va al "
         f"otro bibcode.")
    assert ct.main(["--validar"]) != 0, "con la marca puesta, la cita alterada SIGUE siendo un hallazgo"


def test_la_entrada_del_log_que_CITA_una_cita_defectuosa_es_MENCION(toy_vault, capsys):
    """#387 — el caso REFLEXIVO, que no tenía salida dentro de la regla: una entrada que documenta
    una cita mal formada **tiene que citarla para explicarla**, y en cuanto la cita *es* una cita
    mal formada a los ojos del chequeo. Medido en una bóveda real: la entrada que corrige el
    defecto se reportaba a sí misma. Dentro de un blockquote del `log` la cita es una MENCIÓN, no
    una afirmación de la bóveda — misma doctrina que `SECCIONES_ESTAMPADAS`."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    _log("## 2026-09-01 — corrección de una cita del propio log (#238)\n\n"
         "La entrada vieja publicaba el bibcode del lado equivocado:\n\n"
         f"> Dice «{LARGA}» [[2004Davies]], y lo discute [[2013Voss]].")
    assert ct.main(["--validar"]) == 0, capsys.readouterr().out


def test_la_marca_del_log_NO_exime_a_una_nota_normal(toy_vault, capsys):
    """El recorte que hace que la exención no sea un agujero: `⚠ corregido` es la quinta marca en
    línea y vive **sólo en `log.md`** (es la salida de un artefacto append-only). Escribirla en una
    ficha o un concepto no apaga nada — ahí la corrección se hace editando la nota."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    _nota_323("ica-ruido", f"⚠ corregido 2026-09-01 → otra cosa. "
                           f"Dice «{LARGA}» [[2004Davies]], y lo discute [[2013Voss]].")
    assert ct.main(["--validar"]) == 1


def test_PARIDAD_lint_contrast_sobre_la_MENCION_del_log(toy_vault, capsys):
    """#387 nombra el problema de fondo: una convención en PROSA **no compone** — cada chequeo la
    tiene que aprender por separado, hoy son dos y ya divergían. #391 lo cerró sacando la única
    convención en prosa que quedaba; lo que sobrevive es ESTRUCTURAL (el blockquote sale de
    `Block.kind`). La regla vive en UNA función y los dos consumidores la llaman: lo que se compara
    son las dos salidas sobre el mismo insumo.  @inv INV-141"""
    import lint as lt
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "2004Davies", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _txt("ica_ruido", "2004Davies")
    _log(f"## 2026-09-01 — corrección\n\n"
         f"> la entrada del 2026-08-31 decía «{LARGA}» [[2004Davies]], y la atribución va al otro "
         f"bibcode.")
    lt.main([])
    reporte = capsys.readouterr().out
    assert LARGA[:40] not in reporte, "el lint tampoco la reporta"
    assert ct.validar(cfg.LOG, mostrar=False)["alteradas"] == []


def test_el_barrido_GLOBAL_registra_cuando_se_corrio(toy_vault, capsys):
    """#386 — el gate más fuerte del framework se corría «cuando alguien se acordaba»: `maintain`
    declara la pasada periódica de RED y ninguna de citas, y el paso 6a del skill lo corre **con el
    slug**, que devuelve 0 mientras el global devuelve 1. Medido: cuatro sujetos cerrados con
    `lint --cierre` en 0 y el gate global **nunca en verde**, sin que nada lo dijera.

    Se registra igual que la caducidad (D-46): *cuándo se miró* es información de la bóveda, no de
    la máquina, así que viaja versionada."""
    _extraccion("ica_ruido", "2013Voss")
    _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.main(["--validar"]) == 0
    reg = cfg.REGISTRO / "_citas.yaml"
    assert reg.exists(), "la pasada global no dejó registro"
    import yaml
    pasada = yaml.safe_load(reg.read_text(encoding="utf-8"))["ultima_pasada_citas"]
    assert pasada["fecha"] and pasada["version"]
    assert pasada["poblacion"]["notas"] == 1 and pasada["poblacion"]["citas"] == 1
    assert pasada["alteradas"] == 0


def test_el_barrido_ACOTADO_no_registra_la_pasada(toy_vault, capsys):
    """El recorte que evita la afirmación falsa: con slug el barrido mira **las notas del sujeto**,
    así que registrar eso como «la pasada» diría que se miró la bóveda cuando se miró un rincón. Es
    la misma distinción que `sweep_external --bibcodes`, que tampoco registra la pasada."""
    _extraccion("ica_ruido", "2013Voss")
    _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.main(["ica_ruido", "--validar"]) == 0
    assert not (cfg.REGISTRO / "_citas.yaml").exists()


# ── #329 · la curación declarada se aplica al carril de LECTURA, y sólo a ése ──

def _dropear(slug: str, bib: str, motivo: str = "polisemia: no es el ICA/BSS del tema"):
    """El `--drop-core` como lo escribe `triage.py`: registro VERSIONADO, carril `sujeto` (#112).

    Se escribe el archivo de verdad —no un `monkeypatch` de `load_decisiones`— porque lo que este
    test prueba es que `contrast` cruza la **implementación canónica** (`dropped_from_subject`), que
    es donde vive el `origen: sujeto` y el `decision: descartado`."""
    reg = cfg.load_registro(slug) or {"slug": slug}
    reg.setdefault("decisiones", {})[bib] = {
        "decision": "descartado", "origen": "sujeto", "motivo": motivo, "fecha": "2026-08-31"}
    cfg.save_registro(slug, reg)


def test_el_paper_DROPEADO_no_entra_al_material_del_3b(toy_vault, capsys):
    """#329 — medido en una bóveda real: 13 de 51 extracciones (25 %) del tema `ica` eran de papers
    que el usuario ya había sacado con `--drop-core`, y los trece eran falsos positivos de polisemia
    **declarados**. 3b es el paso que PRODUCE los ejes: servirle ese material es darle exactamente
    lo que fabrica un eje falso (#112 — la decisión de curación que el lector ignora en silencio es
    peor que no tomarla)."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "1982MNRAS", ground_truth=[
        {"que": "componentes independientes", "valor": "las componentes del tensor de tensiones",
         "linea": "p. 3"}])
    _dropear("ica_ruido", "1982MNRAS")
    for extra in ([], ["--filas"], ["--eje"], ["--campo", "valor"]):
        assert ct.main(["ica_ruido"] + extra) == 0
        out = capsys.readouterr().out
        assert "2013Voss" in out, f"el paper vivo sigue saliendo ({extra})"
        assert "1982MNRAS" not in out, f"el dropeado no entra al 3b ({extra})"
        assert "tensor de tensiones" not in out


def test_la_poblacion_DECLARA_cuantas_excluyo_la_curacion(toy_vault, capsys):
    """INV-40/D-43 — se marca, no se borra en silencio. La extracción se pagó (#311) y sigue en
    disco: un listado que no dice cuántas dejó afuera no distingue «no había ninguna dropeada» de
    «nadie miró la curación»."""
    _extraccion("ica_ruido", "2013Voss")
    _extraccion("ica_ruido", "1982MNRAS")
    _dropear("ica_ruido", "1982MNRAS")
    ct.main(["ica_ruido"])
    out = capsys.readouterr().out
    assert "> sobre 2 extracción(es) del sujeto · 1 excluida(s) por `--drop-core`" in out
    assert "--incluir-dropeados" in out, "la escotilla se nombra donde se aplica el filtro"


def test_la_poblacion_declara_TAMBIEN_el_cero(toy_vault, capsys):
    """El `(0)` que nadie declara se lee como veredicto (D-43): sin la línea, «no hay dropeados» y
    «este comando no mira la curación» —el bug de #329— salen idénticos por pantalla."""
    _extraccion("ica_ruido", "2013Voss")
    ct.main(["ica_ruido"])
    assert "> sobre 1 extracción(es) del sujeto · 0 excluida(s) por `--drop-core`" \
        in capsys.readouterr().out


def test_incluir_dropeados_las_muestra_MARCADAS(toy_vault, capsys):
    """La escotilla existe porque a veces se quiere mirar el descarte; lo que no puede pasar es que
    salga mezclado con el material bueno. Cada fuente dropeada sale detrás de su propio banner."""
    _extraccion("ica_ruido", "1982MNRAS")
    _dropear("ica_ruido", "1982MNRAS")
    assert ct.main(["ica_ruido", "--incluir-dropeados"]) == 0
    out = capsys.readouterr().out
    assert "1982MNRAS" in out and "DESCARTADO del sujeto con `--drop-core`" in out
    assert "polisemia: no es el ICA/BSS del tema" in out, "el MOTIVO viaja, no la categoría"
    assert "1 DROPEADA(s) mostrada(s) por `--incluir-dropeados`" in out


def test_el_carril_de_VALIDACION_sigue_viendo_al_dropeado(toy_vault, capsys):
    """⛔ El límite del arreglo (#317/#321/#323): un paper dropeado sigue siendo un testigo válido de
    a quién pertenece una frase. Filtrarlo acá bajaría la población del detector y convertiría una
    atribución correcta en un falso «mal atribuido» — la clase de falso positivo que #324/#325
    acaban de sacar de un paso de cierre que bloquea."""
    # el TESTIGO es el paper dropeado: la nota atribuye la frase a `2013Voss` y quien la tiene
    # verbatim es la extracción de `1982MNRAS`, que el usuario sacó del sujeto.
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "otro", "valor": "algo completamente distinto", "linea": "p. 9"}])
    _extraccion("ica_ruido", "1982MNRAS")
    _txt("ica_ruido", "2013Voss")
    _dropear("ica_ruido", "1982MNRAS")
    nota = _nota_323("ica_ruido", f"Dice «{LARGA}» [[2013Voss]], y lo discute [[1982MNRAS]].")
    assert ct.main(["--validar", str(nota)]) == 1
    out = capsys.readouterr().out
    assert "atribuida a la fuente equivocada" in out
    assert "1982MNRAS" in out, "el dropeado sigue siendo TESTIGO de a quién pertenece la frase"
    # y el barrido —que desde #323 es paso de cierre con exit ≠ 0— bloquea igual, entero y acotado
    # al sujeto: filtrar acá bajaría su población y el hallazgo real desaparecería.
    assert ct.main(["--validar"]) == 1
    assert "atribuida a la fuente equivocada" in capsys.readouterr().out
    assert ct.main(["ica_ruido", "--validar"]) == 1
    assert "notas de `ica_ruido`" in capsys.readouterr().out


# ── #330 · las tres formas de `valor`, y por qué el script no pone NI UNA comilla ──

CITA_A = "«As conclusion, the cost is dominated by the whitening step of the algorithm»"
GLOSA_B = "0.11 ± 0.11 (promedio de las dos líneas; el paper las llama «the two Zn lines»)"
PELADO_C = "< -0.09 (límite superior; Li no detectado)"


def _celda(slug: str, bib: str, valor: str, capsys) -> tuple[str, str]:
    """La celda del valor de la ÚNICA fila de `--filas`, más la salida entera."""
    _extraccion(slug, bib, ground_truth=[{"que": "eje", "valor": valor, "linea": "p. 4"}])
    ct.main([slug, "--filas", "--paper", bib])
    out = capsys.readouterr().out
    fila = next(l for l in out.splitlines() if l.startswith("| "))
    return fila.split("|")[3].strip(), out


def test_A_el_valor_que_YA_es_cita_no_se_DOBLA(toy_vault, capsys):
    """#330 — 686 de 1948 valores reales ya abren con `«`: envolverlos otra vez producía `««…»»`.
    No es cosmético: `«([^»]+)»` captura entonces `«As conclusion…` —con un guillemet colgado que no
    existe en ninguna fuente—, y la cita se cae de la población efectiva del gate de #323."""
    celda, _ = _celda("ica_ruido", "1994Comon", CITA_A, capsys)
    assert "««" not in celda and "»»" not in celda
    assert celda.startswith(CITA_A), "la cita del extractor, entera y sin una comilla de más"


def test_B_la_GLOSA_del_extractor_no_se_publica_como_palabras_del_paper(toy_vault, capsys):
    """La clase más grave (315 de 1948): el `valor` es la glosa del extractor **con** la cita
    adentro. Envolviéndola entera, la prosa en castellano de un LLM se publicaba como las palabras
    de un paper en inglés — exactamente el mecanismo que #322 existe para impedir."""
    celda, _ = _celda("ica_ruido", "2004Ecuvillon", GLOSA_B, capsys)
    assert not celda.startswith("«"), "la glosa NO se entrecomilla"
    assert "«the two Zn lines»" in celda, "y la cita de adentro se preserva tal cual"


def test_C_el_valor_PELADO_no_se_presenta_como_cita(toy_vault, capsys):
    """947 de 1948: un dato de tabla, sin una comilla en el JSON. El script no puede saber si es
    verbatim —eso lo sabe el extractor—, así que no lo afirma: la celda sale sin comillas, que es lo
    que el propio banner manda para lo que no es cita."""
    celda, _ = _celda("ica_ruido", "2004Israelian", PELADO_C, capsys)
    assert "«" not in celda and "»" not in celda
    assert celda.startswith(PELADO_C)


def test_el_BANNER_nombra_las_tres_formas_y_declara_lo_que_emitio(toy_vault, capsys):
    """El banner afirmaba *«la cadena entre «» ya es correcta por construcción»*, que era falso para
    el 65 % de los valores — y le ordenaba al sintetizador pegarla sin tocarla. Ahora dice cuál es
    cuál, cuántas de cada una emitió esta corrida, y que lo que sale sin comillas **no se
    entrecomilla al pegarlo**."""
    _extraccion("ica_ruido", "1994Comon", ground_truth=[
        {"que": "a", "valor": CITA_A, "linea": "p. 1"}])
    _extraccion("ica_ruido", "2004Ecuvillon", ground_truth=[
        {"que": "b", "valor": GLOSA_B, "linea": "p. 2"}])
    _extraccion("ica_ruido", "2004Israelian", ground_truth=[
        {"que": "c", "valor": PELADO_C, "linea": "p. 3"}])
    ct.main(["ica_ruido", "--filas"])
    out = capsys.readouterr().out
    assert "las comillas son las del EXTRACTOR".lower() in out.lower()
    assert "1 que abren" in out and "1 con «» adentro" in out and "1 sin «»" in out
    assert ct.FORMAS["pelado"] in out, "y dice qué hacer con la que no es cita"
    assert "no lo entrecomilles al pegarlo" in out


def test_la_fila_pegada_SIGUE_en_la_poblacion_del_gate_de_cierre(toy_vault, capsys):
    """La consecuencia medida punta a punta, y el molde de #275: con `««…»»` la cita pasaba de
    *verificada* a **no evaluable** y el barrido seguía diciendo `0 ✅` — población efectiva que cae
    sin que el veredicto lo diga. En una bóveda real ya hay 2850 de 2984 citas no evaluables, así
    que margen para perder más no hay.

    Se prueba contra el **paso 1** de `quote_verdict` (`en_su_txt`), que es donde se midió: la fuente
    tiene `.txt` y no tiene extracción —el caso mayoritario—, así que el único testigo es el archivo
    del paper, y ahí el guillemet de más **no existe**. Con la extracción presente el defecto queda
    tapado por el JSON que produjo la fila, que es justamente el testigo que no hay que creerle
    (#205/#324: la cadena que está en el `.txt` prueba que la frase es de ese paper)."""
    celda, _ = _celda("ica_ruido", "1994Comon", CITA_A, capsys)
    (cfg.EXTRACCION / "ica_ruido" / "1994Comon.json").unlink()
    _txt("ica_ruido", "1994Comon", "prosa del paper. As conclusion, the cost is dominated by the "
                                   "whitening step of the algorithm. más prosa.")
    nota = _nota_323("ica_ruido", f"El costo lo fija {celda} [[1994Comon]].")
    r = ct.validar(nota, mostrar=False)
    assert r["citas"] == 1, "la cita se mira"
    assert r["no_evaluables"] == [] and r["alteradas"] == [], "y se VERIFICA contra el `.txt`"

def test_la_poblacion_declara_lo_aprobado_con_UN_SOLO_TESTIGO(toy_vault, capsys):
    """#341 — el `0 ✅` se apoyaba en un solo testigo y no lo decía.

    La cita está en la extracción de su fuente y **no** en el `.txt` de esa misma fuente: es el paso
    2 de `quote_verdict` (`txt_degradado`), o sea una única lectura del PDF, la del LLM. El
    veredicto es correcto —el `.txt` es un índice degradado (#205)—, pero medido sobre la bóveda
    real son **40 de 169** las citas que el comando aprobaba así mientras imprimía `0 ✅` sobre las
    169. INV-40: la población se declara, en los dos modos."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")                    # existe y NO dice la cita
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.validar(nota, mostrar=False)["solo_extraccion"] == 1
    ct.main(["--validar", str(nota)])
    assert "1 sólo respaldada(s) por la extracción" in capsys.readouterr().out
    ct.main(["--validar"])
    barrido = capsys.readouterr().out
    assert "1 sólo respaldada(s) por la extracción" in barrido
    # y el barrido dice QUÉ significa el conteo: sin eso es un número sin doctrina y el lector no
    # sabe si el `✅` de arriba lo incluye ni qué hacer con él.
    assert "UN SOLO TESTIGO" in barrido


def test_la_poblacion_de_un_solo_testigo_declara_el_CERO(toy_vault, capsys):
    """D-43/INV-40 — una categoría que sólo aparece cuando hay algo no distingue «no hay ninguna» de
    «no se miró». Acá la cita está verbatim en el `.txt` de su fuente (paso 1, `en_su_txt`): hay dos
    testigos, así que el conteo es cero **y se imprime**."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", f"prosa del paper. {LARGA}. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    ct.main(["--validar", str(nota)])
    assert "0 sólo respaldada(s) por la extracción" in capsys.readouterr().out
    ct.main(["--validar"])
    barrido = capsys.readouterr().out
    assert "0 sólo respaldada(s) por la extracción" in barrido
    # el cero se declara en la población, pero la advertencia NO se emite: no hay ninguna página que
    # ir a mirar, y una advertencia sobre cero casos entrena a saltearla.
    assert "UN SOLO TESTIGO" not in barrido


def test_el_txt_que_CONTRADICE_al_unico_testigo_se_nombra(toy_vault, capsys):
    """#333 — la cita que nace alterada EN la extracción era invisible por construcción: el juez del
    comando **es** la extracción (#315/#317), y el `.txt` sólo podía absolver.

    Acá el `.txt` de la misma fuente trae el arranque de la cita y sigue distinto, en prosa: es la
    forma de evidencia positiva de #318/#321 aplicada al mismo bibcode entre sus dos artefactos, y
    el testigo que gana es el determinista. Medido: sobre una bóveda real fueron 3 de 25, las 3
    verdaderas — una de ellas, `2026A&A...705A.234O`, invirtiendo el sentido de la oración."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    r = ct.validar(nota, mostrar=False)
    assert len(r["discrepan"]) == 1 and r["solo_extraccion"] == 1
    assert r["alteradas"] == [], "no es un hallazgo bloqueante: el `.txt` es índice degradado"
    ct.main(["--validar"])
    barrido = capsys.readouterr().out
    assert "1 con el `.txt` en contra" in barrido
    assert "1 con el `.txt` de su fuente en contra" in barrido


def test_la_divergencia_decidible_EMITE_la_marca_lista_para_pegar(toy_vault, capsys):
    """#341, parte 2 — cuando las dos lecturas del PDF no coinciden hoy **no pasaba nada**: el gate
    callaba y la ficha quedaba con la versión de una de las dos, sin decir cuál ni que hubo
    discrepancia. No hace falta mecanismo nuevo: `⚠verificar en el PDF (<qué se dudó>, <fecha>)` ya
    existe y tiene justo las propiedades que hacen falta.

    ⛔ Se **emite**, no se aplica: `contrast` propone y no escribe en `vault/`. Y el motivo lleva las
    **dos colas**, no una categoría — en seis meses sirve el motivo."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    _ln, _motivo, marca = ct.validar(nota, mostrar=False)["discrepan"][0]
    assert marca.startswith(cfg.VERIFICAR_PDF_MARK), "es LA marca, no una prosa parecida"
    assert "but the noise covariance" in marca and "and that condition" in marca
    assert nota.read_text(encoding="utf-8").count(cfg.VERIFICAR_PDF_MARK) == 0, "no la aplica"
    ct.main(["--validar", str(nota)])
    assert "pegá al final de la afirmación" in capsys.readouterr().out
    ct.main(["--validar"])
    assert cfg.VERIFICAR_PDF_MARK in capsys.readouterr().out, "y también en el barrido"


def test_AUD427_la_marca_pegable_NO_lleva_una_cita_CORTADA(toy_vault):
    """⛔ AUD-427 — `--validar` cortaba las colas a 70/40 caracteres DENTRO de la marca lista para
    pegar, entre comillas: la forma exacta que #314/#226 prohíben. La cola de la extracción va
    entera; lo que es fragmento (la ventana del `.txt`, el arranque en el reporte) se declara con
    la elipsis FUERA de las comillas."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    _ln, motivo, marca = ct.validar(nota, mostrar=False)["discrepan"][0]
    assert f"«{LARGA[LARGA.index('and that'):]}»" in marca, marca
    for texto in (motivo, marca):
        assert "…»" not in texto and "«…" not in texto, texto


def test_la_marca_que_emite_es_LA_QUE_EL_LINT_LEVANTA(toy_vault, capsys):
    """El cierre del circuito, y la razón por la que el string vive en `lib_config` desde 1.162.0: la
    marca que esta herramienta ofrece y la que el detector del lint busca son **la misma
    definición**. Con dos copias, `contrast` podría proponer una marca que nadie levanta — deuda
    escrita que se lee como agendada y no lo está."""
    import lint as lt
    assert lt.VERIFICAR_PDF_MARK is cfg.VERIFICAR_PDF_MARK
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    marca = ct.validar(nota, mostrar=False)["discrepan"][0][2]
    nota.write_text(nota.read_text(encoding="utf-8").rstrip() + f" {marca}\n", encoding="utf-8")
    levantadas = [m for _s, m in lt.collect().por_clave("verificar_pdf").items]
    assert any("chequear contra el PDF" in m for m in levantadas)


def test_el_txt_que_contradice_NO_mueve_el_rc(toy_vault, capsys):
    """#333, la restricción explícita del issue: **no** se vuelve una cuarta forma de romper el
    cierre. El `.txt` es un índice degradado y desde #323 este gate frena operaciones, así que un
    falso positivo suyo costaría lo que #324/#325 acaban de sacar."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.main(["--validar", str(nota)]) == 0
    assert ct.main(["--validar"]) == 0
    assert "0 cita(s) con evidencia POSITIVA de alteración ✅" in capsys.readouterr().out


def test_lo_aprobado_con_un_solo_testigo_NO_mueve_el_rc(toy_vault, capsys):
    """#341 — no es un hallazgo nuevo ni un bloqueante: es hacer visible sobre qué se apoya el `✅`.
    Si moviera el rc, el paso de cierre de #323 se frenaría en 40 de 169 citas correctas."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    assert ct.main(["--validar", str(nota)]) == 0
    assert ct.main(["--validar"]) == 0
    assert "0 cita(s) con evidencia POSITIVA de alteración ✅" in capsys.readouterr().out


# ── #344 · el hermano de auditoría no es una nota ────────────────────────────────────────────────

def test_el_barrido_NO_mira_los_hermanos_de_verificacion(toy_vault, capsys):
    """#344 — las celdas `Evidencia` del hermano son citas que el fan-out ya sacó de la fuente:
    barrerlas acá inventaría una población entera de «citas de la bóveda» sobre un artefacto que no
    afirma nada, y este gate **frena operaciones** (#323). El hermano no es una nota."""
    _extraccion("ica_ruido", "2013Voss")
    nota = _nota_323("ica-ruido", f"Dice «{LARGA}» [[2013Voss]].")
    cfg.verif_sidecar(nota).write_text(
        "# Rastro\n\n## Verificación de citas\n\n"
        "| # | Fuente | Evidencia |\n|---|---|---|\n"
        f"| 1 | [[2013Voss]] | «{LARGA} y una cola que la extracción no tiene» |\n",
        encoding="utf-8")
    assert nota in ct._notes_of(None)
    assert cfg.verif_sidecar(nota) not in ct._notes_of(None)
    ct.main(["--validar"])
    assert "una cola que la extracción no tiene" not in capsys.readouterr().out


def test_454_la_cita_de_una_SALVEDAD_no_se_aprueba_contra_su_propia_extraccion(toy_vault, capsys):
    """⛔ #454 — el bloque de salvedades lo ESTAMPA la máquina desde el JSON, así que la cita de la
    nota **es** la del JSON: el paso 2 de `quote_verdict` la encuentra siempre y la aprueba como
    `txt_degradado` («la nota tiene razón, el índice la perdió») sobre una cita que nadie verificó.

    Medido en `1999ITNN...10..626H` al cerrar #453: el JSON decía «…it converges globally» donde la
    fuente dice «…the convergence is proven globally» —0 ocurrencias en el `.txt` contra 1 de la de
    la nota— y pasó con `lint` rc 0 y `contrast --validar` rc 0."""
    _extraccion("ica_ruido", "2013Voss", salvedades=[f"el `.txt` dice «{LARGA}»"])
    _txt("ica_ruido", "2013Voss")
    nota = cfg.PAPERS / "2013Voss.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [paper]\nbibcode: 2013Voss\n---\n\n# 2013Voss\n\n"
                    "## Vista — ICA ruidosa\n\n"
                    f"{cfg.SALVEDAD_MARCAS[1]}\n\n- el `.txt` dice «{LARGA}»\n",
                    encoding="utf-8")
    r = ct.validar(nota, mostrar=True)
    out = capsys.readouterr().out
    assert r["copiadas"] == 1, "la población se declara aparte de `solo_extraccion`"
    assert r["discrepan"] and "no es testigo" in r["discrepan"][0][1]
    # ⚠ y nombra LA NOTA: el bloque de salvedades no lleva `[[bibcode]]`, así que el mensaje caía
    # en el literal por defecto y decía «la extracción de sin fuente adyacente»
    assert "extracción de 2013Voss" in r["discrepan"][0][1]
    assert "sin fuente adyacente" not in r["discrepan"][0][1]
    assert cfg.VERIFICAR_PDF_MARK in out, "sale con la marca de #225/#341, no en silencio"
    assert not r["alteradas"], "no bloquea: la evidencia es la AUSENCIA de testigo (#205)"


def test_454_la_misma_cita_en_PROSA_de_una_ficha_sigue_aprobandose(toy_vault, capsys):
    """#454 — la regla es sobre QUIÉN escribió el bloque, no sobre la cita: la que el sintetizador
    re-tipeó en una ficha o concepto tiene a la extracción de testigo real (#315), y eso no se toca.
    (#634: dentro de la `## Vista` de una nota de paper NO — esa sección la copió la máquina.)"""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    nota = _nota_323("ica-ruido", f"El paper dice «{LARGA}» [[2013Voss]].")
    r = ct.validar(nota, mostrar=True)
    assert r["copiadas"] == 0 and not r["discrepan"] and not r["alteradas"]


def test_634_toda_la_VISTA_de_una_nota_de_paper_no_tiene_testigo_en_su_extraccion(toy_vault, capsys):
    """⛔ #634 — #454 cubría sólo el bloque de salvedades, pero TODO el cuerpo de `## Vista — <sujeto>`
    (y sus `### Lente — …`) lo escribe `harvest_views` copiando el JSON: testigo y juzgado son el
    mismo archivo en toda la sección. Tesis: 3 047 de 3 278 `txt_degradado` estaban en vistas, y
    7 citas no verbatim contra el PDF caían todas ahí. La cita cuyo `.txt` calla sale sin testigo
    propio (D-43), con la marca, y no bloquea."""
    import lint as lt
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss")
    nota = cfg.PAPERS / "2013Voss.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [paper]\nbibcode: 2013Voss\n---\n\n# 2013Voss\n\n"
                    "## Vista — ICA ruidosa\n\n| Qué | Valor | Localizador |\n|---|---|---|\n"
                    f"| blanqueo | «{LARGA}» | p. 4 |\n\n### Lente — identificabilidad\n\n"
                    f"- dice «{LARGA}»\n", encoding="utf-8")
    r = ct.validar(nota, mostrar=True)
    assert r["copiadas"] == 2 and len(r["discrepan"]) == 2 and not r["alteradas"], r
    assert cfg.VERIFICAR_PDF_MARK in capsys.readouterr().out
    rep = lt.collect()
    assert not [m for s, m in rep.por_clave("cita_txt_degradado").items if s == "2013Voss"]
    assert len([m for s, m in rep.por_clave("cita_txt_discrepa").items
                if s == "2013Voss" and "no es testigo" in m]) == 2


def _vista_656(bib: str, cita: str):
    nota = cfg.PAPERS / f"{bib}.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text(f"---\ntags: [paper]\nbibcode: {bib}\n---\n\n# {bib}\n\n## Vista — ICA ruidosa\n\n"
                    f"- Aporte: «{cita}» (p. 2)\n", encoding="utf-8")
    return nota


ARRANQUE_656 = "In this paper we show that the proposed estimator converges to the true mixing matrix"


def test_656_la_cita_COPIADA_que_el_txt_acusa_no_es_respaldo_de_la_extraccion(toy_vault):
    # @inv INV-171
    """⛔ #656 (AUD-656) — en la `## Vista` de una nota de paper la extracción no es testigo (#634):
    el `txt_acusa` de una cita copiada es el `.txt` contra LA NOTA, con `en_extraccion: []`. Los dos
    gates la contaban «sólo respaldada por la extracción» (#341) e imprimían «la extracción dice»
    con la cola de la nota — acá sin ninguna extracción en disco: quien corrige desde el mensaje
    busca el error donde no está."""
    import lint as lt
    _txt("ica_ruido", "2020Xcopy", f"Abstract\n{ARRANQUE_656} only when the noise is negligible "
                                   "and white, which limits it.\n")
    nota = _vista_656("2020Xcopy", f"{ARRANQUE_656} under mild assumptions on the sources.")
    assert cfg.extraction_texts("2020Xcopy") == []
    r = ct.validar(nota, mostrar=False)
    assert r["solo_extraccion"] == 0, "la extracción no respaldó nada: no está en disco"
    assert len(r["discrepan"]) == 1 and not r["alteradas"], r
    _ln, motivo, marca = r["discrepan"][0]
    assert "extracción" not in motivo + marca and "la nota dice" in motivo, motivo
    msgs = [m for s, m in lt.collect().por_clave("cita_txt_discrepa").items if s == "2020Xcopy"]
    assert len(msgs) == 1 and "extracción" not in msgs[0] and "la nota dice" in msgs[0], msgs


def test_656_la_cita_RE_TIPEADA_que_el_txt_acusa_sigue_siendo_de_la_extraccion(toy_vault):
    # @inv INV-171 — #687: the True branch of `extraction_witnessed` (AUD-726)
    """#656 — la otra mitad no se toca: en una ficha la extracción SÍ es testigo (#315), así que su
    `txt_acusa` son dos lecturas del mismo PDF y cuenta en la población de #341."""
    cita = f"{ARRANQUE_656} under mild assumptions on the sources."
    _txt("ica_ruido", "2013Voss", f"{ARRANQUE_656} only when the noise is negligible and white.")
    _extraccion("ica_ruido", "2013Voss", ground_truth=[{"que": "x", "valor": cita, "linea": "p. 2"}])
    r = ct.validar(_nota_323("ica-ruido", f"Dice «{cita}» [[2013Voss]]."), mostrar=False)
    assert r["solo_extraccion"] == 1 and len(r["discrepan"]) == 1, r
    assert "la extracción dice" in r["discrepan"][0][1]


def test_AUD660_la_misma_cita_es_CIERRE_en_la_ficha_y_backlog_en_la_vista(toy_vault):
    # @inv INV-171
    """AUD-660 — la consecuencia de #634, enunciada: en la vista la extracción no acusa, así que la
    misma cita, con el mismo `.txt` (no la trae) y la misma extracción (el arranque coincide y la
    cola diverge, el patrón de #314), es `cita_inventada` en la ficha y `cita_no_verbatim` en la
    vista. El `.txt`, único juez de la vista, nunca bloquea (#333/#205)."""
    import lint as lt
    from conftest import mk_note
    base = "the separation matrix is identifiable only up to permutation and scaling of the rows"
    cita = base + " and the extractor never wrote this tail"
    _extraccion("test_star", "2019Own", ground_truth=[{"que": "x", "valor": base + " with another tail"}])
    _txt("test_star", "2019Own", "un txt que no dice la frase")
    mk_note(cfg.PAPERS, "2019Own", {"bibcode": "2019Own", "tags": ["paper"], "stars": ["Estrella Test"]},
            f"# p\n\n## Abstract\n\nx\n\n## Vista — Estrella Test\n\nDice «{cita}» (p. 3).\n")
    mk_note(cfg.STARS, "test_star", {"name": "Estrella Test", "slug": "test_star", "tags": ["star"]},
            f"# Estrella Test\n\nEl paper dice «{cita}» [[2019Own]].\n")
    res = lt.collect(cierre=True)
    inv = res.por_clave("cita_inventada")
    assert inv.severidad == lt.SEV_CIERRE and [s for s, _m in inv.items] == ["test_star"]
    nv = res.por_clave("cita_no_verbatim")
    assert nv.severidad == lt.SEV_BACKLOG and [s for s, _m in nv.items] == ["2019Own"]


# ── #490 · pre-flight sobre el DIFF de la corrección ────────────────────────────────────────────

def test_490_la_negativa_AGREGADA_se_reporta_y_Huecos_y_blockquote_no(toy_vault, monkeypatch,
                                                                      capsys):
    """#490 — corregir es ESCRIBIR, y lo escrito no hereda la evidencia del diagnóstico. La clase
    más barata de chequear es la afirmación negativa o superlativa: medido, 2 de los 14 defectos que
    introdujo un corrector, y `lint` las ve **cero**.

    ⛔ Dos exenciones estructurales, no de vocabulario: `## Huecos` ya declara su alcance (D-34) y
    un blockquote es mención, no afirmación (#387)."""
    f = _nota_323("ica", "Es el único método que converge.\n"
                         "> «ningún algoritmo fue testeado» dice la fuente.\n\n"
                         "## Huecos\n\nNadie midió el régimen de SNR bajo.\n")
    agregadas = {i: ln for i, ln in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)}
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {f: agregadas})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [], "discrepan": [], "cortas": [], "no_evaluables": [], "resueltas": [],
        "citas": 0, "solo_extraccion": 0})

    assert ct.preflight() == 0, "las tres categorías son backlog: el pre-flight no bloquea"
    out = capsys.readouterr().out
    assert "único" in out and "Es el único método" in out
    assert "ningún algoritmo" not in out, "un blockquote es mención, no afirmación (#387)"
    assert "Nadie midió" not in out, "`## Huecos` ya declara su alcance (D-34)"
    # AUD-455/456: sin esto el assert del blockquote era vacuo — «ningún» (apocopada, la forma más
    # común) no la matcheaba el patrón, así que la línea nunca entraba al detector
    for forma in ("ningún", "Ningún", "ninguno", "ninguna", "ningunas"):
        assert ct.NEGATIVA_RE.search(f"{forma} paper lo dice"), forma
    assert not ct.NEGATIVA_RE.search("ningunear"), "palabra entera"


def test_490_el_rol_AGREGADO_que_el_paper_no_declara_se_reporta(toy_vault, monkeypatch, capsys):
    """Tercera categoría: la celda de `Rol` que una fila le pone a un paper cuyo frontmatter declara
    otra cosa. Se cruzaba a mano."""
    _nota_paper("2013Voss", "prosa")
    pf = cfg.PAPERS / "2013Voss.md"
    pf.write_text(pf.read_text(encoding="utf-8").replace(
        "---\n", "---\nrole: [aplicacion]\n", 1), encoding="utf-8")
    f = _nota_323("ica", "| Afirmación | Fuente | Rol |\n|---|---|---|\n"
                         "| lo introduce | [[2013Voss]] | fundacional |\n")
    agregadas = {i: ln for i, ln in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)}
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {f: agregadas})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [], "discrepan": [], "cortas": [], "no_evaluables": [], "resueltas": [],
        "citas": 0, "solo_extraccion": 0})

    assert ct.preflight() == 0
    out = capsys.readouterr().out
    assert "fundacional" in out and "2013Voss" in out and "aplicacion" in out


def test_AUD465_el_rol_se_compara_NORMALIZADO_y_contra_la_celda_FUENTE(toy_vault, monkeypatch,
                                                                     capsys):
    """AUD-465 + #575: `Fundacional` en la celda y `fundacional` en el frontmatter son el mismo rol
    (`method_key`); y el rol de la fila es del paper de la celda `Fuente`, no del que la condición
    menciona al pasar — aunque ése salga PRIMERO en la fila (el `bibs[:1]` de #490)."""
    for bib, rol in (("2013Voss", "fundacional"), ("2020Otro", "aplicacion")):
        _nota_paper(bib, "prosa")
        pf = cfg.PAPERS / f"{bib}.md"
        pf.write_text(pf.read_text(encoding="utf-8").replace("---\n", f"---\nrole: [{rol}]\n", 1),
                      encoding="utf-8")
    f = _nota_323("ica", "| Afirmación | Vale bajo | Fuente | Rol |\n|---|---|---|---|\n"
                         "| x | como lo retoma [[2020Otro]] | [[2013Voss]] | **Fundacional** |\n")
    agregadas = {i: ln for i, ln in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)}
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {f: agregadas})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [], "discrepan": [], "cortas": [], "no_evaluables": [], "resueltas": [],
        "citas": 0, "solo_extraccion": 0})
    assert ct.preflight() == 0
    out = capsys.readouterr().out
    assert "2013Voss" not in out and "2020Otro" not in out, out


def _roles(**por_bib):
    for bib, rol in por_bib.items():
        _nota_paper(bib, "prosa")
        if rol is not None:
            pf = cfg.PAPERS / f"{bib}.md"
            pf.write_text(pf.read_text(encoding="utf-8").replace("---\n", f"---\nrole: {rol}\n", 1),
                          encoding="utf-8")


_TABLA = "## Régimen de validez\n\n| Afirmación | Vale bajo | Fuente | Rol |\n|---|---|---|---|\n"


def test_575_role_mismatches_lee_por_ENCABEZADO_matriz_de_ramas(toy_vault):
    """#575 — la celda `Fuente` dice de quién es el rol, la celda `Rol` cuál; las columnas se leen
    por encabezado (otra tabla puede ordenarlas distinto) y la grafía se compara por clave."""
    _roles(A1="[fundacional]", B2="[aplicacion]", C3="[arbitro, aplicacion]", D4="[]",
           E5=None)
    filas = [
        ("| x | dice [[B2]] | [[A1]] | aplicación |", [("A1", "aplicacion")]),   # Fuente, no 1ro
        ("| x | — | [[C3]] | árbitro |", []),                                   # tilde = misma clave
        ("| x | — | [[A1]] | fundacional / árbitro |", [("A1", "arbitro")]),     # dos roles
        ("| x | — | [[A1]] · [[B2]] | aplicacion |", []),                         # alguno lo declara
        ("| x | — | [[A1]] · [[B2]] | arbitro |", [("A1 B2", "arbitro")]),       # ninguno
        ("| x | — | [[D4]] | fundacional |", []),                                # role vacío: no evaluable
        ("| x | — | [[E5]] | fundacional |", []),                                # sin role
        ("| x | — | [[Z9]] | fundacional |", []),                                # sin nota
        ("| x | — | [[A1]] | segunda mano: lo dice [48] |", []),                 # no es rol
        ("| x | — | Fuente | Rol |", []),                                       # sub-encabezado
    ]
    for fila, esperado in filas:
        got = [(" ".join(b), r) for _i, _s, b, r, _d in ct.role_mismatches(_TABLA + fila + "\n")]
        assert got == esperado, (fila, got)
    # Sin encabezado `Fuente`/`Rol` no hay a quién atribuir: nada.
    assert ct.role_mismatches("| [[A1]] | aplicacion |\n") == []
    assert ct.role_mismatches("| a | b |\n|---|---|\n| [[A1]] | aplicacion |\n") == []
    assert ct.role_mismatches("| a | Rol |\n|---|---|\n| [[A1]] | aplicacion |\n") == []
    assert ct.role_mismatches("| Fuente | b |\n|---|---|\n| [[A1]] | aplicacion |\n") == []
    # El encabezado vale para SU tabla: prosa en el medio la cierra.
    assert ct.role_mismatches(_TABLA + "\nprosa\n| x | — | [[A1]] | aplicacion |\n") == []
    # La sección se informa: el lint filtra por ella.
    assert ct.role_mismatches(_TABLA + "| x | — | [[A1]] | aplicacion |\n")[0][1] == \
        "Régimen de validez"
    # Las columnas en otro orden se leen igual.
    hit = ct.role_mismatches("| Rol | Fuente |\n|---|---|\n| aplicacion | [[A1]] |\n")
    assert [(h[0], h[2], h[3], h[4]) for h in hit] == [(3, ("A1",), "aplicacion", "fundacional")]


def test_575_regresion_rv_doppler_la_condicion_que_nombra_OTRO_paper(toy_vault):
    """#575, caso medido: la fila de `2015A&A...583A.118M` cuya condición dice
    `⚠ [[2020A&A...642A.157M]] usa …` le atribuía el rol al de la condición (2 falsos positivos)."""
    _roles(**{"2015A&A...583A.118M": "[fundacional]", "2020A&A...642A.157M": "[aplicacion]"})
    fila = ("| CCF | ⚠ [[2020A&A...642A.157M]] usa otra máscara | [[2015A&A...583A.118M]] "
            "| fundacional |\n")
    assert ct.role_mismatches(_TABLA + fila) == []


def test_490_la_cita_alterada_AGREGADA_bloquea_y_la_vieja_no(toy_vault, monkeypatch, capsys):
    """La segunda categoría es #333 **acotada al diff**, y el rc sigue la regla vigente (#323): sólo
    la evidencia POSITIVA de alteración bloquea. Y lo que no toca esta corrección no entra: el
    pre-flight mira las líneas AGREGADAS, que es donde vive el defecto del corrector."""
    f = _nota_323("ica", "linea uno\nlinea dos\n")
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {f: {7: "linea dos"}})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [(7, "cita cambiada"), (99, "otra vieja")],
        "discrepan": [(7, "el `.txt` dice otra cosa", "⚠verificar en el PDF")], "cortas": [],
        "no_evaluables": [], "resueltas": [], "citas": 2, "solo_extraccion": 0})

    assert ct.preflight() == 1, "una sola: la de la línea agregada"
    out = capsys.readouterr().out
    assert "cita cambiada" in out and "otra vieja" not in out
    assert "verificar en el PDF" in out


def test_490_un_diff_SIN_lineas_agregadas_no_es_un_verde(toy_vault, monkeypatch, capsys):
    """D-43: «esta corrección no agregó nada» no es «lo agregado está bien» — no se miró nada."""
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {})
    assert ct.preflight() == 2
    assert "no evaluado" in capsys.readouterr().out


def test_490_el_motivo_del_NO_EVALUADO_distingue_las_dos_causas(toy_vault, monkeypatch, capsys):
    """El veredicto es el mismo y el motivo no: «no agregaste nada» y «lo que agregaste lo sacó el
    filtro» piden cosas distintas, y la segunda es información (la corrección tocó sólo el hermano y
    la bitácora). Decir que el diff no agregó ni una línea cuando agregó 254 es una afirmación falsa
    sobre el disco, aunque el rc esté bien."""
    nota = _nota_323("ica", "prosa\n")
    hermano = cfg.verif_sidecar(nota)
    hermano.write_text("| 1 | «x» | [[2013Voss]] |\n", encoding="utf-8")
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {hermano: {1: "| 1 | «x» |", 2: ""}})
    assert ct.preflight() == 2
    out = capsys.readouterr().out
    assert "agrega 2 línea(s)" in out and "SALTEA" in out and "no es un verde" in out
    assert "no agrega ni una línea" not in out

    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {})
    assert ct.preflight() == 2
    assert "no agrega ni una línea" in capsys.readouterr().out


def test_490_added_lines_lee_los_HUNKS_y_el_untracked_cuenta_entero(tmp_path, monkeypatch):
    """La red 4 sobre el parser: los otros tests lo doblan. Repo de juguete real, porque un
    off-by-one acá deja la línea corregida fuera del alcance y el paso sale verde sin mirarla."""
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", k, v], check=True)
    d = tmp_path / "vault" / "wiki"
    d.mkdir(parents=True)
    (d / "a.md").write_text("uno\ndos\ntres\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "x"], check=True)
    (d / "a.md").write_text("uno\nDOS\ntres\n", encoding="utf-8")
    (d / "b.md").write_text("nueva\n", encoding="utf-8")
    monkeypatch.setattr(cfg, "ROOT", tmp_path)

    out = ct.added_lines()
    assert out[d / "a.md"] == {2: "DOS"}, "sólo la línea agregada, con su número nuevo"
    assert out[d / "b.md"][1] == "nueva", "la nota untracked cuenta entera"


def test_490_el_hermano_de_verificacion_y_el_log_NO_son_prosa_del_corrector(toy_vault, monkeypatch,
                                                                            capsys):
    """#490 (validación en la instancia) — el alcance es la PROSA DE NOTA. Medido replayando cuatro
    commits de una corrección real: **130 de 150** líneas marcadas caían fuera de la prosa —122 en
    el hermano `.verif.md`, 8 en `log.md`— y la precisión pasaba de 2/20 a 2/150.

    ⛔ Las dos exenciones son ESTRUCTURALES, como `## Huecos` (D-34) y el blockquote (#387): el
    hermano no lleva prosa nueva —sus filas son el extracto de afirmaciones que ya están en la nota,
    y el re-anclaje (#407) las reescribe TODAS en cada ronda, así que el mismo texto se contaba dos
    veces— y `log.md` es la bitácora, donde una negativa narra la operación (#391)."""
    nota = _nota_323("ica", "Es el único método que converge.\n")
    hermano = cfg.verif_sidecar(nota)
    hermano.write_text("| 1 | «el único …» | [[2013Voss]] | soportada |\n", encoding="utf-8")
    cfg.LOG.parent.mkdir(parents=True, exist_ok=True)
    cfg.LOG.write_text("## 2026-09-17 — fix\n\nNingún paper del corpus lo dice.\n", encoding="utf-8")
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {
        f: {i: ln for i, ln in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)}
        for f in (nota, hermano, cfg.LOG)})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [], "discrepan": [], "cortas": [], "no_evaluables": [], "resueltas": [],
        "citas": 0, "solo_extraccion": 0})

    assert ct.preflight() == 0
    out = capsys.readouterr().out
    assert "Es el único método" in out, "la prosa de la nota SÍ se mira"
    assert "Ningún paper del corpus" not in out, "la bitácora narra la operación (#391)"
    assert "AGREGADA (backlog: ¿está acotada?) (1)" in out, ("UN hallazgo: el extracto del hermano "
                                                             "no es prosa nueva (#344/#407)")
    assert hermano.name not in out
    assert "salteada(s) por estructura" in out, "y lo exento se declara, no desaparece"


# ── #492 · el eje del LOCALIZADOR de página, dentro del mismo barrido ─────────────────────────
def _txt_paginas(slug: str, bib: str, paginas: list):
    """`.txt` con un form feed por página y el número IMPRESO en el pie (AUD-165)."""
    _txt(slug, bib, "\f".join(f"A&A proofs\n\n{cuerpo}\n\n{n}"
                              for n, cuerpo in enumerate(paginas, 1)))


def _nota_492(cuerpo: str):
    return _nota_323("ica-ruido", cuerpo)


def test_492_el_localizador_que_apunta_a_OTRA_pagina_se_reporta_y_NO_bloquea(toy_vault, capsys):
    """El caso de `Almagesto-Tesis#8`: «p. 3» sobre un pasaje que arranca en la p. 2, con la nota
    cerrada. ⛔ No mueve el rc: la población es la más grande de la bóveda y este barrido es paso de
    cierre obligatorio (#323), así que un falso positivo acá frena operaciones."""
    _extraccion("ica_ruido", "2013Voss")
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 3) [[2013Voss]].\n")
    assert ct.main(["--validar", str(nota)]) == 0
    out = capsys.readouterr().out
    assert "la cita está en la p. 2" in out and "Corregí el localizador" in out


def test_492_el_localizador_CORRECTO_no_dice_nada_y_cuenta(toy_vault, capsys):
    """El control, y la población: un `0` sin denominador no distingue «miré» de «no miré» (INV-40),
    así que el barrido declara los cuatro estados aunque no haya hallazgos."""
    _extraccion("ica_ruido", "2013Voss")
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 2) [[2013Voss]].\n")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "Corregí el localizador" not in out
    assert "localizadores de página: 1 · 1 en la página que dicen · 0 MAL" in out


def test_492_la_ATRIBUCION_AMBIGUA_no_se_juzga(toy_vault, capsys, monkeypatch):
    """#316/#325 — con dos fuentes en el bloque y ninguna adyacente, el localizador se contrastaría
    contra la fuente equivocada. Sale *no evaluable* y **no se consulta el veredicto**: preguntarlo
    sobre un dueño que no existe devolvería «sin `.txt` en disco», que es otro motivo."""
    _extraccion("ica_ruido", "2013Voss")
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"[[2004Davies]] y [[2013Voss]] dicen «{LARGA}», y más prosa (p. 3).\n")
    def _no_preguntar(*a, **k):
        raise AssertionError("sin dueño no hay a quién preguntarle la página")
    monkeypatch.setattr(ct.cfg, "quote_page_verdict", _no_preguntar)
    assert ct.main(["--validar", str(nota)]) == 0
    out = capsys.readouterr().out
    assert "Corregí el localizador" not in out


def test_500_el_indice_del_PDF_NO_es_una_categoria_y_el_MAL_sigue(toy_vault, capsys):
    """⛔ #500 — las 44 de 190 que #492 listaba aparte («el índice del PDF, no la impresa») dejan de
    ser hallazgo: el localizador existe para que quien CHEQUEA encuentre la afirmación en el PDF de
    disco, y por cualquiera de las dos numeraciones la encuentra. Medido en una bóveda real, esa
    categoría cobró 518 correcciones de valor cero. ⛔ Lo que no se afloja: la página equivocada
    sigue saliendo MAL, con la suya al lado."""
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "\f".join(
        f"A&A proofs\n\n{cuerpo}\n\n{1208 + n}"
        for n, cuerpo in enumerate(["intro sin nada", f"prosa. {LARGA}. fin", "cierre", "refs"], 1)))
    _nota_492(f"Dice «{LARGA}» (p. 2) [[2013Voss]].\n")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "ÍNDICE del PDF" not in out and "declarado(s) como índice" not in out, out
    assert "1 en la página que dicen · 0 MAL" in out, out
    assert "Corregí el localizador" not in out, "otra convención no es una página equivocada"

    # …y la página impresa de la misma cita también, con la misma categoría
    _nota_492(f"Dice «{LARGA}» (p. 1210) [[2013Voss]].\n")
    assert ct.main(["--validar"]) == 0
    assert "1 en la página que dicen · 0 MAL" in capsys.readouterr().out

    # ⛔ el control: una página que la cita no ocupa sigue siendo MAL
    _nota_492(f"Dice «{LARGA}» (p. 7) [[2013Voss]].\n")
    assert ct.main(["--validar"]) == 0
    out3 = capsys.readouterr().out
    assert "0 en la página que dicen · 1 MAL" in out3, out3


def test_492_el_PDF_REEMPLAZADO_se_nombra_como_causa(toy_vault, capsys):
    """#436/#437 — la causa MEDIDA de la mayoría (104 de 893): la extracción es de otro documento,
    así que el localizador es del anterior. Nombrarla cambia qué hay que hacer, y convierte la deuda
    global de `_paginacion` en esta lista con su página nueva."""
    _extraccion("ica_ruido", "2013Voss", _paginacion={"motivo": "PDF reemplazado"})
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 3) [[2013Voss]].\n")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "PDF REEMPLAZADO" in capsys.readouterr().out


def test_494_con_la_deuda_CERRADA_la_causa_ya_no_se_nombra(toy_vault, capsys):
    """⛔ #494 — la causa es la deuda ABIERTA, no la familia de marcas: tras `_repaginado` la
    relectura actualizó los localizadores de la extracción, así que decir «el localizador es del
    documento anterior» sería FALSO. La exención de #437/#495 sí mira la familia entera, porque
    contesta la otra pregunta —la TRANSCRIPCIÓN—, que el repaginado no toca: una marca, dos
    preguntas, y confundirlas es lo que hacía que el lint contara deuda con el mismo campo con el
    que `contrast` eximía una cita."""
    _extraccion("ica_ruido", "2013Voss", _repaginado={"fecha": "2026-09-21", "pdf_sha": "b" * 10})
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 3) [[2013Voss]].\n")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "PDF REEMPLAZADO" not in capsys.readouterr().out


def test_494_la_ronda_PARCIAL_sigue_siendo_deuda_abierta(toy_vault, capsys):
    """Una deuda a medio cerrar es deuda: la ronda que dejó localizadores en `pendientes` sigue
    publicando los del documento anterior, así que la causa se nombra igual.

    ⚠ Test aparte y no una segunda mitad del anterior: el índice de extracciones se memoiza por
    ruta, así que reescribir el JSON dentro del mismo test lee la versión vieja (la misma razón por
    la que #437 tiene cuatro tests y no uno)."""
    _extraccion("ica_ruido", "2013Voss",
                _repaginado_parcial={"motivo": "PDF reemplazado",
                                     "pendientes": ["ground_truth[0].linea"]})
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 3) [[2013Voss]].\n")
    assert ct.main(["--validar", str(nota)]) == 0
    assert "PDF REEMPLAZADO" in capsys.readouterr().out


def test_492_el_localizador_SIN_cita_textual_queda_fuera_de_alcance_y_se_DECLARA(toy_vault, capsys):
    """El validador midió que 6 de los 12 de `icasso` —incluido el caso de `Almagesto-Tesis#8` que
    motivó el issue— no tienen cita textual: sin «…» no hay qué buscar en el `.txt`, así que están
    fuera de alcance POR CONSTRUCCIÓN. Lo que no puede pasar es que un «0 MAL» se lea como «todo
    mirado» (INV-40): se cuentan aparte."""
    _extraccion("ica_ruido", "2013Voss")
    _txt_paginas("ica_ruido", "2013Voss", ["intro sin nada", f"prosa. {LARGA}. fin", "cierre"])
    nota = _nota_492(f"Dice «{LARGA}» (p. 2) [[2013Voss]].\n\n"
                     f"La taxonomía tiene cinco clases (p. 3) [[2013Voss]].\n")
    assert ct.main(["--validar"]) == 0
    out = capsys.readouterr().out
    assert "localizadores de página: 1 · 1 en la página que dicen" in out
    assert "1 FUERA DE ALCANCE" in out


def test_AUD470_las_filas_escapan_el_dolar_suelto(toy_vault, capsys):
    """AUD-470 — la fila de `--filas` va a una nota: el `$` suelto se escapa (#457)."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "costo $1", "valor": "the fee is US$20 per page", "linea": "p. 4"}])
    ct.main(["ica_ruido", "--filas"])
    filas = [l for l in capsys.readouterr().out.splitlines() if l.startswith("| ")]
    assert filas and r"costo \$1" in filas[0] and r"US\$20" in filas[0], filas


def _nota_516(firmas=None):
    """La nota de #516: una cita cuyo `.txt` sigue distinto (#333), con la firma que se le pase."""
    import yaml
    f = cfg.CONCEPTS / "methods" / "ica-ruido.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    fm = {"tags": ["concept"], **({"cita_revisada": firmas} if firmas is not None else {})}
    f.write_text(f"---\n{yaml.safe_dump(fm, allow_unicode=True)}---\n\n# ica-ruido\n\n"
                 f"Dice «{LARGA}» [[2013Voss]].\n", encoding="utf-8")
    return f


def _entrada_pegable(texto: str) -> dict:
    """La entrada que el reporte imprime, parseada como YAML: si no parsea, no «se pega»."""
    import re as _re
    import yaml
    m = _re.search(r"  - (\{ref: .*?\}) \(#516\)", texto)
    assert m, texto
    return yaml.safe_load(m.group(1))


def test_516_la_cita_confirmada_en_la_pagina_se_FIRMA_y_calla_en_los_DOS_portadores(toy_vault):
    # @inv INV-167
    """#516 — la respuesta del PDF a #220/#333 no tenía dónde escribirse: 45 citas releídas verbatim
    en la hoja quedaban listadas para siempre y la próxima sesión pagaba los mismos lectores. La
    firma `cita_revisada` cubre un ESTADO (la cita + el sha del PDF de `ref`) y calla en los DOS
    portadores de `quote_verdict` —lint y `contrast`— porque la decide UNA función (#324). La
    firmada se lista APARTE (AUD-207); reemplazar el PDF la devuelve y nombra la firma huérfana."""
    import lint as lt
    _extraccion("ica_ruido", "2013Voss")
    _txt("ica_ruido", "2013Voss", "prosa. " + LARGA[:LARGA.index("and that")]
         + "but the noise covariance has to be estimated first. más prosa.")
    pdf = cfg.PDFS / "ica_ruido" / "2013Voss.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"%PDF-1.4 uno")
    nota = _nota_516()
    _ln, motivo, _marca = ct.validar(nota, mostrar=False)["discrepan"][0]
    [(_s, msg)] = lt.collect().por_clave("cita_txt_discrepa").items
    # la entrada que imprimen los dos portadores es la misma, y se pega tal cual (YAML válido)
    entrada = _entrada_pegable(motivo)
    assert entrada == _entrada_pegable(msg)
    assert entrada["ref"] == "2013Voss" and entrada["cita"] == LARGA
    # ⛔ forma dura (D-58): la plantilla sin llenar NO exime, y el lint lo nombra
    _nota_516([entrada])
    assert ct.validar(nota, mostrar=False)["discrepan"], "el `<pág.>` de la plantilla no exime"
    rep = lt.collect()
    assert rep.por_clave("cita_txt_discrepa").items
    assert "pagina" in " ".join(m for _s, m in rep.por_clave("cita_revisada_huerfana").items)
    firma = {**entrada, "pagina": 4, "motivo": "verbatim en la hoja: el `.txt` empalma la columna"}
    _nota_516([firma])
    r = ct.validar(nota, mostrar=False)
    assert not r["discrepan"] and len(r["resueltas"]) == 1, r
    rep = lt.collect()
    assert not rep.por_clave("cita_txt_discrepa").items
    [(_s, rev)] = rep.por_clave("cita_revisada").items
    assert "p. 4" in rev and "empalma la columna" in rev, "listada APARTE, con su motivo"
    assert not rep.por_clave("cita_revisada_huerfana").items
    # el PDF se reemplaza (#436) → la firma deja de cubrir: el hallazgo vuelve y la firma se nombra
    pdf.write_bytes(b"%PDF-1.4 dos, otro documento")
    assert ct.validar(nota, mostrar=False)["discrepan"]
    rep = lt.collect()
    assert rep.por_clave("cita_txt_discrepa").items and not rep.por_clave("cita_revisada").items
    [(_s, hue)] = rep.por_clave("cita_revisada_huerfana").items
    assert "el PDF de 2013Voss cambió" in hue, hue



def test_526_lo_REFUTADO_no_sale_pegable_y_en_la_lectura_sale_MARCADO(toy_vault, capsys):
    # @inv INV-160
    """#526 — la extracción inmutable (#311) conserva lo que una verificación refutó; con la marca
    `_refutado`, `--filas`/`--cita` no lo sirven como cadena «que no se re-tipea» (#322) y la
    lectura (`--grep`, `--eje`) lo muestra con la refutación al lado."""
    _extraccion("t", "2015Bal", ejes={"method": "grilla aleatoria + LM"},
                ground_truth=[{"que": "grilla aleatoria no uniforme", "valor": "LM", "linea": "p. 8"},
                              {"que": "grilla de frecuencias", "valor": "paso 1/T", "linea": "p. 9"}],
                _refutado=[{"texto": "grilla aleatoria", "por": "x.verif#abc", "motivo": "adaptativa",
                            "fecha": "2026-09-24"}])
    ct.main(["t", "--grep", "grilla", "--filas"])
    out = capsys.readouterr().out
    assert "| grilla aleatoria no uniforme |" not in out and "NO se sirve como pegable" in out
    assert "| grilla de frecuencias |" in out, "sólo la fila refutada se retiene"
    assert "1 fila(s) REFUTADA(s)" in out
    ct.main(["t", "--grep", "grilla", "--cita"])
    assert "LM (p. 8)" not in capsys.readouterr().out
    for flags, visible in ((["--grep", "aleatori"], "→ LM"), (["--eje", "method"], "+ LM")):
        ct.main(["t", *flags])
        out = capsys.readouterr().out
        assert "REFUTADO «grilla aleatoria»" in out and visible in out, "la lectura lo muestra"
    ct.main(["t", "--grep", "frecuencias"])
    assert "REFUTADO" not in capsys.readouterr().out, "sólo el valor que lo contiene"


def test_555_parafrasis_pone_la_afirmacion_de_la_ficha_al_lado_de_la_vista(toy_vault, capsys):
    """#555 — 3 de 5 errores de una auditoría nacieron al sintetizar, con la nota del paper bien:
    ningún paso ponía la paráfrasis de la ficha al lado de la vista. Lado a lado, sin veredicto; y
    la fuente citada sin vista para este sujeto se dice."""
    from conftest import write_yaml, mk_note
    write_yaml(cfg.STARS_YAML, {"alpha Cen B": {"slug": "toliman"}})
    nota = mk_note(cfg.STARS, "toliman", {"tags": ["star"], "name": "alpha Cen B"},
                   "Se excluye la temporada 2013 [[2019L]].\n\nOtra cosa [[2020Z]].\n")
    mk_note(cfg.PAPERS, "2019L", {"tags": ["paper"], "bibcode": "2019L"},
            "## Vista — alpha Cen B (2026-09-26)\n\nLas observaciones de alta cadencia de 2013 "
            "se excluyen.\n\n## Otra\n\nx\n")
    mk_note(cfg.PAPERS, "2020Z", {"tags": ["paper"], "bibcode": "2020Z"}, "## Vista — GJ 581\n\ny\n")
    filas = {b: (bl, v) for b, bl, v in ct.paraphrase_pairs(nota)}
    assert filas["2019L"][0] == ["Se excluye la temporada 2013 [[2019L]]."]
    assert "alta cadencia de 2013" in filas["2019L"][1] and "## Otra" not in filas["2019L"][1]
    assert filas["2020Z"][1] is None, "citado sin lectura desde este sujeto"
    assert [b for b, *_ in ct.paraphrase_pairs(nota, paper="2020Z")] == ["2020Z"]
    assert ct.main(["--parafrasis", str(nota)]) == 0
    out = capsys.readouterr().out
    assert "2 fuente(s) · 1 sin vista" in out
    assert ct.main(["--parafrasis", str(nota) + "x"]) == 2


def test_586_la_cita_CORTA_que_el_txt_no_trae_sale_MARCADA_y_no_mueve_el_rc(toy_vault, capsys):
    """#586 — las «…» de menos de `QUOTE_MIN` no las miraba ningún gate textual. El caso: «the most
    inactive star in the sample», nacida en la extracción y aprobada por el juez dos veces; el
    PDF dice «the most inactive star is Gl 699». La extracción NO es testigo (ahí nació el error):
    sólo el `.txt`. La glosa en castellano («no daña») no es cita de la fuente y calla; la cita
    que el `.txt` trae pasa; ninguna mueve el rc."""
    _txt("barnard", "2012A&A...541A...9G",
         "the most active star in the sample is gj 3 and the most inactive star is gl 699")
    _extraccion("barnard", "2012A&A...541A...9G", ejes={"actividad": "the most inactive star in the sample"})
    nota = cfg.STARS / "barnard.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [star]\n---\n\n# Barnard\n\n"
                    "Es «the most inactive star in the sample» [[2012A&A...541A...9G]].\n\n"
                    "Dice «the most inactive star is Gl 699» [[2012A&A...541A...9G]].\n\n"
                    "La corrección «no daña» [[2012A&A...541A...9G]].\n", encoding="utf-8")
    assert ct.main(["--validar", str(nota)]) == 0
    out = capsys.readouterr().out
    assert "«the most inactive star in the sample» — cita corta" in out
    assert cfg.VERIFICAR_PDF_MARK in out
    assert "Gl 699» — cita corta" not in out and "no daña» — cita corta" not in out
    assert "1 corta" in out and "a confirmar en el PDF (#586)" in out


def test_586_la_cita_corta_de_una_nota_de_PAPER_no_entra(toy_vault):
    """#586 — la nota de paper lleva lo que la máquina copió de la extracción: el carril es de la
    nota de ENTIDAD, donde se re-tipea (con las de paper eran 605 marcas en vez de 43)."""
    bib = "2012A&A...541A...9G"
    _txt("barnard", bib, "the most inactive star is gl 699")
    nota = cfg.PAPERS / f"{bib}.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text(f"---\nbibcode: {bib}\n---\n\nEs «the most inactive star in the sample».\n",
                    encoding="utf-8")
    r = ct.validar(nota, mostrar=False)
    assert r["cortas"] == [] and r["cortas_n"] == 0


def test_709_el_aviso_estampado_no_suma_citas_cortas(toy_vault):
    """#709 — las siete frases entre «» del aviso de cabecera no citan ninguna fuente: sumaban 7
    cortas no evaluables por nota. La cita corta de la prosa se sigue contando."""
    bib = "2012A&A...541A...9G"
    nota = cfg.STARS / "barnard.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text(f"---\ntags: [star]\n---\n# Barnard\n\n{cfg.AVISO_DATO_AJENO}\n>\n"
                    f"{cfg.GENERATOR_LINE}1.0_\n\nEs «the most inactive star» [[{bib}]].\n",
                    encoding="utf-8")
    r = ct.validar(nota, mostrar=False)
    assert (r["cortas_n"], r["cortas_no_eval"]) == (1, 1), r


def test_587_la_firma_de_una_cita_CORTA_calla_en_los_DOS_portadores_y_no_es_huerfana(toy_vault):
    """#587 — el carril corto de #586 vivía sólo en `contrast`: la `cita_revisada` que su marca pide
    callaba ahí y el lint la nombraba huérfana (34 de 34 en la instancia). Ahora los dos portadores
    pasan por `cfg.short_quote_verdicts`; la firmada se lista aparte y reemplazar el PDF la devuelve."""
    import lint as lt
    bib = "2012A&A...541A...9G"
    _txt("barnard", bib, "the most inactive star is gl 699, the most active in the sample is gj 3")
    pdf = cfg.PDFS / "barnard" / f"{bib}.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"%PDF-1.4 uno")
    nota = cfg.STARS / "barnard.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    cuerpo = f"# Barnard\n\nEs «the most inactive star in the sample» [[{bib}]].\n"
    firma = {"ref": bib, "cita": "the most inactive star in the sample",
             "pdf_sha": cfg.quote_pdf_sha(bib), "pagina": 4, "motivo": "verbatim en la hoja"}
    nota.write_text("---\ntags: [star]\ncita_revisada:\n  - " + json.dumps(firma) + "\n---\n\n"
                    + cuerpo, encoding="utf-8")
    r = ct.validar(nota, mostrar=False)
    assert not r["cortas"] and len(r["resueltas"]) == 1, r
    rep = lt.collect()
    assert not rep.por_clave("cita_revisada_huerfana").items
    assert any("cita corta" in m for _s, m in rep.por_clave("cita_revisada").items)
    pdf.write_bytes(b"%PDF-1.4 dos, otro documento")
    assert ct.validar(nota, mostrar=False)["cortas"]
    [(_s, hue)] = lt.collect().por_clave("cita_revisada_huerfana").items
    assert "cambió" in hue


def test_594_la_vista_de_lectura_trae_el_autor_de_la_nota_del_paper(toy_vault):
    """#594 — el apellido que la prosa le pega a un `[[bibcode]]` se COPIA de la nota del paper:
    el sintetizador, con todo el corpus en contexto, escribió «Al Moulla et al.» sobre Artigau."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2024AJ....168..252A.md").write_text(
        "---\nfirst_author: Artigau, Étienne\nn_authors: 9\nyear: 2024\n---\n", encoding="utf-8")
    (cfg.PAPERS / "2020A&A...600A..10A.md").write_text(
        "---\nfirst_author: Solo, A.\nn_authors: 1\nyear: 2020\n---\n", encoding="utf-8")
    assert ct.autor("2024AJ....168..252A") == "Artigau et al. 2024"
    assert ct.autor("2020A&A...600A..10A") == "Solo 2020"
    assert ct.autor("2099Zzz...999..999Z") == "autor ?"


def test_612_autor_marca_con_interrogacion_lo_que_no_consta_y_conserva_la_grafia(toy_vault):
    """#612 · AUD-611 — sin `n_authors` salía «et al.» aunque hubiera un solo autor, y sin `year`
    sin año ni `?` (#392). «Nombre Apellido» da el apellido; la grafía no se normaliza (se pega)."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2011P.md").write_text("---\nfirst_author: Gautam V. Pendse\n---\n", encoding="utf-8")
    (cfg.PAPERS / "2001H.md").write_text("---\nfirst_author: Hyvärinen, A.\nn_authors: 3\n"
                                         "year: 2001\n---\n", encoding="utf-8")
    assert ct.autor("2011P") == "Pendse et al.? ?"
    assert ct.autor("2001H") == "Hyvärinen et al. 2001"


def test_598_cita_avisa_el_localizador_estructural_de_esa_pagina_sin_sustituirlo(toy_vault, capsys):
    """#598 — un `linea` sólo-página cuando la extracción ubica esa página por sección: el
    fragmento lo AVISA y no lo sustituye (sería pegarle a un hecho el localizador de otro)."""
    _extraccion("ica_ruido", "2013Voss", ground_truth=[
        {"que": "a", "valor": "K = 2.5 m/s", "linea": "p. 4"},
        {"que": "b", "valor": "P = 34 d", "linea": "§3.2, p. 4"},
        {"que": "c", "valor": "e = 0.1", "linea": "p. 9"}])
    ct.main(["ica_ruido", "--cita"])
    out = capsys.readouterr().out
    assert "K = 2.5 m/s (p. 4) [[2013Voss]] · ⚠ sólo página; en esa página la extracción ubica: §3.2, p. 4" in out
    assert "P = 34 d (§3.2, p. 4) [[2013Voss]]\n" in out
    assert "e = 0.1 (p. 9) [[2013Voss]]\n" in out


def test_629_validar_es_UN_modo_boveda_slug_o_nota(toy_vault, capsys, monkeypatch):
    """#629 — `--validar-todo` y `--validar NOTA` eran dos flags para un recorrido: ahora `--validar`
    sin valor barre la bóveda, con un slug el sujeto y con la ruta de una nota esa nota (con su
    listado por línea, el que usa `audit-note`). Una ruta que no existe NO cae a slug: rc 2."""
    llamadas = []
    monkeypatch.setattr(ct, "validar_todo", lambda slug=None: llamadas.append(slug) or 0)
    assert ct.main(["--validar"]) == 0 and ct.main(["ica_ruido", "--validar"]) == 0
    assert ct.main(["--validar", "ica_ruido"]) == 0
    assert llamadas == [None, "ica_ruido", "ica_ruido"]
    assert ct.main(["--validar", "vault/wiki/no/existe.md"]) == 2
    with pytest.raises(SystemExit):
        ct.main(["--validar-todo"])


def test_697_la_exencion_de_Huecos_es_la_del_encabezado_no_un_prefijo(toy_vault, monkeypatch,
                                                                    capsys):
    # @inv INV-154
    """#697 (#659) — `preflight` eximía toda sección que EMPEZARA con «Huecos»: `## Huecos de
    cobertura` o `## Huecosx` no son `## Huecos` (`section_start`/`_header_suffix_ok`)."""
    f = _nota_323("ica", "## Huecos de cobertura\n\nNadie midió el régimen de SNR bajo.\n\n"
                         "## Huecos (2026-01-01)\n\nNingún paper lo mide.\n")
    agregadas = {i: ln for i, ln in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)}
    monkeypatch.setattr(ct, "added_lines", lambda ref="HEAD": {f: agregadas})
    monkeypatch.setattr(ct, "validar", lambda n, mostrar=True: {
        "alteradas": [], "discrepan": [], "cortas": [], "no_evaluables": [], "resueltas": [],
        "citas": 0, "solo_extraccion": 0})
    ct.preflight()
    out = capsys.readouterr().out
    assert "Nadie midió" in out, "`## Huecos de cobertura` no es `## Huecos`"
    assert "Ningún paper" not in out, "el sufijo de puntuación sigue siendo `## Huecos`"
