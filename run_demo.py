"""Generate a new synthetic case, drawings and five Word booklets in one directory."""

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build"))
    args = parser.parse_args()
    out = args.out.resolve()
    demo, books = out / "demo", out / "books"
    if books.exists() or demo.exists():
        parser.error("Existing demo or books directory. Use --out with a new folder.")
    plan = demo / "section-plan.json"
    scripts = ROOT / "skills/cn-patent-draft/scripts"
    run("examples/demo/make_demo.py", "--out", demo)
    run("skills/patent-sections/scripts/pfk_section.py", plan, "--out", demo / "plates",
        "--dpi", "300", "--book-images")
    run("tests/check_demo.py", demo)
    run(scripts / "compose.py", "examples/demo/draft.json", plan, "--out", books,
        "--plates", demo / "plates")
    run(scripts / "audit_books.py", books)
    print(books / "combined.docx")
    print(demo / "plates/figures.pdf")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
