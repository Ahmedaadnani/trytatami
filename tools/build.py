#!/usr/bin/env python3
"""Builds the generated parts of trytatami.com.

    python3 tools/build.py                       # glossary, sitemap, shared blocks
    python3 tools/build.py --refresh-app-facts   # re-read the App Store rating first

What it writes:
  * glossary/index.html and glossary/<term>/index.html, from
    tools/glossary/terms.json (made from the app's own content by
    tools/glossary/export.sh). Text only: no technique photos.
  * sitemap.xml. A page's <lastmod> only moves when its content changes
    (dates kept in tools/glossary/lastmod.json).
  * In the hand-written pages (index.html, glossary is generated, support/,
    privacy/, terms/, 404.html): the blocks between <!-- build:NAME --> and
    <!-- /build:NAME --> markers, that is the shared head lines, the header,
    the footer, the home page's app facts (JSON-LD) and its glossary teaser.
    Everything else in those pages is edited by hand, as before.
  * Every App Store link marked data-ct="campaign" gets its URL from
    app_store_url(), so the campaign token goes in once, below. Google Play
    links, marked data-play="campaign", get theirs from play_store_url().

Python 3.9 and the standard library only.
"""
import argparse
import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "tools" / "glossary" / "terms.json"
LASTMOD = ROOT / "tools" / "glossary" / "lastmod.json"
FACTS = ROOT / "tools" / "app-facts.json"
SITE = "https://trytatami.com"
APP_ID = "6802830885"
HAND_PAGES = ["index.html", "support/index.html", "privacy/index.html", "delete-account/index.html", "terms/index.html", "join/index.html", "404.html"]

# App Store Connect > Apps > Tatami > App Analytics > Campaigns > Generate a link:
# the number after "pt=". Until it's set, links use Apple's plain badge link.
APP_STORE_PROVIDER_TOKEN = None


def app_store_url(campaign):
    if APP_STORE_PROVIDER_TOKEN:
        return (f"https://apps.apple.com/app/apple-store/id{APP_ID}"
                f"?pt={APP_STORE_PROVIDER_TOKEN}&ct={campaign}&mt=8")
    return (f"https://apps.apple.com/gb/app/tatami-learn-judo/id{APP_ID}"
            f"?itscg=30200&itsct=apps_box_badge&mttnsubad={APP_ID}")


# The Android app (live on Google Play since 9 Dec 2026). Its minSdk is 26, Android 8.0.
PLAY_ID = "com.trytatami.app"
PLAY_URL = f"https://play.google.com/store/apps/details?id={PLAY_ID}"
ANDROID_MIN = "8.0"


def play_store_url(campaign):
    """Google Play's listing, with the campaign in its install referrer, so Play Console's
    acquisition reports can tell the site's links apart."""
    referrer = f"utm_source=trytatami.com&utm_medium=website&utm_campaign={campaign}"
    return f"{PLAY_URL}&referrer={urllib.parse.quote(referrer, safe='')}"


BELTS = ["White Belt", "Red Belt", "Yellow Belt", "Orange Belt", "Green Belt",
         "Blue Belt", "Brown Belt", "Black Belt"]
ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th"}

# The app's Library kinds (LibraryView.swift, Tatami 2.0), in its order.
KINDS = {
    "throws": ("Throws", "Nage-waza", "投技", "throws"),
    "holds": ("Holds", "Osaekomi-waza", "抑込技", "holds"),
    "armlocks": ("Armlocks & strangles", "Kansetsu-waza & Shime-waza", "関節技 · 絞技", "armlocks-and-strangles"),
    "escapes": ("Escapes", "Getting out from under a hold", None, "escapes"),
    "combinations": ("Combinations & counters", "Transitions, combinations and Kaeshi-waza", None, "combinations-and-counters"),
    "breakfalls": ("Breakfalls", "Ukemi", "受身", "breakfalls"),
    "words": ("Words", "Commands, ideas and the parts of names", None, "words"),
    "rules": ("Rules & referee", "Contest rules, the referee’s signals, the mat", None, "rules-and-referee"),
    "code": ("Judo Code & kata", "The moral code and the forms", None, "judo-code-and-kata"),
}
TECHNIQUE_KINDS = ("throws", "holds", "armlocks", "breakfalls")

BADGE_BLACK = ("https://toolbox.marketingtools.apple.com/api/v2/badges/download-on-the-app-store/"
               "black/en-us?releaseDate=1794182400")
BADGE_WHITE = BADGE_BLACK.replace("/black/", "/white/")
# Google's badge, the black one, on paper, on ink and at night alike. The PNG is 646 x 250, with
# 41 px of clear space round the 564 x 168 badge; style.css crops that so it lines up with Apple's.
PLAY_BADGE = "https://play.google.com/intl/en_us/badges/static/images/badges/en_badge_web_generic.png"

ICON_INSTAGRAM = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
                  '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/>'
                  '<circle cx="17.3" cy="6.7" r="1.1" fill="currentColor" stroke="none"/></svg>')
ICON_TIKTOK = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
               'stroke-linejoin="round" aria-hidden="true"><path d="M14.5 3.5v11a3.5 3.5 0 1 1-3.5-3.5"/>'
               '<path d="M14.5 3.5c.4 2.5 2.3 4.4 5 4.6"/></svg>')
ICON_YOUTUBE = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" '
                'aria-hidden="true"><rect x="2.5" y="5.5" width="19" height="13" rx="4"/>'
                '<path d="M10.2 9.4v5.2l4.4-2.6z" fill="currentColor" stroke="none"/></svg>')
ICON_PLAY = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" '
             'aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><path d="M10 8.5v7l6-3.5z" fill="currentColor"/></svg>')


def e(text):
    return html.escape(str(text), quote=True)


# Names the app respelt the Kodokan's way (2.0.1), with how they were written before. Their pages keep
# the address they were first published at, and still say the older spelling, which people search for.
RESPELT = {
    "De-ashi-harai": "De-ashi-barai", "Okuri-ashi-harai": "Okuri-ashi-barai", "O-soto-otoshi": "Osoto-otoshi",
    "Tsurikomi-goshi": "Tsuri-komi-goshi", "Sasae-tsurikomi-ashi": "Sasae-tsuri-komi-ashi",
    "Sode-tsurikomi-goshi": "Sode-tsuri-komi-goshi", "Soto-makikomi": "Soto-maki-komi",
    "Katate-jime": "Kata-te-jime", "Kataha-jime": "Kata-ha-jime", "Sankaku-jime": "San-gaku-jime",
    "Sankaku-gatame": "San-gaku-gatame", "Sankaku-osae-gatame": "San-gaku-osae-gatame",
    "Migi-shizen-tai": "Migi Shizentai", "Hidari-shizen-tai": "Hidari Shizentai",
}

KATAME_NO_KATA = [
    ("Osaekomi-waza", ["Kesa-gatame", "Kata-gatame", "Kami-shiho-gatame", "Yoko-shiho-gatame", "Kuzure-kami-shiho-gatame"]),
    ("Shime-waza", ["Kata-juji-jime", "Hadaka-jime", "Okuri-eri-jime", "Kataha-jime", "Gyaku-juji-jime"]),
    ("Kansetsu-waza", ["Ude-garami", "Ude-hishigi-juji-gatame", "Ude-hishigi-ude-gatame", "Ude-hishigi-hiza-gatame", "Ashi-garami"]),
]


def short_meaning(meaning):
    """("the front of the dojo", "kata starts and ends…") for a term whose English is a definition with a
    colon: the first part is what it means. The whole of it is still the page's own line."""
    first, colon, rest = meaning.partition(": ")
    if colon and first.startswith("‘") and first.endswith("’"):   # “I give up”, not “‘I give up’”
        first = first[1:-1]
    return (first, rest) if colon else (meaning, "")


def slugify(name):
    name = RESPELT.get(name, name)
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("’", "").replace("'", "")).strip("-")


def lower_first(text):
    """"Judo mat" -> "judo mat", but "BJA rules" stays as it is."""
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def ensure_stop(text):
    return text if text.endswith((".", "!", "?", "”")) else text + "."


def clip(text, limit=158):
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    cut = cut[:cut.rfind(" ")] if " " in cut else cut
    return cut.rstrip(",;:·– ") + "…"


def json_ld(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1).replace("</", "<\\/")


def css_version():
    return hashlib.sha256((ROOT / "assets" / "style.css").read_bytes()).hexdigest()[:8]


# ─── Shared blocks ──────────────────────────────────────────────────────────

def common_head():
    return "\n".join([
        '<meta name="theme-color" content="#F4EFE6" media="(prefers-color-scheme: light)">',
        '<meta name="theme-color" content="#171512" media="(prefers-color-scheme: dark)">',
        '<link rel="icon" href="/assets/logo-light.png" sizes="96x96" type="image/png" media="(prefers-color-scheme: light)">',
        '<link rel="icon" href="/assets/logo-dark.png" sizes="96x96" type="image/png" media="(prefers-color-scheme: dark)">',
        '<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">',
        '<link rel="preload" href="/assets/fonts/shippori-mincho-b1-800.woff2" as="font" type="font/woff2" crossorigin>',
        '<link rel="preload" href="/assets/fonts/shippori-mincho-b1-700.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="stylesheet" href="/assets/style.css?v={css_version()}">',
    ])


