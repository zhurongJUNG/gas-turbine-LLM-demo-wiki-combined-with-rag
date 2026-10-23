# -*- coding: utf-8 -*-
"""将 创新课题申报.md 转为 docx。
技术路线（ASCII 图）渲染为【可编辑的 Word 框线图】：用表格+单元格边框构成方框，
用 → / ↓ 文本箭头连线，黑白线框、无彩色图形，可在 Word 中直接编辑。
"""

import os
import re

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_MD = os.path.join(HERE, "创新课题申报.md")
OUT_DOCX = os.path.join(HERE, "创新课题申报.docx")


# ============================================================
# 单元格工具（边框 / 文本 / 对齐 / 列宽）
# ============================================================

def _borders(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    tb = tcPr.find(qn("w:tcBorders"))
    if tb is None:
        tb = OxmlElement("w:tcBorders")
        tcPr.append(tb)
    return tb


def set_cell_border(cell, sz=8, color="000000"):
    tb = _borders(cell)
    for edge in ("top", "left", "bottom", "right"):
        e = tb.find(qn("w:%s" % edge))
        if e is None:
            e = OxmlElement("w:%s" % edge)
            tb.append(e)
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:color"), color)


def no_border(cell):
    tb = _borders(cell)
    for edge in ("top", "left", "bottom", "right"):
        e = tb.find(qn("w:%s" % edge))
        if e is None:
            e = OxmlElement("w:%s" % edge)
            tb.append(e)
        e.set(qn("w:val"), "nil")


def set_valign(cell, val="center"):
    tcPr = cell._tc.get_or_add_tcPr()
    el = tcPr.find(qn("w:vAlign"))
    if el is None:
        el = OxmlElement("w:vAlign")
        tcPr.append(el)
    el.set(qn("w:val"), val)


def _run(p, text, bold, size, ea_font):
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    r.font.name = "Times New Roman"
    rPr = r._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), ea_font)
    return r


def fill_cell(cell, lines, align="left", valign="center"):
    """lines: list of (text, bold, size)。"""
    cell.text = ""
    for idx, ln in enumerate(lines):
        text, bold, size = ln
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(0)
        _run(p, text, bold, size, "黑体" if bold else "宋体")
    set_valign(cell, valign)


def set_fixed_layout(table, widths_cm):
    table.autofit = False
    table.allow_autofit = False
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    for row in table.rows:
        for i, w in enumerate(widths_cm):
            if i < len(row.cells):
                row.cells[i].width = Cm(w)


# ============================================================
# 步骤图（Word 可编辑框线图）
# ============================================================

def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.size = Pt(9)
    r.font.name = "Times New Roman"
    rPr = r._element.get_or_add_rPr()
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:eastAsia"), "黑体")
    rPr.insert(0, rFonts)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)


def add_causal_diagram(doc):
    """图1：三专题 → 总目标（框线图）。"""
    t = doc.add_table(rows=3, cols=3)
    set_fixed_layout(t, [6.6, 1.4, 9.0])
    boxes = [
        [("专题一  知识库自构建与智能检索", True, 10.5),
         ("规程条款结构化、可检索、可引用", False, 9)],
        [("专题二  定期工作智能化", True, 10.5),
         ("状态 / 预警 → 匹配规程 → 生成清单", False, 9)],
        [("专题三  耗差偏差分解与传递", True, 10.5),
         ("能耗偏差 → 子系统 / 因素贡献分解", False, 9)],
    ]
    for i, lines in enumerate(boxes):
        c = t.cell(i, 0)
        fill_cell(c, lines, align="center")
        set_cell_border(c)
        ac = t.cell(i, 1)
        fill_cell(ac, [("→", False, 16)], align="center")
        no_border(ac)
    goal = t.cell(0, 2).merge(t.cell(2, 2))
    fill_cell(goal,
              [("总  目  标", True, 12),
               ("燃机运维知识自动化、", False, 10),
               ("定期工作智能化、", False, 10),
               ("能效偏差可定位", False, 10)],
              align="center")
    set_cell_border(goal)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    add_caption(doc, "图 1  三专题与总目标的因果关系")


