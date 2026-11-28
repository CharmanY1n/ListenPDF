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
