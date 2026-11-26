import ast, glob, re, os, math, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle

MD = os.environ.get("MODELS_DIR", os.path.join("..", "app", "models"))
classes, enums = {}, {}
TM = {"Numeric": "Decimal", "LargeBinary": "Binary", "ForeignKey": "String"}
for f in sorted(glob.glob(os.path.join(MD, "*.py"))):
    for c in ast.parse(open(f, encoding="utf-8").read()).body:
        if not isinstance(c, ast.ClassDef): continue
        if any("Enum" in ast.unparse(b) for b in c.bases):
            enums[c.name] = [s.targets[0].id for s in c.body if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) and s.targets[0].id.isupper()]
            continue
        cols, seen = [], set()
        for s in c.body:
            if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name):
                n = s.targets[0].id; src = ast.unparse(s.value)
                if "Column(" in src and n not in seen:
                    seen.add(n); first = src.split("Column(", 1)[1]
                    m = re.match(r"\s*(\w+)", first); t = m.group(1) if m else "String"
                    if t in ("SQLEnum", "Enum"):
                        e = re.search(r"Enum\((\w+)", first); t = e.group(1) if e else "Enum"
                    cols.append((n, TM.get(t, t)))
        if cols: classes[c.name] = cols
enums["ClassStatus"] = ["NOT_STARTED", "ONGOING", "COMPLETED"]

def pick(name, k):
    cols = classes[name]
    useful = [c for c in cols if c[0] == "id" or not c[0].endswith("_id")]
    first = [c for c in useful if c[0] == "id"]
    key = [c for c in useful if c[1] in enums or c[0] in ("status", "name", "title", "full_name", "email", "amount")]
    rest = [c for c in useful if c not in first and c not in key]
    order = first + [c for c in key if c not in first] + rest
    shown = sorted(order[:k], key=cols.index)
    return shown, len(cols) - len(shown)

PUR, FILL, HEAD, GREY, TXT, LINE = "#6D28D9", "#F5F3FF", "#EDE9FE", "#9CA3AF", "#1F2937", "#6B7280"

