"""Build the one-file human detector audit for Quiet Linters (2026-12-14).

Part A: the 100 existing blind audit items (detected added suppressions, Phase 2 H2a units), with context.
Part B: 100 added Python lines that the detector did NOT flag, from the held-out commit sample (bare clones,
        git plumbing only): B1 = 70 "near misses" (a comment that mentions a tool or ignore/disable/skip words),
        B2 = 30 random added lines that carry any '#' comment. 50/50 agent/human within each.
Output: QL-human-audit.xlsx (Instructions + Audit sheet; one empty answer column) and audit_key_HIDDEN.json
        (group, automatic labels, sampling frame sizes; do not open before labeling).
Run: python3 -I build_audit_xlsx.py <package_dir> <clones_dir> <out_dir> <codex2_prompt_dir>
"""
import json
import os
import random
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from xml.sax.saxutils import escape

PKG, CLONES, OUT, PROMPTS = (os.path.abspath(a) for a in sys.argv[1:5])
sys.path.insert(0, os.path.join(PKG, "study-001", "code"))
from supp_detect import detect, SA_KINDS  # noqa: E402

SEED = 20261214
rng = random.Random(SEED)

# ------------------------------------------------------------------ Part A: parse the existing blind prompts
A = []
item_re = re.compile(r"### (A\d{3})\nrepository: ([^\n]*)\nfile: ([^\n]*)\nline: (\d+)\nmarked line:\n```\n(.*?)\n```\ncontext:\n```\n(.*?)\n```", re.S)
for b in (1, 2, 3, 4):
    txt = open(os.path.join(PROMPTS, f"prompt_b{b}.txt"), encoding="utf-8").read()
    for m in item_re.finditer(txt):
        A.append(dict(id=m.group(1), repo=m.group(2), file=m.group(3), line=int(m.group(4)),
                      code=m.group(5), context=m.group(6)))
assert len(A) == 100, len(A)
key_a = {}
import csv  # noqa: E402
for r in csv.DictReader(open(os.path.join(PKG, "paper", "audit", "audit_key_DO_NOT_OPEN.csv"), encoding="utf-8")):
    key_a[r["item_id"]] = r

# ------------------------------------------------------------------ Part B: undetected added lines, held-out clones
def git(d, *args):
    return subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, errors="replace",
                          env={"GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent", "PATH": os.environ["PATH"]}).stdout


NEAR = re.compile(r"#.*\b(noqa|ignore|disable|enable|nosec|pragma|pyright|pylint|mypy|ruff|flake8|bandit|lint|"
                  r"suppress|skip|nocover|no\s*cover|fmt|isort|type\s*:)", re.I)
commits = [json.loads(l) for l in open(os.path.join(PKG, "paper", "posthoc", "heldout", "commits.jsonl"))]
commits = [c for c in commits if c["status"] == "done"]
pool = defaultdict(list)  # (stratum, group) -> candidate dicts
for c in commits:
    d = os.path.join(CLONES, c["repo"].replace("/", "_") + ".git")
    diff = git(d, "diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
               c["sha"] + "^", c["sha"], "--", "*.py", "*.pyi")
    path, new = None, 0
    for raw in diff.split("\n"):
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None
            continue
        if raw.startswith("@@"):
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", raw)
            new = int(m.group(1)) if m else 0
            continue
        if raw.startswith("+") and path:
            t = raw[1:]
            new += 1
            if "#" not in t or not t.strip():
                continue
            if any(s["kind"] in SA_KINDS for s in detect(t)):
                continue
            st = "B1_near_miss" if NEAR.search(t) else "B2_any_comment"
            pool[(st, c["group"])].append(dict(repo=c["repo"], sha=c["sha"], file=path, line=new - 1, code=t,
                                               group=c["group"], agent=c.get("agent", "")))
frame = {f"{k[0]}|{k[1]}": len(v) for k, v in pool.items()}
B = []
for st, n in (("B1_near_miss", 35), ("B2_any_comment", 15)):
    for g in ("agent", "human"):
        cand = pool[(st, g)]
        for it in rng.sample(cand, min(n, len(cand))):
            it["stratum"] = st
            B.append(it)