def add_layer_diagram(doc):
    """图2：技术总体路线（六层框线图）。"""
    layers = [
        ("数据层", "原始文档(docx/pptx/pdf/xlsx) · SCADA 实时数据(29 项) · 历史时序(含耗差值) · 预警 · 专家规则/因果图 · 多机组台账(F 级/H 级)"),
        ("知识层", "DocumentParser 解析 → WikiGenerator(LLM) 提取五类词条 → WikiManager 分层(raw/wiki) → ChunkStore 混合索引(BM25+Embedding+RRF)"),
        ("分析层", "能效分析  /  耗差偏差分解与传递(能耗偏差→燃机·余热锅炉·汽机效率→各因素)  /  对标"),
        ("智能层", "BaseAgent(LLM+工具) — Scheduler 意图路由 — 工具注册表    (WikiAgent / AnalysisAgent / RootCauseAgent / ChatAgent)"),
        ("编排层", "TriggerEngine(一键 / 定时 / 条件触发)   +   WorkflowEngine(DAG 工作流)"),
        ("应用层", "一键分析 · 智能问答 · 定期工作清单生成 · 预警响应 · 耗差归因 · 多机组看板"),
    ]
    n = len(layers)
    t = doc.add_table(rows=n + (n - 1), cols=2)
    set_fixed_layout(t, [2.4, 14.6])
    r = 0
    for i, (name, content) in enumerate(layers):
        nc = t.cell(r, 0)
        fill_cell(nc, [(name, True, 11)], align="center")
        set_cell_border(nc)
        cc = t.cell(r, 1)
        fill_cell(cc, [(content, False, 9.5)], align="left")
        set_cell_border(cc)
        r += 1
        if i < n - 1:
            ac = t.cell(r, 0).merge(t.cell(r, 1))
            fill_cell(ac, [("↓", False, 14)], align="center")
            no_border(ac)
            r += 1
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    add_caption(doc, "图 2  技术总体路线（自底向上）")


# ============================================================
# Markdown 解析
# ============================================================

def is_table_sep(s):
    s = s.strip()
    return s.startswith("|") and re.match(r"^\|[\s:|\-]+\|\s*$", s) is not None


def parse_md(text):
    lines = text.split("\n")
    elems = []
    i = 0
    N = len(lines)

    def special_start(s):
        s2 = s.strip()
        return (s2.startswith("#") or s2.startswith("|") or s2 == "---"
                or s2.startswith(">") or re.match(r"^\s*[-*]\s+", s)
                or re.match(r"^\s*\d+\.\s+", s) or s2.startswith("```"))

    while i < N:
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            code = []
            i += 1
            while i < N and not lines[i].strip().startswith("```"):
                code.append(lines[i]); i += 1
            i += 1
            elems.append(("code", "\n".join(code)))
            continue
        if s == "---":
            elems.append(("hr", None)); i += 1; continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            elems.append(("h%d" % len(m.group(1)), m.group(2).strip())); i += 1; continue
        if s.startswith("|") and i + 1 < N and is_table_sep(lines[i + 1]):
            tbl = []
            while i < N and lines[i].strip().startswith("|"):
                tbl.append(lines[i]); i += 1
            elems.append(("table", tbl)); continue
        if s.startswith(">"):
            q = []
            while i < N and lines[i].strip().startswith(">"):
                q.append(re.sub(r"^\s*>\s?", "", lines[i])); i += 1
            elems.append(("quote", "\n".join(q))); continue
        if re.match(r"^\s*[-*]\s+", line):
            items = []
            while i < N and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i])); i += 1
            elems.append(("ul", items)); continue
        if re.match(r"^\s*\d+\.\s+", line):
            items = []
            while i < N and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i])); i += 1
            elems.append(("ol", items)); continue
        if s == "":
            i += 1; continue
        para = []
        while i < N and lines[i].strip() != "" and not special_start(lines[i]):
            para.append(lines[i]); i += 1
        elems.append(("p", "\n".join(para)))
    return elems


