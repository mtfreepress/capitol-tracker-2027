"""Build the private Python 3.11+ CLI from an explicit source allowlist."""

from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def package(output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w") as archive:
        archive.writestr("__main__.py", "from transcripts.__main__ import main\nraise SystemExit(main())\n")
        for name in ("__init__.py", "__main__.py", "transport.py", "models.py"):
            archive.write(ROOT / "packages/transcripts" / name, "transcripts/" + name)


if __name__ == "__main__":
    package(ROOT / ".artifacts/private-cli/transcripts.pyz")
