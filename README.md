# decred.zip

> An archive of Decred resources.

A small, static directory site that indexes Decred ecosystem websites,
explorers, tools, and governance.

## How it works

The list of resources lives in one human-editable file,
[`resources.txt`](resources.txt). A tiny build script reads it together with
[`styles.css`](styles.css) and writes a self-contained static `index.html`.
There is **no framework, no third-party requests, and no dependencies** — just
Python 3 to run the generator, and any static file host to serve the result.

```
resources.txt + styles.css   ──build.py──▶   index.html
        (you edit)                           (generated)
```

## Add or edit a resource

1. Open [`resources.txt`](resources.txt) and add a line under the section you want:

   ```
   ## Tools

   timestamply.org | Anchor a file's hash to the Decred blockchain.
   ```

   - Format is `domain | description` — the domain becomes both the link
     text and the target (`https://` is added automatically).
   - Start a new section with a line beginning `## `.
   - Need a link target different from the displayed name? Use the
     three-field form: `name | https://full-url | description`.
   - Lines starting with `#` are comments; blank lines are ignored.

2. Regenerate the page:

   ```bash
   python3 build.py
   ```

   Useful checks:

   ```bash
   python3 build.py --check        # verify index.html is up to date
   python3 build.py --check-links  # verify every listed URL responds
   ```

3. Commit `resources.txt` (or `styles.css`) **and** the regenerated `index.html`.

## Preview locally

```bash
python3 -m http.server 8765
# then open http://localhost:8765
```

## Files

| File                    | Purpose                                                  |
| ----------------------- | -------------------------------------------------------- |
| `resources.txt`         | Source of truth — the editable resource list.            |
| `styles.css`            | Hand-written CSS (dark theme, blue→teal accent, inlined).|
| `build.py`              | Generates `index.html` from `resources.txt` & `styles.css`. |
| `index.html`            | Generated output. Do not edit by hand.                   |
| `dcr.svg`               | Decred logo, used as the SVG favicon and header.         |
| `favicon.ico`           | Fallback multi-size favicon.                             |
| `apple-touch-icon.png`  | 180×180 iOS home-screen icon.                            |
| `fonts/`                | Self-hosted Inter variable font (Latin WOFF2, SIL OFL).  |
| `og.svg`                | Source for the social-share card.                        |
| `og.png`                | Generated 1200×630 preview image (`og:image`).           |
| `robots.txt`            | Crawler allow rule.                                      |

The site includes a client-side filter box (with `/` to focus, `Esc` to clear,
multi-word and section matching, and `?q=` URL sync), and hides the filter box
automatically when JavaScript is disabled so the page degrades cleanly.

## Social preview (Open Graph)

`index.html` references `https://decred.zip/og.png` for link previews on
social media. To change the card, edit `og.svg` and regenerate the PNG:

```bash
rsvg-convert -w 1200 -h 630 og.svg -o og.png
```

After deploying a new image, social platforms cache aggressively — re-scrape via
[Facebook's Sharing Debugger](https://developers.facebook.com/tools/debug/) or
[LinkedIn's Post Inspector](https://www.linkedin.com/post-inspector/) to refresh.
