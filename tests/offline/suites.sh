#!/bin/bash
# suites.sh OUT.tsv SUITE[:argument]...   Runs suites one after another (they share an index store that takes a file lock) under the S9 guard.
# Columns: suite, exit code, checks passed, checks failed, seconds. A log for each suite lies beside OUT.
cd "$(dirname "$0")/../.." || exit 9
OUT="$1"; shift; mkdir -p "$(dirname "$OUT")"; : > "$OUT"; LOGS="${OUT%.tsv}-logs"; mkdir -p "$LOGS"
for x in "$@"; do
  t=${x%%:*}; a=""; [ "$x" != "$t" ] && a=${x#*:}; s=$(date +%s)
  bash tests/offline/guarded.sh "$t" -m "tests.$t" $a > "$LOGS/$t.txt" 2>&1; c=$?
  printf "%s\t%s\t%s\t%s\t%s\n" "$x" $c "$(grep -cE '^ *(ok|PASS)\b' "$LOGS/$t.txt")" "$(grep -cE '^ *FAIL\b' "$LOGS/$t.txt")" $(( $(date +%s) - s )) >> "$OUT"
done
