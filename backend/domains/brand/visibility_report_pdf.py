"""Print the UC07 report blocks as an A4 PDF with Folia's fonts. No figures are decided here."""
import unicodedata

from ...paths import ROOT

FONTS = ROOT / "backend" / "assets" / "fonts"
INK, MUTED, LINE = (46, 38, 33), (115, 103, 94), (222, 212, 202)
ACCENT, PALE, AMBER, AMBER_PALE = (168, 72, 50), (250, 246, 240), (140, 96, 20), (247, 236, 206)
MARGIN, WIDTH = 20, 170


def render(blocks):
    from fpdf import FPDF
    from fpdf.enums import TableBordersLayout
    from fpdf.fonts import FontFace

    class Page(FPDF):
        def footer(self):
            self.set_y(-14)
            self.set_font("Text", size=8)
            self.set_text_color(*MUTED)
            self.cell(WIDTH / 2, 5, "Folia. Kết quả đo mô phỏng, không phải số đo trên dịch vụ AI thật.")
            self.cell(WIDTH / 2, 5, f"Trang {self.page_no()}/{{nb}}", align="R")

    pdf = Page(format="A4")
    pdf.add_font("Text", "", FONTS / "BeVietnamPro-Regular.ttf")
    pdf.add_font("Text", "B", FONTS / "BeVietnamPro-SemiBold.ttf")
    pdf.add_font("Title", "B", FONTS / "Newsreader-SemiBold.ttf")
    pdf.set_margins(MARGIN, 18)
    pdf.set_auto_page_break(True, 20)
    pdf.c_margin = 0
    pdf.add_page()
    pdf.set_draw_color(*LINE)

    def write(text, size=10, color=INK, style="", font="Text", height=5.4, left=0, **options):
        pdf.set_font(font, style, size)
        pdf.set_text_color(*color)
        pdf.set_x(MARGIN + left)
        # Precomposed letters only: the fonts carry no combining marks.
        pdf.multi_cell(WIDTH - left, height, unicodedata.normalize("NFC", text), align="L", new_x="LMARGIN", new_y="NEXT", **options)

    def room(height):
        if pdf.will_page_break(height):
            pdf.add_page()

    def table(head, rows):
        pdf.set_font("Text", size=9)
        pdf.set_text_color(*INK)
        # Rows take the current fill, which an earlier block may have left in the accent colour.
        pdf.set_fill_color(255)
        first = 60 if len(head) > 4 else 92
        widths = (first, *[(WIDTH - first) / (len(head) - 1)] * (len(head) - 1))
        with pdf.table(col_widths=widths, width=WIDTH, line_height=5, padding=(1.6, 2), text_align=("LEFT", *["RIGHT"] * (len(head) - 1)),
                       borders_layout=TableBordersLayout.HORIZONTAL_LINES,
                       headings_style=FontFace(emphasis="BOLD", color=MUTED, fill_color=PALE)) as grid:
            for cells in (head, *rows):
                row = grid.row()
                for cell in cells:
                    row.cell(unicodedata.normalize("NFC", cell))
        pdf.ln(2)

    for kind, *content in blocks:
        if kind == "title":
            write(content[0], 20, font="Title", style="B", height=8.6)
        elif kind == "meta":
            pdf.ln(1.5)
            write(content[0], 9, MUTED)
            pdf.ln(2)
            pdf.set_fill_color(*ACCENT)
            pdf.rect(MARGIN, pdf.get_y(), 18, 0.8, style="F")
            pdf.ln(2)
        elif kind == "warning":
            pdf.ln(2)
            pdf.set_fill_color(*AMBER_PALE)
            write(content[0], 9, AMBER, fill=True, padding=2.5)
        elif kind == "heading":
            # A heading never ends a page on its own.
            room(34)
            pdf.ln(5)
            write(content[0], 12, ACCENT, "B", height=6)
            pdf.ln(1.2)
        elif kind == "lead":
            write(content[0], 11, height=6.2)
        elif kind == "text":
            write(content[0])
        elif kind == "note":
            write(content[0], 8.5, MUTED, height=4.8)
        elif kind == "list":
            for item in content[0]:
                pdf.set_font("Text", size=10)
                lines = pdf.multi_cell(WIDTH - 5, 5.4, unicodedata.normalize("NFC", item), dry_run=True, output="LINES")
                room(5.4 * len(lines))
                pdf.set_fill_color(*ACCENT)
                pdf.ellipse(MARGIN + 1, pdf.get_y() + 2.1, 1.2, 1.2, style="F")
                write(item, left=5)
                pdf.ln(0.8)
        elif kind == "item":
            title, body, notes = content
            room(26)
            write(title, 10, style="B")
            write(body)
            for note in notes:
                write(note, 8.5, MUTED, height=4.8, left=4)
            pdf.ln(2.6)
        elif kind == "table":
            table(*content)
    return bytes(pdf.output())
