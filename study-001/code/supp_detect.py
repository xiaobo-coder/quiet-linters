"""Regex detectors for Python static-analysis suppressions in single source lines.

Frozen with DESIGN.md (see SHA256SUMS). Pure functions, no I/O.

Each detected suppression is a dict:
  kind:   noqa | ruff_file_noqa | type_ignore | mypy_file_ignore | pyright_ignore |
          pylint | nosec | pragma_no_cover (control, not a static-analysis suppression)
  tool:   ruff/flake8 | mypy | pyright | pylint | bandit | coverage
  codes:  tuple of sorted, upper/lower-normalised rule codes ('' = none given)
  coded:  True if at least one rule code is given and none of them is 'all'
  scope:  line | block | file
  broad:  True if not coded OR scope in {block, file}
"""
import re

_CODE_FLAKE = r"[A-Za-z]+[0-9]+"
# '# noqa' / '# noqa: E501, F401' (flake8 and ruff; case-insensitive marker)
RE_NOQA = re.compile(
    r"#\s*noqa(?![\w-])(?:\s*:\s*(?P<codes>" + _CODE_FLAKE + r"(?:[\s,]+" + _CODE_FLAKE + r")*))?",
    re.IGNORECASE)
# file-level '# ruff: noqa' / '# flake8: noqa' (optionally with codes)
RE_FILE_NOQA = re.compile(
    r"#\s*(?:ruff|flake8)\s*:\s*noqa(?![\w-])(?:\s*:\s*(?P<codes>" + _CODE_FLAKE + r"(?:[\s,]+" + _CODE_FLAKE + r")*))?",
    re.IGNORECASE)
# '# type: ignore' / '# type: ignore[attr-defined, misc]'
RE_TYPE_IGNORE = re.compile(r"#\s*type\s*:\s*ignore(?![\w-])(?:\[(?P<codes>[^\]]*)\])?")
RE_MYPY_FILE = re.compile(r"#\s*mypy\s*:\s*ignore-errors\b")
RE_PYRIGHT = re.compile(r"#\s*pyright\s*:\s*ignore(?![\w-])(?:\[(?P<codes>[^\]]*)\])?")
# '# pylint: disable=a,b' / disable-next / disable-line / skip-file
RE_PYLINT = re.compile(
    r"#\s*pylint\s*:\s*(?P<verb>disable-next|disable-line|disable|skip-file)\b(?:\s*=\s*(?P<codes>[\w\-]+(?:\s*,\s*[\w\-]+)*))?")
RE_NOSEC = re.compile(r"#\s*nosec\b(?:\s*:?\s*(?P<codes>[Bb]\d{3}(?:[\s,]+[Bb]\d{3})*))?")
RE_PRAGMA = re.compile(r"#\s*pragma\s*:\s*no\s*cover\b", re.IGNORECASE)

ALL_KINDS = ("noqa", "ruff_file_noqa", "type_ignore", "mypy_file_ignore", "pyright_ignore",
             "pylint", "nosec", "pragma_no_cover")
SA_KINDS = ALL_KINDS[:-1]  # static-analysis suppressions (pragma_no_cover is a control)


def _split(codes, upper):
    if not codes:
        return ()
    parts = [p.strip() for p in re.split(r"[\s,]+", codes) if p.strip()]
    parts = [p.upper() if upper else p.lower() for p in parts]
    return tuple(sorted(set(parts)))


def _code_before(line, start):
    """True if there is non-whitespace code before the comment at `start`."""
    return line[:start].strip() != ""


def detect(line):
    """Return a list of suppressions found in one source line (without diff prefix)."""
    out = []
    file_noqa_spans = []
    for m in RE_FILE_NOQA.finditer(line):
        codes = _split(m.group("codes"), True)
        out.append(dict(kind="ruff_file_noqa", tool="ruff/flake8", codes=codes, coded=bool(codes), scope="file"))
        file_noqa_spans.append(m.span())
    for m in RE_NOQA.finditer(line):
        # skip the 'noqa' that is part of a '# ruff: noqa' match (different '#', so finditer does not overlap
        # unless the file form starts at the same '#'); RE_NOQA needs '#\s*noqa', which the file form lacks.
        codes = _split(m.group("codes"), True)
        out.append(dict(kind="noqa", tool="ruff/flake8", codes=codes, coded=bool(codes), scope="line"))
    for m in RE_TYPE_IGNORE.finditer(line):
        codes = _split(m.group("codes"), False)
        out.append(dict(kind="type_ignore", tool="mypy", codes=codes, coded=bool(codes), scope="line"))
    for m in RE_MYPY_FILE.finditer(line):
        out.append(dict(kind="mypy_file_ignore", tool="mypy", codes=(), coded=False, scope="file"))
    for m in RE_PYRIGHT.finditer(line):
        codes = _split(m.group("codes"), False)
        out.append(dict(kind="pyright_ignore", tool="pyright", codes=codes, coded=bool(codes), scope="line"))
    for m in RE_PYLINT.finditer(line):
        verb = m.group("verb")
        codes = _split(m.group("codes"), False)
        if verb == "skip-file":
            scope, codes = "file", ()
        elif verb in ("disable-next", "disable-line"):
            scope = "line"
        else:  # 'disable': trailing comment -> that line; own line -> rest of block/module
            scope = "line" if _code_before(line, m.start()) else "block"
        coded = bool(codes) and "all" not in codes
        out.append(dict(kind="pylint", tool="pylint", codes=codes, coded=coded, scope=scope, verb=verb))
    for m in RE_NOSEC.finditer(line):
        codes = _split(m.group("codes"), True)
        out.append(dict(kind="nosec", tool="bandit", codes=codes, coded=bool(codes), scope="line"))
    for m in RE_PRAGMA.finditer(line):
        out.append(dict(kind="pragma_no_cover", tool="coverage", codes=(), coded=False,
                        scope="line" if _code_before(line, m.start()) else "block"))
    for s in out:
        s["broad"] = (not s["coded"]) or s["scope"] in ("block", "file")
    return out


def is_python_path(path):
    return isinstance(path, str) and (path.endswith(".py") or path.endswith(".pyi"))


def iter_patch_lines(patch):
    """Yield (sign, text, old_lineno, new_lineno) for '+'/'-' lines of a unified-diff patch."""
    if not patch:
        return
    old = new = 0
    hunk = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    for raw in patch.split("\n"):
        if raw.startswith("@@"):
            m = hunk.match(raw)
            if m:
                old, new = int(m.group(1)), int(m.group(2))
            continue
        if raw.startswith("+++") or raw.startswith("---"):
            # GitHub per-file patches have no file headers; a real '+++' line is code starting with '++'.
            pass
        if raw.startswith("+"):
            yield "+", raw[1:], None, new
            new += 1
        elif raw.startswith("-"):
            yield "-", raw[1:], old, None
            old += 1
        elif raw.startswith("\\"):
            continue
        else:
            old += 1
            new += 1


def key_of(path, s):
    """Aggregation key used for PR-level net counting (carried-over suppressions cancel)."""
    return (path, s["kind"], s["scope"], ",".join(s["codes"]))
