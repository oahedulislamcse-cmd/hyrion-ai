"""Try reading a real resume file: python scripts/14_try_ingestion.py path/to/cv.pdf"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.ingestion.pii import redact_contacts
from hyrion.ingestion.readers import InvalidDocument, read_document


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/14_try_ingestion.py path/to/file.pdf")
    path = Path(sys.argv[1])
    try:
        text = read_document(path.name, path.read_bytes())
    except InvalidDocument as error:
        raise SystemExit(f"Rejected: {error}")
    redacted, counts = redact_contacts(text)
    print(f"Read {len(text)} characters, {len(text.split())} words. Removed: {counts}\n")
    print(redacted[:1500])
    print("\n... (first 1500 characters shown)")


if __name__ == "__main__":
    main()