class Page:
    def __init__(self, title, pkgtitle, k, bw, fs=5.9):
        self.W, self.H = 100, 141
        self.fig = plt.figure(figsize=(8.27, 11.69))
        self.ax = self.fig.add_axes([0, 0, 1, 1]); a = self.ax
        a.set_xlim(0, self.W); a.set_ylim(self.H, 0); a.axis("off")
        self.k, self.bw, self.fs = k, bw, fs
        self.box = {}
        a.text(50, 3, title, ha="center", va="center", fontsize=12.5, fontweight="bold", color=TXT)
        self.pkgtitle = pkgtitle
        self.lh = 2.15  # line height for attributes

    def height(self, n):
        if n in enums: return 4.2 + len(enums[n]) * self.lh + 1
        shown, more = pick(n, self.k)
        return 4.2 + (len(shown) + (1 if more else 0)) * self.lh + 1

    def cls(self, n, x, y):
        """x = centre, y = top"""
        a, bw = self.ax, self.bw
        h = self.height(n)
        self.box[n] = (x - bw/2, y, x + bw/2, y + h)
        a.add_patch(FancyBboxPatch((x-bw/2, y), bw, h, boxstyle="round,pad=0,rounding_size=0.7", fc=FILL, ec=PUR, lw=1.0, zorder=4))
        a.add_patch(Rectangle((x-bw/2, y), bw, 4.2, fc=HEAD, ec="none", zorder=4.5))
        a.plot([x-bw/2, x+bw/2], [y+4.2, y+4.2], color=PUR, lw=0.8, zorder=5)
        if n in enums:
            a.text(x, y+1.35, "«enumeration»", ha="center", va="center", fontsize=4.8, color="#4B5563", zorder=6)
            a.text(x, y+3.0, n, ha="center", va="center", fontsize=7, fontweight="bold", color=TXT, zorder=6)
            for i, v in enumerate(enums[n]):
                a.text(x-bw/2+1.2, y+4.2+0.6+(i+0.5)*self.lh, v, ha="left", va="center", fontsize=self.fs, color=TXT, zorder=6)
            return
        a.text(x, y+2.1, n, ha="center", va="center", fontsize=7.2, fontweight="bold", color=TXT, zorder=6)
        shown, more = pick(n, self.k)
        for i, (c, t) in enumerate(shown):
            a.text(x-bw/2+1.2, y+4.2+0.6+(i+0.5)*self.lh, f"- {c} : {t}", ha="left", va="center", fontsize=self.fs, color=TXT, zorder=6)
        if more:
            i = len(shown)
            a.text(x-bw/2+1.2, y+4.2+0.6+(i+0.5)*self.lh, f"… {more} more attributes", ha="left", va="center", fontsize=self.fs-0.4, color="#6B7280", style="italic", zorder=6)

    def pkg(self, x0, y0, x1, y1, title=None):
        a = self.ax
        a.add_patch(FancyBboxPatch((x0, y0), x1-x0, y1-y0, boxstyle="round,pad=0,rounding_size=1.5", fc="white", ec=GREY, lw=1.1, zorder=1))
        a.text((x0+x1)/2, y0+2.4, title or self.pkgtitle, ha="center", va="center", fontsize=9, fontweight="bold", color=TXT, zorder=5)

    # anchor points on a box side: side in L,R,T,B ; f = fraction along the side
    def P(self, n, side, f=0.5):
        x0, y0, x1, y1 = self.box[n]
        if side == "L": return (x0, y0 + (y1-y0)*f)
        if side == "R": return (x1, y0 + (y1-y0)*f)
        if side == "T": return (x0 + (x1-x0)*f, y0)
        return (x0 + (x1-x0)*f, y1)

    def link(self, pts, label=None, ma=None, mb=None, comp=False, dashed=False, seg=None, where=0.5, side="above", arrow=False):
        a = self.ax
        xs, ys = zip(*pts)
        a.plot(xs, ys, color=LINE, lw=0.8, zorder=2, ls=(0, (3, 2)) if dashed else "-")
        if comp:
            (x0, y0), (x1, y1) = pts[0], pts[1]
            ang = math.atan2(y1-y0, x1-x0); s = 1.0
            c, si = math.cos(ang), math.sin(ang); pc, ps = math.cos(ang+math.pi/2), math.sin(ang+math.pi/2)
            poly = [(x0, y0), (x0+c*s+pc*s*0.55, y0+si*s+ps*s*0.55), (x0+2*c*s, y0+2*si*s), (x0+c*s-pc*s*0.55, y0+si*s-ps*s*0.55)]
            a.add_patch(Polygon(poly, closed=True, fc="#4B5563", ec="#4B5563", zorder=6))
        if arrow:
            (x0, y0), (x1, y1) = pts[-2], pts[-1]
            ang = math.atan2(y1-y0, x1-x0); s = 1.3
            for d in (0.45, -0.45):
                a.plot([x1, x1-math.cos(ang+d)*s], [y1, y1-math.sin(ang+d)*s], color=LINE, lw=0.8, zorder=2)
        def mult(p, q, txt):
            (x0, y0), (x1, y1) = p, q
            ang = math.atan2(y1-y0, x1-x0)
            mx, my = x0 + math.cos(ang)*2.0, y0 + math.sin(ang)*2.0
            if abs(math.sin(ang)) < 0.5: my += 1.3      # horizontal end: below the line
            else: mx -= 1.7                              # vertical end: left of the line
            a.text(mx, my, txt, ha="center", va="center", fontsize=5.3, color="#4B5563", zorder=7)
        if ma: mult(pts[0], pts[1], ma)
        if mb: mult(pts[-1], pts[-2], mb)
        if label:
            if seg is None: seg = (len(pts) - 2) // 2
            (x0, y0), (x1, y1) = pts[seg], pts[seg+1]
            mx, my = x0+(x1-x0)*where, y0+(y1-y0)*where
            if abs(y0-y1) < 1e-6:
                my += -0.9 if side == "above" else 0.9
                a.text(mx, my, label, ha="center", va="center", fontsize=5.6, color="#374151", zorder=7)
            elif side == "rot":
                a.text(mx, my, label, ha="center", va="center", rotation=90, fontsize=5.6, color="#374151", zorder=7,
                       bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none"))
            else:
                ha = "left" if side == "right" else "right"
                a.text(mx + (0.5 if side == "right" else -0.5), my, label, ha=ha, va="center", fontsize=5.6, color="#374151", zorder=7,
                       bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none"))

    def rows(self, X, rows, top, gap):
        """rows: list of lists of names (None = empty); returns list of row tops"""
        tops = []
        y = top
        for r in rows:
            tops.append(y)
            for x, n in zip(X, r):
                if n: self.cls(n, x, y)
            y += max(self.height(n) for n in r if n) + gap
        return tops

    def subpkg(self, x0, y0, x1, y1, title):
        a = self.ax
        a.add_patch(FancyBboxPatch((x0, y0), x1-x0, y1-y0, boxstyle="round,pad=0,rounding_size=1.2", fc="#FAFAFA", ec="#D1D5DB", lw=0.9, zorder=1.5))
        a.text((x0+x1)/2, y0+2.0, title, ha="center", va="center", fontsize=7.6, fontweight="bold", color="#374151", zorder=5)

    def note(self, txt):
        self.ax.text(3, 139.6, txt, fontsize=5.6, color="#4B5563", va="center")

    def save(self, name):
        os.makedirs("pk", exist_ok=True)
        self.fig.savefig(f"pk/{name}.png", dpi=220)
        self.fig.savefig(f"pk/{name}.svg")
        self.fig.savefig(f"pk/{name}.pdf")
        plt.close(self.fig)
