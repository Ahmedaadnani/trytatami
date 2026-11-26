#!/bin/zsh
# Rebuilds tools/glossary/terms.json from the Tatami app's content, the way
# the app's Tools/export-widget-moves.sh does: it compiles the app's
# Tatami/Content files for the Mac with export.swift and runs the result.
#
#   tools/glossary/export.sh [path to the Tatami app repo]
#
# The app repo defaults to ~/Documents/Tatami. Then run tools/build.py to
# write the glossary pages and the sitemap.
set -e
here="${0:A:h}"
app="${1:-$HOME/Documents/Tatami}"
content="$app/Tatami/Content"
[[ -f "$content/JudoTerm.swift" ]] || { echo "No Tatami/Content in $app" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Top-level code only compiles in a file called main.swift.
cp "$here/export.swift" "$work/main.swift"
swiftc -O -o "$work/export" \
    "$content/JudoTerm.swift" "$content/KodokanVideos.swift" \
    "$content/MoveOfTheDay.swift" "$content/TechniqueBreakdowns.swift" \
    "$content/BlackBeltSyllabus.swift" "$content/BeltLesson.swift" \
    "$work/main.swift"
"$work/export" "$here/terms.json"

python3 - "$here/terms.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print(f"{len(d['terms'])} terms, {len(d['kodokan100'])} Kodokan techniques, "
      f"{len(d['danGrades'])} dan grade notes -> {sys.argv[1]}")
PY