def header(path):
    def current(href):
        if path == href:
            return ' aria-current="page"'
        return ' aria-current="true"' if href != "/" and path.startswith(href) else ""   # a page inside it
    return "\n".join([
        '<header class="site-header wrap">',
        '  <a class="brand" href="/">',
        '    <picture><source srcset="/assets/logo-dark.png" media="(prefers-color-scheme: dark)">'
        '<img src="/assets/logo-light.png" alt="" width="36" height="36"></picture>Tatami',
        '  </a>',
        '  <nav class="nav" aria-label="Main">',
        f'    <a class="link" href="/glossary/"{current("/glossary/")}>Glossary</a>',
        f'    <a class="link wide" href="/support/"{current("/support/")}>Support</a>',
        f'    <a class="icon-btn" href="https://www.instagram.com/trytatami/" rel="me noopener" aria-label="Tatami on Instagram">{ICON_INSTAGRAM}</a>',
        f'    <a class="icon-btn" href="https://www.tiktok.com/@try_tatami" rel="me noopener" aria-label="Tatami on TikTok">{ICON_TIKTOK}</a>',
        f'    <a class="icon-btn" href="https://www.youtube.com/@trytatami" rel="me noopener" aria-label="Tatami on YouTube">{ICON_YOUTUBE}</a>',
        f'    <a class="btn ink" href="{e(app_store_url("header"))}" data-ct="header" '
        f'data-android-href="{e(play_store_url("header"))}">Get the app</a>',
        '  </nav>',
        '</header>',
        # On an Android phone, "Get the app" goes to Google Play instead.
        '<script>if (/Android/i.test(navigator.userAgent)) for (const a of document.querySelectorAll("a[data-android-href]")) '
        'a.href = a.dataset.androidHref;</script>',
    ])


def footer():
    return "\n".join([
        '<footer class="site-footer wrap">',
        '  <span>© 2026 Kuzushi Technologies Limited</span>',
        '  <nav aria-label="Footer">',
        '    <a href="/glossary/">Judo glossary</a>',
        '    <a href="/support/">Support</a>',
        '    <a href="/privacy/">Privacy Policy</a>',
        '    <a href="/terms/">Terms of Use</a>',
        f'    <a class="social" href="https://www.instagram.com/trytatami/" rel="me noopener">{ICON_INSTAGRAM}Instagram</a>',
        f'    <a class="social" href="https://www.tiktok.com/@try_tatami" rel="me noopener">{ICON_TIKTOK}TikTok</a>',
        f'    <a class="social" href="https://www.youtube.com/@trytatami" rel="me noopener">{ICON_YOUTUBE}YouTube</a>',
        '  </nav>',
        '  <p class="legal">Registered in England and Wales, company number 17599102.</p>',
        '</footer>',
    ])


def badge(campaign, on_ink=False, lazy=True):
    """Apple's badge: black on paper, white at night (the reverse on an ink block)."""
    day, night = (BADGE_WHITE, BADGE_BLACK) if on_ink else (BADGE_BLACK, BADGE_WHITE)
    loading = ' loading="lazy"' if lazy else ""
    return (f'<a class="store" href="{e(app_store_url(campaign))}" data-ct="{campaign}">'
            f'<picture><source srcset="{night}" media="(prefers-color-scheme: dark)">'
            f'<img src="{day}" alt="Download on the App Store" width="162" height="54"{loading}></picture></a>')


def play_badge(campaign, lazy=True):
    """Google's badge, which goes beside Apple's."""
    loading = ' loading="lazy"' if lazy else ""
    return (f'<a class="store play" href="{e(play_store_url(campaign))}" data-play="{campaign}">'
            f'<img src="{PLAY_BADGE}" alt="Get it on Google Play" width="646" height="250"{loading}></a>')


def stores(campaign, on_ink=False, lazy=True):
    """Both badges, the App Store's first."""
    return badge(campaign, on_ink, lazy) + play_badge(campaign, lazy)


# ─── The glossary's pages ───────────────────────────────────────────────────

class Page:
    def __init__(self, slug, name, english, kind):
        self.slug, self.name, self.english, self.kind = slug, name, english, kind
        self.belts = []          # [(beltId, english at that belt or None)], kyu syllabus
        self.dan = None          # its Kodokan 100 entry
        self.black_only = False  # only in Black Belt (the Kodokan 100)
        self.also = []           # other spellings: [(name, note)]
        self.example = None
        self.videos = []
        self.sections = []       # [Section]
        self.facts = []          # [(label, html)]
        self.signal = None       # the referee's signal for it
        self.rules = []          # contest rules about it
        self.has_photo = False
        self.topic = None        # "name-part", "judo-code", "kata"…
        self.app_arg = None      # (beltId, romaji) for the Smart App Banner
        self.kata = []           # [(kata page slug, text)]
        self.summary = ""
        self.cta_line = ""
        self.noun = ""

    @property
    def path(self):
        return f"/glossary/{self.slug}/"

    @property
    def url(self):
        return SITE + self.path

    @property
    def belt(self):
        if self.belts:
            return self.belts[0][0]
        return 7 if self.black_only else 1

    def belt_text(self):
        if self.black_only:
            return f"Black Belt · {ORDINAL[self.dan['dan']]} Dan set" if self.dan else "Black Belt"
        names = [BELTS[b] for b, _ in self.belts]
        if len(names) == 1:
            return names[0]
        return f"{names[0]}, then {' and '.join(names[1:])}"

    def syllabus_phrase(self):
        """"on the Red Belt syllabus, and again at Yellow Belt"."""
        names = [BELTS[b] for b, _ in self.belts]
        text = f"on the {names[0]} syllabus"
        return text + (f", and again at {' and '.join(names[1:])}" if len(names) > 1 else "")

    def kicker(self):
        topic = {"name-part": "Name decoder", "judo-code": "Judo Code", "signals": "Referee signals",
                 "on-the-mat": "Contest procedure", "kata": "Kata", "kodokan-100": "Kodokan 100",
                 "dan-grades": "Dan grades"}.get(self.topic)
        return f"{BELTS[self.belt] if not self.black_only else 'Black Belt'} · " + (
            topic or (self.noun.capitalize() if self.noun else "Word"))


class Section:
    def __init__(self, sid, title, items, intro=None, ordered=False, start=1, linked_rows=False):
        self.sid, self.title, self.items, self.intro = sid, title, items, intro
        self.ordered, self.start, self.linked_rows = ordered, start, linked_rows


def family_singular(family_english):
    s = family_english[:-1] if family_english.endswith("s") else family_english
    return s[0].lower() + s[1:]


def technique_noun(kind, name, english, family=None):
    """What a move is, from the app's kind and, for submissions, its Kodokan
    family or its name: "-jime" is a strangle."""
    low = english.lower()
    if kind == "throws":
        return "throw"
    if kind == "holds":
        return "hold"
    if kind == "breakfalls":
        return "breakfall"
    if family == "Shime-waza" or (family is None and name.lower().endswith("jime")):
        return "strangle"
    if family == "Kansetsu-waza":
        return "armlock" if "arm" in low else "joint lock"
    if family is None and "lock" in low:
        return "armlock"
    return "submission"   # San-gaku-osae-gatame: a strangle and a hold-down


NOUN_JAPANESE = {"throw": "Nage-waza", "hold": "Osaekomi-waza", "breakfall": "Ukemi", "strangle": "Shime-waza",
                 "armlock": "Kansetsu-waza", "joint lock": "Kansetsu-waza", "submission": "Katame-waza",
                 "turnover": "Osaekomi-waza"}


def article(word):
    return "an" if word[0] in "aeiou" else "a"


