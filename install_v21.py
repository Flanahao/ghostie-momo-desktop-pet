"""Guarded source upgrade; default is dry run. Existing assets/data are untouched.
Requires the V2 Preview API verified in the public main branch, Python 3.12+.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, shutil, sys, time
from pathlib import Path
from momo_v21.persistence import atomic_bytes

HERE=Path(__file__).resolve().parent
MARKER="# Ghostie Momo V2.1 integration"
class CompatibilityError(RuntimeError):pass

def require(ok,message):
    if not ok:raise CompatibilityError(message)

def cls(tree,name):
    found=[x for x in tree.body if isinstance(x,ast.ClassDef) and x.name==name]
    require(len(found)==1,f"Expected class {name}");return found[0]

def method(c,name):
    found=[x for x in c.body if isinstance(x,ast.FunctionDef) and x.name==name]
    require(len(found)==1,f"Expected {c.name}.{name}");return found[0]

def text_of(node):
    return ast.unparse(node)

def edit_lines(src,edits):
    lines=src.splitlines(keepends=True)
    for a,b,new in sorted(edits,reverse=True):lines[a:b]=[new]
    out="".join(lines);ast.parse(out);return out

def patch_pet(src):
    require(MARKER not in src,"V2.1 already installed")
    t=ast.parse(src);c=cls(t,"DesktopPetWindow")
    require([text_of(b) for b in c.bases]==["QWidget"],"Unexpected DesktopPetWindow base")
    for name in ("_on_tick","_v2_follow","_pick_next_behavior","_on_minute_tick","build_menu",
                 "toggle_pomodoro","_finish_pomodoro","play_manual_action","trigger_shy","trigger_pat",
                 "feed_snack","_on_plan_task_completed","_toggle_pin","set_click_through","cleanup",
                 "say","_schedule_next_ai","_check_fullscreen"):
        method(c,name)
    # Reject API drift rather than guessing.
    names=set(x.attr for x in ast.walk(c) if isinstance(x,ast.Attribute))
    for n in ("_pomodoro_end","_frame_timer","_hidden_by_fullscreen","_action_until",
              "_v2_occluders","_current_surface","profile_store","roam_enabled",
              "_fx","_fy","_dragging","renderer","_last_reminded_task_id"):
        require(n in names,f"Missing expected member {n}")
    move=method(c,"mouseMoveEvent")
    matches=[]
    for x in ast.walk(move):
        if isinstance(x,ast.If) and text_of(x.test)=="self._pomodoro_end is not None":
            if len(x.body)==2 and text_of(x.body[0])=="self._pomodoro_end = None" and isinstance(x.body[1],ast.Expr) and isinstance(x.body[1].value,ast.Call) and text_of(x.body[1].value.func)=="self.say" and not x.orelse:
                matches.append(x)
    require(len(matches)==1,"Drag-cancels-focus block has changed; review manually.")
    x=matches[0]
    line=src.splitlines(keepends=True)[c.lineno-1]
    require(line.strip()=="class DesktopPetWindow(QWidget):","Unexpected class header")
    out=edit_lines(src,[(x.lineno-1,x.end_lineno,""),
                        (c.lineno-1,c.lineno,"class _V21BaseDesktopPetWindow(QWidget):\n")])
    out=out.rstrip()+"\n\n"+MARKER+"\nfrom momo_v21.integration import V21Mixin\n\nclass DesktopPetWindow(V21Mixin, _V21BaseDesktopPetWindow):\n    pass\n"
    ast.parse(out);return out

def patch_store(src):
    require(MARKER not in src,"V2.1 storage already installed")
    t=ast.parse(src);p=cls(t,"DailyPlanStore");q=cls(t,"PetProfileStore")
    load=method(p,"_load_or_init");save=method(p,"_save")
    export=method(p,"export_markdown");qload=method(q,"_load");qsave=method(q,"save")
    first=load.body[0]
    require(isinstance(first,ast.If) and text_of(first.test)=="os.path.exists(self.json_path)","Plan loading API changed")
    require(len(save.body)==2 and isinstance(save.body[0],ast.With) and "json.dump(self._data" in text_of(save.body[0]) and text_of(save.body[1])=="self.export_markdown()","Plan save API changed")
    require(len(qsave.body)==1 and isinstance(qsave.body[0],ast.With) and "json.dump(self.data" in text_of(qsave.body[0]),"Profile save API changed")
    require(len(qload.body)==2 and isinstance(qload.body[0],ast.If) and text_of(qload.body[0].test)=="os.path.exists(self.json_path)" and text_of(qload.body[1])=="self.save()","Profile loading API changed")
    last=export.body[-1]
    require(isinstance(last,ast.With) and "self.md_path" in text_of(last) and "f.write" in text_of(last),"Markdown export API changed")
    futures=[x for x in t.body if isinstance(x,ast.ImportFrom) and x.module=="__future__"]
    insert=futures[-1].end_lineno if futures else 0
    a=save.body[0];b=qsave.body[0]
    edits=[
      (insert,insert,"\n"+MARKER+"\nfrom momo_v21.persistence import atomic_json, atomic_bytes, read_or_recover, valid_plan, valid_profile\n"),
      (first.lineno-1,first.end_lineno,'        loaded = read_or_recover(self.json_path, valid_plan)\n        if loaded is not None:\n            self._data.update(loaded)\n'),
      (a.lineno-1,a.end_lineno,'        atomic_json(self.json_path, self._data, valid_plan)\n'),
      (last.lineno-1,last.end_lineno,'        atomic_bytes(self.md_path, "\\n".join(lines).encode("utf-8"))\n'),
      (qload.body[0].lineno-1,qload.body[-1].end_lineno,'        loaded = read_or_recover(self.json_path, valid_profile)\n        if loaded is not None:\n            self.data.update(loaded)\n        self.save()\n'),
      (b.lineno-1,b.end_lineno,'        atomic_json(self.json_path, self.data, valid_profile)\n')]
    return edit_lines(src,edits)

def sha(b):return hashlib.sha256(b).hexdigest()
def plan(repo):
    for n in ("main.py","pet_window.py","state_store.py","momo_v2/qt_renderer.py","momo_v2/win_native.py"):
        require((repo/n).is_file(),f"Missing {n}: choose the V2 repository root.")
    require(not (repo/"momo_v21").exists(),"momo_v21 already exists. Review/rollback before reinstalling.")
    changes={}
    for n,patch in (("pet_window.py",patch_pet),("state_store.py",patch_store)):
        raw=(repo/n).read_bytes()
        new=patch(raw.decode("utf-8-sig")).encode("utf-8")
        changes[n]=(raw,new)
    for file in sorted((HERE/"momo_v21").glob("*.py")):
        changes["momo_v21/"+file.name]=(None,file.read_bytes())
    return changes

def apply(repo,changes,backup):
    require(not backup.exists(),"Backup destination already exists")
    backup.mkdir(parents=True)
    info={"repo":str(repo),"files":{}}
    for name,(old,new) in changes.items():
        info["files"][name]={"before":sha(old) if old is not None else None,"after":sha(new)}
        if old is not None:atomic_bytes(backup/"original"/name,old)
    atomic_bytes(backup/"manifest.json",json.dumps(info,indent=2).encode())
    # Check for edits between planning and writing. Never overwrite a modified checkout.
    for name,(old,new) in changes.items():
        f=repo/name
        require((f.read_bytes() if f.is_file() else None)==old,f"Changed during install: {name}")
    done=[]
    try:
        for name,(old,new) in changes.items():
            atomic_bytes(repo/name,new);done.append(name)
    except Exception:
        for name in reversed(done):
            old=changes[name][0]
            if old is None:(repo/name).unlink(missing_ok=True)
            else:atomic_bytes(repo/name,old)
        raise
    print("Installed V2.1. Original source backup:",backup)

def rollback(repo,backup):
    info=json.loads((backup/"manifest.json").read_text(encoding="utf-8"))
    require(Path(info["repo"]).resolve()==repo,"Backup belongs to another repository")
    # Preflight all hashes before touching anything.
    for name,v in info["files"].items():
        f=(repo/name).resolve()
        require(f.is_relative_to(repo) and f.is_file() and sha(f.read_bytes())==v["after"],f"Installed file changed: {name}; merge manually.")
        if v["before"] is not None:
            orig=backup/"original"/name
            require(orig.is_file() and sha(orig.read_bytes())==v["before"],f"Backup damaged: {name}")
    for name,v in info["files"].items():
        if v["before"] is None:(repo/name).unlink()
        else:atomic_bytes(repo/name,(backup/"original"/name).read_bytes())
    package=repo/"momo_v21"
    if (package/"__pycache__").is_dir():
        # Delete only interpreter-generated cache files.
        for f in (package/"__pycache__").glob("*.pyc"):f.unlink()
        try:(package/"__pycache__").rmdir()
        except OSError:pass
    try:package.rmdir()
    except OSError:pass
    print("Restored source. Data and new profile fields were intentionally not rolled back.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--backup-dir",type=Path)
    p.add_argument("--rollback",type=Path)
    a=p.parse_args();repo=a.repo.resolve()
    if a.rollback:
        if a.apply:p.error("Choose apply or rollback")
        rollback(repo,a.rollback.resolve());return
    changes=plan(repo)
    print("Compatible source structure. Planned files:",*changes,sep="\n  ")
    if not a.apply:
        print("Dry run only; no files changed. Stop desktop pet, back up data/, then add --apply.")
        return
    backup=(a.backup_dir or repo.parent/(repo.name+"_v21_backup_"+time.strftime("%Y%m%d_%H%M%S"))).resolve()
    require(not backup.is_relative_to(repo),"Keep backup outside repository")
    apply(repo,changes,backup)
    print("Start the original main.py as usual. Use original shortcuts.")
if __name__=="__main__":
    try:main()
    except CompatibilityError as e:
        print("Compatibility check failed:",e,file=sys.stderr);raise SystemExit(2)
