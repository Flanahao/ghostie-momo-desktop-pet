"""Non-destructive adapter for the inspected upstream PySide6 project."""
from dataclasses import replace
from pathlib import Path
import time, json, sys, os
from .core import Rect,follow_surface,Perf

def install(package_root,upstream,walk_mode="interpolated",live2d=None,perf=False):
    upstream=Path(upstream).resolve()
    required=("main.py","pet_renderer.py","pet_window.py","window_tracker.py","state_store.py","daily_plan_dialog.py","camp14_plan.py")
    missing=[n for n in required if not (upstream/n).is_file()]
    if missing:raise RuntimeError(f"Upstream directory incomplete: {missing}")
    if os.name!="nt":raise RuntimeError("The upstream desktop host requires Windows. Use preview.html on other platforms.")
    sys.path.insert(0,str(upstream))
    import pet_renderer,pet_window
    from PySide6.QtCore import Qt,QRect,QTimer
    from PySide6.QtGui import QRegion,QPainter
    from PySide6.QtWidgets import QApplication
    from .qt_renderer import renderer_class
    from .win_native import NativeWindows
    Old=pet_window.DesktopPetWindow
    methods=("place_feet_at","_on_tick","_on_surface_refresh","_start_fall","set_click_through","paintEvent")
    if not all(hasattr(Old,x) for x in methods):
        raise RuntimeError("Upstream API changed; see docs/UPSTREAM_INTEGRATION.md")
    pet_window.ChibiRenderer=renderer_class(pet_renderer.ChibiRenderer,package_root,walk_mode,live2d)
    class V2Window(Old):
        def __init__(self,*a,**kw):
            self._v2_hwnd=0;self._v2_rect=None
            self._v2_next_follow=0.;self._v2_next_occlusion=0.
            self._v2_occluders=[];self._v2_perf=Perf()
            self._v2_native=NativeWindows()
            super().__init__(*a,**kw)
            self.renderer.owner=self
            self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus,True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
            self._frame_timer.start(16)
            self._surface_timer.start(500)
            QApplication.instance().aboutToQuit.connect(self._v2_cleanup)
            if perf:
                self._v2_perf_timer=QTimer(self)
                self._v2_perf_timer.timeout.connect(self._v2_report)
                self._v2_perf_timer.start(5000)
        def _v2_report(self):
            report=self._v2_perf.report()
            report["animation_backend"]="live2d-experimental" if self.renderer.live else "png"
            report["live2d_error"]=self.renderer.live_error
            dest=upstream/"data"/"momo_v2_perf.json";dest.parent.mkdir(exist_ok=True)
            temp=dest.with_suffix(".tmp")
            temp.write_text(json.dumps(report,indent=2),encoding="utf-8")
            temp.replace(dest)
        def _v2_cleanup(self):
            self._v2_native.close()
            if getattr(self.renderer,"live",None):self.renderer.live.close()
            if perf:self._v2_report()
        def _v2_follow(self,now):
            surface=self._current_surface
            if self._dragging or self.state.action in ("fall","dangled","climb") or surface is None or surface.kind!="window":
                self._v2_hwnd=0;self._v2_rect=None;self._v2_occluders=[]
                self._v2_native.target=0
                return
            hwnd=int(surface.hwnd)
            if hwnd!=self._v2_hwnd:
                self._v2_hwnd=hwnd;self._v2_rect=None;self._v2_native.watch(hwnd)
                self._v2_next_occlusion=0.
            if now>=self._v2_next_follow or self._v2_native.dirty:
                self._v2_native.dirty=False;self._v2_next_follow=now+.033
                raw=self.tracker.get_window_logical_rect(hwnd)
                try:rect=Rect(*raw) if raw else None
                except ValueError:rect=None
                prior=self._v2_rect
                pos=follow_surface(prior,rect,self._fx,self._fy)
                if pos is None:
                    self._v2_hwnd=0;self._v2_rect=None;self._v2_occluders=[]
                    self._start_fall();return
                dx=rect.left-prior.left if prior else 0
                # Preserve the upstream's visible surface segment, without confusing it with actual window origin.
                left=max(rect.left,surface.left+dx)
                right=min(rect.right,surface.right+dx)
                if right<=left:left,right=rect.left,rect.right
                self._current_surface=replace(surface,left=left,right=right,y=rect.top,win_bottom=rect.bottom)
                if abs(pos[0]-self._fx)>.001 or abs(pos[1]-self._fy)>.001:self.place_feet_at(*pos)
                self._v2_rect=rect
            if now>=self._v2_next_occlusion:
                self._v2_next_occlusion=now+.1
                self._v2_occluders=self._v2_native.higher_rects(hwnd,self._cached_dpi)
        def _on_tick(self):
            self._v2_follow(time.monotonic())
            super()._on_tick()
        def _on_surface_refresh(self):
            # The upstream background worker stays unchanged; do not fall on stale scan snapshots.
            self._cached_work_area=self.tracker.get_work_area()
            self._cached_dpi=self.tracker.get_dpi_scale()
            with self._bg_lock:
                if self._bg_surfaces is not None:
                    self._surfaces=self._bg_surfaces;self._bg_surfaces=None
            surface=self._current_surface
            if not self._dragging and self.state.action not in ("fall","dangled","climb") and surface is not None:
                if surface.kind=="taskbar":
                    tb=next((s for s in reversed(self._surfaces) if s.kind=="taskbar"),None)
                    if tb:
                        self._current_surface=tb
                        if abs(self._fy-tb.y)>1:self.place_feet_at(self._fx,float(tb.y))
                else:self._v2_follow(time.monotonic())
        def set_click_through(self,enabled):
            self.click_through=bool(enabled)
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput,bool(enabled))
            self.setWindowOpacity(1.0)
            self.show()
            if enabled:self.say("鼠标穿透已开启，角色保持原本透明度；托盘可恢复。")
        def paintEvent(self,event):
            start=time.perf_counter()
            p=QPainter(self)
            try:
                if self._v2_occluders:
                    region=QRegion(self.rect())
                    for x1,y1,x2,y2 in self._v2_occluders:
                        region=region.subtracted(QRegion(QRect(x1-self.x(),y1-self.y(),x2-x1,y2-y1)))
                    p.setClipRegion(region)
                self.renderer.render(p,self.state,scale=self.scale)
            finally:
                p.end()
                self._v2_perf.record(start,time.perf_counter())
    pet_window.DesktopPetWindow=V2Window
    import main
    return main.main