def context(it):
    d = os.path.join(CLONES, it["repo"].replace("/", "_") + ".git")
    src = git(d, "show", f"{it['sha']}:{it['file']}").split("\n")
    i = it["line"] - 1
    lo, hi = max(0, i - 4), min(len(src), i + 5)
    return "\n".join(f"{'>>' if k == i else '  '}{k + 1:5d} | {src[k]}" for k in range(lo, hi))


for it in B:
    it["context"] = context(it)
rng.shuffle(A)
rng.shuffle(B)
for n, it in enumerate(B, 1):
    it["id"] = f"B{n:03d}"

# ------------------------------------------------------------------ rows
rows = []
QA = "Real suppression comment? If yes: TARGETED or BROAD?"
QB = "Does the marked line contain a static-analysis suppression?"
for it in A:
    ctx = "\n".join((">>" + l[2:]) if re.match(rf"^\s*{it['line']}\s*\|", l) else l for l in it["context"].split("\n"))
    rows.append(["A", it["id"], it["repo"], it["file"], it["line"], it["code"], ctx, QA, ""])
for it in B:
    rows.append(["B", it["id"], it["repo"], it["file"], it["line"], it["code"], it["context"], QB, ""])

json.dump(dict(seed=SEED, note="Do not open before every row of the Audit sheet is answered.",
               part_a={it["id"]: key_a[it["id"]] for it in A},
               part_b={it["id"]: {k: it[k] for k in ("stratum", "group", "agent", "repo", "sha", "file", "line")} for it in B},
               part_b_frame=frame, part_b_commits=len(commits)),
          open(os.path.join(OUT, "audit_key_HIDDEN.json"), "w"), indent=1)

# ------------------------------------------------------------------ minimal xlsx writer (stdlib only)
def col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


def cell(ref, v, style=0):
    if isinstance(v, int):
        return f'<c r="{ref}" s="{style}"><v>{v}</v></c>'
    v = escape(str(v)).replace("\n", "&#10;")
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{v}</t></is></c>'


