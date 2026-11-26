"""Run on Windows after setup. Checks the REAL upstream renderer and optional model.
Does not claim desktop present FPS; measures QPainter offscreen callback duration.
"""
import argparse, json, statistics, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,default=ROOT/"upstream")
    ap.add_argument("--live2d-model",type=Path)
    a=ap.parse_args()
    repo=a.repo.resolve()
    sys.path.insert(0,str(repo))
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPainter,QImage
    from PySide6.QtCore import Qt
    import pet_renderer
    from momo_v2.qt_renderer import renderer_class
    app=QApplication([])
    ren=renderer_class(pet_renderer.ChibiRenderer,ROOT,model_path=a.live2d_model)()
    if a.live2d_model and ren.live is None:
        raise RuntimeError("Live2D load failure: "+str(ren.live_error))
    st=pet_renderer.PetRenderState()
    actions=("idle","walk","run","sleep","peek","mug","happy","shy","eat","study","climb","dangled","fall")
    output=[]
    for action in actions:
        st.action=action
        samples=[]
        for i in range(90):
            st.t=i/60
            img=QImage(270,270,QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            painter=QPainter(img)
            t=time.perf_counter()
            try:ren.render(painter,st,1.5)
            finally:painter.end()
            samples.append((time.perf_counter()-t)*1000)
        assert not img.isNull()
        output.append({"action":action,"mean_ms":statistics.mean(samples),
                       "p95_ms":sorted(samples)[int(len(samples)*.95)-1]})
        if a.live2d_model and ren.live_error:
            raise RuntimeError("Live2D runtime failure: "+ren.live_error)
    if ren.live:ren.live.close()
    report={"test":"offscreen real Qt renderer, not DWM FPS","results":output}
    dest=ROOT/"reports"/"windows_smoke_local.json"
    dest.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