def build_glossary(data):
    terms = data["terms"]
    pages = {}
    by_name = {}
    index_rows = []   # (kind, name, what, belt, href)

    def add(page):
        if page.slug in pages:
            raise SystemExit(f"Two glossary pages want /glossary/{page.slug}/ ({page.name})")
        pages[page.slug] = page
        by_name.setdefault(page.name.lower(), page)
        return page

    def page_named(name):
        """A page by its own name, not by another spelling of it."""
        page = by_name.get(name.lower())
        return page if page and page.name.lower() == name.lower() else None

    def kind_of(t):
        c = t["category"]
        simple = {"Throws": "throws", "Holds": "holds", "Submissions": "armlocks", "Escapes": "escapes",
                  "Counters": "combinations", "Transitions": "combinations", "Breakfalls": "breakfalls",
                  "Terminology": "words"}
        if c in simple:
            return simple[c]
        topic = t.get("topic")
        if topic == "Name decoder":
            return "words"
        if topic in ("Contest rules", "Referee signals", "On the mat"):
            return "rules"
        return "code"

    # Techniques and words from the kyu syllabus. Variants of a move (an entry
    # into Juji-gatame, the prone Hadaka-jime, a grip, a turnover) are folded
    # into its page rather than given thin pages of their own.
    folded = []
    for t in terms:
        kind = kind_of(t)
        if kind not in TECHNIQUE_KINDS and kind != "words":
            continue
        if t.get("topic") == "Name decoder":
            continue
        r = t["romaji"]
        if r.startswith("Turnover") or r.startswith("Arm roll") or " – " in r or re.search(r" \(.+\)$", r):
            continue
        if page_named(r):   # the same move again at a later belt
            page_named(r).belts.append((t["beltId"], t["english"]))
            continue
        # “"I give up": said…” would put quotes inside quotes on the page.
        page = add(Page(slugify(r), r, re.sub(r'"([^"]+)"', r"‘\1’", t["english"]), kind))
        page.belts.append((t["beltId"], None))
        page.videos = t.get("videos", [])
        page.has_photo = bool(t.get("hasPhoto"))
        page.example = t.get("example")   # "Kenka means a quarrel: the two grips clash."
        if kind in TECHNIQUE_KINDS:
            page.app_arg = (t["beltId"], r)
        if t.get("kodokanName"):
            by_name.setdefault(t["kodokanName"].lower(), page)

    arm_roll = None
    for t in terms:
        r = t["romaji"]
        kind = kind_of(t)
        if kind not in TECHNIQUE_KINDS and kind != "words":
            continue
        if r.startswith("Turnover"):
            folded.append((t, r.split(" into ")[-1], "turnovers"))
        elif r.startswith("Arm roll"):
            if arm_roll is None:
                arm_roll = add(Page("arm-roll", "Arm roll",
                                    "Turnover when uke comes at you from the front or from behind", "holds"))
                arm_roll.belts.append((t["beltId"], None))
            folded.append((t, "Arm roll", "variants"))
        elif " – " in r and kind == "armlocks":
            folded.append((t, r.split(" – ")[0], "entries"))
        else:
            m = re.match(r"(.+) \((.+)\)$", r)
            if not m:
                continue
            base, note = m.group(1), m.group(2)
            if note.endswith("Belt"):   # "Randori (Blue Belt)": the same word again
                page_named(base).belts.append((t["beltId"], t["english"]))
            else:
                folded.append((t, base, "grips" if base == "Kumi-kata" else "variants"))

    folded_sections = {}
    section_titles = {"turnovers": "Turnovers into it", "variants": "Variations", "entries": "Ways in",
                      "grips": "Grips on the syllabus"}
    for t, target, sid in folded:
        page = by_name[target.lower()]
        folded_sections.setdefault((page.slug, sid), []).append(t)
        what = t["english"]
        index_rows.append((kind_of(t), t["romaji"], what, t["beltId"], f"{page.path}#{sid}"))

    # The four grips have pages of their own (2.3.5); Kumi-kata's page lists them.
    grips = [page_named(n) for n in ("Ai-yotsu", "Kenka-yotsu", "Ryo-eri", "Oku-eri")]
    page_named("Kumi-kata").sections.append(Section("grips", "Grips on the syllabus", [
        dict(sid=p.slug, name=p.name, what=p.english, href=p.path) for p in grips if p]))

    # The Kodokan 100. One already in the kyu syllabus gets its dan set on its
    # page; the 49 that aren't get pages of their own, at Black Belt.
    family_kind = {"Osaekomi-waza": "holds", "Shime-waza": "armlocks", "Kansetsu-waza": "armlocks"}
    for k in data["kodokan100"]:
        page = by_name.get(k["name"].lower()) or (by_name.get(k["appName"].lower()) if k.get("appName") else None)
        if page:
            page.dan = k
            if k["name"].lower() != page.name.lower():
                note = "the Kodokan’s name"
                if k["name"] == "Seoi-nage":   # Nage-no-kata's Seoi-nage is one-handed: see build below
                    note += "; Nage-no-kata’s Seoi-nage is done one-handed, like Ippon-seoi-nage"
                page.also.append((k["name"], note))
            if not page.videos:
                page.videos = k["videos"]
            continue
        kind = family_kind.get(k["family"], "throws")
        page = add(Page(slugify(k["name"]), k["name"], k["english"], kind))
        page.dan, page.black_only = k, True
        page.videos = k["videos"]
        page.has_photo = k["hasPhoto"]
        page.app_arg = (7, k["name"])

    # Kodokan spellings that differ from the app's (De-ashi-harai, Sankaku-jime…).
    for kodokan, app in data["kodokanAppNames"].items():
        page = by_name.get(app.lower())
        if page and kodokan.lower() != page.name.lower() and all(a != kodokan for a, _ in page.also):
            page.also.append((kodokan, "the Kodokan’s name"))
        if page:
            by_name.setdefault(kodokan.lower(), page)

    # The other common spelling, so a search for it still finds the page.
    for name, before in RESPELT.items():
        page = page_named(name)
        if page and before.replace(" ", "-").lower() != name.lower():
            page.also.append((before, "a common spelling"))
            by_name.setdefault(before.lower(), page)

    # The words technique names are built from (the Name Decoder lessons, Red and Yellow Belt).
    part_meaning = {}   # spelling -> (short meaning, page)
    for t in terms:
        if t.get("topic") != "Name decoder":
            continue
        page = add(Page(slugify(t["romaji"]), t["romaji"], t["english"], "words"))
        page.belts.append((t["beltId"], None))
        page.topic = "name-part"
        page.example = t.get("example")
        short = t["english"].split(" (")[0].lower()
        for spelling in t["romaji"].split("/"):
            part_meaning[spelling.strip().lower()] = (short, page)

    # Judo Knowledge: topic pages, each a list.
    def knowledge(topic):
        return [t for t in terms if t.get("topic") == topic]

    code = add(Page("judo-code", "The Judo Code", "The moral code of judo", "code"))
    code.belts.append((1, None))
    code.topic = "judo-code"
    values = knowledge("Judo Code")
    code.sections.append(Section("values", "The values", [
        dict(sid=slugify(t["romaji"]), name=t["romaji"], what=t["english"]) for t in values]))
    for t in values:
        index_rows.append(("code", t["romaji"], t["english"], t["beltId"], f"{code.path}#{slugify(t['romaji'])}"))
    code.summary = ("The Judo Code is the set of values every judoka learns at Red Belt: "
                    + ", ".join(lower_first(t["romaji"]) for t in values[:-2])
                    + f" and {lower_first(values[-2]['romaji'])}, with a rule on {lower_first(values[-1]['romaji'])}.")
    code.cta_line = "The Judo Code is one of Red Belt’s lessons, with a quiz and the belt test."

    signals = knowledge("Referee signals")
    signals_page = add(Page("referee-signals", "Referee signals", "The referee’s calls, and the signal for each", "rules"))
    signals_page.belts.append((3, None))
    signals_page.topic = "signals"

    on_mat = add(Page("on-the-mat", "On the mat", "Entering and leaving the mat for a contest", "rules"))
    on_mat.belts.append((3, None))
    on_mat.topic = "on-the-mat"
    steps = knowledge("On the mat")
    on_mat.sections.append(Section("steps", "Step by step", [
        dict(sid=slugify(t["romaji"]), name=t["romaji"], what=t["english"]) for t in steps], ordered=True))
    for t in steps:
        index_rows.append(("rules", t["romaji"], t["english"], t["beltId"], f"{on_mat.path}#{slugify(t['romaji'])}"))
    on_mat.summary = ("What to do when you walk on for a contest and when you leave, in order, as you learn it "
                      "at Orange Belt.")
    on_mat.cta_line = "Entering and leaving the mat is one of Orange Belt’s lessons, with a quiz and the belt test."

    kata_terms = {t["romaji"]: t for t in knowledge("Kata")}
    kata = add(Page("kata", "Kata", kata_terms["Kata"]["english"], "code"))
    kata.belts.append((6, None))
    kata.topic = "kata"
    nage = add(Page("nage-no-kata", "Nage-no-kata", kata_terms["Nage-no-kata"]["english"], "code"))
    nage.belts.append((6, None))
    nage.topic = "kata"
    nage.videos = kata_terms["Nage-no-kata"].get("videos", [])
    katame = add(Page("katame-no-kata", "Katame-no-kata", kata_terms["Katame-no-kata"]["english"], "code"))
    katame.belts.append((6, None))
    katame.topic = "kata"
    katame.videos = kata_terms["Katame-no-kata"].get("videos", [])
    kodokan = add(Page("kodokan-100", "The Kodokan 100", "The 100 techniques the Kodokan recognises", "code"))
    kodokan.black_only = True
    kodokan.topic = "kodokan-100"

    # Words whose page also carries the referee's signal, or a contest rule.
    for t in signals:
        r = t["romaji"]
        targets = [by_name.get(x.strip().lower()) for x in r.split(" or ")]
        for page in targets:
            if page:
                page.signal = t["english"]
    signal_items = []
    for t in signals:
        page = by_name.get(t["romaji"].lower())
        sid = slugify(t["romaji"])
        signal_items.append(dict(sid=sid, name=t["romaji"], what=t["english"],
                                 href=f"{page.path}#signal" if page else None))
        index_rows.append(("rules", t["romaji"], t["english"], t["beltId"],
                           f"{page.path}#signal" if page else f"{signals_page.path}#{sid}"))
    signals_page.sections.append(Section("signals", "The signals", signal_items))
    signals_page.summary = ("The calls a judo referee makes, and the hand signal for each, as you learn them "
                            "at Orange Belt: from Matte and Osaekomi to Ippon, Waza-ari, Yuko and the penalties.")
    signals_page.cta_line = ("The referee’s signals are one of Orange Belt’s lessons, drawn for the app, "
                             "with a picture quiz and the belt test.")

    shido, hansoku = by_name["shido"], by_name["hansoku-make"]
    shido_items, hansoku_items = [], []
    for t in knowledge("Contest rules"):
        text = t["english"]
        target = by_name.get(t["romaji"].lower())
        if text.endswith(": shido"):
            item_page, items, what = shido, shido_items, text[:-len(": shido")]
        elif text.endswith(": hansoku-make"):
            item_page, items, what = hansoku, hansoku_items, text[:-len(": hansoku-make")]
        elif t["romaji"] in ("Third shido", "Direct hansoku-make"):   # both end in hansoku-make
            item_page, items, what = hansoku, hansoku_items, text
        else:
            raise SystemExit(f"Contest rule {t['romaji']!r}: is it a shido or hansoku-make? ({text})")
        sid = slugify(t["romaji"])
        href = target.path if target else None
        items.append(dict(sid=sid, name=t["romaji"], what=ensure_stop(what), belt=t["beltId"], href=href))
        if target:
            target.rules.append(f"{ensure_stop(what)} In a contest, that’s {'a shido' if item_page is shido else 'hansoku-make'}.")
        index_rows.append(("rules", t["romaji"], text, t["beltId"], href or f"{item_page.path}#{sid}"))
    shido.sections.append(Section("what-gets-one", "What gets a shido", shido_items,
                                  intro="From the contest rules you learn at Yellow and Orange Belt."))
    hansoku.sections.append(Section("what-gets-one", "What gets hansoku-make", hansoku_items,
                                    intro="From the contest rules you learn at Orange and Brown Belt."))

    # Nage-no-kata, in Kodokan order. Its Seoi-nage is done one-handed, so it
    # links to Ippon-seoi-nage, as the app's photo does.
    n = 0
    for set_no, s in enumerate(data["nageNoKata"], start=1):
        items = []
        for name in s["throws"]:
            n += 1
            target = by_name["ippon-seoi-nage"] if name == "Seoi-nage" else by_name[name.lower()]
            note = " Done one-handed, Ippon-seoi-nage style." if name == "Seoi-nage" else ""
            items.append(dict(name=name, what=f"{target.english}.{note}", href=target.path, belt=target.belt))
            called = f", where it’s called {name}" if name.lower() != target.name.lower() else ""
            target.kata.append((nage, f"Set {set_no} ({s['family']}), throw {n} of 15{called}"))
        nage.sections.append(Section(slugify(s["family"]), f"Set {set_no} · {s['family']} · {s['english']}",
                                     items, ordered=True, start=n - len(items) + 1))
        index_rows.append(("code", f"{s['family']} set", f"Nage-no-kata set {set_no}: {', '.join(s['throws'])}",
                           6, f"{nage.path}#{slugify(s['family'])}"))
    if n != 15:
        raise SystemExit(f"Nage-no-kata has {n} throws in terms.json, not 15")
    nage.summary = ("Nage-no-kata is the Kodokan’s forms of throwing: 15 throws, done in pairs on both sides, in "
                    "five sets of three. It’s on the Brown Belt syllabus, and the full kata is needed for 1st Dan.")
    nage.cta_line = "Nage-no-kata has its own Brown Belt lesson in Tatami, all 15 throws in order, and it’s in Black Belt too."

    # Katame-no-kata, in Kodokan order. The app teaches it as its own lesson, not as lines of
    # terms, so the three sets are written here; every technique must have a page.
    for set_no, (family, names) in enumerate(KATAME_NO_KATA, start=1):
        items = []
        for name in names:
            target = by_name.get(name.lower())
            if target is None:
                raise SystemExit(f"Katame-no-kata's {name!r} has no glossary page")
            items.append(dict(name=name, what=f"{target.english}.", href=target.path, belt=target.belt))
            target.kata.append((katame, f"Set {set_no} ({family})"))
        katame.sections.append(Section(slugify(family), f"Set {set_no} · {family} · "
                                       f"{data['familyEnglish'].get(family, '')}", items, ordered=True))
        index_rows.append(("code", f"{family} set", f"Katame-no-kata set {set_no}: {', '.join(names)}", 6,
                           f"{katame.path}#{slugify(family)}"))
    # How a kata is done (the bows, the opening, uke's strike): rows on the kata page.
    kata_steps = []
    for t in knowledge("Kata"):
        if t["romaji"] in ("Kata", "Nage-no-kata", "Katame-no-kata"):
            continue
        sid = slugify(t["romaji"])
        kata_steps.append(dict(sid=sid, name=t["romaji"], what=ensure_stop(t["english"]), belt=t["beltId"]))
        index_rows.append(("code", t["romaji"], t["english"], 6, f"{kata.path}#{sid}"))
    katame.summary = ("Katame-no-kata is the Kodokan’s forms of grappling: 15 techniques in three sets of five, "
                      "holds, strangles and armlocks. Brown Belt can show one set; the whole kata is for 2nd Dan.")
    katame.cta_line = "Katame-no-kata has its own Brown Belt lesson in Tatami, technique by technique."
    kata.summary = ("The two kata you meet first in judo are "
                    "Nage-no-kata, the forms of throwing, and Katame-no-kata, the forms of grappling.")
    kata.sections.append(Section("the-kata", "Two kata on the syllabus", [
        dict(name="Nage-no-kata", what=nage.english, href=nage.path, belt=6),
        dict(name="Katame-no-kata", what=katame.english, href=katame.path, belt=6)], linked_rows=True))
    if kata_steps:
        kata.sections.append(Section("how-its-done", "How a kata is done", kata_steps))
    kata.cta_line = "Brown Belt’s kata lessons in Tatami cover both, technique by technique, with kata quizzes."

    for d in range(1, 6):
        items = []
        for k in data["kodokan100"]:
            if k["dan"] != d:
                continue
            target = by_name[k["name"].lower()]
            items.append(dict(name=k["name"], what=f"{k['english']} · {k['family']}", href=target.path,
                              belt=target.belt))
        kodokan.sections.append(Section(f"dan-{d}", f"{ORDINAL[d]} Dan set", items, linked_rows=True))
    if len(data["kodokan100"]) != 100:
        raise SystemExit(f"The Kodokan 100 has {len(data['kodokan100'])} techniques in terms.json")
    kodokan_note = next(t for t in data["danGrades"] if t["romaji"] == "Kodokan 100")
    kodokan.summary = ensure_stop(kodokan_note["english"].replace("The BJA", "British Judo"))
    kodokan.cta_line = ("Black Belt in Tatami is built on the Kodokan 100: each dan set’s throws and groundwork, "
                        "with photos and the Kodokan’s own videos.")

    # Dan grades: Black Belt's first lesson in the app, 1st to 5th Dan as
    # British Judo (the BJA) grades them.
    dan = add(Page("dan-grades", "Dan grades", "The black belt grades, 1st Dan to 5th Dan", "code"))
    dan.black_only = True
    dan.topic = "dan-grades"
    first, later = [], []
    for t in data["danGrades"]:
        sid = slugify(t["romaji"])
        what = ensure_stop(t["english"].replace("The BJA", "British Judo"))
        if t["romaji"] == "Kodokan 100":
            (later if later else first).append(dict(name=t["romaji"], what=what, href=kodokan.path))
            continue   # the Kodokan 100 page's own row stands for it in the index
        if t["romaji"] == "Nidan" or later:
            later.append(dict(sid=sid, name=t["romaji"], what=what))
        else:
            first.append(dict(sid=sid, name=t["romaji"], what=what))
        index_rows.append(("code", t["romaji"], t["english"], 7, f"{dan.path}#{sid}"))
    dan.sections.append(Section("first-dan", "1st Dan (Shodan)", first))
    dan.sections.append(Section("second-to-fifth-dan", "2nd to 5th Dan", later))
    dan.summary = ("The black belt grades, from Shodan (1st Dan) to Godan (5th Dan), and how you reach them under "
                   "British Judo’s (BJA) dan grade syllabus: the competitive and technical routes, the exams and "
                   "the kata for each grade.")
    dan.cta_line = "Dan Grades is Black Belt’s first lesson in Tatami: both routes, from 1st to 5th Dan."

    # Escapes, combinations and counters: on the page of each move they name.
    names_for_matching = sorted(
        ((name, page) for name, page in by_name.items()
         if page.kind in TECHNIQUE_KINDS or ("-" in page.name and page.kind == "words")),
        key=lambda x: -len(x[0]))

    def mentioned(text):
        low = text.lower()
        taken, found = [], []
        for name, page in names_for_matching:
            start = 0
            while True:
                i = low.find(name, start)
                if i < 0:
                    break
                j = i + len(name)
                start = j
                before_ok = i == 0 or not (low[i - 1].isalpha() or low[i - 1] == "-")
                after_ok = j == len(low) or not (low[j].isalpha() or low[j] == "-")
                if before_ok and after_ok and not any(a < j and i < b for a, b in taken):
                    taken.append((i, j))
                    found.append((i, page))
        seen, pages_in = set(), []
        for _, page in sorted(found, key=lambda x: x[0]):
            if page.slug not in seen:
                seen.add(page.slug)
                pages_in.append(page)
        return pages_in

    # An escape names the hold it gets out of ("Kesa-gatame escape – …") or,
    # after an arrow, the hold it ends in ("Escape through legs → Kesa-gatame").
    lists = {"combinations": {}, "escapes": {}, "escapes-into": {}}
    for t in terms:
        kind = kind_of(t)
        if kind not in ("escapes", "combinations"):
            continue
        in_it = mentioned(t["romaji"])
        # The same strangle from another position ("Katate-jime (uke on all fours)") is a variation, not a
        # combination or a counter.
        if kind == "combinations" and len(in_it) == 1 and re.fullmatch(r"[^→]+ \((?!against)[^)]*\)", t["romaji"]) \
                and " countered " not in t["romaji"]:
            page = in_it[0]
            folded_sections.setdefault((page.slug, "variants"), []).append(t)
            index_rows.append((kind, t["romaji"], t["english"], t["beltId"], f"{page.path}#{slugify(t['romaji'])}"))
            continue
        href = None
        for page in in_it:
            sid = "combinations"
            if kind == "escapes":
                ends_in = t["romaji"].split("→")[-1].strip().lower() if "→" in t["romaji"] else None
                spellings = {page.name.lower()} | {a.lower() for a, _ in page.also}
                sid = "escapes-into" if ends_in in spellings else "escapes"
            lists[sid].setdefault(page.slug, []).append((t, in_it))
            href = href or f"{page.path}#{sid}"
        index_rows.append((kind, t["romaji"], t["english"], t["beltId"], href or "/glossary/"))

    def linked_name(name, in_it, here):
        """A combination's name with each other move in it linked."""
        out = e(name)
        for page in in_it:
            if page is here:
                continue
            for spelling in [page.name] + [a for a, _ in page.also]:
                pattern = re.compile(r"(?<![A-Za-z-])" + re.escape(e(spelling)) + r"(?![A-Za-z-])", re.I)
                if pattern.search(out):
                    out = pattern.sub(lambda m: f'<a href="{page.path}">{m.group(0)}</a>', out, count=1)
                    break
        return out

    list_titles = {"escapes": "Escapes", "escapes-into": "Escapes into it",
                   "combinations": "Combinations and counters"}
    for slug, page in pages.items():
        for sid in ("escapes", "escapes-into", "combinations"):
            if slug in lists[sid]:
                page.sections.append(Section(sid, list_titles[sid], [
                    dict(name_html=linked_name(t["romaji"], in_it, page), what=t["english"], belt=t["beltId"])
                    for t, in_it in lists[sid][slug]]))
        for sid in ("turnovers", "variants", "entries", "grips"):
            if (slug, sid) in folded_sections:
                page.sections.append(Section(sid, section_titles[sid], [
                    dict(name=t["romaji"], what=t["english"], belt=t["beltId"], sid=slugify(t["romaji"]))
                    for t in folded_sections[(slug, sid)]]))

    # Name parts: every move a word appears in, and one name read part by part.
    def parts_of(name):
        return [p for p in re.split(r"[- ]", name) if p]

    def readable(spelling):
        ps = parts_of(spelling)
        return len(ps) >= 2 and all(w.lower() in part_meaning for w in ps)

    # Each move is read in its own spelling or, if that has a word the decoder
    # doesn't know, another spelling it goes by: Osoto-otoshi as O-soto-otoshi.
    for page in pages.values():
        page.parts, page.read_as = [], page.name
        if page.kind in TECHNIQUE_KINDS:
            spellings = [page.name] + [a for a, _ in page.also]
            page.read_as = next((s for s in spellings if readable(s)), page.name)
            page.parts = [(w, part_meaning.get(w.lower())) for w in parts_of(page.read_as)]

    technique_pages = [p for p in pages.values() if p.kind in TECHNIQUE_KINDS and " " not in p.name]

    def words_in(p):
        return {w.lower() for s in [p.name] + [a for a, _ in p.also] for w in parts_of(s)}

    for page in pages.values():
        if page.topic != "name-part":
            continue
        spellings = {s.strip().lower() for s in page.name.split("/")}
        uses = sorted((p for p in technique_pages if words_in(p) & spellings), key=lambda p: p.name.lower())
        page.uses = uses
        page.decode = None
        example = (page.example or "").lower()
        candidates = [p for p in uses if readable(p.read_as)]
        if candidates:
            def rank(p):
                at = example.find(p.name.lower())
                return (at < 0, -len(parts_of(p.read_as)), at, p.name.lower())
            best = min(candidates, key=rank)
            page.decode = (best, parts_of(best.read_as))
        page.sections.append(Section("in-these-names", "In these names", [
            dict(name=p.name, what=p.english, href=p.path, belt=p.belt) for p in uses], linked_rows=True))

    # Related moves: same Kodokan family first, then moves sharing a word.
    for page in pages.values():
        page.related = []
        if page.kind not in TECHNIQUE_KINDS:
            continue
        mine = {w.lower() for w, m in page.parts if m}
        family = page.dan["family"] if page.dan else None

        def score(p):
            shared = len(mine & {w.lower() for w, m in p.parts if m})
            same_family = 1 if family and p.dan and p.dan["family"] == family else 0
            return (-(same_family * 2 + shared), p.belt, p.name.lower())

        candidates = [p for p in pages.values() if p is not page and p.kind in TECHNIQUE_KINDS
                      and ((family and p.dan and p.dan["family"] == family)
                           or (mine & {w.lower() for w, m in p.parts if m}))]
        page.related = sorted(candidates, key=score)[:8]

    # Every page in the index under its kind, A to Z with the folded entries.
    for page in pages.values():
        if page.slug in ("arm-roll",):
            continue
        index_rows.append((page.kind, page.name, page.english, page.belt, page.path))
    return pages, by_name, index_rows


