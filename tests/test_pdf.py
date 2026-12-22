import unittest
from pathlib import Path
import tempfile

import pymupdf

from backend.pdf_reader import parse_pdf


class PdfTests(unittest.TestCase):
    def parse(self, write, mode="academic"):
        with tempfile.TemporaryDirectory() as directory, pymupdf.open() as pdf:
            path = Path(directory) / "paper.pdf"
            write(pdf)
            pdf.save(path)
            return parse_pdf(path, mode)

    def test_off_center_columns_keep_full_width_heading(self):
        from backend.pdf_reader import Paragraph, reading_order
        blocks = [Paragraph(1, i, box, []) for i, box in enumerate([
            (50, 20, 545, 36), (50, 60, 215, 86), (242, 60, 540, 90),
            (50, 110, 212, 138), (242, 115, 544, 138),
        ])]
        ordered, paired = reading_order(blocks, 600)
        self.assertTrue(paired)
        self.assertEqual([b.number for b in ordered], [0, 1, 3, 2, 4])
        # A centered heading and a few indents are not a pair of columns.
        self.assertFalse(reading_order(blocks[:3], 600)[1])

    def test_two_columns_and_reference_rules(self):
        def write(pdf):
            page = pdf.new_page()
            for x, y, text in [
                (320, 95, "Right column starts here."),
                (70, 95, "Left column starts here [12]."),
                (320, 165, "Value x = 2.5 [0, 1]."),
                (70, 165, "Left body (Smith et al., 2021)."),
                (320, 625, "References"),
                (320, 650, "Reference entry."),
            ]:
                page.insert_text((x, y), text)
        result = self.parse(write)
        self.assertEqual([item["speech_text"] for item in result["chunks"]],
                         ["Left column starts here.", "Left body.", "Right column starts here.",
                          "Value x = 2.5 [0, 1]."])
        self.assertIn("[12]", result["chunks"][0]["original_text"])
        self.assertEqual(result["chunks"][2]["source_spans"][0]["page"], 1)

    def test_running_header_and_cross_page_continuation(self):
        def write(pdf):
            for i in range(2):
                page = pdf.new_page()
                page.insert_text((72, 25), "Journal name")
                page.insert_text((72, 775 if i == 0 else 75),
                                 "The condition holds for" if i == 0 else "every real value.")
        result = self.parse(write)
        self.assertEqual(len(result["chunks"]), 1)
        item = result["chunks"][0]
        self.assertEqual(item["speech_text"], "The condition holds for every real value.")
        self.assertEqual([s["page"] for s in item["source_spans"]], [1, 2])
        self.assertIn("Journal name", self.parse(write, "original")["chunks"][0]["speech_text"])

    def test_academic_skips_arxiv_side_stamps_but_keeps_body_text(self):
        stamp = "arXiv:2412.19437v2 [cs.CL] 18 Feb 2025"
        old_stamp = "arXiv:hep-th/9901001v1"
        citation = "The method is described in arXiv:2412.19437v2."

        def write(pdf):
            page = pdf.new_page()
            page.insert_text((25, 390), stamp, rotate=90)
            page.insert_text((page.rect.width - 25, 190), old_stamp, rotate=270)
            page.insert_text((27, 680), "An explanatory sidebar.", rotate=90)
            page.insert_text((72, 260), citation)
            page.insert_text((72, 320), stamp)

        academic = self.parse(write)["chunks"]
        self.assertEqual([item["speech_text"] for item in academic],
                         [citation, stamp, "An explanatory sidebar."])
        self.assertGreater(academic[1]["source_spans"][0]["bbox"][0], 50)
        original = [item["speech_text"] for item in self.parse(write, "original")["chunks"]]
        self.assertEqual(original.count(stamp), 2)
        self.assertIn(old_stamp, original)

    def test_scan_is_readable_as_pdf_with_diagnostic(self):
        def write(pdf):
            with pymupdf.open() as original:
                source = original.new_page()
                source.insert_text((72, 90), "This English sentence is present only as pixels.")
                raster = source.get_pixmap()
            scanned = pdf.new_page()
            scanned.insert_image(scanned.rect, pixmap=raster)
        result = self.parse(write)
        self.assertEqual(result["chunks"], [])
        self.assertIn("Page 1", result["warnings"][0])

    def test_cleaned_line_breaks_retain_source_mapping(self):
        def write(pdf):
            page = pdf.new_page()
            page.insert_text((72, 95), "This is a compli-\ncated example with x = 12.5.")
        result = self.parse(write)
        item = result["chunks"][0]
        self.assertIn("complicated", item["speech_text"])
        self.assertIn("12.5", item["speech_text"])
        self.assertIn("compli-\ncated", item["original_text"])
        self.assertEqual(len(item["source_spans"]), 2)
        for span in item["source_spans"]:
            self.assertTrue(item["original_text"][span["start"]:span["end"]])

    def test_paper_front_matter_merges_title_and_keeps_body_superscript(self):
        def write(pdf):
            page = pdf.new_page()
            for y, text in [(85, "Listening to Long Academic Papers"), (106, "with Accurate Playback")]:
                width = pymupdf.get_text_length(text, fontname="hebo", fontsize=16)
                page.insert_text(((page.rect.width - width) / 2, y), text, fontname="hebo", fontsize=16)
            page.insert_text((220, 151), "Jane Roe", fontsize=12)
            x = 220 + pymupdf.get_text_length("Jane Roe", fontsize=12)
            page.insert_text((x, 147), "1", fontsize=8)
            page.insert_text((172, 170), "2", fontsize=8)
            page.insert_text((177, 170), "University of Example", fontsize=12)
            page.insert_text((252, 215), "Abstract", fontname="hebo", fontsize=12)
            page.insert_text((72, 250), "The body contains the expression x")
            x = 72 + pymupdf.get_text_length("The body contains the expression x")
            page.insert_text((x, 246), "2", fontsize=7)
        result = self.parse(write)["chunks"]
        self.assertEqual(result[0]["speech_text"], "Listening to Long Academic Papers with Accurate Playback")
        self.assertEqual(len(result[0]["source_spans"]), 2)
        self.assertEqual(result[1]["speech_text"], "Jane Roe")
        self.assertIn("1", result[1]["original_text"])
        self.assertEqual(result[2]["speech_text"], "University of Example")
        self.assertIn("x2", result[-1]["speech_text"])
        self.assertIn("Jane Roe1", [item["speech_text"] for item in self.parse(write, "original")["chunks"]])

    def test_section_index_uses_playable_chunk_positions(self):
        def write(pdf):
            first = pdf.new_page()
            first.insert_text((75, 110), "1 Introduction", fontname="hebo")
            first.insert_text((75, 145), "A body paragraph introduces the study.")
            first.insert_text((75, 175), "Figure 1. The results overview.", fontname="hebo")
            first.insert_text((75, 220), "1.1 Research questions", fontname="hebo")
            second = pdf.new_page()
            second.insert_text((75, 110), "Study design")
            second.insert_text((75, 145), "A separate paragraph describes the study design.")
            pdf.set_toc([[1, "Study design", 2]])
        result = self.parse(write)
        sections = result["sections"]
        self.assertEqual([(item["title"], item["level"], item["page"]) for item in sections],
                         [("1 Introduction", 1, 1), ("1.1 Research questions", 2, 1), ("Study design", 1, 2)])
        self.assertEqual([result["chunks"][item["index"]]["speech_text"] for item in sections],
                         ["1 Introduction", "1.1 Research questions", "Study design"])

    def test_chinese_pdf_joins_wrapped_text_and_preserves_mixed_content(self):
        def write(pdf):
            page = pdf.new_page()
            page.insert_text((72, 106), "中文段落跨行\n时应连续朗读。保留 PDF 和 12.5%，\n并保留标点！", fontname="china-s", fontsize=12)
        result = self.parse(write)
        speech = " ".join(chunk["speech_text"] for chunk in result["chunks"])
        self.assertIn("中文段落跨行时应连续朗读。", speech)
        self.assertIn("PDF", speech)
        self.assertIn("12.5%", speech)
        self.assertIn("，并保留标点！", speech)
        self.assertFalse(any("little or no extractable" in note for note in result["warnings"]))
