"""Optional, editable execution tables. Only synthetic content is used."""
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.append(str(SCRIPTS))
import official_word as word


class BidTables(unittest.TestCase):
    def test_native_tables_survive_round_trip(self):
        examples = {
            'script': (['时段', '画面与动作', '旁白与同期声', '屏幕文字'],
                       ['0–5秒', '打开画册。', '翻页声。\n画外音响起。', None]),
            'shots': (['镜号', '时长', '景别与运镜', '画面与动作', '声音'],
                      [1, '5秒', '特写，推近', '书页展开。', '翻页声']),
            'staff': (['岗位', '主要职责', '协作交接', '交付成果'],
                      ['摄影', '完成拍摄', '向剪辑移交素材', '镜头文件']),
        }
        fonts = ('TitleFace', 'BodyFace', 'HeaderFace', 'SubFace', 'FooterFace')
        doc = word.style_document(fonts)
        doc.add_paragraph('拍摄方案。')
        self.assertEqual(len(doc.tables), 0)
        for kind, (_, cells) in examples.items():
            doc.add_paragraph(kind, 'Caption')
            word.add_bid_table(doc, kind, iter([cells]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'tables.docx'
            doc.save(path)
            self.assertEqual(word.inspect(path, fonts), [])
            saved = word.Document(path)
        self.assertEqual(len(saved.tables), 3)
        for table, (labels, values) in zip(saved.tables, examples.values()):
            self.assertEqual([c.text for c in table.rows[0].cells], labels)
            self.assertEqual([c.text for c in table.rows[1].cells],
                             ['' if v is None else str(v) for v in values])
            self.assertFalse(table.autofit)
            self.assertEqual(table._tbl.xpath('./w:tr/w:trPr/w:tblHeader/@w:val'), ['1'])
            for i, row in enumerate(table.rows):
                self.assertEqual(row._tr.xpath('./w:trPr/w:cantSplit/@w:val'), ['1'])
                self.assertFalse(row._tr.xpath('./w:trPr/w:trHeight'))
                self.assertEqual(bool(row._tr.xpath('./w:trPr/w:tblHeader')), i == 0)
                for c in row.cells:
                    p = c.paragraphs[0]
                    self.assertEqual(p.paragraph_format.first_line_indent, 0)
                    self.assertEqual(p.paragraph_format.keep_with_next, i == 0)
                    self.assertEqual(p._p.xpath('./w:pPr/w:spacing/@w:lineRule'), ['auto'])
                    self.assertEqual(p.runs[0].font.size, word.Pt(16))
                    self.assertEqual(p._p.xpath('./w:r/w:rPr/w:rFonts/@w:eastAsia'),
                                     [fonts[2 if i == 0 else 1]])

    def test_current_section_and_prescribed_table(self):
        doc = word.style_document()
        original = doc.add_table(rows=1, cols=2)
        original.cell(0, 0).text = '指定格式'
        section = doc.add_section()
        section.left_margin = word.Mm(30)
        section.right_margin = word.Mm(24)
        section.gutter = word.Mm(4)
        before = original._tbl.xml
        table = word.add_bid_table(doc, 'staff', [('剪辑', '剪辑成片', '交付导演', '成片')])
        self.assertEqual(original._tbl.xml, before)
        expected = section.page_width - section.left_margin - section.right_margin - section.gutter
        self.assertEqual(sum(col.width for col in table.columns), expected)
        for row in table.rows:
            self.assertEqual([c.width for c in row.cells], [col.width for col in table.columns])
        self.assertEqual(word.Twips(int(table._tbl.xpath('./w:tblPr/w:tblW/@w:w')[0])), expected)

    def test_invalid_input_does_not_create_partial_table(self):
        doc = word.style_document()
        for kind, rows in [('unknown', []), ('staff', []), ('shots', ['abcde']),
                           ('script', [(1, 2, 3, 4), (1, 2)]), ('staff', [('', ' ', None, '')])]:
            with self.subTest(kind=kind, rows=rows), self.assertRaises(ValueError):
                word.add_bid_table(doc, kind, rows)
            self.assertFalse(doc.tables)


if __name__ == '__main__':
    unittest.main()
