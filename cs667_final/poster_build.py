import sys, copy
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from lxml import etree

SRC, OUT, IMG = sys.argv[1], sys.argv[2], sys.argv[3]
NAVY = RGBColor(0x00, 0x2D, 0x72); BLUE = RGBColor(0x2A, 0x6F, 0x97); GREEN = RGBColor(0x3E, 0x7C, 0x59)
RED = RGBColor(0xC8, 0x55, 0x3D); GREY = RGBColor(0x55, 0x65, 0x70); TXT = RGBColor(0x1B, 0x24, 0x30)
LIGHT = RGBColor(0xE9, 0xF0, 0xF7); LGREEN = RGBColor(0xE6, 0xF2, 0xEA); LRED = RGBColor(0xF8, 0xE9, 0xE5); WHITE = RGBColor(255, 255, 255)
FONT = "Calibri"
BODY, HEAD, CAP, REF = 20, 30, 16, 13

prs = Presentation(SRC); slide = prs.slides[0]
keep = {"Picture 18", "Picture 19"}
for sh in list(slide.shapes):
    if sh.name not in keep:
        sh._element.getparent().remove(sh._element)

def tb(x, y, w, h, paras, size=BODY, color=TXT, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, bold=False, italic=False, name=None, spacing=6):
    s = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name: s.name = name
    tf = s.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"): setattr(tf, m, 0)
    if isinstance(paras, str): paras = [paras]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align; para.space_after = Pt(spacing)
        bullet = False
        if isinstance(p, tuple): p, opts = p
        else: opts = {}
        if p.startswith("• "):
            bullet = True; p = p[2:]
        parts = p.split("**")
        for j, part in enumerate(parts):
            if not part: continue
            r = para.add_run(); r.text = part
            f = r.font; f.name = FONT; f.size = Pt(opts.get("size", size)); f.color.rgb = opts.get("color", color)
            f.bold = bold or (j % 2 == 1) or opts.get("bold", False); f.italic = italic or opts.get("italic", False)
        if bullet:
            pPr = para._p.get_or_add_pPr(); pPr.set("marL", str(Inches(0.3))); pPr.set("indent", str(-Inches(0.3)))
            bu = etree.SubElement(pPr, qn("a:buChar")); bu.set("char", "•")
    return s

import math
def est(paras, size=BODY, w=10.4, spacing=6):
    if isinstance(paras, str): paras=[paras]
    cpl = w * 72 / (size * 0.47)
    h = 0
    for p in paras:
        t = p[0] if isinstance(p, tuple) else p
        sz = (p[1].get("size", size) if isinstance(p, tuple) else size)
        cpl_p = w * 72 / (sz * 0.47)
        h += math.ceil(len(t.replace("**","")) / cpl_p) * sz * 1.2 / 72 + spacing / 72
    return h
def T(x, y, paras, size=BODY, spacing=6, w=10.4, **kw):
    h = est(paras, size, w, spacing)
    tb(x, y, w, h + 0.1, paras, size=size, spacing=spacing, **kw)
    return y + h + 0.25
def header(x, y, text):
    tb(x, y, 10.4, 0.6, text.upper(), size=HEAD, color=NAVY, bold=True, align=PP_ALIGN.LEFT)

def caption(x, y, w, text, h=0.5):
    tb(x, y, w, h, text, size=CAP, color=GREY, italic=True, align=PP_ALIGN.CENTER)

def pic(path, x, y, w):
    from PIL import Image
    iw, ih = Image.open(path).size; h = w * ih / iw
    slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h)); return h

