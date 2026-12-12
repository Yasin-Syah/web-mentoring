import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
AI_ENGINE_ROOT = REPO_ROOT / "services" / "ai-engine"

if str(AI_ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ENGINE_ROOT))

os.environ.setdefault("VERCEL", "1")
os.environ.setdefault("OMR_LAYOUT_PATH", str(REPO_ROOT / "shared" / "omr_layout_v1.json"))

from app.main import app  # noqa: E402, F401