# ─── Writing a page's words ─────────────────────────────────────────────────

def describe(page):
    """The page's summary, meta description, title and app line."""
    meaning = lower_first(page.english)
    if page.kind in TECHNIQUE_KINDS:
        family = page.dan["family"] if page.dan else None
        page.noun = ("turnover" if page.slug == "arm-roll"
                     else technique_noun(page.kind, page.name, page.english, family))
        a = article(page.noun)
        fam = ""
        if page.dan:
            # Groundwork families name what the move is (a strangle, an armlock, a joint lock).
            fam_word = (page.noun if family in ("Shime-waza", "Kansetsu-waza")
                        else family_singular(page.dan["familyEnglish"]))
            fam = f"{article(fam_word)} {fam_word} ({family}) in the {ORDINAL[page.dan['dan']]} Dan set"
        if page.black_only:
            page.summary = f"{page.name} is one of the Kodokan 100, the techniques the Kodokan recognises: {fam}."
        else:
            page.summary = f"{page.name} is {a} {page.noun} {page.syllabus_phrase()}."
            if page.dan:
                page.summary += f" It’s also one of the Kodokan 100: {fam}."
        if page.dan and page.dan.get("explainOnly"):
            page.summary += " It’s banned in contests, so at a dan grading you explain it rather than show it."
        where = (f"one of the Kodokan 100 ({ORDINAL[page.dan['dan']]} Dan set)" if page.black_only
                 else f"a judo {page.noun} on the {BELTS[page.belt]} syllabus")
        extras = []
        known = [m for _, m in page.parts if m]
        if known:
            complete = len(page.parts) >= 2 and len(known) == len(page.parts)
            extras.append("its name read word by word" if complete else "the words in its name")
        if any(s.sid == "combinations" for s in page.sections):
            extras.append("its combinations and counters")
        if any(s.sid in ("escapes", "escapes-into") for s in page.sections):
            extras.append("its escapes")
        if page.videos:
            extras.append("the Kodokan’s video")
        first = f"{page.name} means “{meaning}”: {where}."
        description = first
        while extras:   # as much as fits in a search snippet
            tail = " With " + ", ".join(extras[:-1]) + (" and " if len(extras) > 1 else "") + extras[-1] + "."
            if len(first + tail) <= 158:
                description = first + tail
                break
            extras = extras[:-1]
        if page.black_only:
            page.cta_line = (f"It’s in Black Belt’s {ORDINAL[page.dan['dan']]} Dan set, "
                             + ("with a photo and the Kodokan’s video." if page.has_photo else "with the Kodokan’s video."))
        else:
            page.cta_line = (f"It’s in the {BELTS[page.belt]} lessons, with "
                             + ("a photo, " if page.has_photo else "") + "quizzes and the belt test.")
    elif page.topic == "name-part":
        page.summary = (f"{page.name} is one of the words judo technique names are built from. "
                        f"It means “{meaning}”.")
        description = (f"What {page.name} means in judo names: “{meaning}”. "
                       f"Every move on the syllabus with {page.name.replace(' / ', ' or ')} in its name, and how to read it.")
        page.cta_line = (f"It’s in {BELTS[page.belt]}’s Name Decoder lesson: "
                         + ("the words most technique names are built from." if page.belt == 1
                            else "the words hold and strangle names are built from."))
    elif page.kind == "words":
        meaning, rest = short_meaning(meaning)
        page.summary = (f"{page.name} is {page.syllabus_phrase()}." if rest
                        else f"In judo, {page.name} means “{meaning}”. It’s {page.syllabus_phrase()}.")
        if page.signal:
            page.summary += " It’s also one of the referee’s calls, with a hand signal."
        description = f"What {page.name} means in judo: “{meaning}”. It’s {page.syllabus_phrase()}"
        if any(s.sid == "what-gets-one" for s in page.sections):
            description = (f"What {page.name} means in judo: “{meaning}”. What gets one under the contest rules, "
                           "and the referee’s signal for it.")
        elif page.signal:
            description += ", with the referee’s signal for it."
        elif page.videos:
            description += ", with the Kodokan’s video."
        else:
            description += "."
            tail = " From Tatami’s judo glossary, belt by belt."
            if len(description + tail) <= 160:
                description += tail
        page.cta_line = f"It’s in the {BELTS[page.belt]} lessons, with quizzes and the belt test."
    else:
        description = {
            "judo-code": ("The Judo Code’s values, as every judoka learns them at Red Belt: courtesy, courage, "
                          "fairplay, honour, modesty, respect, self-control, friendship and hygiene."),
            "signals": ("Every judo referee signal on the syllabus, from Matte and Osaekomi to Ippon, Waza-ari, Yuko "
                        "and the penalties, and what each one looks like."),
            "nage-no-kata": ("Nage-no-kata, the Kodokan’s forms of throwing: all 15 throws in order, in five sets "
                             "of three, with the Kodokan’s guide and demonstration."),
            "katame-no-kata": ("Katame-no-kata, the Kodokan’s forms of grappling: all 15 holds, strangles and "
                               "armlocks in order, in three sets of five, with the Kodokan’s videos."),
            "kata": ("What kata are in judo: set patterns of attack and defence, practised with a partner. "
                     "Nage-no-kata, Katame-no-kata and how a kata is done."),
            "dan-grades": ("Judo’s black belt grades, Shodan (1st Dan) to Godan (5th Dan), and how to reach them "
                           "with British Judo: both routes, the exams and the kata."),
        }.get(page.topic if page.topic != "kata" else page.slug, page.summary)
    page.description = clip(description)
    title = f"{page.name} meaning: {meaning} | Tatami"
    if page.topic in ("judo-code", "signals", "on-the-mat", "kata", "kodokan-100", "dan-grades") or len(title) > 66:
        title = {
            "judo-code": "The Judo Code: its values, explained | Tatami",
            "signals": "Judo referee signals, explained | Tatami",
            "on-the-mat": "Entering and leaving the mat for a judo contest | Tatami",
            "kodokan-100": "The Kodokan 100: every technique, by dan set | Tatami",
            "dan-grades": "Judo dan grades: Shodan to Godan | Tatami",
            "kata": {"kata": "Kata in judo: the forms, explained | Tatami",
                     "nage-no-kata": "Nage-no-kata: the 15 throws, in order | Tatami",
                     "katame-no-kata": "Katame-no-kata: the 15 techniques, in order | Tatami"}.get(page.slug),
        }.get(page.topic) or f"{page.name} | Tatami judo glossary"
    before = RESPELT.get(page.name)
    if before and before.lower() != page.name.lower():
        both = f"{page.name} ({before}): {meaning} | Tatami"
        title = both if len(both) <= 66 else f"{page.name} ({before}) | Tatami judo glossary"
        if len(title) > 66:
            title = f"{page.name} ({before}) | Tatami"
    page.title = title


