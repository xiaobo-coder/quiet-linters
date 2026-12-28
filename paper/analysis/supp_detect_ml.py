"""Regex detectors for static-analysis suppressions in TypeScript/JavaScript, Go, Java and Rust source lines
(post hoc round K). Same dict schema as study-001/code/supp_detect.py:
  kind, tool, codes (tuple), coded (a rule is named and none is 'all'/'warnings'), scope (line | block | file),
  broad = not coded or scope in {block, file}; strict = the tool reports the directive if it suppresses nothing.
Coverage and formatter pragmas (istanbul/c8 ignore, prettier-ignore, gofmt) are not counted. Pure functions, no I/O.
"""
import re

LANG_EXT = {"ts": (".ts", ".tsx", ".mts", ".cts"), "js": (".js", ".jsx", ".mjs", ".cjs"), "go": (".go",),
            "java": (".java",), "rust": (".rs",)}


def lang_of(path):
    if not isinstance(path, str):
        return None
    p = path.lower()
    if p.endswith(".d.ts"):
        return "ts"
    for lang, exts in LANG_EXT.items():
        if p.endswith(exts):
            return lang
    return None


def _codes(s, lower=True, sep=r"[\s,]+"):
    if not s:
        return ()
    parts = [x.strip().strip("\"'") for x in re.split(sep, s) if x.strip().strip("\"'")]
    return tuple(sorted({x.lower() if lower else x for x in parts}))


def _before(line, start):
    return line[:start].strip() != ""


# TypeScript / JavaScript
RE_TS = re.compile(r"(?://|/\*+|\*)\s*@ts-(?P<v>ignore|expect-error|nocheck)\b")
RE_ESLINT = re.compile(r"(?://|/\*+)\s*eslint-disable(?P<v>-next-line|-line)?(?![\w-])(?P<rules>[^\n]*)")
RE_TSLINT = re.compile(r"(?://|/\*+)\s*tslint:disable(?P<v>-next-line|-line)?(?::(?P<rules>[^\n*]*))?")
RE_BIOME = re.compile(r"//\s*biome-ignore(?P<v>-all|-start)?\s+(?P<rules>[\w/,\s()]+?)\s*:")
# Go
RE_NOLINT = re.compile(r"//\s*nolint(?![\w-])(?::(?P<rules>[\w,\-./]+))?")
RE_GOLINT = re.compile(r"//\s*lint:(?P<v>ignore|file-ignore)\s+(?P<rules>[\w,]+)")
RE_NOSEC_GO = re.compile(r"//\s*#?nosec\b(?P<rules>(?:\s+G\d{3})*)")
# Java
RE_SUPPRESS = re.compile(r"@SuppressWarnings\s*\((?P<args>[^)]*)\)")
RE_SUPPRESS_FB = re.compile(r"@SuppressFBWarnings\s*(?:\((?P<args>[^)]*)\))?")
RE_NOSONAR = re.compile(r"//\s*NOSONAR\b")
RE_NOPMD = re.compile(r"//\s*NOPMD\b")
RE_CHECKSTYLE = re.compile(r"(?://|/\*)\s*CHECKSTYLE[:.]OFF\b(?::?\s*(?P<rules>\w+))?", re.I)
RE_NOINSPECTION = re.compile(r"//\s*noinspection\s+(?P<rules>[\w,\s]+)")
# Rust
RE_ALLOW = re.compile(r"#(?P<inner>!?)\[\s*(?P<v>allow|expect)\s*\((?P<lints>[^)]*)\)\s*\]")


def _mk(out, kind, tool, codes, scope, strict=False, blanket_words=()):
    coded = bool(codes) and not any(c in blanket_words for c in codes)
    out.append(dict(kind=kind, tool=tool, codes=codes, coded=coded, scope=scope, strict=strict,
                    broad=(not coded) or scope in ("block", "file")))


def detect_ml(line, lang):
    out = []
    if lang in ("ts", "js"):
        for m in RE_TS.finditer(line):
            v = m.group("v")
            _mk(out, "ts_" + v.replace("-", "_"), "tsc", (), "file" if v == "nocheck" else "line",
                strict=(v == "expect-error"))
        for m in RE_ESLINT.finditer(line):
            v = m.group("v") or ""
            rules = m.group("rules").split("--")[0].split("*/")[0]
            codes = _codes(rules)
            scope = "line" if v else ("line" if _before(line, m.start()) else "block")
            _mk(out, "eslint_disable" + v.replace("-", "_"), "eslint", codes, scope)
        for m in RE_TSLINT.finditer(line):
            v = m.group("v") or ""
            _mk(out, "tslint_disable", "tslint", _codes(m.group("rules")), "line" if v else "block")
        for m in RE_BIOME.finditer(line):
            v = m.group("v") or ""
            codes = tuple(c for c in _codes(m.group("rules")) if c not in ("lint",))
            _mk(out, "biome_ignore", "biome", codes, "file" if v == "-all" else ("block" if v == "-start" else "line"))
    elif lang == "go":
        for m in RE_NOLINT.finditer(line):
            codes = _codes(m.group("rules"))
            _mk(out, "nolint", "golangci-lint", codes, "line" if _before(line, m.start()) else "block",
                blanket_words=("all",))
        for m in RE_GOLINT.finditer(line):
            _mk(out, "lint_ignore", "staticcheck", _codes(m.group("rules")),
                "file" if m.group("v") == "file-ignore" else "line")
        for m in RE_NOSEC_GO.finditer(line):
            _mk(out, "nosec", "gosec", _codes(m.group("rules"), lower=False), "line")
    elif lang == "java":
        for m in RE_SUPPRESS.finditer(line):
            codes = _codes(re.sub(r"[{}]|value\s*=", " ", m.group("args")))
            _mk(out, "suppress_warnings", "javac/ide", codes, "block", blanket_words=("all",))
        for m in RE_SUPPRESS_FB.finditer(line):
            codes = _codes(re.sub(r"[{}]|value\s*=|justification\s*=\s*\"[^\"]*\"", " ", m.group("args") or ""))
            _mk(out, "suppress_fb", "spotbugs", codes, "block")
        for m in RE_NOSONAR.finditer(line):
            _mk(out, "nosonar", "sonar", (), "line")
        for m in RE_NOPMD.finditer(line):
            _mk(out, "nopmd", "pmd", (), "line")
        for m in RE_CHECKSTYLE.finditer(line):
            _mk(out, "checkstyle_off", "checkstyle", _codes(m.group("rules")), "block")
        for m in RE_NOINSPECTION.finditer(line):
            _mk(out, "noinspection", "intellij", _codes(m.group("rules")), "line")
    elif lang == "rust":
        for m in RE_ALLOW.finditer(line):
            codes = _codes(m.group("lints"))
            _mk(out, "allow" if m.group("v") == "allow" else "expect", "rustc/clippy", codes,
                "file" if m.group("inner") else "block", strict=(m.group("v") == "expect"),
                blanket_words=("warnings", "clippy::all"))
    return out


def key_of(path, s):
    return (path, s["kind"], s["scope"], ",".join(s["codes"]))
