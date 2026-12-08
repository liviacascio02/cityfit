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

report = {}
# ---------- COLUMN 1 ----------
def col1(scale):
    x = X[0]; y = TOP
    y = header(25, x, y); y = text_block(26, x, y)
    y = header(27, x, y); y = text_block(28, x, y)
    y = header(29, x, y); y = text_block(30, x, y, 10.1)
    y = header(37, x, y); y = text_block(165, x, y)
    y = picture(162, x, y, 9.2 * scale); y = caption(163, x, y)
    y = picture(15, x, y, 9.6 * scale); y = caption(18, x, y)
    y = picture(16, x, y, 9.6 * scale); y = caption(160, x, y)
    return y
sc = 1.0
while col1(sc) > BOTTOM and sc > 0.6: sc -= 0.02
report["col1 scale"] = round(sc, 2); report["col1 end"] = round(col1(sc), 2)

# ---------- COLUMN 2 (Alexis) ----------
descs = {
 8: "The four categories are imbalanced: about 13,000 records each for efficient buildings with low GHG and inefficient buildings with high GHG, but fewer than 2,000 for the two mixed categories.",
 10: "The improved MLP performs almost the same as the baseline: for both, accuracy is about 0.78 and macro F1 about 0.44.",
 12: "Validation and test scores are very close, for example accuracy 0.77 and 0.76, so the model works on unseen data without overfitting.",
 13: "Most buildings in the two large categories are classified correctly (2,330 and 2,453), while the two small mixed categories are rarely predicted correctly, an effect of class imbalance.",
 14: "The loss drops quickly in the first iterations and then decreases slowly, showing that the network converged during training.",
}
pics2 = [(2, 8), (3, 10), (4, 12), (6, 13), (7, 14)]
base_w = {2: 9.4, 3: 9.0, 4: 9.0, 6: 7.6, 7: 9.0}
created = []
def col2(scale, commit=False):
    x = X[1]; y = TOP
    for pid, cid in pics2:
        y = picture(pid, x, y, base_w[pid] * scale); y = caption(cid, x, y) - 0.2
        if commit: y = add_desc(x, y, descs[cid])
        else:
            tmp = slide.shapes.add_textbox(0, 0, Inches(W), Inches(1)); tmp.text_frame.text = descs[cid]
            tmp.text_frame.paragraphs[0].runs[0].font.size = Pt(18)
            y += est(tmp) + 0.35; tmp._element.getparent().remove(tmp._element)
    return y
sc2 = 1.0
while col2(sc2) > BOTTOM and sc2 > 0.5: sc2 -= 0.02
report["col2 scale"] = round(sc2, 2); report["col2 end"] = round(col2(sc2, commit=True), 2)

# ---------- COLUMN 3 (Livia) ----------
x = X[2]; y = TOP
y = header(58, x, y)
diagram = list(range(59, 139))
label_top = sh[116].top / IN
dx = x - sh[116].left / IN; dy = (y + 0.1) - label_top
for i in diagram:
    if i in sh: pos(sh[i], sh[i].left / IN + dx, sh[i].top / IN + dy)
y = max((sh[i].top + sh[i].height) / IN for i in diagram if i in sh) + 0.12
y = caption(139, x, y)
y = text_block(140, x, y)
s141 = sh[141]
for p in s141.text_frame.paragraphs: p.alignment = PP_ALIGN.CENTER
pos(s141, x, y, W, 0.4); y += 0.48
pos(sh[142], x, y, W); y += sh[142].height / IN + 0.35
pos(sh[143], x, y, 5.1, 3.8); pos(sh[144], x + 5.3, y, 5.1, 3.8); y += 3.9
y = caption(145, x, y)
y = text_block(146, x, y)
y = picture(5, x, y, 9.6)
y += 0.25
pos(sh[147], x, y, W, 4.3); y += 4.35
y = caption(148, x, y)
report["col3 end"] = round(y, 2)

# ---------- COLUMN 4: align only ----------
x = X[3]
for hid in (149, 151):
    s = sh[hid]
    for p in s.text_frame.paragraphs: p.alignment = PP_ALIGN.LEFT
    pos(s, x, None, W)
for tid in (150, 152): pos(sh[tid], x, None, W)
prs.save(sys.argv[2]); print(report)
