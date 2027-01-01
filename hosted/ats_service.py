"""Local adapter. The release builder replaces this with the canonical scorer."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.services.ats_service import score_resume  # noqa: E402

__all__ = ["score_resume"]
