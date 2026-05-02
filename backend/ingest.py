"""
Ingest BFSI PDF documents into the knowledge graph.

Usage:
    python ingest.py path/to/policy.pdf
    python ingest.py docs/arogya_sanjeevani.pdf
    python ingest.py docs/  (ingests all PDFs in a folder)
"""

import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from kg_rag import ensure_schema, ingest_document, read_document


def main():
    if len(sys.argv) < 2:
        print("Usage: python ingest.py <path_to_pdf_or_folder>")
        sys.exit(1)

    target = Path(sys.argv[1])
    ensure_schema()

    if target.is_dir():
        pdfs = list(target.glob("*.pdf")) + list(target.glob("*.txt"))
        print(f"Found {len(pdfs)} documents in {target}")
    else:
        pdfs = [target]

    for pdf in pdfs:
        print(f"\nIngesting: {pdf.name}")
        try:
            text = read_document(str(pdf))
            stats = ingest_document(text, source=pdf.name)
            print(f"  chunks={stats.chunks} entities={stats.entities_created} "
                  f"merged={stats.entities_merged} relations={stats.relations}")
        except Exception as e:
            print(f"  ERROR: {e}")

    print("\nDone. FAISS index saved to", os.getenv("KG_INDEX_DIR", "./.kg_index"))


if __name__ == "__main__":
    main()
