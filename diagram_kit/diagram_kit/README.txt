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
