from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from pypdf import PdfReader

_XML_SUFFIXES = frozenset({".nxml", ".xml"})


def _clean_text(text: str) -> str:
	"""Normalize repeated whitespace in extracted document content."""
	return " ".join(text.replace("\xa0", " ").replace("\u200b", " ").split())


# JATS elements that sit inside a sentence; everything else is treated as a block boundary.
_INLINE_XML_TAGS = frozenset(
	{
		"abbrev",
		"bold",
		"email",
		"ext-link",
		"inline-formula",
		"italic",
		"monospace",
		"named-content",
		"sc",
		"styled-content",
		"sub",
		"sup",
		"underline",
		"uri",
		"xref",
	}
)
# Bibliography lists add citation noise to retrieval without clinical content.
_SKIPPED_XML_TAGS = frozenset({"ref-list"})
# Elements holding a document's substantive text, as opposed to metadata or references.
_CONTENT_XML_TAGS = frozenset({"body", "abstract"})
_BLOCK_BREAK = "\x00"


def _xml_text(root: ET.Element) -> str:
	"""Extract readable text in document order, keeping inline markup within its sentence."""
	pieces: list[str] = []

	def walk(element: ET.Element) -> None:
		is_block = _xml_local_name(element.tag) not in _INLINE_XML_TAGS
		if is_block:
			pieces.append(_BLOCK_BREAK)
		if element.text:
			pieces.append(element.text)
		for child in element:
			if _xml_local_name(child.tag) not in _SKIPPED_XML_TAGS:
				walk(child)
			if child.tail:
				pieces.append(child.tail)
		if is_block:
			pieces.append(_BLOCK_BREAK)

	walk(root)
	blocks = (_clean_text(block) for block in "".join(pieces).split(_BLOCK_BREAK))
	return "\n\n".join(block for block in blocks if block)


def _has_content_text(root: ET.Element) -> bool:
	"""Whether a JATS document has body or abstract text, not just front/back matter.

	Generic XML without these elements is treated as all content.
	"""
	content_nodes = [
		node for node in root.iter() if _xml_local_name(node.tag) in _CONTENT_XML_TAGS
	]
	return not content_nodes or any(_xml_text(node) for node in content_nodes)


def _parse_xml(path: Path) -> ET.Element | None:
	try:
		return ET.parse(str(path)).getroot()
	except ET.ParseError:
		return None


def _xml_local_name(tag: str) -> str:
	return tag.rsplit("}", maxsplit=1)[-1]


def _element_text(element: ET.Element) -> str:
	return _clean_text(" ".join(element.itertext()))


def _first_element_text(
	root: ET.Element,
	*names: str,
	parent_name: str | None = None,
) -> str:
	for parent in root.iter():
		if parent_name is not None and _xml_local_name(parent.tag) != parent_name:
			continue
		for node in parent.iter():
			if _xml_local_name(node.tag) in names:
				text = _element_text(node)
				if text:
					return text
	return ""


def extract_document_metadata(file_path: str | Path) -> dict[str, str]:
	"""Extract identifiers and descriptive metadata available in the source file."""
	path = Path(file_path)
	suffix = path.suffix.lower()
	if suffix in _XML_SUFFIXES:
		return _xml_metadata(path, _parse_xml(path))
	if suffix == ".pdf":
		return _pdf_metadata(path, PdfReader(str(path)))
	return _basic_metadata(path)


def _basic_metadata(path: Path) -> dict[str, str]:
	return {
		"title": path.stem,
		"document_type": path.suffix.lower().lstrip(".").upper() or "document",
	}


def _pdf_metadata(path: Path, reader: PdfReader) -> dict[str, str]:
	metadata = _basic_metadata(path)
	pdf_metadata = reader.metadata
	if pdf_metadata and pdf_metadata.title:
		metadata["title"] = _clean_text(pdf_metadata.title)
	if pdf_metadata and pdf_metadata.author:
		metadata["author"] = _clean_text(pdf_metadata.author)
	metadata["source_type"] = "document"
	metadata["guideline_status"] = "not_verified"
	return metadata


