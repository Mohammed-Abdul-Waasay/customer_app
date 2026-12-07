"""Copy only browser assets into Vercel's public output directory."""
from pathlib import Path
from shutil import copyfile


ROOT = Path(__file__).resolve().parent.parent


def main():
    output = ROOT / "public"
    output.mkdir(exist_ok=True)
    for filename in ("index.html", "app.js", "style.css"):
        copyfile(ROOT / filename, output / filename)


if __name__ == "__main__":
    main()
