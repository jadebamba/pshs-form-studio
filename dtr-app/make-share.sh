#!/bin/sh
# Build a zip you can hand to someone else.
#
#   ./make-share.sh              -> ../dtr-app-share.zip
#   ./make-share.sh /tmp/out.zip -> choose the path
#
# Left out: the local virtualenv, caches, and every PDF in tests/fixtures
# (those are real, filled DTRs — personal data that should not travel).
set -e
cd "$(dirname "$0")"

MODE="normal"
OUT="../dtr-app-share.zip"
case "$1" in
  --public) MODE="public" ;;
  "") ;;
  *) OUT="$1" ;;
esac

rm -f "$OUT"

if [ "$MODE" = "public" ]; then
  # copy the tree, replace the real names, then zip the copy
  TMP=$(mktemp -d)
  trap 'rm -rf "$TMP"' EXIT
  mkdir -p "$TMP/app"
  (cd . && tar -cf - \
      --exclude=.venv --exclude=__pycache__ --exclude=work \
      --exclude='*.pdf' --exclude='.DS_Store' --exclude='make-share.sh' .) \
      | (cd "$TMP/app" && tar -xf -)
  find "$TMP/app" -type f \( -name '*.json' -o -name '*.md' -o -name '*.py' \
        -o -name '*.html' -o -name '*.sh' -o -name '*.txt' \) -exec sed -i '' \
        -e "s/JADE F\\. BAMBA/EMPLOYEE NAME/g" \
        -e "s/NELVI ROSARY D\\. CAJES/IN CHARGE NAME/g" \
        -e "s/Jade Bamba/Employee Name/g" {} +
  (cd "$TMP/app" && zip -qr "$OLDPWD/$OUT" .)
  echo "wrote $OUT ($(du -h "$OUT" | cut -f1))  [names replaced]"
  unzip -Z1 "$OUT" | sed 's/^/  /'
  exit 0
fi

zip -qr "$OUT" . \
  -x "./.venv/*" \
  -x "*/__pycache__/*" \
  -x "./__pycache__/*" \
  -x "./work/*" \
  -x "*/__pycache__/*" \
  -x "./macapp/build/*" \
  -x "*/__pycache__/*" \
  -x "./tests/fixtures/*.pdf" \
  -x "*.DS_Store"

echo "wrote $OUT ($(du -h "$OUT" | cut -f1))"
echo
echo "contents:"
unzip -Z1 "$OUT" | sed 's/^/  /'

echo
echo "personal data still inside (check before publishing):"
hits=$(grep -rlE "JADE|NELVI|BAMBA|CAJES" . \
        --include="*.json" --include="*.md" --include="*.py" \
        --include="*.html" 2>/dev/null | grep -v "^./.venv" || true)
if [ -n "$hits" ]; then
  echo "$hits" | sed 's/^/  /'
  echo
  echo "  NOTE: tests/fixtures/nov-2026.json is an example recipe with real names."
  echo "        Delete it (or edit the names) if the zip goes outside your office;"
  echo "        the test suite then skips those checks instead of failing."
else
  echo "  none found"
fi
