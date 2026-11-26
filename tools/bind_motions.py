"""Register design motions into a REAL exported Cubism model after its parameters are bound."""
import argparse,json,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from momo_v2.live2d_model import inspect_model

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("model",type=Path)
    ap.add_argument("--confirm-bound",action="store_true",
                    help="Confirm all used parameter IDs are present and rigged in the real model.")
    args=ap.parse_args()
    if not args.confirm_bound:ap.error("Bind/verify parameters in Cubism first; then use --confirm-bound.")
    p=args.model.resolve()
    data=inspect_model(p)
    target=p.parent/"momo_v2_motions"
    backup=p.with_name(p.name+".before_momo_v2.bak")
    if not backup.exists():shutil.copy2(p,backup)
    target.mkdir(exist_ok=True)
    groups=data["FileReferences"].setdefault("Motions",{})
    for src in sorted((ROOT/"live2d/motions").glob("*.motion3.json")):
        dest=target/src.name
        shutil.copy2(src,dest)
        group=src.name.split(".")[0]
        groups[group]=[{"File":dest.relative_to(p.parent).as_posix(),"FadeInTime":.15,"FadeOutTime":.15}]
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
    tmp.replace(p)
    inspect_model(p)
    print(f"Registered {len(groups)} motion groups. Backup: {backup}")
if __name__=="__main__":main()
