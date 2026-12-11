# trytatami.com

The website for Tatami, the app for learning the judo syllabus belt by belt: the home page, a judo glossary built from the app's own content, Support, the Privacy Policy and the Terms of Use. Static HTML and CSS, served by GitHub Pages from `main`.

## The look

Tatami 2.0's ink style: warm paper (#F4EFE6) with a faint grain, ink (#1D1B18), one vermilion accent (#B23A26) for things to notice, and belt colours only to say which belt something is. Display type is Shippori Mincho B1 (SIL Open Font License, self-hosted subsets in `assets/fonts`, licence in `assets/fonts/OFL.txt`); text is the system sans. Dark mode follows `prefers-color-scheme`, with the app's own night colours. Everything is in `assets/style.css`.

- `assets/logo-light.png` / `logo-dark.png`: the app icon (black 畳 on white by day, white on black at night), also the favicons. `apple-touch-icon.png` and `icon.png` are the light icon.
- `assets/paper.png`: the app's paper grain, drawn at 80 px like the app's.
- `assets/og.jpg` and `assets/og-glossary.jpg`: the 1200 × 630 share images. Their sources are `tools/og/*.html`; re-render with `tools/og/render.sh` (uses the Mac's WebKit).
- `assets/screens/`: 2.0 app screenshots (600 × 1304 JPEG, from AppStoreScreenshots/2.0/captures), with `-dark` versions for dark mode where the app has them.

## Hand-written and generated pages

`index.html`, `support/`, `privacy/`, `terms/` and `404.html` are written by hand. Inside them, the blocks between `<!-- build:NAME -->` and `<!-- /build:NAME -->` are filled in by `tools/build.py`: the shared head lines, the header, the footer, the home page's app facts (JSON-LD) and its glossary teaser. Edit everything else directly.

`glossary/` and `sitemap.xml` are generated. Don't edit them by hand.

```
python3 tools/build.py                       # rebuild the glossary, sitemap and shared blocks
python3 tools/build.py --refresh-app-facts   # also re-read the App Store rating and price
```

`build.py` checks every internal link and anchor, and warns about any character the Mincho subset doesn't have. It also warns about placeholders left to fill in before a release, like the privacy page's `[the day Tatami 2.0 goes live]`; `python3 tools/build.py --release` fails while any are left.

## The glossary

One page per term on the app's syllabus (techniques, words and the Name Decoder's name parts), plus the Kodokan 100 techniques that aren't in the kyu syllabus, and a few topic pages (the Judo Code, referee signals, on the mat, the kata, the Kodokan 100, dan grades). Variants of a move (Juji-gatame's entries, the four Kumi-kata grips, turnovers) and the escapes, combinations and contest rules appear on the pages of the moves they belong to. The index at `/glossary/` lists everything A to Z within the app's Library kinds.

Text only: the technique photos are licensed for the app, not the web. No technique breakdowns either: those are part of Tatami Unlimited.

When the app's content changes (`Tatami/Content` in the app repo):

```
tools/glossary/export.sh ~/Documents/Tatami   # compiles the app's content files, writes tools/glossary/terms.json
python3 tools/build.py
```

A page's `<lastmod>` in the sitemap only moves when that page's content changes (dates kept in `tools/glossary/lastmod.json`).

## App Store and Google Play links

Every App Store link carries `data-ct="…"`, a campaign name, and gets its URL from `app_store_url()` in `tools/build.py`. Set `APP_STORE_PROVIDER_TOKEN` there (App Store Connect → App Analytics → Campaigns) and rebuild to turn them into campaign links. The badge is Apple's official artwork from Apple's marketing tools.

Every Google Play link carries `data-play="…"` and gets its URL from `play_store_url()`, with the campaign in the install referrer (`utm_source=trytatami.com`, `utm_campaign=<campaign>`) for Play Console's acquisition reports. The badge is Google's official one (`PLAY_BADGE`); `style.css` crops its built-in clear space so it lines up with Apple's. Wherever the App Store badge goes, Google Play's goes beside it. The header's "Get the app" goes to Google Play on Android phones (a one-line script in the shared header).

## Search

`robots.txt` points at `sitemap.xml`. Each page has its own title, description and canonical URL, Open Graph and Twitter tags, and JSON-LD: `MobileApplication` (price from the App Store; no rating, since Google only allows ratings collected and shown on the site) and `WebSite` on the home page, `DefinedTerm` / `DefinedTermSet` and breadcrumbs in the glossary. The Smart App Banner (`apple-itunes-app`) is on every page; on a technique's page it passes `tatami://move?…` so the app can open that move.