def facts(page):
    rows = []
    kind_title = KINDS[page.kind][0]
    if page.kind in TECHNIQUE_KINDS:
        japanese = NOUN_JAPANESE[page.noun]
        rows.append(("Kind", f'<a href="/glossary/#{KINDS[page.kind][3]}">{e(page.noun.capitalize())}</a> · {e(japanese)}'))
    else:
        rows.append(("Kind", f'<a href="/glossary/#{KINDS[page.kind][3]}">{e(kind_title)}</a>'))
    if page.belts or page.black_only:
        belt_html = f'<span class="swatch b{page.belt}" aria-hidden="true"></span> {e(page.belt_text())}'
        rows.append(("Belt", belt_html))
    for belt, english in page.belts[1:]:
        if english and english != page.english:
            rows.append((f"At {BELTS[belt]}", e(english)))
    if page.dan:
        d = page.dan
        rows.append(("Kodokan 100", f'<a href="/glossary/kodokan-100/#dan-{d["dan"]}">{ORDINAL[d["dan"]]} Dan set</a>'
                                    f' · {e(d["family"])} ({e(lower_first(d["familyEnglish"]))})'))
    for kata_page, text in page.kata:
        rows.append((kata_page.name, f'<a href="{kata_page.path}">{e(text)}</a>'))
    if page.also:
        rows.append(("Also written", "; ".join(f"{e(n)} ({e(note)})" for n, note in page.also)))
    for rule in page.rules:
        rows.append(("In contests", e(rule)))
    if page.dan and page.dan.get("explainOnly"):
        rows.append(("At a grading", "Explain it, don’t demonstrate it"))
    return rows


