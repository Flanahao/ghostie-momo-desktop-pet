"""Validate an actual exported Cubism model; never generate a fake moc3."""
from pathlib import Path
import json

def inspect_model(path):
    path=Path(path).resolve()
    if not path.is_file() or not path.name.endswith(".model3.json"):
        raise ValueError("Supply an exported .model3.json file")
    m=json.loads(path.read_text(encoding="utf-8-sig"))
    if m.get("Version") != 3:raise ValueError("Cubism model3 Version 3 required")
    refs=m.get("FileReferences",{})
    def checked(name):
        if not isinstance(name,str) or not name:raise ValueError("Missing model reference")
        f=(path.parent/name).resolve()
        if not f.is_relative_to(path.parent) or not f.is_file():
            raise ValueError(f"Missing or unsafe referenced file: {name}")
        return f
    moc=checked(refs.get("Moc"))
    if moc.suffix.lower()!=".moc3" or moc.stat().st_size<64:
        raise ValueError("Invalid or absent .moc3 binary")
    with moc.open("rb") as f:
        if f.read(4)!=b"MOC3":raise ValueError("Not a MOC3 file")
    textures=refs.get("Textures")
    if not isinstance(textures,list) or not textures:raise ValueError("Missing model textures")
    for t in textures:checked(t)
    for name in ("Physics","Pose","UserData","DisplayInfo"):
        if refs.get(name):checked(refs[name])
    for group,items in refs.get("Motions",{}).items():
        for item in items:
            checked(item["File"])
            if item.get("Sound"):checked(item["Sound"])
    for item in refs.get("Expressions",[]):checked(item["File"])
    return m