def _xml_metadata(path: Path, root: ET.Element | None) -> dict[str, str]:
	if root is None:
		return {"title": path.stem, "document_type": path.suffix.lstrip(".").upper()}

	root_name = _xml_local_name(root.tag)
	if root_name == "book-part-wrapper":
		title = _first_element_text(root, "title", parent_name="book-part-meta")
		document_type = "book chapter"
		book_title = _first_element_text(root, "book-title", parent_name="book-meta")
	else:
		title = _first_element_text(root, "article-title", parent_name="article-meta")
		document_type = "journal article" if root_name == "article" else "XML document"

	metadata: dict[str, str] = {
		"title": title or path.stem,
		"document_type": document_type,
		"source_type": (
			"reference_chapter"
			if document_type == "book chapter"
			else "research_article"
			if document_type == "journal article"
			else "unknown"
		),
		"guideline_status": "not_verified",
	}
	publisher = _first_element_text(root, "publisher-name")
	if publisher:
		metadata["publisher"] = publisher
		if publisher.casefold() == "statpearls publishing":
			metadata["jurisdiction"] = "UNSPECIFIED"

	if root_name == "article":
		journal = _first_element_text(root, "journal-title", parent_name="journal-meta")
		if journal:
			metadata["journal"] = journal
		article_type = root.attrib.get("article-type", "").strip()
		if article_type:
			metadata["article_type"] = article_type
	elif root_name == "book-part-wrapper" and book_title:
		metadata["book_title"] = book_title

	publication_year = _first_element_text(root, "year", parent_name="pub-date")
	if publication_year:
		metadata["publication_year"] = publication_year

	for node in root.iter():
		node_name = _xml_local_name(node.tag)
		if node_name in {"pub-id", "article-id", "book-id"}:
			id_type_key = (
				"book-id-type" if node_name == "book-id" else "pub-id-type"
			)
			if node.attrib.get(id_type_key, "").casefold() == "doi":
				doi = _element_text(node)
				if doi:
					metadata["doi"] = doi
					break

	for node in root.iter():
		if _xml_local_name(node.tag) != "license":
			continue
		license_type = next(
			(value for key, value in node.attrib.items() if _xml_local_name(key) == "license-type"),
			"",
		)
		license_url = next(
			(value for key, value in node.attrib.items() if _xml_local_name(key) == "href"),
			"",
		)
		license_description = _first_element_text(node, "license-p")
		license_value = license_type or license_description
		if license_value:
			metadata["license"] = license_value
		if license_url:
			metadata["license_url"] = license_url
		break

	return metadata


def _extract_html_text(path: Path) -> str:
	"""Strip most HTML tags while preserving readable text."""
	text = path.read_text(encoding="utf-8", errors="ignore")
	text = re.sub(r"<script.*?</script>", " ", text, flags=re.DOTALL | re.IGNORECASE)
	text = re.sub(r"<style.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
	text = re.sub(r"<[^>]+>", " ", text)
	return _clean_text(text)


def extract_pdf_pages(pdf_path: str | Path) -> list[dict[str, str | int]]:
	"""Extract selectable text from a PDF, preserving its one-based page number."""
	path = Path(pdf_path)
	return _pdf_pages(path, PdfReader(str(path)))


def _pdf_pages(path: Path, reader: PdfReader) -> list[dict[str, str | int]]:
	pages: list[dict[str, str | int]] = []
	for page_number, page in enumerate(reader.pages, start=1):
		text = (page.extract_text() or "").strip()
		if text:
			pages.append({"text": text, "page": page_number, "source": str(path)})
	return pages


def _single_page(path: Path, text: str, metadata: dict[str, str]) -> list[dict[str, str | int]]:
	if not text:
		return []
	return [{"text": text, "page": 1, "source": str(path), **metadata}]


def extract_document_pages(file_path: str | Path) -> list[dict[str, str | int]]:
	"""Extract text and metadata from a supported file, reading and parsing it once."""
	path = Path(file_path)
	suffix = path.suffix.lower()

	if suffix == ".pdf":
		reader = PdfReader(str(path))
		metadata = _pdf_metadata(path, reader)
		return [{**page, **metadata} for page in _pdf_pages(path, reader)]
	if suffix in {".txt", ".md"}:
		text = _clean_text(path.read_text(encoding="utf-8", errors="ignore"))
		return _single_page(path, text, _basic_metadata(path))
	if suffix in _XML_SUFFIXES:
		root = _parse_xml(path)
		text = _xml_text(root) if root is not None and _has_content_text(root) else ""
		return _single_page(path, text, _xml_metadata(path, root))
	if suffix in {".html", ".htm"}:
		return _single_page(path, _extract_html_text(path), _basic_metadata(path))

	raise ValueError(f"Unsupported input type: {path.suffix or 'unknown'}")
