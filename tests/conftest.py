import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "worker")]
os.environ.setdefault("DATABASE_URL", "postgresql://unused")
os.environ["DASHBOARD_USERS"] = "tester:test-password"
