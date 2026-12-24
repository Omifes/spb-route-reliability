# -*- coding: utf-8 -*-
"""Сборка DOCX-отчёта из README.md в оформлении примера SplitWallet."""

import os
import re
from pathlib import Path

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"C:\Users\russo\spb-route-reliability")
README = ROOT / "README.md"
OUT = ROOT / "docs" / "КПО_отчёт_spb-route-reliability.docx"
ASSETS = ROOT / "docs" / "report-assets"

BLACK = RGBColor(0x00, 0x00, 0x00)
GRAY = RGBColor(0x55, 0x55, 0x55)

MERMAID_IMAGES = {
    "Контекстная диаграмма C4": "c4-context.png",
    "Диаграмма контейнеров C4": "c4-container.png",
    "ER-диаграмма: пользователи, маршруты и поездки": "er-diagram-users-trips.png",
    "ER-диаграмма: статистика и обновления": "er-diagram-stats-updates.png",
    "Схема масштабирования сервиса": "scaling.png",
}


# ----------------------------------------------------------------------------
# Низкоуровневые helpers
# ----------------------------------------------------------------------------

def force_rfonts(rpr, name="Times New Roman"):
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(attr)) is not None:
            del rfonts.attrib[qn(attr)]
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)


def force_style_font(style, name="Times New Roman", size=14, bold=False,
                     italic=False, color=BLACK):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = italic
    style.font.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    force_rfonts(rpr, name)
    color_el = rpr.find(qn("w:color"))
    if color_el is not None:
        for attr in ("w:themeColor", "w:themeShade", "w:themeTint"):
            if color_el.get(qn(attr)) is not None:
                del color_el.attrib[qn(attr)]


def set_run(run, size=14, bold=False, italic=False, name="Times New Roman",
            color=BLACK, superscript=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    if superscript:
        run.font.superscript = True
    rpr = run._element.get_or_add_rPr()
    force_rfonts(rpr, name)
    return run


def shade_paragraph(paragraph, fill):
    ppr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    ppr.append(shd)


def set_cell_margins(cell, top=50, bottom=50, left=90, right=90):
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for tag, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{tag}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tc_pr.append(mar)


def set_table_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def set_table_fixed_layout(table):
    tbl_pr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def cant_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    split = OxmlElement("w:cantSplit")
    split.set(qn("w:val"), "true")
    tr_pr.append(split)


def twips_from_cm(cm):
    return int(round(cm / 2.54 * 1440))


def apply_widths(table, widths_cm):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    total = twips_from_cm(sum(widths_cm))

    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(total))

    grid = tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for col in list(grid.findall(qn("w:gridCol"))):
            grid.remove(col)
        for width in widths_cm:
            col = OxmlElement("w:gridCol")
            col.set(qn("w:w"), str(twips_from_cm(width)))
            grid.append(col)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            if idx < len(widths_cm):
                cell.width = Cm(widths_cm[idx])


# ----------------------------------------------------------------------------
# Инлайн-разметка
# ----------------------------------------------------------------------------

TOKEN_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def strip_inline(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "")
    text = text.replace("`", "")
    return text.strip()


def soften_word(word):
    if len(word) < 12:
        return word
    if not re.fullmatch(r"[A-Za-z0-9_:./\-]+", word):
        return word
    if not ("_" in word or "/" in word or re.search(r"[a-z0-9][A-Z]", word)):
        return word
    word = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "\u200b", word)
    word = word.replace("_", "_\u200b").replace("/", "/\u200b")
    return word


def soften(text):
    return " ".join(soften_word(word) for word in text.split(" "))


def longest_segment(text):
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    parts = re.split(r"[\s/\-–—_]+", text)
    return max((len(part) for part in parts), default=1)


