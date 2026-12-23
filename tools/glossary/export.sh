#!/bin/zsh
# Rebuilds tools/glossary/terms.json from the Tatami app's content, the way
# the app's Tools/export-widget-moves.sh does: it compiles the app's
# Tatami/Content files for the Mac with export.swift and runs the result.
#
#   tools/glossary/export.sh [path to the Tatami app repo]
#
# The app repo defaults to ~/Documents/Tatami: content goes in on main and is
# merged into Tatami 2.0 from there, so main has it first. The commit it was
# read from is recorded in terms.json ("source"). Then run tools/build.py to
# write the glossary pages and the sitemap.
set -e
here="${0:A:h}"
app="${1:-$HOME/Documents/Tatami}"
content="$app/Tatami/Content"
[[ -f "$content/JudoTerm.swift" ]] || { echo "No Tatami/Content in $app" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Top-level code only compiles in a file called main.swift. The app's content
# leans on its theme and quiz model, so it's built the way the app's own
# Tools/export-widget-moves.sh does it: Mac Catalyst, with the export's stubs.
cp "$here/export.swift" "$work/main.swift"
sdk=$(xcrun --sdk macosx --show-sdk-path)
swiftc -O -target arm64-apple-ios26.0-macabi -sdk "$sdk" \
    -F "$sdk/System/iOSSupport/System/Library/Frameworks" \
    -I "$sdk/System/iOSSupport/usr/lib/swift" -L "$sdk/System/iOSSupport/usr/lib/swift" \
    -Xlinker -rpath -Xlinker /System/iOSSupport/usr/lib/swift \
    -o "$work/export" "$content"/*.swift "$app/Tatami/Theme.swift" "$app/Tatami/QuizModel.swift" \
    "$app/Tools/android-export/Stubs.swift" "$work/main.swift"
"$work/export" "$here/terms.json"

commit=$(git -C "$app" log -1 --format='%h %cs' -- Tatami/Content 2>/dev/null || true)
python3 - "$here/terms.json" "$commit" <<'PY'
import json, sys
path, commit = sys.argv[1], sys.argv[2]
d = json.load(open(path))
d["source"] = f"Tatami/Content at {commit}" if commit else "Tatami/Content"
with open(path, "w") as f:
    json.dump(d, f, indent=1, sort_keys=True, ensure_ascii=False)
    f.write("\n")
print(f"{len(d['terms'])} terms, {len(d['kodokan100'])} Kodokan techniques, "
      f"{len(d['danGrades'])} dan grade notes, from {d['source']} -> {path}")
PY
