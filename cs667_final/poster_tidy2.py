import sys, math, copy
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
IN = 914400
prs = Presentation(sys.argv[1]); slide = prs.slides[0]
sh = {s.shape_id: s for s in slide.shapes}
GREY = RGBColor(0x55, 0x65, 0x70); TXT = RGBColor(0x1B, 0x24, 0x30)
X = [0.79, 12.8, 24.81, 36.82]; W = 10.4; TOP = 6.3; BOTTOM = 34.75

def pos(s, x=None, y=None, w=None, h=None):
    if x is not None: s.left = int(x * IN)
    if y is not None: s.top = int(y * IN)
    if w is not None: s.width = int(w * IN)
    if h is not None: s.height = int(h * IN)

def est(s, w=W):
    h = 0
    for p in s.text_frame.paragraphs:
        t = "".join(r.text for r in p.runs).replace("\u200b", "").strip()
        if not t: continue
        size = next((r.font.size.pt for r in p.runs if r.font.size), 20)
        cpl = w * 72 / (size * 0.47)
        h += max(1, math.ceil(len(t) / cpl)) * size * 1.2 / 72 + 4 / 72
    return h

def text_block(sid, x, y, w=W):
    s = sh[sid]; s.text_frame.word_wrap = True
    h = est(s, w); pos(s, x, y, w, h + 0.05); return y + h + 0.2

def header(sid, x, y):
    s = sh[sid]
    for p in s.text_frame.paragraphs: p.alignment = PP_ALIGN.LEFT
    pos(s, x, y, W, 0.6); return y + 0.72

def caption(sid, x, y):
    s = sh[sid]; s.text_frame.word_wrap = True
    for p in s.text_frame.paragraphs:
        p.alignment = PP_ALIGN.CENTER
        for r in p.runs:
            r.font.size = Pt(16); r.font.italic = True; r.font.color.rgb = GREY
    h = est(s, W); pos(s, x, y, W, h + 0.05); return y + h + 0.3

def picture(sid, x, y, w):
    s = sh[sid]; ratio = s.height / s.width; h = w * ratio
    pos(s, x + (W - w) / 2, y, w, h); return y + h + 0.08

def add_desc(x, y, text):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(W), Inches(1))
    tf = tb.text_frame; tf.word_wrap = True
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"): setattr(tf, m, 0)
    p = tf.paragraphs[0]; r = p.add_run(); r.text = text
    r.font.size = Pt(18); r.font.name = "Calibri"; r.font.color.rgb = TXT
    h = est(tb, W); tb.height = int((h + 0.05) * IN); return y + h + 0.35


from pptx.enum.text import MSO_ANCHOR
NAVY = RGBColor(0x00, 0x2D, 0x72); LIGHT = RGBColor(0xE9, 0xF0, 0xF7); LGREEN = RGBColor(0xE6, 0xF2, 0xEA); WHITE = RGBColor(255, 255, 255)
report = {}

def native_table(x, y, rows, col_w, highlight=1):
    g = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(W), Inches(0.45 * len(rows))).table
    for j, cw in enumerate(col_w): g.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        g.rows[i].height = Inches(0.45)
        for j, v in enumerate(row):
            c = g.cell(i, j); c.text = ""; c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.margin_left = c.margin_right = Inches(0.06)
            q = c.text_frame.paragraphs[0]; q.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            r = q.add_run(); r.text = v; r.font.size = Pt(15); r.font.name = "Calibri"
            c.fill.solid()
            if i == 0: c.fill.fore_color.rgb = NAVY; r.font.bold = True; r.font.color.rgb = WHITE
            else:
                c.fill.fore_color.rgb = LGREEN if i == highlight else (WHITE if i % 2 else LIGHT)
                r.font.color.rgb = TXT; r.font.bold = (i == highlight)
    return 0.45 * len(rows)

def new_caption(x, y, text):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(W), Inches(0.4))
    tf = tb.text_frame; tf.word_wrap = True
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"): setattr(tf, m, 0)
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = text; r.font.size = Pt(16); r.font.italic = True; r.font.color.rgb = GREY; r.font.name = "Calibri"
    return y + 0.48

# ---------- COLUMN 3 (Livia) ----------
x = X[2]; y = TOP
y = header(58, x, y)
diagram = [i for i in range(59, 139) if i in sh]
dx = x - sh[116].left / IN; dy = (y + 0.1) - sh[116].top / IN
for i in diagram: pos(sh[i], sh[i].left / IN + dx, sh[i].top / IN + dy)
y = max((sh[i].top + sh[i].height) / IN for i in diagram) + 0.12
y = caption(139, x, y)
y = text_block(140, x, y)
s141 = sh[141]
for p in s141.text_frame.paragraphs: p.alignment = PP_ALIGN.CENTER
pos(s141, x, y, W, 0.4); y += 0.48
pos(sh[142], x, y, W); y += sh[142].height / IN + 0.35
pos(sh[143], x, y, 5.1, 3.8); pos(sh[144], x + 5.3, y, 5.1, 3.8); y += 3.9
y = caption(145, x, y)
y = text_block(146, x, y)
old = sh[5]; old._element.getparent().remove(old._element)
y = new_caption(x, y, "Table 2. Network size search (best alpha per size), validation set split by property.")
y += native_table(x, y, [["Network (hidden layers)", "Alpha", "Epochs", "Validation R² (log)"],
                         ["Small (32)", "0.0001", "62", "0.503"], ["Medium (64, 32)", "0.01", "58", "0.502"],
                         ["Large (128, 64, 32)", "0.0001", "75", "0.464"]], [3.9, 1.5, 1.5, 3.5]) + 0.35
pos(sh[147], x, y, W, 4.3); y += 4.35
y = caption(148, x, y)
report["col3 end"] = round(y, 2)

# ---------- COLUMN 4 ----------
x = X[3]; y = TOP
y = header(9, x, y)
y = text_block(31, x, y)
y = picture(32, x, y, 9.4); y = caption(35, x, y)
y = picture(33, x, y, 7.5); y = caption(38, x, y)
y = header(149, x, y)
s40 = sh[40]; ps = s40.text_frame.paragraphs; runs = ps[0].runs
runs[0].text = "The research shows the importance of combining energy efficiency and GHG emissions intensity while considering property-type-specific metrics to identify retrofit opportunities. The concentration of approximately 70% of the theoretical GHG gap among the top 10% of properties highlights the importance of targeted prioritization."
for r in runs[1:]: r._r.getparent().remove(r._r)
for p in ps[1:]: p._p.getparent().remove(p._p)
for p in s40.text_frame.paragraphs: p.alignment = PP_ALIGN.LEFT
y = text_block(40, x, y)
for p in sh[44].text_frame.paragraphs: p.alignment = PP_ALIGN.LEFT
y = text_block(44, x, y)
y = header(151, x, y)
y = text_block(152, x, y)
report["col4 end"] = round(y, 2)
prs.save(sys.argv[2]); print(report)
