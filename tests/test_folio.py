"""Synthetic DOCX/PDF cases for running text and fields, no project material."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / 'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.append(str(SCRIPTS))
import official_word as word
import check_layout as layout


class Folios(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'sample.docx'

    def inspect(self, doc, header=None):
        doc.save(self.path)
        return word.inspect(self.path, header=header)

    def test_unbranded_default_and_real_parts(self):
        for title in (None, '示例技术文件'):
            doc = word.style_document(header=title)
            doc.add_paragraph('第一节说明。')
            doc.add_section()
            doc.add_paragraph('第二节说明。')
            self.assertEqual(self.inspect(doc, title), [])
            with ZipFile(self.path) as z:
                headers = [n for n in z.namelist() if n.startswith('word/header')]
                footers = [n for n in z.namelist() if n.startswith('word/footer')]
                self.assertEqual(len(headers), 2 if title else 0)
                self.assertEqual(len(footers), 2)
                self.assertTrue(all(b' PAGE ' in z.read(f) for f in footers))
                self.assertNotIn(b' PAGE ', z.read('word/document.xml'))
                if title:
                    self.assertNotIn(title.encode(), z.read('word/document.xml'))
                    self.assertTrue(all(title.encode() in z.read(f) for f in headers))
                    self.assertTrue(word.inspect(self.path))

    def test_missing_even_footer_after_section_break(self):
        doc = word.style_document()
        doc.add_paragraph('首节。')
        doc.add_section().even_page_footer.is_linked_to_previous = False
        self.assertIn('节2 偶数页', ''.join(self.inspect(doc)))

    def test_field_not_reference(self):
        doc = word.style_document()
        para = doc.add_paragraph('详见附表所在页。')
        node = word.OxmlElement('w:fldSimple')
        node.set(word.qn('w:instr'), ' PAGEREF item1 ')
        para._p.append(node)
        self.assertEqual(self.inspect(doc), [])
        node.set(word.qn('w:instr'), ' PAGE ')
        self.assertIn('误放页码域', ''.join(self.inspect(doc)))

    def test_running_styles_and_manual_folios(self):
        doc = word.style_document()
        doc.add_paragraph('正文。')
        doc.add_paragraph('某标段', 'Header')
        doc.add_paragraph('— 2 —')
        doc.add_paragraph('第3页，共4页')
        errors = ''.join(self.inspect(doc))
        self.assertIn('误用页眉', errors)
        self.assertEqual(errors.count('手写页码'), 2)

    def test_page_edges(self):
        for mark in ('hard', 'rendered', 'before'):
            doc = word.style_document()
            doc.add_paragraph('项目短题')
            doc.add_paragraph('具体内容。')
            if mark == 'hard':
                doc.add_page_break()
            p = doc.add_paragraph()
            if mark == 'rendered':
                p.add_run()._r.append(word.OxmlElement('w:lastRenderedPageBreak'))
            if mark == 'before':
                p.paragraph_format.page_break_before = True
            p.add_run('项目短题')
            doc.add_paragraph('下一页的内容。')
            self.assertIn('疑似重复页眉', ''.join(self.inspect(doc)), mark)

    def test_repeated_table_heads_and_references(self):
        doc = word.style_document()
        for n in range(3):
            if n: doc.add_page_break()
            doc.add_paragraph('交付说明', 'Heading 2')
            doc.add_paragraph('核对材料见第2页。')
            doc.add_table(rows=1, cols=1).cell(0, 0).text = '项目名称'
        self.assertEqual(self.inspect(doc), [])

    def test_pdf(self):
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen.canvas import Canvas
        path = self.path.with_suffix('.pdf')
        for top in (780, 690):
            pdf = Canvas(str(path), pagesize=A4)
            for n, x in ((1, 485), (2, 94)):
                pdf.setFont('Helvetica', 14)
                pdf.drawString(79, top, 'Demo')
                pdf.drawString(x, 75, f'— {n} —')
                pdf.setFont('Helvetica', 16)
                pdf.drawString(95, 520, 'Sample paragraph.')
                pdf.showPage()
            pdf.save()
            with contextlib.redirect_stdout(io.StringIO()):
                issues = layout.audit(path, header='Demo')
            if top == 780:
                self.assertEqual(issues, [])
            else:
                self.assertIn('版心首行', ''.join(issues))


if __name__ == '__main__':
    unittest.main()
