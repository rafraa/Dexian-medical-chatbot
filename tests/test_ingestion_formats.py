from pathlib import Path

from src.ingestion.parser import extract_document_metadata, extract_document_pages


def test_extract_document_pages_handles_txt(tmp_path: Path) -> None:
    file_path = tmp_path / "sample.txt"
    file_path.write_text("Alpha beta\nGamma delta\n", encoding="utf-8")

    pages = extract_document_pages(file_path)

    assert len(pages) == 1
    assert pages[0]["page"] == 1
    assert "Alpha beta" in pages[0]["text"]
    assert "Gamma delta" in pages[0]["text"]


def test_extract_document_pages_handles_nxml(tmp_path: Path) -> None:
    file_path = tmp_path / "sample.nxml"
    file_path.write_text(
        """
        <book-part-wrapper xmlns:xlink="http://www.w3.org/1999/xlink">
          <body>
            <sec>
              <title>Title</title>
              <p>Alpha beta</p>
            </sec>
          </body>
        </book-part-wrapper>
        """,
        encoding="utf-8",
    )

    pages = extract_document_pages(file_path)

    assert len(pages) == 1
    assert pages[0]["page"] == 1
    assert "Alpha beta" in pages[0]["text"]


def test_extract_nxml_metadata_for_book_chapter(tmp_path: Path) -> None:
    file_path = tmp_path / "chapter.nxml"
    file_path.write_text(
        """
        <book-part-wrapper xmlns:xlink="http://www.w3.org/1999/xlink">
          <book-meta>
            <book-title>Clinical Reference</book-title>
            <publisher><publisher-name>Example Publisher</publisher-name></publisher>
            <pub-date><year>2024</year></pub-date>
            <permissions>
              <license license-type="open-access" xlink:href="https://example.test/license">
                <license-p>Example license</license-p>
              </license>
            </permissions>
          </book-meta>
          <book-part-meta>
            <title-group><title>Specific Chapter</title></title-group>
            <book-id book-id-type="doi">10.1234/example.chapter</book-id>
          </book-part-meta>
          <body><p>Chapter content.</p></body>
        </book-part-wrapper>
        """,
        encoding="utf-8",
    )

    metadata = extract_document_metadata(file_path)
    pages = extract_document_pages(file_path)

    assert metadata == {
        "title": "Specific Chapter",
        "document_type": "book chapter",
        "source_type": "reference_chapter",
        "guideline_status": "not_verified",
        "book_title": "Clinical Reference",
        "publisher": "Example Publisher",
        "publication_year": "2024",
        "doi": "10.1234/example.chapter",
        "license": "open-access",
        "license_url": "https://example.test/license",
    }
    assert pages[0]["title"] == "Specific Chapter"
    assert pages[0]["publisher"] == "Example Publisher"


def test_extract_nxml_metadata_for_article(tmp_path: Path) -> None:
    file_path = tmp_path / "article.nxml"
    file_path.write_text(
        """
        <article article-type="research-article">
          <front>
            <journal-meta>
              <journal-title>Example Journal</journal-title>
              <publisher><publisher-name>Example Publisher</publisher-name></publisher>
            </journal-meta>
            <article-meta>
              <title-group><article-title>Article Title</article-title></title-group>
              <pub-date><year>2025</year></pub-date>
              <article-id pub-id-type="doi">10.5678/example.article</article-id>
            </article-meta>
          </front>
          <body><p>Article content.</p></body>
        </article>
        """,
        encoding="utf-8",
    )

    metadata = extract_document_metadata(file_path)

    assert metadata["title"] == "Article Title"
    assert metadata["document_type"] == "journal article"
    assert metadata["article_type"] == "research-article"
    assert metadata["journal"] == "Example Journal"
    assert metadata["publisher"] == "Example Publisher"
    assert metadata["publication_year"] == "2025"
    assert metadata["doi"] == "10.5678/example.article"


def test_nxml_inline_markup_keeps_sentence_order(tmp_path: Path) -> None:
    file_path = tmp_path / "order.nxml"
    file_path.write_text(
        "<article><body>"
        "<p>Give <italic>aspirin</italic> 75 mg daily.</p>"
        "<p>Second para with a citation<xref ref-type=\"bibr\">1</xref> inside.</p>"
        "</body></article>",
        encoding="utf-8",
    )

    text = extract_document_pages(file_path)[0]["text"]

    assert "Give aspirin 75 mg daily." in text
    assert text.index("Give aspirin 75 mg daily.") < text.index("Second para")
    assert "Second para with a citation1 inside." in text


def test_nxml_reference_list_is_excluded(tmp_path: Path) -> None:
    file_path = tmp_path / "refs.nxml"
    file_path.write_text(
        "<article><body><p>Body text.</p></body>"
        "<back><ack><p>Thanks to staff.</p></ack>"
        "<ref-list><ref><mixed-citation>Smith J. Old trial. 1999.</mixed-citation></ref>"
        "</ref-list></back></article>",
        encoding="utf-8",
    )

    text = extract_document_pages(file_path)[0]["text"]

    assert "Body text." in text
    assert "Thanks to staff." in text
    assert "Old trial" not in text


def test_nxml_is_parsed_once_per_extraction(tmp_path: Path, monkeypatch) -> None:
    import src.ingestion.parser as parser

    file_path = tmp_path / "once.nxml"
    file_path.write_text("<article><body><p>Text.</p></body></article>", encoding="utf-8")
    calls = []
    real_parse = parser.ET.parse
    monkeypatch.setattr(
        parser.ET, "parse", lambda *args, **kwargs: calls.append(1) or real_parse(*args, **kwargs)
    )

    extract_document_pages(file_path)

    assert len(calls) == 1


def test_pdf_is_opened_once_per_extraction(tmp_path: Path, monkeypatch) -> None:
    import src.ingestion.parser as parser

    class FakePage:
        def extract_text(self):
            return "Page text."

    class FakeReader:
        opened = 0

        def __init__(self, _path):
            FakeReader.opened += 1
            self.pages = [FakePage(), FakePage()]
            self.metadata = None

    monkeypatch.setattr(parser, "PdfReader", FakeReader)
    file_path = tmp_path / "doc.pdf"
    file_path.write_bytes(b"%PDF-fake")

    pages = extract_document_pages(file_path)

    assert FakeReader.opened == 1
    assert [page["page"] for page in pages] == [1, 2]
    assert pages[0]["title"] == "doc"


def test_xml_with_only_a_reference_list_produces_no_excerpt(tmp_path: Path) -> None:
    file_path = tmp_path / "refs-only.nxml"
    file_path.write_text(
        "<article><front><article-meta><article-title>Some title</article-title>"
        "</article-meta></front><body/><back><ref-list><ref>Smith 1999.</ref></ref-list>"
        "</back></article>",
        encoding="utf-8",
    )

    assert extract_document_pages(file_path) == []


def test_abstract_only_article_is_still_indexed(tmp_path: Path) -> None:
    file_path = tmp_path / "abstract.nxml"
    file_path.write_text(
        "<article><front><article-meta><abstract><p>Useful findings.</p></abstract>"
        "</article-meta></front></article>",
        encoding="utf-8",
    )

    assert "Useful findings." in extract_document_pages(file_path)[0]["text"]