def video_text(page, v):
    title = v["title"]
    t = urllib.parse.parse_qs(urllib.parse.urlparse(v["url"]).query).get("t", [""])[0]
    when = ""
    if t.endswith("s") and t[:-1].isdigit() and int(t[:-1]) > 0:
        secs = int(t[:-1])
        when = f", from {secs // 60}:{secs % 60:02d}"
    if title == "Kodokan video":
        return f"The Kodokan’s video of {page.name}{when}"
    if title == "Escapes":
        return f"The Kodokan’s video of the escapes from {page.name}"
    m = re.match(r"(Guide|Demo) · (\d+) min", title)
    if m:
        what = "guide to" if m.group(1) == "Guide" else "demonstration of"
        return f"The Kodokan’s {what} {page.name} ({m.group(2)} min)"
    return f"The Kodokan’s video of {title}"


# ─── Rendering ──────────────────────────────────────────────────────────────

def page_head(title, description, url, og_type="website", og_image="/assets/og.jpg",
              og_alt="Tatami: learn judo, belt by belt", app_arg=None, extra="", robots=None):
    banner = f"app-id={APP_ID}"
    if app_arg:
        belt, name = app_arg
        banner += f", app-argument=tatami://move?belt={belt}&name={urllib.parse.quote(name)}"
    lines = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(description)}">',
        f'<link rel="canonical" href="{e(url)}">',
        f'<meta name="apple-itunes-app" content="{e(banner)}">',
    ]
    if robots:
        lines.append(f'<meta name="robots" content="{robots}">')
    lines += [
        "<!-- build:common-head -->", common_head(), "<!-- /build:common-head -->",
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:site_name" content="Tatami">',
        '<meta property="og:locale" content="en_GB">',
        f'<meta property="og:title" content="{e(re.sub(r" [|] Tatami( judo glossary)?$", "", title))}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:image" content="{SITE}{og_image}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{e(og_alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    return "\n".join(lines) + ("\n" + extra if extra else "")


GENERATED = "<!-- Generated by tools/build.py from the app's content. Don't edit by hand. -->"


def document(head, path, body, generated=True):
    return "\n".join([
        "<!doctype html>",
        *([GENERATED] if generated else []),
        '<html lang="en-GB">',
        "<head>",
        head,
        "</head>",
        "<body>",
        '<a class="skip" href="#main">Skip to content</a>',
        "<!-- build:header -->", header(path), "<!-- /build:header -->",
        body,
        "<!-- build:footer -->", footer(), "<!-- /build:footer -->",
        "</body>",
        "</html>",
        "",
    ])


def row_li(name, what, belt, href, name_html=None):
    hidden = f'<span class="visually-hidden">, {e(BELTS[belt])}</span>'
    return (f'<li><a class="row" href="{e(href)}"><span class="bar b{belt}" aria-hidden="true"></span>'
            f'<span class="text"><span class="name">{name_html or e(name)}</span>'
            f'<span class="what">{e(what)}{hidden}</span></span></a></li>')


def section_html(page, s):
    out = [f'<section class="list-section" id="{s.sid}" aria-labelledby="{s.sid}-title">',
           f'<h2 class="list-head" id="{s.sid}-title"><span>{e(s.title)}</span><span>{len(s.items)}</span></h2>']
    if s.intro:
        out.append(f'<p class="intro">{e(s.intro)}</p>')
    if s.linked_rows:
        out.append('<ul class="rows">')
        for it in s.items:
            out.append(row_li(it["name"], it["what"], it["belt"], it["href"]))
        out.append("</ul>")
    else:
        tag = "ol" if s.ordered else "ul"
        style = f' style="counter-reset: step {s.start - 1}"' if s.ordered and s.start > 1 else ""
        out.append(f'<{tag} class="plain-rows"{style}>')
        for it in s.items:
            sid = f' id="{it["sid"]}"' if it.get("sid") else ""
            name = it.get("name_html") or (f'<a href="{e(it["href"])}">{e(it["name"])}</a>' if it.get("href")
                                           else e(it["name"]))
            belt = it.get("belt")
            belt_note = (f'<span class="visually-hidden"> ({e(BELTS[belt])})</span>' if belt is not None else "")
            what = f'<span class="what">{e(it["what"])}{belt_note}</span>' if it.get("what") else ""
            out.append(f'<li{sid}><div><span class="name">{name}</span>{what}</div></li>')
        out.append(f"</{tag}>")
    out.append("</section>")
    return "\n".join(out)


def decode_html(page):
    """"Read the name": every part of a move's name, or the parts we know."""
    if page.topic == "name-part":
        if not page.decode:
            return ""
        move, ps = page.decode
        spellings = {s.strip().lower() for s in page.name.split("/")}
        cells = []
        for w in ps:
            short, word_page = PART_MEANING[w.lower()]
            here = " here" if w.lower() in spellings else ""
            cells.append(f'<a class="part{here}" href="{word_page.path}"><span class="w">{e(w)}</span>'
                         f'<span class="m">{e(short)}</span></a>')
        so = lower_first(move.english)   # its own name: "the scarf hold", not "the scarf hold or lock"
        return (f'<section class="card decode" aria-labelledby="read-title"><h2 class="label" id="read-title">Read a name</h2>'
                f'<p class="parts">{DOT.join(cells)}</p>'
                f'<p class="so">So <a href="{move.path}">{e(move.name)}</a> is the {e(so)}.</p></section>')
    known = [(w, m) for w, m in page.parts if m]
    if not known:
        return ""
    complete = len(page.parts) >= 2 and len(known) == len(page.parts)
    cells = []
    for w, m in page.parts:
        if m:
            cells.append(f'<a class="part" href="{m[1].path}"><span class="w">{e(w)}</span><span class="m">{e(m[0])}</span></a>')
        else:
            cells.append(f'<span class="part"><span class="w">{e(w)}</span><span class="m">&nbsp;</span></span>')
    label = "Read the name" if complete else "Words in the name"
    meanings = [m[0] for _, m in page.parts if m]
    so = ""
    # "So O-soto-gari is the major outer reaping." Two-word names ("sweep hip") and
    # words with two meanings ("hold or lock") don't read well, so they're left as parts.
    if complete and len(page.parts) >= 3 and not any(" or " in m for m in meanings):
        so = f'<p class="so">So {e(page.read_as)} is the {e(lower_first(page.english))}.</p>'
    if page.read_as != page.name:
        so += f'<p class="so">Read as {e(page.read_as)}, the way the Kodokan writes it.</p>'
    return (f'<section class="card decode" aria-labelledby="read-title"><h2 class="label" id="read-title">{label}</h2>'
            f'<p class="parts">{DOT.join(cells)}</p>{so}</section>')


DOT = '<span class="dot" aria-hidden="true">·</span>'


def term_page(page, pages):
    kind_title, _, _, kind_anchor = KINDS[page.kind]
    kicker = page.kicker()
    head_extra = []
    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "DefinedTerm", "@id": page.url + "#term", "name": page.name,
             "description": f"{page.english}. {page.summary}", "url": page.url,
             "inDefinedTermSet": {"@id": SITE + "/glossary/#set"}},
            {"@type": "DefinedTermSet", "@id": SITE + "/glossary/#set", "name": "Tatami judo glossary",
             "url": SITE + "/glossary/"},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
                {"@type": "ListItem", "position": 2, "name": "Judo glossary", "item": SITE + "/glossary/"},
                {"@type": "ListItem", "position": 3, "name": page.name, "item": page.url}]},
        ],
    }
    if page.also:
        graph["@graph"][0]["alternateName"] = [n for n, _ in page.also]
    head_extra.append(f'<script type="application/ld+json">\n{json_ld(graph)}\n</script>')
    head = page_head(page.title, page.description, page.url, og_type="article", og_image="/assets/og-glossary.jpg",
                     og_alt="Tatami’s judo glossary", app_arg=page.app_arg, extra="\n".join(head_extra))

    main = ['<main id="main" class="wrap">',
            '<nav class="crumbs" aria-label="Breadcrumb"><ol>',
            '<li><a href="/">Home</a></li>',
            '<li><a href="/glossary/">Glossary</a></li>',
            f'<li><a href="/glossary/#{kind_anchor}">{e(kind_title)}</a></li>',
            f'<li><span aria-current="page">{e(page.name)}</span></li>',
            "</ol></nav>",
            '<div class="term-layout">',
            '<article class="term">',
            '<header class="term-head">',
            f'<p class="kicker"><span class="swatch b{page.belt}" aria-hidden="true"></span>{e(kicker)}</p>',
            f"<h1>{e(page.name)}</h1>",
            f'<p class="meaning">{e(page.english)}</p>',
            f'<p class="summary">{e(page.summary)}</p>']
    if page.example:
        main.append(f'<p class="example">{e(page.example)}</p>')
    main.append("</header>")
    main.append(decode_html(page))
    fact_rows = facts(page)
    if fact_rows:
        main.append('<dl class="facts">')
        for label, value in fact_rows:
            main.append(f"<div><dt>{e(label)}</dt><dd>{value}</dd></div>")
        main.append("</dl>")
    if page.signal:
        main.append('<section class="list-section" id="signal" aria-labelledby="signal-title">'
                    '<h2 class="list-head" id="signal-title"><span>The referee’s signal</span></h2>'
                    f'<p class="lead">{e(ensure_stop(page.signal))}</p>'
                    '<p class="intro"><a href="/glossary/referee-signals/">All the referee’s signals</a></p></section>')
    for s in page.sections:
        main.append(section_html(page, s))
    if page.videos:
        main.append('<section class="list-section" id="video" aria-labelledby="video-title">'
                    '<h2 class="list-head" id="video-title"><span>Watch it</span></h2><ul class="plain-rows">')
        for v in page.videos:
            main.append(f'<li><a class="video-link" href="{e(v["url"])}">{ICON_PLAY}<span>{e(video_text(page, v))}</span></a></li>')
        main.append('</ul><p class="intro">On the Kodokan’s YouTube channel.</p></section>')
    if page.related:
        main.append('<section class="list-section" id="related" aria-labelledby="related-title">'
                    f'<h2 class="list-head" id="related-title"><span>Related moves</span><span>{len(page.related)}</span></h2>'
                    '<ul class="rows">')
        for p in page.related:
            main.append(row_li(p.name, p.english, p.belt, p.path))
        main.append("</ul></section>")
    main.append('<footer class="term-foot"><p>From the content of the Tatami app, which follows the judo '
                'syllabus belt by belt. Spellings follow the app; other spellings are listed where they differ.</p>'
                '<p><a href="/glossary/">The whole glossary, A to Z</a></p></footer>')
    main.append("</article>")

    # The aside: the app, and more from the same belt.
    more = more_like(page, pages)
    main.append('<aside class="term-aside" aria-label="Tatami for iPhone, iPad and Android">')
    main.append('<div class="card cta-card">'
                '<picture><source srcset="/assets/logo-dark.png" media="(prefers-color-scheme: dark)">'
                '<img class="logo" src="/assets/logo-light.png" alt="" width="52" height="52" loading="lazy"></picture>'
                f'<h2>Learn {e(page.name)} in Tatami</h2>'
                f'<p>{e(page.cta_line or "Tatami teaches the judo syllabus belt by belt, with quizzes and belt tests.")}</p>'
                f'<div class="store-row">{stores("glossary-term")}</div>'
                '<p class="small">Free on the App Store and Google Play.</p></div>')
    if more and more[1]:
        title, items = more
        main.append(f'<div class="card aside-links"><h2 class="list-head"><span>{e(title)}</span></h2><ul class="rows">')
        for p in items:
            main.append(row_li(p.name, p.english, p.belt, p.path))
        main.append("</ul></div>")
    main.append("</aside>")
    main.append("</div>")
    main.append("</main>")
    return document(head, page.path, "\n".join(main))


