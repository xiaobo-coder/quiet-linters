import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from supp_detect import detect, iter_patch_lines

def k(line):
    return [(s["kind"], s["codes"], s["coded"], s["scope"], s["broad"]) for s in detect(line)]

CASES = [
    ("import os  # noqa", [("noqa", (), False, "line", True)]),
    ("import os  # NOQA:F401", [("noqa", ("F401",), True, "line", False)]),
    ("x = 1  # noqa: E501, F841", [("noqa", ("E501", "F841"), True, "line", False)]),
    ("# ruff: noqa", [("ruff_file_noqa", (), False, "file", True)]),
    ("# flake8: noqa: E501", [("ruff_file_noqa", ("E501",), True, "file", True)]),
    ("x = f()  # type: ignore", [("type_ignore", (), False, "line", True)]),
    ("x = f()  # type: ignore[attr-defined, misc]", [("type_ignore", ("attr-defined", "misc"), True, "line", False)]),
    ("# mypy: ignore-errors", [("mypy_file_ignore", (), False, "file", True)]),
    ("x = f()  # pyright: ignore[reportGeneralTypeIssues]", [("pyright_ignore", ("reportgeneraltypeissues",), True, "line", False)]),
    ("except Exception:  # pylint: disable=broad-except", [("pylint", ("broad-except",), True, "line", False)]),
    ("    # pylint: disable=too-many-locals,invalid-name", [("pylint", ("invalid-name", "too-many-locals"), True, "block", True)]),
    ("# pylint: disable-next=W0718", [("pylint", ("w0718",), True, "line", False)]),
    ("# pylint: skip-file", [("pylint", (), False, "file", True)]),
    ("x = 1  # pylint: disable=all", [("pylint", ("all",), False, "line", True)]),
    ("subprocess.call(cmd, shell=True)  # nosec", [("nosec", (), False, "line", True)]),
    ("subprocess.call(cmd, shell=True)  # nosec B602", [("nosec", ("B602",), True, "line", False)]),
    ("if x:  # pragma: no cover", [("pragma_no_cover", (), False, "line", True)]),
    ("x = f()  # type: ignore[attr-defined]  # noqa: E501",
        [("noqa", ("E501",), True, "line", False), ("type_ignore", ("attr-defined",), True, "line", False)]),
    ("x = 'type: ignore'", []),
    ("# noqa-ish comment noqa", []),
    ("x = 1  # typed: ignored", []),
]

def test_cases():
    for line, exp in CASES:
        got = k(line)
        assert sorted(got) == sorted(exp), (line, got, exp)

def test_patch_lines():
    p = "@@ -10,3 +10,4 @@ def f():\n a\n-b  # noqa\n+b  # noqa: E501\n+c\n d"
    got = list(iter_patch_lines(p))
    assert got == [("-", "b  # noqa", 11, None), ("+", "b  # noqa: E501", None, 11), ("+", "c", None, 12)], got

if __name__ == "__main__":
    test_cases(); test_patch_lines(); print("all tests passed", len(CASES) + 1)