# ============================================================
# docx 生成
# ============================================================

def set_cell_bg(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def add_runs(p, text, size=None, color=None):
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("`") and part.endswith("`"):
            r = p.add_run(part[1:-1]); r.font.name = "Consolas"
        else:
            r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color


def style_doc(doc):
    for sec in doc.sections:
        sec.top_margin = Cm(2.2); sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.0); sec.right_margin = Cm(2.0)
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(11)
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    for lvl, sz, col in [(1, 18, "1F3864"), (2, 15, "1F3864"), (3, 13, "2B579A"),
                         (4, 12, "2B579A")]:
        hs = doc.styles["Heading %d" % lvl]
        hs.font.name = "Times New Roman"
        hs.font.size = Pt(sz)
        hs.font.bold = True
        hs.font.color.rgb = RGBColor.from_string(col)
        hs._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")


def add_data_table(doc, rows):
    n_col = len(rows[0])
    t = doc.add_table(rows=len(rows), cols=n_col)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    for ri, row in enumerate(rows):
        for ci, cell_text in enumerate(row):
            cell = t.cell(ri, ci)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            add_runs(p, cell_text.strip(), size=9,
                     color=RGBColor(0xFF, 0xFF, 0xFF) if ri == 0 else None)
            if ri == 0:
                for r in p.runs:
                    r.bold = True
                set_cell_bg(cell, "2B579A")
            else:
                set_cell_bg(cell, "FFFFFF" if ri % 2 else "EAF1FB")
            for r in p.runs:
                r.font.size = Pt(9)


def build():
    with open(SRC_MD, "r", encoding="utf-8") as f:
        md = f.read()
    elems = parse_md(md)

    doc = Document()
    style_doc(doc)

    for kind, data in elems:
        if kind == "h1":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(data)
            r.bold = True; r.font.size = Pt(20)
            r.font.color.rgb = RGBColor.from_string("1F3864")
            r.font.name = "Times New Roman"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        elif kind == "h2":
            doc.add_heading(data, level=1)
        elif kind == "h3":
            doc.add_heading(data, level=2)
        elif kind == "h4":
            doc.add_heading(data, level=3)
        elif kind == "hr":
            pass
        elif kind == "p":
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Cm(0.74)
            add_runs(p, data)
        elif kind == "quote":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            add_runs(p, data)
            for r in p.runs:
                r.italic = True
                r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        elif kind == "ul":
            for it in data:
                p = doc.add_paragraph(style="List Bullet")
                add_runs(p, it)
        elif kind == "ol":
            for it in data:
                p = doc.add_paragraph(style="List Number")
                add_runs(p, it)
        elif kind == "table":
            rows = []
            for ln in data:
                ln = ln.strip()
                if is_table_sep(ln):
                    continue
                cells = [c.strip() for c in ln.strip("|").split("|")]
                rows.append(cells)
            if rows:
                add_data_table(doc, rows)
        elif kind == "code":
            txt = data
            if "专题一（知识可计算）" in txt or "专题一(知识可计算)" in txt:
                add_causal_diagram(doc)
            elif "数据层" in txt and "应用层" in txt:
                add_layer_diagram(doc)
            else:
                for ln in txt.split("\n"):
                    p = doc.add_paragraph()
                    r = p.add_run(ln)
                    r.font.name = "Consolas"
                    r.font.size = Pt(9)
                    p.paragraph_format.space_after = Pt(0)

    doc.save(OUT_DOCX)
    print("OK ->", OUT_DOCX)


if __name__ == "__main__":
    build()