def more_like(page, pages):
    others = [p for p in pages.values() if p is not page]
    if page.black_only and page.dan:
        items = [p for p in others if p.black_only and p.dan and p.dan["dan"] == page.dan["dan"]]
        return (f"More from the {ORDINAL[page.dan['dan']]} Dan set", sorted(items, key=lambda p: p.name.lower())[:6])
    if page.topic == "name-part":
        items = [p for p in others if p.topic == "name-part"]
        return ("More words in names", sorted(items, key=lambda p: p.name.lower())[:8])
    if page.kind in TECHNIQUE_KINDS or page.kind == "words":
        items = [p for p in others if p.kind == page.kind and p.belts and p.belt == page.belt
                 and not p.black_only and p.topic is None]
        noun = KINDS[page.kind][0].lower()
        return (f"More {BELTS[page.belt]} {noun}", sorted(items, key=lambda p: p.name.lower())[:6])
    items = [p for p in others if p.kind == page.kind and p.topic]
    return (f"More in {KINDS[page.kind][0]}", sorted(items, key=lambda p: p.name.lower())[:6])


def index_page(pages, rows):
    n_pages = len(pages)
    head_graph = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "DefinedTermSet", "@id": SITE + "/glossary/#set", "name": "Tatami judo glossary",
             "description": "Every term on the judo syllabus, belt by belt, and all of the Kodokan 100.",
             "url": SITE + "/glossary/", "inLanguage": "en-GB",
             "hasDefinedTerm": [{"@type": "DefinedTerm", "name": p.name, "url": p.url}
                                for p in sorted(pages.values(), key=lambda p: p.name.lower())]},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
                {"@type": "ListItem", "position": 2, "name": "Judo glossary", "item": SITE + "/glossary/"}]},
        ],
    }
    description = ("The judo glossary: what every term on the syllabus means, from Hajime and Ippon to O-soto-gari "
                   "and the Kodokan 100, by kind and by belt.")
    head = page_head("Judo glossary: every term, belt by belt | Tatami", clip(description), SITE + "/glossary/",
                     og_image="/assets/og-glossary.jpg", og_alt="Tatami’s judo glossary",
                     extra=f'<script type="application/ld+json">\n{json_ld(head_graph)}\n</script>')
    by_kind = {}
    seen = set()
    for kind, name, what, belt, href in rows:
        key = (kind, name.lower(), href)
        if key in seen:
            continue
        seen.add(key)
        by_kind.setdefault(kind, []).append((name, what, belt, href))
    main = ['<main id="main" class="wrap">',
            '<header class="page-head">',
            '<p class="kicker">Judo glossary</p>',
            "<h1>Every term,<br>belt by belt.</h1>",
            '<p class="lede">What each word and move on the judo syllabus means, which belt it’s on and the words '
            f'its name is built from, with all of the Kodokan 100. {n_pages} pages, from the content of the Tatami app.</p>',
            '<ul class="jump" aria-label="Kinds">']
    for kind in KINDS:
        if kind in by_kind:
            main.append(f'<li><a class="chip" href="#{KINDS[kind][3]}">{e(KINDS[kind][0])}</a></li>')
    main.append("</ul></header>")
    for kind, (title, sub, kanji, anchor) in KINDS.items():
        items = by_kind.get(kind)
        if not items:
            continue
        items.sort(key=lambda x: (x[0].lower(), x[2]))
        sub_html = e(sub) + (f' · <span lang="ja">{e(kanji)}</span>' if kanji else "")
        main.append(f'<section class="kind" id="{anchor}" aria-labelledby="{anchor}-title">'
                    f'<div class="kind-head"><div><h2 id="{anchor}-title">{e(title)}</h2><p>{sub_html}</p></div>'
                    f'<span class="count">{len(items)}</span></div><ul class="rows cols">')
        for name, what, belt, href in items:
            main.append(row_li(name, what, belt, href))
        main.append("</ul></section>")
    main.append('<section class="cta" aria-labelledby="cta-title"><h2 id="cta-title">Learn it all,<br>belt by belt.</h2>'
                '<p>Tatami teaches every term here with lessons, quizzes and a belt test for each belt. '
                'Free on the App Store and Google Play.</p>'
                f'<div class="store-row">{stores("glossary-index", on_ink=True)}</div></section>')
    main.append("</main>")
    return document(head, "/glossary/", "\n".join(main))


# ─── The hand-written pages ─────────────────────────────────────────────────

def replace_block(text, name, content, path):
    pattern = re.compile(r"<!-- build:%s -->.*?<!-- /build:%s -->" % (name, name), re.S)
    if not pattern.search(text):
        raise SystemExit(f"{path}: the <!-- build:{name} --> … <!-- /build:{name} --> markers are missing")
    return pattern.sub(lambda m: f"<!-- build:{name} -->\n{content}\n<!-- /build:{name} -->", text)


def app_facts_block():
    f = json.loads(FACTS.read_text())
    app = {
        "@type": "MobileApplication", "@id": SITE + "/#app",
        "name": f["trackName"], "alternateName": "Tatami",
        "description": ("Learn judo belt by belt: the techniques, throws, holds, kata and Japanese terms for every "
                        "grade, with quizzes, belt tests, daily streaks and a map of 28,000+ places to train judo."),
        "operatingSystem": f"iOS {f['minimumOsVersion']} or later, Android {ANDROID_MIN} or later",
        "applicationCategory": "EducationalApplication",
        "url": SITE + "/", "installUrl": [f"https://apps.apple.com/app/id{APP_ID}", PLAY_URL],
        "image": SITE + "/assets/icon.png", "inLanguage": ["en", "de", "fr", "es", "it", "nl", "pt-BR"],
        "offers": {"@type": "Offer", "price": str(f["price"]), "priceCurrency": f["currency"]},
        "author": {"@type": "Organization", "name": "Kuzushi Technologies Limited", "url": SITE + "/"},
        "sameAs": ["https://apps.apple.com/app/id" + APP_ID, PLAY_URL, "https://www.instagram.com/trytatami/",
                   "https://www.tiktok.com/@try_tatami", "https://www.youtube.com/@trytatami"],
    }
    # No aggregateRating: Google only allows ratings collected on the site itself and
    # shown on the page, and the App Store's (in app-facts.json) are neither.
    graph = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": SITE + "/#website", "name": "Tatami", "url": SITE + "/", "inLanguage": "en-GB"},
        app]}
    note = (f"<!-- Price and minimum iOS from the App Store's public lookup ({f['storefront'].upper()} store), "
            f"checked {f['checked']}. Refresh: python3 tools/build.py --refresh-app-facts -->")
    return f'{note}\n<script type="application/ld+json">\n{json_ld(graph)}\n</script>'


