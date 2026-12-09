import io
import tarfile
from pathlib import Path

import scripts.extract_statpearls as extract


def _archive(tmp_path: Path, members: dict[str, bytes], link: str | None = None) -> Path:
	path = tmp_path / "statpearls.tar.gz"
	with tarfile.open(path, "w:gz") as archive:
		for name, data in members.items():
			info = tarfile.TarInfo(name)
			info.size = len(data)
			archive.addfile(info, io.BytesIO(data))
		if link:
			info = tarfile.TarInfo(link)
			info.type = tarfile.SYMTYPE
			info.linkname = "/etc/passwd"
			archive.addfile(info)
	return path


def test_only_nxml_chapters_are_extracted_flat(tmp_path) -> None:
	archive = _archive(
		tmp_path,
		{
			"statpearls_NBK430685/article-1.nxml": b"<article/>",
			"statpearls_NBK430685/sub/article-2.nxml": b"<article/>",
			"statpearls_NBK430685/figure.jpg": b"jpg",
		},
	)
	dest = tmp_path / "out"

	count = extract.extract_chapters(archive, dest)

	assert count == 2
	assert sorted(p.name for p in dest.iterdir()) == ["article-1.nxml", "article-2.nxml"]


def test_unsafe_members_are_refused(tmp_path) -> None:
	archive = _archive(
		tmp_path,
		{"../evil.nxml": b"x", "/abs/evil2.nxml": b"x", "ok/article-3.nxml": b"<article/>"},
		link="ok/link.nxml",
	)
	dest = tmp_path / "out"

	count = extract.extract_chapters(archive, dest)

	assert count == 1
	assert [p.name for p in dest.iterdir()] == ["article-3.nxml"]
	assert not (tmp_path / "evil.nxml").exists()
