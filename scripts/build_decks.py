"""Builds the PDF decks in docs from the Markdown in docs/deck.

    python scripts/build_decks.py               builds every deck
    python scripts/build_decks.py appliance     builds one

Needs Node.js, a browser (Chrome, Edge or Firefox) and an internet connection for the fonts.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
SOURCE = DOCS / "deck"
MARP = "@marp-team/marp-cli@4.5.1"
DECKS = {  # Markdown file in docs/deck: PDF in docs
    "appliance": "appliance-deck.pdf",
    "case-study": "case-study-joiners-movers-leavers.pdf",
}


def build(npx: str, deck: str) -> bool:
    target = DOCS / DECKS[deck]
    with tempfile.TemporaryDirectory(dir=DOCS) as folder:  # keeps the old PDF if the build fails
        draft = Path(folder) / target.name
        command = [npx, "--yes", MARP, "--no-stdin", "-c", str(SOURCE / "marp.config.yml"), str(SOURCE / f"{deck}.md"), "-o", str(draft)]
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            problem = result.stderr.strip()
        except subprocess.TimeoutExpired:
            problem = "Stopped after five minutes."
        if not draft.exists() or not draft.read_bytes().startswith(b"%PDF"):
            print(f"{deck}: not built, and the old PDF is unchanged\n{problem}", file=sys.stderr)
            return False
        os.replace(draft, target)
    print(f"{deck}: docs/{target.name}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the PDF decks in docs from the Markdown in docs/deck.")
    parser.add_argument("decks", nargs="*", metavar="deck", help=f"which to build: {', '.join(DECKS)} (default: all)")
    chosen = parser.parse_args().decks or list(DECKS)
    if unknown := [deck for deck in chosen if deck not in DECKS]:
        parser.error(f"no deck called {', '.join(unknown)}. Choose from {', '.join(DECKS)}")
    npx = shutil.which("npx")
    if not npx:
        print("npx was not found. Install Node.js from https://nodejs.org and try again.", file=sys.stderr)
        return 1
    return 0 if all([build(npx, deck) for deck in chosen]) else 1


if __name__ == "__main__":
    sys.exit(main())
