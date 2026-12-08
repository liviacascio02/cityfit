import sys
from pptx import Presentation
from pptx.util import Pt, Emu
from pptx.dml.color import RGBColor
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
prs = Presentation(sys.argv[1]); slide = prs.slides[0]
sh = {s.shape_id: s for s in slide.shapes}
# 1) caption numbering
cap = sh[38]
done = False
for p in cap.text_frame.paragraphs:
    for r in p.runs:
        if "Fig. 2:" in r.text: r.text = r.text.replace("Fig. 2:", "Figure 13:"); done = True
assert done
# 2) replace low-res picture with a native chart, same place and size
pic = sh[33]; x, y, w, h = pic.left, pic.top, pic.width, pic.height
pic._element.getparent().remove(pic._element)
cd = CategoryChartData(); cd.categories = ["Linear Regression (EUI)", "Linear Regression (GHG)", "MLP"]
cd.add_series("R² Score", (0.444, 0.475, 0.471))
ch = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, x, y, w, h, cd).chart
ch.has_legend = False
ch.has_title = True; ch.chart_title.text_frame.text = "Regression Model Performance"
tr = ch.chart_title.text_frame.paragraphs[0].runs[0]; tr.font.size = Pt(16); tr.font.bold = False; tr.font.name = "Calibri"
pl = ch.plots[0]; pl.gap_width = 70
pl.has_data_labels = True; dl = pl.data_labels; dl.number_format = "0.000"; dl.number_format_is_linked = False
dl.font.size = Pt(14); dl.font.name = "Calibri"; dl.position = XL_LABEL_POSITION.OUTSIDE_END
s = pl.series[0]; s.format.fill.solid(); s.format.fill.fore_color.rgb = RGBColor(0x1F, 0x77, 0xB4)
va = ch.value_axis; va.minimum_scale = 0; va.maximum_scale = 1.0; va.major_unit = 0.2
va.has_major_gridlines = True; va.major_gridlines.format.line.color.rgb = RGBColor(0xDD, 0xDD, 0xDD)
va.tick_labels.font.size = Pt(13); va.tick_labels.font.name = "Calibri"; va.tick_labels.number_format = "0.0"; va.tick_labels.number_format_is_linked = False
va.has_title = True; va.axis_title.text_frame.text = "R² Score"
at = va.axis_title.text_frame.paragraphs[0].runs[0]; at.font.size = Pt(13); at.font.bold = False; at.font.name = "Calibri"
ca = ch.category_axis; ca.tick_labels.font.size = Pt(13); ca.tick_labels.font.name = "Calibri"
prs.save(sys.argv[2]); print("ok")
