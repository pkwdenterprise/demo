# Workday and ServiceNow deck

`deck.md` is the source. Edit it, rebuild, and commit both the text and the PDF.

| File | What it holds |
|---|---|
| `deck.md` | The words, badges, sources and speaker notes. `---` starts a new slide |
| `theme.css` | Colors, fonts and layout |
| `marp.config.yml` | Build settings |

On each slide, `_header` is the badge in the top right corner, `_footer` is the source line, and the comment starting `Notes:` is for the speaker. Notes don't appear on the PDF's pages.

Build from the top of the repository. You need Node.js, Chrome, Edge or Firefox, and an internet connection for the fonts.

```bash
npx @marp-team/marp-cli@4.5.1 --no-stdin -c docs/deck/marp.config.yml docs/deck/deck.md -o docs/workday-servicenow-deck.pdf
```
