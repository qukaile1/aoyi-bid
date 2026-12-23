"""Word-native nine-frame overviews use synthetic in-memory test colors only."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import sys
import unittest

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / 'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.insert(0, str(SCRIPTS))
import official_word as word


def picture(i, size=(90, 160), **kwargs):
    stream = BytesIO()
    Image.new('RGB', size, (50 + i * 10, 125, 180)).save(stream, 'PNG', **kwargs)
    return stream


def sheet_picture():
    # Nine synthetic solid colors in row-major order. No customer or sample imagery.
    stream = BytesIO()
    colors = [bytes((40 + 20 * i, 110, 180)) for i in range(9)]
    pixels = b''.join(b''.join(c * 90 for c in colors[i:i+3]) * 160 for i in (0, 3, 6))
    Image.frombytes('RGB', (270, 480), pixels).save(stream, 'PNG')
    return stream


def sequence(size=(90, 160)):
    return [(i // 2 + 1, i * 1.25, picture(i, size)) for i in range(9)]


class StoryboardGrid(unittest.TestCase):
    def test_nine_independent_pictures_and_editable_labels(self):
        for shape in ((90, 160), (160, 90)):
            with self.subTest(shape=shape):
                doc = word.style_document()
                doc.add_paragraph('分镜总览', 'Heading 1')
                frames = sequence(shape)
                frames[-1] = ('05B', 62.035, frames[-1][2])
                grid = word.add_storyboard_grid(doc, iter(frames))
                self.assertEqual(len(grid.rows), 3)
                self.assertEqual(len(grid.columns), 3)
                self.assertFalse(grid.autofit)
                self.assertEqual(sum(col.width for col in grid.columns),
                                 doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin)
                out = BytesIO()
                doc.save(out)
                saved = word.Document(out)
                self.assertEqual(len(saved.inline_shapes), 9)
                labels = []
                for i, row in enumerate(saved.tables[0].rows):
                    self.assertEqual(row._tr.xpath('./w:trPr/w:cantSplit/@w:val'), ['1'])
                    for cell in row.cells:
                        img, caption = cell.paragraphs
                        self.assertEqual(len(img._p.xpath('.//w:drawing')), 1)
                        self.assertTrue(img.paragraph_format.keep_with_next)
                        self.assertEqual(caption.paragraph_format.keep_with_next, i < 2)
                        self.assertEqual(caption.runs[0].font.size, word.Pt(16))
                        labels.append(caption.text)
                self.assertEqual(labels[:3], ['01 00:00', '01 00:01.25', '02 00:02.5'])
                self.assertEqual(labels[-1], '05B 01:02.035')
                for size in saved.inline_shapes:
                    self.assertAlmostEqual(size.width / size.height, shape[0] / shape[1], places=5)
                    self.assertLessEqual(size.width, word.Mm(49.1))
                    self.assertLessEqual(size.height, word.Mm(51.1))

    def test_sheet_uses_nine_views_of_one_intact_original(self):
        original = sheet_picture()
        labels = [(shot, seconds) for shot, seconds, _ in sequence()]
        doc = word.style_document()
        word.add_storyboard_sheet(doc, labels, original)
        out = BytesIO()
        doc.save(out)
        with ZipFile(out) as archive:
            files = [k for k in archive.namelist() if k.startswith('word/media/')]
            self.assertEqual(len(files), 1)
            self.assertEqual(archive.read(files[0]), original.getvalue())
        saved = word.Document(out)
        self.assertEqual(len(saved.inline_shapes), 9)
        for k, shape in enumerate(saved.inline_shapes):
            row, col = divmod(k, 3)
            crop = shape._inline.xpath('.//pic:blipFill/a:srcRect')
            self.assertEqual(len(crop), 1)
            expected = (col, row, 2 - col, 2 - row)
            for side, third in zip('ltrb', expected):
                self.assertEqual(int(crop[0].get(side)), round(third * 100000 / 3) + 150)
            self.assertAlmostEqual(shape.width / shape.height, 9 / 16, places=5)
        self.assertEqual(saved.tables[0].cell(0, 1).paragraphs[-1].text, '01 00:01.25')

    def test_sheet_input_validation(self):
        labels = [(i, i) for i in range(9)]
        doc = word.style_document()
        for seq, source in [(labels[:-1], picture(0)), (labels[::-1], picture(0)),
                            (labels, picture(0, (1, 1))), (labels, None)]:
            with self.assertRaises(ValueError):
                word.add_storyboard_sheet(doc, seq, source)
        self.assertFalse(doc.tables)

    def test_bad_frame_cannot_leave_partial_grid(self):
        valid = sequence()
        tests = [valid[:-1], valid * 2]
        for item in [None, (1,), ('', 20, picture(10)), ('01', -1, picture(10)),
                     (1, 8.75, picture(10)), (1, 8.75001, picture(10)),
                     (1, float('nan'), picture(10)), (1, float('inf'), picture(10)),
                     (1, 20, None), (1, 20, BytesIO(b'corrupt')),
                     (1, 20, valid[0][2]), (1, 20, picture(0, compress_level=0))]:
            tests.append(valid[:-1] + [item])
        doc = word.style_document()
        for i, invalid in enumerate(tests):
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    word.add_storyboard_grid(doc, invalid)
                self.assertFalse(doc.tables)
                self.assertFalse(doc.inline_shapes)


if __name__ == '__main__':
    unittest.main()
