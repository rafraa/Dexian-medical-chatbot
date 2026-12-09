#!/usr/bin/env python3
"""Extract only the StatPearls chapter files (*.nxml) from the NCBI bulk archive."""

import argparse
import tarfile
from pathlib import Path, PurePosixPath


def _safe_chapter_name(member: tarfile.TarInfo) -> str | None:
	"""The flat file name to write, or None when the member is not a safe chapter file."""
	if not member.isfile() or not member.name.lower().endswith(".nxml"):
		return None
	path = PurePosixPath(member.name.replace("\\", "/"))
	if path.is_absolute() or ".." in path.parts:
		return None
	return path.name


def extract_chapters(archive_path: Path, dest: Path) -> int:
	"""Write every safe *.nxml member of the archive into dest, flattened. Returns the count."""
	dest.mkdir(parents=True, exist_ok=True)
	count = 0
	# The archive is untrusted input: members are streamed one at a time and only regular
	# .nxml files with relative, non-escaping paths are written, under their base name.
	with tarfile.open(archive_path, "r:*") as archive:
		for member in archive:
			name = _safe_chapter_name(member)
			if name is None:
				continue
			source = archive.extractfile(member)
			if source is None:
				continue
			with source, open(dest / name, "wb") as target:
				while chunk := source.read(1 << 20):
					target.write(chunk)
			count += 1
	return count


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("archive", type=Path, help="Path to statpearls_NBK430685.tar.gz")
	parser.add_argument("dest", type=Path, help="Folder to write the chapter files into")
	args = parser.parse_args()
	count = extract_chapters(args.archive, args.dest)
	print(f"Extracted {count} chapter files to {args.dest}.")


if __name__ == "__main__":
	main()
