"""Atomic JSON with previous-version backup and fail-closed recovery."""
from pathlib import Path
import json, os, tempfile, uuid, math

class DataError(RuntimeError): pass

def valid_plan(d):
    if not isinstance(d,dict) or "days" not in d: return False
    days=d.get("days",{}); tpl=d.get("default_template",[])
    if not isinstance(days,dict) or not isinstance(tpl,list): return False
    return all(isinstance(k,str) and isinstance(v,list) and
        all(isinstance(x,dict) and isinstance(x.get("id"),str)
            and all(isinstance(x.get(f,""),str) for f in ("title","time_range","category"))
            for x in v) for k,v in days.items()) and all(isinstance(x,dict) for x in tpl)

def valid_profile(d):
    if not isinstance(d,dict) or not any(k in d for k in ("affection","hunger","study_minutes")): return False
    for k in ("hunger","affection","study_minutes","completed_tasks_total","scale","opacity"):
        if k in d:
            x=d[k]
            if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):return False
            if k in ("affection","study_minutes","completed_tasks_total") and (x<0 or int(x)!=x):return False
    if "v21_focus" in d:
        from .focus import Session
        try:Session.load(d["v21_focus"])
        except ValueError:return False
    return True

def _decode(p,validator):
    try:
        raw=p.read_bytes(); obj=json.loads(raw.decode("utf-8-sig"))
        if not validator(obj):raise ValueError("invalid schema")
        return obj,raw
    except (OSError,ValueError,TypeError) as e:
        raise DataError(f"Invalid JSON {p}: {e}") from e

def atomic_bytes(path,data):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix="."+p.name+".",suffix=".tmp",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
        if os.name!="nt":
            try:
                fd=os.open(p.parent,os.O_RDONLY)
                try:os.fsync(fd)
                finally:os.close(fd)
            except OSError:pass
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def read_or_recover(path,validator):
    p=Path(path);bak=p.with_name(p.name+".v21.bak")
    if not p.exists() and not bak.exists():return None
    if p.exists():
        try:return _decode(p,validator)[0]
        except DataError:pass
    if not bak.exists():raise DataError(f"Damaged {p}; no backup. Original retained.")
    obj,raw=_decode(bak,validator)
    if p.exists():atomic_bytes(p.with_name(p.name+".damaged."+uuid.uuid4().hex),p.read_bytes())
    atomic_bytes(p,raw)
    return obj

def atomic_json(path,obj,validator):
    p=Path(path);bak=p.with_name(p.name+".v21.bak")
    if not validator(obj):raise DataError(f"Refusing invalid new data: {p}")
    payload=(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    if p.exists():
        _,old=_decode(p,validator)
        if old==payload:return
        atomic_bytes(bak,old)
    elif bak.exists():raise DataError(f"Recover missing primary first: {p}")
    atomic_bytes(p,payload)
