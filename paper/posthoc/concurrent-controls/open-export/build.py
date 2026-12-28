"""Pack the standalone GitHub metadata exporter from the included sources."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

here = Path(__file__).resolve().parent
with ZipFile(here / "fetch-open-prs.pyz", "w", ZIP_DEFLATED) as bundle:
    for path in (here / "__main__.py", here.parent / "github_pr_frame.py", here.parent / "targets.csv"):
        bundle.write(path, path.name)