def add_inline(paragraph, text, size=14, bold=False, italic=False):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    for part in TOKEN_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) >= 4:
            run = paragraph.add_run(part[2:-2])
            set_run(run, size=size, bold=True, italic=italic)
        elif part.startswith("`") and part.endswith("`") and len(part) >= 2:
            run = paragraph.add_run(part[1:-1])
            set_run(run, size=max(size - 2, 8), bold=False, italic=italic,
                    name="Consolas")
        else:
            run = paragraph.add_run(part)
            set_run(run, size=size, bold=bold, italic=italic)
    return paragraph


# ----------------------------------------------------------------------------
# Блоки документа
# ----------------------------------------------------------------------------

class ReportBuilder:
    def __init__(self):
        self.doc = docx.Document()
        self.figure_no = 0
        self.first_h1_done = False
        self._setup()

    def _setup(self):
        section = self.doc.sections[0]
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.header_distance = Cm(1.0)
        section.footer_distance = Cm(1.0)
        section.different_first_page_header_footer = True

        styles = self.doc.styles
        normal = styles["Normal"]
        force_style_font(normal, "Times New Roman", 14, False, False)
        normal.paragraph_format.line_spacing = 1.5
        normal.paragraph_format.space_after = Pt(0)

        for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 13)):
            style = styles[name]
            force_style_font(style, "Times New Roman", size, True, False)
            pf = style.paragraph_format
            pf.space_before = Pt(10)
            pf.space_after = Pt(6)
            pf.line_spacing = 1.15
            pf.keep_with_next = True

        footer = section.footer
        footer.is_linked_to_previous = False
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._add_page_field(fp)
        first_footer = section.first_page_footer
        first_footer.is_linked_to_previous = False
        # оставляем первый колонтитул пустым

    @staticmethod
    def _add_page_field(paragraph):
        run = paragraph.add_run()
        begin = OxmlElement("w:fldChar")
        begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = "PAGE"
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        run._r.append(begin)
        run._r.append(instr)
        run._r.append(end)
        set_run(run, size=11)

    def add_paragraph_text(self, text, size=14, bold=False, italic=False,
                           align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_indent=True,
                           space_before=0, space_after=6, keep_with_next=False):
        p = self.doc.add_paragraph()
        p.alignment = align
        pf = p.paragraph_format
        pf.first_line_indent = Cm(1.25) if first_indent else Cm(0)
        pf.line_spacing = 1.5
        pf.space_before = Pt(space_before)
        pf.space_after = Pt(space_after)
        pf.keep_with_next = keep_with_next
        add_inline(p, text, size=size, bold=bold, italic=italic)
        return p

    def add_bullet(self, text):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(1.5)
        pf.first_line_indent = Cm(-0.5)
        pf.line_spacing = 1.5
        pf.space_after = Pt(3)
        run = p.add_run("•\u00A0")
        set_run(run, size=14)
        add_inline(p, text, size=14)
        return p

    def add_heading(self, text, level):
        style = f"Heading {level}"
        p = self.doc.add_paragraph(style=style)
        run = p.add_run(text)
        size = {1: 16, 2: 14, 3: 13}[level]
        set_run(run, size=size, bold=True)
        if level == 1:
            if self.first_h1_done:
                p.paragraph_format.page_break_before = True
            self.first_h1_done = True
        return p

    def add_code(self, lines):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.5)
        pf.right_indent = Cm(0.3)
        pf.first_line_indent = Cm(0)
        pf.line_spacing = 1.0
        pf.space_before = Pt(6)
        pf.space_after = Pt(8)
        pf.keep_together = True
        shade_paragraph(p, "F2F2F2")
        if not lines:
            lines = [""]
        run = p.add_run(lines[0])
        set_run(run, size=9, name="Consolas")
        for line in lines[1:]:
            run.add_break()
            run.add_text(line)
        return p

    def add_image(self, path, caption, width_cm=15.5):
        if not path.exists():
            raise FileNotFoundError(path)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.first_line_indent = Cm(0)
        p.add_run().add_picture(str(path), width=Cm(width_cm))

        self.figure_no += 1
        cap = self.doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before = Pt(0)
        cap.paragraph_format.space_after = Pt(10)
        cap.paragraph_format.first_line_indent = Cm(0)
        run = cap.add_run(f"Рисунок {self.figure_no}. {caption}")
        set_run(run, size=9, bold=True, italic=True)

    def add_table(self, headers, rows):
        ncols = len(headers)
        font_size = 9.0 if ncols >= 4 else 10.0
        clean_headers = [strip_inline(h) for h in headers]
        clean_rows = [[strip_inline(c) for c in row] for row in rows]

        weights = []
        min_widths = []
        coef = 0.19 if font_size >= 10 else 0.17
        for idx in range(ncols):
            cells = [clean_headers[idx]] + [row[idx] for row in clean_rows]
            longest = max(len(c) for c in cells) if cells else 8
            weights.append(max(8, min(50, longest)))
            segment = max((longest_segment(c) for c in cells), default=1)
            min_widths.append(min(5.8, max(0.95, 0.35 + segment * coef)))

        base = sum(min_widths)
        if base >= 16.0:
            widths = [w * 16.0 / base for w in min_widths]
        else:
            remaining = 16.0 - base
            total_weight = sum(weights)
            widths = [min_widths[i] + remaining * weights[i] / total_weight
                      for i in range(ncols)]

        table = self.doc.add_table(rows=1, cols=ncols)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table.allow_autofit = False
        set_table_borders(table)
        set_table_fixed_layout(table)

        header_row = table.rows[0]
        repeat_header(header_row)
        cant_split(header_row)
        for i, text in enumerate(clean_headers):
            cell = header_row.cells[i]
            cell.width = Cm(widths[i])
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.first_line_indent = Cm(0)
            run = p.add_run(soften(text))
            set_run(run, size=font_size, bold=True)

        for row in clean_rows:
            cells = table.add_row().cells
            cant_split(table.rows[-1])
            for i, text in enumerate(row):
                cell = cells[i]
                cell.width = Cm(widths[i])
                set_cell_margins(cell)
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.first_line_indent = Cm(0)
                run = p.add_run(soften(text))
                set_run(run, size=font_size)

        apply_widths(table, widths)

        spacer = self.doc.add_paragraph()
        spf = spacer.paragraph_format
        spf.space_before = Pt(0)
        spf.space_after = Pt(0)
        spf.line_spacing = Pt(6)
        spf.first_line_indent = Cm(0)

    # ------------------------------------------------------------------ титул
    def add_title_page(self):
        def centered(text, size=14, space_after=0, bold=False):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(space_after)
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.first_line_indent = Cm(0)
            run = p.add_run(text)
            set_run(run, size=size, bold=bold)
            return p

        def empty(count=1):
            for _ in range(count):
                p = self.doc.add_paragraph()
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.15

        centered("Санкт-Петербургский политехнический университет Петра Великого")
        centered("Институт компьютерных наук и кибербезопасности")
        centered("Высшая школа программной инженерии")

        empty(6)
        centered("Отчет по курсовой работе", size=22)
        centered("По курсу «Конструирование программного обеспечения»", size=18)
        empty(9)

        def tab_line(left, right, space_after=0):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(space_after)
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.tab_stops.add_tab_stop(Cm(16.4), WD_TAB_ALIGNMENT.RIGHT)
            run = p.add_run(left + "\t" + right)
            set_run(run, size=14)

        tab_line("Выполнили", "Крыжановский Никита Эдуардович,")
        tab_line("студенты гр. 5130904/40107", "Конев Дмитрий Васильевич", space_after=10)
        tab_line("Преподаватель", "Юркин В. А.")

        empty(7)
        centered("Санкт-Петербург")
        centered("2026 г.")

        self.doc.add_page_break()

        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(10)
        p.paragraph_format.first_line_indent = Cm(0)
        run = p.add_run("Содержание")
        set_run(run, size=14)

        toc = self.doc.add_paragraph()
        toc.paragraph_format.first_line_indent = Cm(0)
        run = toc.add_run()
        begin = OxmlElement("w:fldChar")
        begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = 'TOC \\o "1-1" \\h \\z \\u'
        sep = OxmlElement("w:fldChar")
        sep.set(qn("w:fldCharType"), "separate")
        text = OxmlElement("w:t")
        text.text = "Обновление оглавления..."
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        run._r.append(begin)
        run._r.append(instr)
        run._r.append(sep)
        run._r.append(text)
        run._r.append(end)
        set_run(run, size=12)

        self.doc.add_page_break()

    # ------------------------------------------------------------------ парсер
    def parse_markdown(self):
        lines = README.read_text(encoding="utf-8").splitlines()
        i = 0
        # пропускаем заголовок и метаданные до первого ##
        while i < len(lines):
            if lines[i].startswith("## "):
                break
            i += 1

        pending_caption = None
        paragraph_buffer = []

        def flush_paragraph():
            nonlocal paragraph_buffer
            text = " ".join(x.strip() for x in paragraph_buffer).strip()
            paragraph_buffer = []
            if text:
                p = self.add_paragraph_text(text)
                cleaned = strip_inline(text)
                if cleaned.endswith(":") or cleaned.startswith("Таблица "):
                    p.paragraph_format.keep_with_next = True

        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            if not stripped:
                flush_paragraph()
                i += 1
                continue

            if stripped.startswith("<!--") and stripped.endswith("-->"):
                flush_paragraph()
                m = re.search(r"caption:\s*(.*?)\s*-->", stripped)
                if m:
                    pending_caption = m.group(1)
                i += 1
                continue

            if stripped.startswith("#"):
                flush_paragraph()
                level = len(stripped) - len(stripped.lstrip("#"))
                text = stripped[level:].strip()
                self.add_heading(strip_inline(text), min(level - 1, 3))
                i += 1
                continue

            if stripped.startswith("```"):
                flush_paragraph()
                lang = stripped[3:].strip()
                i += 1
                code_lines = []
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    code_lines.append(lines[i].rstrip("\r"))
                    i += 1
                i += 1  # закрывающий fence
                if lang == "mermaid":
                    caption = pending_caption or "Диаграмма"
                    image_name = MERMAID_IMAGES.get(caption)
                    if image_name is None:
                        raise RuntimeError(f"Не найден рисунок для диаграммы: {caption}")
                    self.add_image(ASSETS / image_name, caption)
                    pending_caption = None
                else:
                    self.add_code(code_lines)
                continue

            if stripped.startswith("|"):
                flush_paragraph()
                table_lines = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    table_lines.append(lines[i].strip())
                    i += 1
                parsed = []
                for tline in table_lines:
                    cells = [c.strip() for c in tline.strip("|").split("|")]
                    parsed.append(cells)
                headers = parsed[0]
                body = []
                for row in parsed[1:]:
                    if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in row):
                        continue
                    body.append(row)
                if body:
                    self.add_table(headers, body)
                continue

            image_match = re.match(r"^!\[(.*?)\]\((.*?)\)$", stripped)
            if image_match:
                flush_paragraph()
                caption = image_match.group(1).strip()
                rel_path = image_match.group(2).strip()
                self.add_image(ROOT / rel_path, caption)
                i += 1
                continue

            if stripped.startswith("- "):
                flush_paragraph()
                self.add_bullet(stripped[2:].strip())
                i += 1
                continue

            # обычный абзац (может занимать несколько строк)
            paragraph_buffer.append(line)
            i += 1

        flush_paragraph()

    def build(self):
        self.add_title_page()
        self.parse_markdown()
        self.doc.core_properties.title = "Отчет по курсовой работе — SPB Transit"
        self.doc.core_properties.author = "Крыжановский Н.Э., Конев Д.В."
        self.doc.core_properties.subject = "Веб-сервис оценки надёжности маршрутов общественного транспорта Санкт-Петербурга"
        self.doc.save(OUT)
        print("saved", OUT, "figures:", self.figure_no, "tables:", len(self.doc.tables))


if __name__ == "__main__":
    builder = ReportBuilder()
    builder.build()
