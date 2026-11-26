9antra - UML sequence diagrams (one scenario per A4 page)

What is here
  src/<package>/<n>_<nn>_<name>.puml   the diagrams, written in PlantUML's text language, by package
                                        (the same 6 packages as the class diagrams)
  src/_style.iuml                       the colours, when a .puml file is opened in PlantUML itself
  seqdraw.py                            draws them (Matplotlib, nothing else to install)
  make_sequences.py                     draws every page and checks the diagrams against the code
  out/png/<package>/*.png               each diagram on an A4 page, 300 dpi (2480 x 3508): ready for Word
  out/svg/<package>/*.svg               the same pages as vectors
  out/9antra_sequence_diagrams_A4.pdf   everything in one PDF: the index, the 68 diagrams, then which
                                        diagram covers each test of System > Control room
  out/plantuml/<package>/*.puml         the code to paste in PlantUML: each diagram on its own, the look built in
  out/plantuml/all_sequence_diagrams.puml   every diagram in one file

The test tests/test_sequence_diagrams.py (run with the others: python tests/run_all.py) fails when a diagram no
longer matches the application, when a Control room test has no diagram, or when the pages were not drawn again.

Draw them again (from this folder, the project's app/ two folders up)
    python make_sequences.py            draws everything into out/
    python make_sequences.py --check    only checks

The check says when a diagram is no longer true to the application:
  - a name written like a call, name(...), that is not a function of app/;
  - a "control" that is not a module of app/, an "entity" that is not a table of app/models;
  - a test of the Control room that no diagram covers ("NO DIAGRAM ...").
So when a delivery adds a test to the Control room, it adds (or updates) its diagram here, on its own page:
write the .puml in the right package with "' covers: <test key>" and run make_sequences.py again.

Writing a diagram (the part of PlantUML read here)
  actor / boundary / control / entity / database / participant "Label" as X
  A -> B : call            A ->> B : sent without waiting       A --> B : answer       A -> A : to itself
  A -> B ++ : starts B's activation      B --> A -- : ends it      return label : answers the last call
  alt / else / opt / loop / par / group ... end         note over A, B : text        ref over A, B : text
  == section ==     ... delay ...     autonumber     newpage (the diagram goes on, on a second A4 page)
  ' scenario: one or two sentences for the page's header
  ' covers: page:/payments, auto:classes   (the Control room tests it shows)
A page takes the largest text size that fits A4 (9 pt down to 5.7 pt); a diagram that does not fit even
then asks for a "newpage".
