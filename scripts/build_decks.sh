#!/usr/bin/env bash
# Builds the PDF decks in docs from the Markdown in docs/deck.
# Needs Node.js, a browser (Chrome, Edge or Firefox) and an internet connection for the fonts.
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'rm -f docs/*.tmp.pdf' EXIT

build() {  # Markdown name, PDF name. The old PDF is replaced only if the build works.
  npx --yes @marp-team/marp-cli@4.5.1 --no-stdin -c docs/deck/marp.config.yml "docs/deck/$1.md" -o "docs/$2.tmp.pdf"
  mv "docs/$2.tmp.pdf" "docs/$2.pdf"
}

build appliance appliance-deck
build case-study case-study-joiners-movers-leavers
