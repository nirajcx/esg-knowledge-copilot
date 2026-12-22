from pypdf import PdfWriter

from backend.app.services.document_processing.pdf_parser import parse_pdf


def test_blank_pages_keep_their_original_numbers(tmp_path):
    path = tmp_path / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_blank_page(width=200, height=200)
    writer.write(path)

    pages = parse_pdf(path)

    assert [page.page_number for page in pages] == [1, 2]
    assert all(page.source_file == "sample.pdf" for page in pages)
    assert all(page.text == "" and page.warning for page in pages)
