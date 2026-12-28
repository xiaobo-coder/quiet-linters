#!/bin/sh
# Runs inside aidev-supp-checkers:1 with --network none. /snap/<side>/ holds the snapshot (read-only),
# /snap/<side>.files lists the files to check (one per line); results go to /out/<side>.<tool>.txt.
# Repository configuration is ignored by all three tools.
for side in base head; do
  [ -f /snap/$side.files ] || continue
  [ -s /snap/$side.files ] || continue
  cd /snap/$side || continue
  timeout 300 ruff check --isolated --no-cache --select ALL --output-format json $(cat /snap/$side.files) \
      > /out/$side.ruff.json 2> /out/$side.ruff.err; echo "$?" > /out/$side.ruff.rc
  : > /out/$side.mypy.txt
  for f in $(cat /snap/$side.files); do
    echo "### $f" >> /out/$side.mypy.txt
    timeout 120 mypy --config-file= --warn-unused-ignores --ignore-missing-imports --follow-imports=silent \
      --no-incremental --cache-dir=/dev/null --show-error-codes --no-error-summary --no-pretty "$f" >> /out/$side.mypy.txt 2>&1
    echo "### rc $?" >> /out/$side.mypy.txt
  done
  timeout 300 pylint --rcfile=/opt/empty-pylintrc --enable=all --persistent=n --score=n --jobs=1 \
      --output-format=parseable $(cat /snap/$side.files) > /out/$side.pylint.txt 2> /out/$side.pylint.err; echo "$?" > /out/$side.pylint.rc
done
echo done > /out/DONE
