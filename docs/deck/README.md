# Decks

The Markdown files are the source. Edit one, rebuild its PDF, and commit both.

| File | What it holds |
|---|---|
| `appliance.md` | The secure AI appliance. This is the main deck |
| `case-study.md` | One use of the appliance: joiners, movers and leavers |
| `theme.css` | Colors, fonts and layout for both decks |
| `marp.config.yml` | Build settings |

`---` starts a new slide. On each slide, `_header` is the badge in the top right corner, `_footer` is the source line, and the comment starting `Notes:` is for the speaker. Notes don't appear on the PDF's pages.

Security and architecture belong in the appliance deck only, so there is one place to update them.

Build from the top of the repository. You need Node.js, Chrome, Edge or Firefox, and an internet connection for the fonts.

```bash
npx @marp-team/marp-cli@4.5.1 --no-stdin -c docs/deck/marp.config.yml docs/deck/appliance.md -o docs/appliance-deck.pdf
```

```bash
npx @marp-team/marp-cli@4.5.1 --no-stdin -c docs/deck/marp.config.yml docs/deck/case-study.md -o docs/case-study-joiners-movers-leavers.pdf
```
