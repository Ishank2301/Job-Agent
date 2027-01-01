"""Build a self-contained Vercel directory from an explicit release list."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    if any(entry.name != ".vercel" for entry in destination.iterdir()):
        raise ValueError("Use a fresh output directory")
    for name in ("main.py", "requirements.txt", "vercel.json"):
        shutil.copyfile(ROOT / "hosted" / name, destination / name)
    shutil.copytree(ROOT / "hosted/web", destination / "web", ignore=shutil.ignore_patterns(".env*", "*.map"))
    shutil.copyfile(ROOT / "backend/app/services/ats_service.py", destination / "ats_service.py")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