def box(x, y, w, h, fill, line=None, dash=False, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None: s.line.fill.background()
    else:
        s.line.color.rgb = line; s.line.width = Pt(2)
        if dash:
            from pptx.enum.dml import MSO_LINE_DASH_STYLE
            s.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE: s.adjustments[0] = 0.08
    s.shadow.inherit = False
    return s

def node(x, y, w, h, title, body, fill, title_color=NAVY, line=None, dash=False):
    box(x, y, w, h, fill, line, dash)
    tb(x + 0.15, y + 0.1, w - 0.3, h - 0.2, [(title, {"bold": True, "color": title_color, "size": 17})] + [(b, {"size": 15}) for b in body], spacing=2, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

def arrow(x1, y1, x2, y2):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = GREY; c.line.width = Pt(2.5)
    ln = c.line._get_or_add_ln(); te = etree.SubElement(ln, qn("a:tailEnd")); te.set("type", "triangle"); te.set("w", "med"); te.set("len", "med")

def table(x, y, w, rows, col_w, size=15, header_fill=NAVY, highlight=None):
    nr, nc = len(rows), len(rows[0])
    g = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(0.45 * nr)).table
    for j, cw in enumerate(col_w): g.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        g.rows[i].height = Inches(0.45)
        for j, val in enumerate(row):
            cell = g.cell(i, j); cell.text = ""
            cell.margin_left = cell.margin_right = Inches(0.06); cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]; p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            r = p.add_run(); r.text = str(val); r.font.name = FONT; r.font.size = Pt(size)
            cell.fill.solid()
            if i == 0:
                cell.fill.fore_color.rgb = header_fill; r.font.bold = True; r.font.color.rgb = WHITE
            else:
                cell.fill.fore_color.rgb = (LGREEN if highlight and i in highlight else (WHITE if i % 2 else LIGHT))
                r.font.color.rgb = TXT; r.font.bold = bool(highlight and i in highlight)
    return 0.45 * nr

def bar_chart(x, y, w, h, cats, series, colors, fmt="0.00", title=None, max_v=None, label_size=14, legend=False, horiz=True):
    cd = CategoryChartData(); cd.categories = cats
    for name, vals in series: cd.add_series(name, vals)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED if horiz else XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_legend = legend
    if legend:
        ch.legend.include_in_layout = False; ch.legend.font.size = Pt(label_size); ch.legend.font.name = FONT
        from pptx.enum.chart import XL_LEGEND_POSITION
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    if title:
        ch.has_title = True; ch.chart_title.text_frame.text = title
        tp = ch.chart_title.text_frame.paragraphs[0]; tp.runs[0].font.size = Pt(16); tp.runs[0].font.bold = True; tp.runs[0].font.name = FONT; tp.runs[0].font.color.rgb = TXT
    else: ch.has_title = False
    pl = ch.plots[0]; pl.gap_width = 50; pl.overlap = 0 if len(series) == 1 else -10
    pl.has_data_labels = True; dl = pl.data_labels; dl.number_format = fmt; dl.number_format_is_linked = False
    dl.font.size = Pt(label_size); dl.font.name = FONT; dl.position = XL_LABEL_POSITION.OUTSIDE_END
    for s, col in zip(pl.series, colors):
        s.format.fill.solid(); s.format.fill.fore_color.rgb = col
    ca = ch.category_axis; ca.tick_labels.font.size = Pt(label_size); ca.tick_labels.font.name = FONT; ca.format.line.color.rgb = RGBColor(0xBB, 0xBB, 0xBB)
    if horiz: ca.reverse_order = True
    va = ch.value_axis; va.visible = False; va.has_major_gridlines = False
    if max_v is not None: va.maximum_scale = max_v
    va.minimum_scale = 0
    return gf


def circle(cx, cy, r, fill, line):
    s = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - r), Inches(cy - r), Inches(2 * r), Inches(2 * r))
    s.fill.solid(); s.fill.fore_color.rgb = fill; s.line.color.rgb = line; s.line.width = Pt(1.5); s.shadow.inherit = False
def line(x1, y1, x2, y2, col=RGBColor(0xB8, 0xC4, 0xCE), w=0.75):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = col; c.line.width = Pt(w)

