# Decks

The Markdown files are the source. Edit one, rebuild its PDF, and commit both.

| File | What it holds |
|---|---|
| `appliance.md` | The Private AI Appliance. This is the main deck |
| `case-study.md` | One use of the appliance: joiners, movers and leavers |
| `theme.css` | Colors, fonts and layout for both decks |
| `marp.config.yml` | Build settings |

`---` starts a new slide. On each slide, `_header` is the badge in the top right corner, `_footer` is the source line, and the comment starting `Notes:` is for the speaker. Notes don't appear on the PDF's pages.

Security and architecture belong in the appliance deck only, so there is one place to update them.

Build both PDFs from the top of the repository:

```bash
./scripts/build_decks.sh
```

You need Node.js, Chrome, Edge or Firefox, and an internet connection for the fonts. On Windows, run it in Git Bash or WSL. To add a deck, put its Markdown file here and add a `build` line to the script.

Text that doesn't fit on a slide is cut off without a warning, so look through the PDF after adding lines.