def teaser_block(pages):
    picks = ["o-soto-gari", "uchi-mata", "ippon", "matte", "kesa-gatame", "juji-gatame", "gari-kari", "tomoe-nage"]
    items = [row_li(pages[s].name, pages[s].english, pages[s].belt, pages[s].path) for s in picks if s in pages]
    return ('<ul class="rows cols">\n' + "\n".join(items) + "\n</ul>\n"
            f'<p class="more"><a class="btn paper" href="/glossary/">Browse all {len(pages)} pages of the glossary</a></p>')


def sync_hand_pages(pages):
    for rel in HAND_PAGES:
        path = ROOT / rel
        text = path.read_text()
        url_path = "/" + rel.replace("index.html", "") if rel != "404.html" else "/404"
        text = replace_block(text, "common-head", common_head(), url_path)
        text = replace_block(text, "header", header(url_path), url_path)
        text = replace_block(text, "footer", footer(), url_path)
        if rel == "index.html":
            text = replace_block(text, "app-facts", app_facts_block(), url_path)
            text = replace_block(text, "glossary-teaser", teaser_block(pages), url_path)
        text = set_play_links(set_store_links(text))
        path.write_text(text)


def set_store_links(text):
    """Every link with data-ct="campaign" gets app_store_url(campaign), whatever the attribute order."""
    def fix(m):
        tag = m.group(0)
        campaign = re.search(r'\sdata-ct="([a-z0-9-]+)"', tag).group(1)
        return re.sub(r'\shref="[^"]*"', f' href="{e(app_store_url(campaign))}"', tag, count=1)
    return re.sub(r'<a\b[^>]*\sdata-ct="[a-z0-9-]+"[^>]*>', fix, text)


def set_play_links(text):
    """Every link with data-play="campaign" gets play_store_url(campaign), like set_store_links."""
    def fix(m):
        tag = m.group(0)
        campaign = re.search(r'\sdata-play="([a-z0-9-]+)"', tag).group(1)
        return re.sub(r'\shref="[^"]*"', f' href="{e(play_store_url(campaign))}"', tag, count=1)
    return re.sub(r'<a\b[^>]*\sdata-play="[a-z0-9-]+"[^>]*>', fix, text)


# ─── Sitemap ────────────────────────────────────────────────────────────────

def write_sitemap(paths_and_files):
    today = datetime.date.today().isoformat()
    old = json.loads(LASTMOD.read_text()) if LASTMOD.exists() else {}
    new = {}
    entries = []
    for url_path, file in paths_and_files:
        text = (ROOT / file).read_text()
        # Only the page's own content counts: its title, description and <main>.
        # The shared header and footer, the stylesheet's version, App Store links
        # and the "checked" date of the app facts don't move its date.
        title = re.search(r"<title>.*?</title>", text, re.S)
        description = re.search(r'<meta name="description"[^>]*>', text)
        main = re.search(r"<main\b.*?</main>", text, re.S)
        body = "".join(m.group(0) for m in (title, description, main) if m)
        body = re.sub(r'href="https://apps\.apple\.com/[^"]*"', "", body)
        digest = hashlib.sha256(body.encode()).hexdigest()[:16]
        date = old[url_path]["date"] if url_path in old and old[url_path]["hash"] == digest else today
        new[url_path] = {"hash": digest, "date": date}
        entries.append(f"  <url><loc>{SITE}{url_path}</loc><lastmod>{date}</lastmod></url>")
    LASTMOD.write_text(json.dumps(new, indent=1, sort_keys=True) + "\n")
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(entries) + "\n</urlset>\n")


# ─── Checks ─────────────────────────────────────────────────────────────────

def check_links(files):
    """Every internal link and #anchor in the site points at something."""
    ids = {}
    for f in files:
        text = (ROOT / f).read_text()
        url = "/" + f.replace("index.html", "")
        ids[url] = set(re.findall(r'\sid="([^"]+)"', text))
    problems = []
    for f in files:
        text = (ROOT / f).read_text()
        here = "/" + f.replace("index.html", "")
        for href in re.findall(r'href="([^"]+)"', text):
            if href.startswith(("http", "mailto:", "/assets/")):
                continue
            target, _, anchor = href.partition("#")
            target = target or here
            if target not in ids:
                problems.append(f"{f}: {href} (no such page)")
            elif anchor and anchor not in ids[target]:
                problems.append(f"{f}: {href} (no #{anchor})")
    return problems


def check_font(files):
    """Characters set in Mincho that the font subset in assets/fonts lacks."""
    have = set(chr(c) for c in range(0x20, 0x7F)) | set("‘’“”–—…·•→×é畳審白赤黄橙緑青茶黒帯初段投技抑込関節絞受身始め ")
    missing = set()
    for f in files:
        text = (ROOT / f).read_text()
        text = re.sub(r"<footer class=\"site-footer.*?</footer>", "", text, flags=re.S)   # set in the sans
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
        missing |= {c for c in text if c not in have and not c.isspace()}
    return missing


def refresh_app_facts():
    url = f"https://itunes.apple.com/lookup?id={APP_ID}&country=gb"
    with urllib.request.urlopen(url, timeout=20) as r:
        result = json.load(r)["results"][0]
    facts = json.loads(FACTS.read_text())
    for key in ("trackName", "price", "currency", "averageUserRating", "userRatingCount", "minimumOsVersion",
                "version", "genres"):
        facts[key] = result.get(key)
    if isinstance(facts["price"], float) and facts["price"].is_integer():
        facts["price"] = int(facts["price"])  # the lookup sometimes says 0.0; keep the page's "0"
    facts["checked"] = datetime.date.today().isoformat()
    FACTS.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n")
    print(f"App Store: {facts['averageUserRating']} from {facts['userRatingCount']} ratings, "
          f"price {facts['price']} {facts['currency']} (checked {facts['checked']})")


PART_MEANING = {}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--refresh-app-facts", action="store_true")
    parser.add_argument("--release", action="store_true",
                        help="fail if a page still has a placeholder such as [the day Tatami 2.0 goes live]")
    args = parser.parse_args()
    if args.refresh_app_facts:
        refresh_app_facts()

    data = json.loads(DATA.read_text())
    pages, by_name, rows = build_glossary(data)
    for page in pages.values():
        if page.topic == "name-part":
            for spelling in page.name.split("/"):
                PART_MEANING[spelling.strip().lower()] = (page.english.split(" (")[0].lower(), page)
    for page in pages.values():
        describe(page)

    # Remove the pages of terms the app no longer has: only folders holding
    # nothing but a page this script wrote.
    out_dir = ROOT / "glossary"
    keep = {p.slug for p in pages.values()}
    if out_dir.exists():
        for d in out_dir.iterdir():
            page_file = d / "index.html"
            if (d.is_dir() and d.name not in keep and [f.name for f in d.iterdir()] == ["index.html"]
                    and GENERATED in page_file.read_text()):
                shutil.rmtree(d)
                print(f"removed /glossary/{d.name}/ (no longer in the app's content)")
    out_dir.mkdir(exist_ok=True)
    (out_dir / "index.html").write_text(index_page(pages, rows))
    for page in pages.values():
        (out_dir / page.slug).mkdir(exist_ok=True)
        (out_dir / page.slug / "index.html").write_text(term_page(page, pages))

    sync_hand_pages(pages)

    glossary_files = ["glossary/index.html"] + [f"glossary/{p.slug}/index.html"
                                                for p in sorted(pages.values(), key=lambda p: p.slug)]
    listed = [("/", "index.html"), ("/glossary/", "glossary/index.html")]
    listed += [(p.path, f"glossary/{p.slug}/index.html") for p in sorted(pages.values(), key=lambda p: p.slug)]
    listed += [("/support/", "support/index.html"), ("/privacy/", "privacy/index.html"), ("/delete-account/", "delete-account/index.html"), ("/terms/", "terms/index.html")]
    listed += [("/kafeel/", "kafeel/index.html"), ("/kafeel/support/", "kafeel/support/index.html"), ("/kafeel/privacy/", "kafeel/privacy/index.html")]
    write_sitemap(listed)

    all_files = HAND_PAGES + glossary_files
    problems = check_links(all_files)
    for p in problems[:40]:
        print("link:", p, file=sys.stderr)
    missing = check_font(glossary_files + ["index.html"])
    if missing:
        print("not in the Mincho subset:", " ".join(sorted(missing)), file=sys.stderr)
    print(f"{len(pages)} glossary pages, {len(rows)} index rows, sitemap {len(listed)} URLs"
          + (f", {len(problems)} link problems" if problems else ""))

    # Words in square brackets are for filling in before a release, like the
    # privacy page's "Last updated [the day Tatami 2.0 goes live]".
    placeholders = [(f, m) for f in HAND_PAGES
                    for m in re.findall(r"\[(?:the day|date|YOUR)[^\]]*\]", (ROOT / f).read_text())]
    for f, m in placeholders:
        print(f"{'NOT READY' if args.release else 'to fill in before release'}: {f} has {m}", file=sys.stderr)
    return 1 if problems or (args.release and placeholders) else 0


if __name__ == "__main__":
    sys.exit(main())
