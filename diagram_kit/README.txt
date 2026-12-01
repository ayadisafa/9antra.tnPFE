9antra - class diagram pages (Matplotlib)

1. Put this folder inside your project folder, next to "app":
       9antra.tnPFE/
         app/
         diagrams/      <- this folder
2. Install Matplotlib once:
       pip install matplotlib
3. Open a terminal in this folder and run:
       python make_all.py
4. The 6 pages are written to diagrams/pk/ as PNG, SVG and PDF.

Files:
  pkgdraw.py  shared drawing tools (reads the classes from ../app/models)
  p1.py       page 1  Registrations & payments
  p2.py       page 2  Programs, classes & professors
  p345.py     pages 3, 4, 5
  draw2.py    page 6  Interactions between packages
  p7.py       page 7  Tables kept by the services (app/services)
  class_puml.py       the PlantUML code of the class diagrams -> plantuml_class/ (every attribute, every link)

Everything at once (all A4, PNG + SVG + PDF + PlantUML code):
    python make_everything.py   -> 9antra_UML_A4.pdf (the diagrams)
                                -> 9antra_UML_with_PlantUML_A4.pdf (each diagram followed by its PlantUML code)
                                -> plantuml_all/ (the code of every diagram, numbered in the report's order; README.txt lists them)
  architecture/   physical architecture (deployment) and logical architecture (layers), + physical.puml, logical.puml
  usecases/       use case diagrams: an overview and one per package (src/*.puml is the PlantUML code)
  pk/             the 7 class diagram pages
  sequences/      one sequence diagram per scenario (see sequences/README.txt); checked by tests/test_sequence_diagrams.py