# ---------------- HEADER ----------------
tb(6.63, 0.45, 34.76, 1.2, "Predicting Building Energy Use and Efficiency in New York City with Neural Networks", size=52, color=NAVY, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
tb(6.63, 1.85, 34.76, 0.6, "Livia Cascio  ·  Alexis Rivera  ·  Abhijay Gore", size=28, color=TXT, bold=True, align=PP_ALIGN.CENTER)
tb(6.63, 2.55, 34.76, 0.5, "lc39071n@pace.edu  ·  ar02328n@pace.edu  ·  ag29609n@pace.edu", size=22, color=GREY, align=PP_ALIGN.CENTER)
tb(6.63, 3.3, 34.76, 0.6, "Seidenberg School of Computer Science and Information Systems, Pace University", size=26, color=TXT, align=PP_ALIGN.CENTER)
X = [0.79, 12.8, 24.81, 36.82]; W = 10.4; TOP = 6.3

def placeholder(x, y, h, title, text):
    box(x, y, W, h, WHITE, line=GREY, dash=True)
    tb(x + 0.3, y + 0.2, W - 0.6, h - 0.4, [(title, {"bold": True, "color": GREY}), (text, {"italic": True, "color": GREY})], anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

# ---------------- COLUMN 1 ----------------
x = X[0]; y = TOP
header(x, y, "Introduction / Problem Statement"); y += 0.75
y = T(x, y, [
    "Large buildings in New York City must report their yearly energy and water use under Local Law 84, and since 2024 Local Law 97 limits their emissions.",
    "We use these benchmarking records to train neural networks for two tasks: **predicting how much energy a building uses** (regression) and **classifying its efficiency profile** (classification), using only basic characteristics such as size, type, age and location."])
header(x, y, "Related Work"); y += 0.75
y = T(x, y, [
    "Kontokosta and Tull [1] predicted city-scale building energy use from NYC benchmarking data with machine learning, and a review by Amasyali and El-Gohary [2] identifies neural networks as one of the most common data-driven approaches.",
    "Benchmarking data are self-reported and very skewed. We study how a neural network handles them and how much its design and preprocessing matter."])
header(x, y, "Dataset Preparation"); y += 0.75
y = T(x, y, [
    "• **Source:** NYC Open Data, Local Law 84 benchmarking 2022–present.",
    "• **Task 1 (regression):** 50,000-record extract saved as CSV; 47,025 records with valid energy use; 138 removed with area below 100 sq ft. Target: total site energy use (kBtu). Features: building area, property type, borough, year built, occupancy, number of buildings.",
    "• **Split:** 80/20 by property ID, so no building is in both sets: 37,511 training and 9,376 test records. 68 training records above 1,000 kBtu/sq ft removed; the test set is never cleaned.",
    "• **Task 2 (classification):** data preparation to be added by Alexis Rivera."], spacing=8, w=10.1)
header(x, y, "Exploratory Data Analysis"); y += 0.75
h = pic(f"{IMG}/distribution.png", x, y, W); y += h + 0.05
caption(x, y, W, "Figure 1. Energy use is extremely skewed (left, skewness 148); the log transformation makes it usable (right)."); y += 0.85
h = pic(f"{IMG}/heatmap.png", x + 0.5, y, 9.4); y += h + 0.05
caption(x, y, W, "Figure 2. Spearman correlation between numerical variables."); y += 0.6
y = T(x, y, [
    "These findings shaped the network: the extreme skew led us to train on log energy use, and the very different scales of the features made standardization necessary.",
    "Building area is strongly linked to energy use (ρ = 0.78). Emissions (ρ = 0.98) and ENERGY STAR score are calculated from energy use, so they are excluded to avoid data leakage."])
print("col1", round(y, 2))

# ---------------- COLUMN 2 ----------------
x = X[1]; y = TOP
header(x, y, "Methodology"); y += 0.8
node(x + 1.7, y, 7.0, 1.1, "1. Data", ["LL84 benchmarking records, cleaned and split by property"], LIGHT); arrow(x + 5.2, y + 1.1, x + 5.2, y + 1.4); y += 1.4
node(x + 1.7, y, 7.0, 1.35, "2. Neural network preprocessing", ["Log of skewed features · standardization", "one-hot encoding · log target"], LIGHT)
arrow(x + 5.2, y + 1.35, x + 2.6, y + 1.75); arrow(x + 5.2, y + 1.35, x + 7.8, y + 1.75); y += 1.75
node(x + 0.2, y, 4.8, 1.8, "Task 1: MLP regression", ["Energy use (kBtu)", "Livia Cascio"], LGREEN, title_color=GREEN, line=GREEN)
node(x + 5.4, y, 4.8, 1.8, "Task 2: MLP classification", ["Efficiency profile", "Alexis Rivera"], WHITE, title_color=GREY, line=GREY, dash=True)
arrow(x + 2.6, y + 1.8, x + 5.2, y + 2.2); arrow(x + 7.8, y + 1.8, x + 5.2, y + 2.2); y += 2.2
node(x + 1.7, y, 7.0, 1.1, "3. Tuning and evaluation", ["Network size search · early stopping · held-out test"], LIGHT); arrow(x + 5.2, y + 1.1, x + 5.2, y + 1.4); y += 1.4
node(x + 1.7, y, 7.0, 1.1, "4. Interpretation", ["Permutation feature importance · error analysis"], LIGHT); y += 1.15
caption(x, y, W, "Figure 3. System architecture and research workflow."); y += 0.7

# MLP schematic
top = y; hgt = 4.3
ins = ["Area (log)", "No. buildings (log)", "Year built", "Occupancy", "Property type (78)", "Borough (5)"]
xi, xh, xo = x + 2.6, x + 5.6, x + 8.4
yi = [top + 0.35 + k * (hgt - 0.7) / 5 for k in range(6)]
yh = [top + 0.25 + k * (hgt - 0.5) / 7 for k in range(8)]
yo = top + hgt / 2
for a in yi:
    for b in yh: line(xi, a, xh, b)
for b in yh: line(xh, b, xo, yo)
for k, a in enumerate(yi):
    circle(xi, a, 0.2, LIGHT, BLUE)
    tb(x, a - 0.2, 2.25, 0.4, ins[k], size=14, color=TXT, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
for b in yh: circle(xh, b, 0.2, LGREEN, GREEN)
circle(xo, yo, 0.28, LRED, RED)
tb(xo + 0.4, yo - 0.45, 1.6, 0.9, ["Log energy", "use"], size=14, color=TXT, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
tb(xh - 1.2, top + hgt + 0.02, 2.4, 0.4, "32 ReLU neurons", size=14, color=GREEN, bold=True, align=PP_ALIGN.CENTER)
tb(xi - 1.2, top + hgt + 0.02, 2.4, 0.4, "87 inputs", size=14, color=BLUE, bold=True, align=PP_ALIGN.CENTER)
y = top + hgt + 0.45
caption(x, y, W, "Figure 4. Final regression network: 87 inputs, one hidden layer of 32 neurons, one output."); y += 0.65
y = T(x, y, [
    "The Multi-Layer Perceptron combines the inputs through layers of neurons and learns their weights with the Adam optimizer [3]. Early stopping keeps 10% of the training data aside and halts training when the validation score stops improving, to avoid overfitting."], spacing=8)
tb(x, y, W, 0.5, "Table 1. Network size comparison on a validation set split by property.", size=CAP, color=GREY, italic=True, align=PP_ALIGN.CENTER); y += 0.5
th = table(x, y, W, [["Network (hidden layers)", "Alpha", "Epochs", "Validation R² (log)"],
                     ["Small (32)", "0.0001", "62", "0.503"], ["Medium (64, 32)", "0.01", "58", "0.502"],
                     ["Medium (64, 32)", "0.0001", "58", "0.499"], ["Small (32)", "0.01", "106", "0.493"],
                     ["Large (128, 64, 32)", "0.0001", "75", "0.464"], ["Large (128, 64, 32)", "0.01", "75", "0.463"]],
           [3.9, 1.5, 1.5, 3.5], highlight=[1]); y += th + 0.25
y = T(x, y, "The smallest network generalizes best: with only six input features, larger networks add weights that memorize the training data.")
placeholder(x, y, 34.7 - y, "Task 2: MLP classification method", "To be added by Alexis Rivera.")
print("col2 placeholder", round(34.7 - y, 2))

# ---------------- COLUMN 3 ----------------
x = X[2]; y = TOP
header(x, y, "Results: Task 1, Energy Use Regression"); y += 0.8
h = pic(f"{IMG}/learning.png", x, y, W); y += h + 0.05
caption(x, y, W, "Figure 5. Learning curve: training loss and validation R² (log energy) by epoch."); y += 0.6
y = T(x, y, "The network learns most of the pattern in the first five epochs; the validation R² then levels off at about 0.53, and early stopping ends training at epoch 128.")
tb(x, y, W, 0.5, "Table 2. Results on the 9,376 test records (energy in million kBtu).", size=CAP, color=GREY, italic=True, align=PP_ALIGN.CENTER); y += 0.5
th = table(x, y, W, [["Model", "MAE", "Median error", "R² (EUI ≤ 1,000)", "R² (log)"],
                     ["Baseline (median)", "12.92", "2.57", "−0.03", "0.00"],
                     ["Random Forest (midterm)", "9.17", "1.24", "0.56", "0.42"],
                     ["MLP (64, 32)", "9.96", "1.17", "−0.26", "0.46"],
                     ["MLP small (32), final", "9.39", "1.16", "0.49", "0.47"]],
           [3.5, 1.3, 1.8, 2.2, 1.6], size=15, highlight=[4]); y += th + 0.3
bar_chart(x, y, W / 2 - 0.1, 4.0, ["Baseline", "Random Forest", "MLP (64, 32)", "MLP final"], [("Median error", (2.57, 1.24, 1.17, 1.16))], [GREEN], fmt="0.00", title="Median absolute error (M kBtu)", max_v=3.2)
bar_chart(x + W / 2 + 0.1, y, W / 2 - 0.1, 4.0, ["Baseline", "Random Forest", "MLP (64, 32)", "MLP final"], [("R² log", (0.0, 0.42, 0.46, 0.47))], [GREEN], fmt="0.00", title="R² on log scale", max_v=0.6)
y += 4.05
caption(x, y, W, "Figure 6. Accuracy for a typical building: lower error and higher R² are better."); y += 0.65
y = T(x, y, [
    "The final network has the **lowest median error** (1.16 million kBtu) and the **highest R² on a log scale** (0.47): it is the most accurate model for a typical building, 6.5% better than the Random Forest from our midterm.",
    "The first, larger network made very large errors on a few huge buildings (negative R² up to 1,000 kBtu/sq ft); the smaller network fixed most of them (0.49), although the Random Forest is still better on the largest buildings."], spacing=8)
h = pic(f"{IMG}/mlp_actual_pred.png", x + 0.6, y, 9.2); y += h + 0.05
caption(x, y, W, "Figure 7. Final network: actual vs. predicted energy use (log1p kBtu). The red line is a perfect prediction."); y += 0.85
print("col3", round(y, 2))

# ---------------- COLUMN 4 ----------------
x = X[3]; y = TOP
header(x, y, "What the Network Relies On"); y += 0.8
bar_chart(x, y, W, 5.0, ["Building area", "Occupancy", "Property type", "Year built", "Borough", "Number of buildings"],
          [("Drop in R²", (0.814, 0.142, 0.089, 0.025, 0.014, 0.005))], [GREEN], fmt="0.00", title="Permutation importance (drop in R² when shuffled)", max_v=1.0)
y += 5.05
caption(x, y, W, "Figure 8. Feature importance of the final network, on 2,000 test records."); y += 0.6
y = T(x, y, "Building area is by far the most important input. Occupancy comes second: the network uses small continuous differences in occupancy that tree-based models barely used, although this needs further investigation.")
header(x, y, "Results: Task 2, Efficiency Classification"); y += 0.8
placeholder(x, y, 9.8, "Task 2: MLP classification results", "To be added by Alexis Rivera.")
y += 10.1
header(x, y, "Conclusions and Future Work"); y += 0.75
y = T(x, y, [
    "• A small neural network predicts a typical building's energy use better than our earlier models; bigger networks overfit.",
    "• Preprocessing is essential: log transformation and standardization made the network usable on very skewed data.",
    "• Self-reported errors and a few huge buildings still limit accuracy.",
    "• **Future work:** train on the full 2022–2025 dataset, add building characteristics, and combine neural networks with tree-based models for the largest buildings."], spacing=8, w=10.1)
header(x, y, "References"); y += 0.7
y = T(x, y, [
    "[1] C. E. Kontokosta and C. Tull, \"A data-driven predictive model of city-scale energy use in buildings,\" Applied Energy, vol. 197, pp. 303–317, 2017.",
    "[2] K. Amasyali and N. M. El-Gohary, \"A review of data-driven building energy consumption prediction studies,\" Renewable and Sustainable Energy Reviews, vol. 81, pp. 1192–1205, 2018.",
    "[3] D. P. Kingma and J. Ba, \"Adam: A method for stochastic optimization,\" International Conference on Learning Representations (ICLR), 2015."], size=REF, spacing=4)
qy = max(y, 34.7 - 2.6)
box(x, qy, 2.6, 2.6, WHITE, line=GREY, dash=True, shape=MSO_SHAPE.RECTANGLE)
tb(x, qy, 2.6, 2.6, ["QR code", "(to add)"], size=14, color=GREY, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
tb(x + 2.9, qy, W - 2.9, 2.6, [("Scan for Full Research Report", {"bold": True, "color": NAVY, "size": 18}),
                               ("Link to add", {"size": 15, "color": GREY, "italic": True}),
                               ("Contact / Collaboration", {"bold": True, "color": NAVY, "size": 18}),
                               ("Livia Cascio · lc39071n@pace.edu", {"size": 15}),
                               ("Alexis Rivera · ar02328n@pace.edu", {"size": 15}),
                               ("Abhijay Gore · ag29609n@pace.edu", {"size": 15})], spacing=2, anchor=MSO_ANCHOR.MIDDLE)
print("col4 refs end", round(y, 2), "qr", round(qy, 2))
prs.save(OUT); print("saved")