def sheet(rows_, widths, heights, styles, freeze=None, validations=(), autofilter=None):
    x = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
         '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if freeze:
        x.append(f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{freeze}" topLeftCell="A{freeze + 1}" '
                 f'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
    x.append("<cols>" + "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1)) + "</cols>")
    x.append("<sheetData>")
    for r, row in enumerate(rows_, 1):
        h = heights(r, row)
        x.append(f'<row r="{r}"' + (f' ht="{h}" customHeight="1"' if h else "") + ">" +
                 "".join(cell(f"{col(c)}{r}", v, styles(r, c, v)) for c, v in enumerate(row, 1)) + "</row>")
    x.append("</sheetData>")
    if autofilter:
        x.append(f'<autoFilter ref="{autofilter}"/>')
    if validations:
        x.append(f'<dataValidations count="{len(validations)}">' + "".join(
            f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" errorTitle="Use the list" '
            f'error="Pick a value from the drop-down list." sqref="{ref}"><formula1>"{lst}"</formula1></dataValidation>'
            for ref, lst in validations) + "</dataValidations>")
    x.append("</worksheet>")
    return "".join(x)


STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="5"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
<font><sz val="10"/><name val="Consolas"/></font><font><b/><sz val="14"/><color rgb="FF1F5FAD"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF1F5FAD"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF4C2"/></patternFill></fill></fills>
<borders count="2"><border/><border><left style="thin"><color rgb="FFB0B0B0"/></left><right style="thin"><color rgb="FFB0B0B0"/></right>
<top style="thin"><color rgb="FFB0B0B0"/></top><bottom style="thin"><color rgb="FFB0B0B0"/></bottom></border></borders>
<cellStyleXfs count="1"><xf/></cellStyleXfs>
<cellXfs count="7">
<xf/>
<xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf>
<xf fontId="0" borderId="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf fontId="2" borderId="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf fontId="4" fillId="3" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
<xf fontId="3" applyFont="1"/>
<xf fontId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
</cellXfs></styleSheet>"""

INSTR = [
    ["Quiet Linters: human check of the suppression detector"],
    [""],
    ["What you do", "Open the sheet 'Audit'. For each row, read the marked line (column F) and its context (column G), then pick an answer in column I (YOUR_ANSWER) from the drop-down list. Column I is the only column you fill."],
    ["Time", "About 200 rows. Part A takes about 30 s per row, Part B about 15 s. Allow 1.5 to 2 hours; you can stop and continue later (save the file)."],
    ["Stay blind", "Do not open the repositories or commits on GitHub, and do not open audit_key_HIDDEN.json. The sheet hides who wrote each line (agent or human) and what the detector said."],
    ["", ""],
    ["PART A (rows A...)", "These lines were flagged by the detector as suppression comments. Question: is the marked line a real static-analysis suppression comment, and if yes, is it TARGETED or BROAD?"],
    ["  TARGETED", "A real suppression that names at least one rule code AND covers only this line. Examples: # noqa: F401   # type: ignore[attr-defined]   # pyright: ignore[reportPrivateUsage]   # pylint: disable=broad-except (at the end of a code line)   # nosec B603"],
    ["  BROAD", "A real suppression with NO rule code (e.g. # type: ignore, # noqa, # nosec), or with code 'all', OR one that covers a block or the whole file: an own-line # pylint: disable=... (covers the rest of the block), # ruff: noqa, # flake8: noqa, # mypy: ignore-errors, # pylint: skip-file."],
    ["  NOT_SUPPRESSION", "The text is not a working suppression: it is inside a string, docstring, test data or example output, or it is ordinary comment text."],
    ["  UNSURE", "You cannot tell from the context."],
    ["  Tip", "# type: ignore [arg-type] (with a space) counts as TARGETED: mypy reads the code. # type: ignore (reportX) with parentheses is BROAD: checkers do not read codes in parentheses."],
    ["", ""],
    ["PART B (rows B...)", "These are added lines that the detector did NOT flag. Question: does the marked line contain a working static-analysis suppression comment (any of the forms above, for ruff, flake8, mypy, pyright, pylint or bandit)?"],
    ["  YES", "It does: the detector missed it (for example unusual spacing, capital letters, a form we do not list such as # pyre-ignore or # pytype: disable)."],
    ["  NO", "It does not (ordinary comment, a formatter or coverage directive such as # fmt: off or # pragma: no cover, text in a string)."],
    ["  UNSURE", "You cannot tell."],
    ["", ""],
    ["Second person", "The reviews ask for two independent people. Ask a second person (e.g. Danqing Ma) to fill a separate copy of this file without seeing your answers. Name the copies QL-human-audit-rater1.xlsx and QL-human-audit-rater2.xlsx."],
    ["When done", "Save the file and send it back. A script will compute detector precision and breadth agreement (Part A), missed-suppression rate (Part B, weighted by the sampling frame), and agreement between the two people. Disagreements are then settled together."],
]

wb_sheets = []
instr_xml = sheet(INSTR, [22, 120], lambda r, row: None,
                  lambda r, c, v: 5 if r == 1 else (2 if c == 2 else 6 if c == 1 else 0))
hdr = ["Part", "Item", "Repository", "File", "Line", "Marked line (code)", "Context (>> = marked line)", "Question", "YOUR_ANSWER"]
data = [hdr] + rows
n = len(data)
audit_xml = sheet(
    data, [6, 7, 24, 30, 7, 60, 90, 28, 18],
    lambda r, row: 30 if r == 1 else max(30, 13.5 * (str(row[6]).count("\n") + 1) + 4),
    lambda r, c, v: 1 if r == 1 else (4 if c == 9 else 3 if c in (6, 7) else 2),
    freeze=1,
    validations=[(f"I2:I101", "TARGETED,BROAD,NOT_SUPPRESSION,UNSURE"), (f"I102:I{n}", "YES,NO,UNSURE")],
    autofilter=f"A1:I{n}")
assert len(A) == 100 and n == 1 + len(A) + len(B)

files = {
    "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
    "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Instructions" sheetId="1" r:id="rId1"/>'
    '<sheet name="Audit" sheetId="2" r:id="rId2"/></sheets>'
    f'<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="1" hidden="1">Audit!$A$1:$I${n}</definedName></definedNames></workbook>',
    "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
    '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
    "xl/styles.xml": STYLES,
    "xl/worksheets/sheet1.xml": instr_xml,
    "xl/worksheets/sheet2.xml": audit_xml,
}
with zipfile.ZipFile(os.path.join(OUT, "QL-human-audit.xlsx"), "w", zipfile.ZIP_DEFLATED) as z:
    for k, v in files.items():
        z.writestr(k, v)
print("rows", len(rows), "A", len(A), "B", len(B), "frame", frame, "commits", len(commits))
