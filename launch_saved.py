from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
if (ROOT / "main.py").is_file():
    sys.argv = [sys.argv[0], "--perf"]
    from main import main
    raise SystemExit(main())

p = ROOT / "repo_path.txt"
repo = p.read_text(encoding="utf-8-sig").strip() if p.is_file() else str(ROOT / "upstream")
sys.argv = [sys.argv[0], "--repo", repo, "--perf"]
from run_momo_v2 import main
raise SystemExit(main())
