#!/bin/zsh
# Renders the share images, assets/og.jpg and assets/og-glossary.jpg (1200 x 630),
# from home.html and glossary.html with the Mac's WebKit (render.swift). The
# pages are copied to a temp folder first, so WebKit only reads from there.
set -e
here="${0:A:h}"
root="${here:h:h}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/tools/og" "$work/assets/fonts"
cp "$here"/*.html "$here"/og.css "$work/tools/og/"
cp "$root"/assets/{paper.png,logo-light.png,icon.png} "$work/assets/"
cp "$root"/assets/fonts/*.woff2 "$work/assets/fonts/"
swiftc -O -o "$work/render" "$here/render.swift"
"$work/render" "$work/tools/og/home.html" "$work/og.png"
"$work/render" "$work/tools/og/glossary.html" "$work/og-glossary.png"
for n in og og-glossary; do sips -s format jpeg -s formatOptions 86 "$work/$n.png" --out "$root/assets/$n.jpg" >/dev/null; done
