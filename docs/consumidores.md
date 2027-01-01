# Usar la bóveda desde otro repo — contrato para quien consume

Un agente de otro repo no carga el `CLAUDE.md` de la bóveda (#701): **copiá este archivo tal cual** en
el `CLAUDE.md` de tu repo. Si cambia, actualizar las copias es tarea de quien lo cambia (el template
avisa a cada repo consumidor). Lo propio de tu repo (p. ej. qué unidad de localizador usa tu informe)
va aparte en tu `CLAUDE.md`, sin contradecir esto.

- **Sólo lectura.** Se saca un valor, una ecuación o un mecanismo; nada de tu lado entra a la bóveda.
- **Todo viaja con su `[[bibcode]]`**: en un comentario junto al código que lo usa, o como cita en el informe.
- **Se confirma en el PDF** (`vault/raw/pdfs/**/<bibcode>.pdf`), en el localizador que declara la nota
  (`§3.1`, `Ec. 4`, `Tabla 2`, `p. 7`), y se cita **el localizador visto**: sección, ecuación, figura,
  tabla o página (la unidad del original sobrevive al paso preprint → editor, #500).
- **Si el PDF es un archivo de tres líneas que empieza con `version https://git-lfs`, no está bajado**:
  `git lfs pull --include "vault/raw/pdfs/<slug>/<bibcode>.pdf"` en el repo de la bóveda (#718).
- **El `.txt` de `vault/raw/fulltext/` sirve para ubicar, no para citar**: pierde fórmulas, tablas-imagen
  y figuras sin avisar; un `grep` vacío no prueba que la fuente no lo diga. (Excepción: fuente web,
  donde el `.txt` es la captura.)
- **El dato que el paper citado toma de otro no se confirma en el paper citado (#709).** Donde la nota
  dice «según X», «de X et al.», «atribuido a X», «citado por» o «segunda mano», el dato es de X
  («según la fuente» y «según los autores» son el paper citado, no otro):
  salvo que la nota diga que se verificó en X, **abrí el original antes de usarlo**. Si no lo tenés,
  no lo presentes como de `[[A]]`: citá «X, citado por `[[A]]`» y decí que falta verlo en el original.
- **Con `pdf_source: eprint`** el PDF es el preprint: una discrepancia numérica puede ser de versión.
- **Si lo visto en el PDF no coincide con la nota**, la conducta depende del caso (#599):
  - `difiere` → usá lo que dice la fuente, con su localizador, **marcando en tu salida** que difiere
    de la nota;
  - `localizador` → está, pero en otro lugar: usá el localizador visto;
  - `la fuente calla` → **no lo uses**;
  - `no decidible` (preprint contra publicado, lectura de figura) → **declaralo sin elegir**.
- **En los cuatro casos avisá**, sin corregir nada de tu lado en silencio, con: fecha, nota,
  `[[bibcode]]`, afirmación, localizador declarado, lo visto con su localizador, y el caso.

