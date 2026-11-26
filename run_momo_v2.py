"""Launch V2 on top of an existing GitHub checkout without editing its source."""
import argparse, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,default=ROOT/"upstream")
    p.add_argument("--walk",choices=("interpolated","keys"),default="interpolated")
    p.add_argument("--live2d-model",type=Path)
    p.add_argument("--perf",action="store_true")
    args=p.parse_args()
    # Qt must not receive unknown launcher arguments.
    sys.argv=[sys.argv[0]]
    from momo_v2.bridge import install
    return install(ROOT,args.repo,args.walk,args.live2d_model,args.perf)()
if __name__=="__main__":
    raise SystemExit(main())
