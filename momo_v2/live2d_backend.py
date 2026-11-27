"""Experimental actual Cubism runtime bridge (requires external exported model).
Uses the live2d-py Native SDK binding and one small transparent FBO readback.
This is not enabled by default; benchmark on Windows before production use.
"""
from pathlib import Path
from .live2d_model import inspect_model

class Live2DBackend:
    SIZE=384
    def __init__(self,path):
        self.data=inspect_model(path)
        self.path=Path(path).resolve()
        from PySide6.QtGui import QOpenGLContext,QOffscreenSurface,QSurfaceFormat
        from PySide6.QtOpenGL import QOpenGLFramebufferObject,QOpenGLFramebufferObjectFormat
        from OpenGL import GL
        try:
            import live2d.v3 as sdk
        except ImportError:
            import live2d as sdk
        self.sdk=sdk;self.gl=GL
        self.model=None;self.fbo=None;self.ctx=None;self.surface=None;self.initialized=False
        self.last_action=None
        self.groups=self.data.get("FileReferences",{}).get("Motions",{})
        self.ids={"idle":"Idle","sit":"Idle","study":"Study","walk":"Walk","run":"Run",
                  "sleep":"Sleep","happy":"Happy","shy":"Shy","eat":"Eat","mug":"Mug","pat":"Happy"}
        # Allow a calibrated model to override motion group bindings and scale offsets.
        cfg=self.path.parent/"momo_binding.json"
        self.binding={}
        if cfg.is_file():
            import json
            self.binding=json.loads(cfg.read_text(encoding="utf-8"))
            self.ids.update(self.binding.get("motion_groups",{}))
        destination=self.binding.get("render_rect_logical",[5,-1,170,170])
        if (not isinstance(destination,list) or len(destination)!=4
                or not all(isinstance(v,(int,float)) for v in destination)
                or destination[2]<=0 or destination[3]<=0):
            raise ValueError("Invalid render_rect_logical")
        self.destination=tuple(float(v) for v in destination)
        try:
            fmt=QSurfaceFormat()
            fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
            fmt.setVersion(3,3)
            fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile)
            fmt.setAlphaBufferSize(8);fmt.setDepthBufferSize(24);fmt.setStencilBufferSize(8)
            self.ctx=QOpenGLContext();self.ctx.setFormat(fmt)
            if not self.ctx.create():raise RuntimeError("OpenGL context creation failed")
            self.surface=QOffscreenSurface();self.surface.setFormat(self.ctx.format());self.surface.create()
            if not self.surface.isValid():raise RuntimeError("Invalid offscreen surface")
            old=QOpenGLContext.currentContext()
            old_surface=old.surface() if old else None
            if not self.ctx.makeCurrent(self.surface):raise RuntimeError("OpenGL makeCurrent failed")
            try:
                self.sdk.init();self.initialized=True
                self.sdk.glInit()
                cls=getattr(self.sdk,"LAppModel",None) or getattr(self.sdk,"Model",None)
                if cls is None:raise RuntimeError("Unsupported live2d-py API")
                self.model=cls();self.model.LoadModelJson(str(self.path))
                self.model.Resize(self.SIZE,self.SIZE)
                fbformat=QOpenGLFramebufferObjectFormat()
                fbformat.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
                fbformat.setInternalTextureFormat(GL.GL_RGBA8)
                self.fbo=QOpenGLFramebufferObject(self.SIZE,self.SIZE,fbformat)
                if not self.fbo.isValid():raise RuntimeError("FBO creation failed")
            finally:
                self.ctx.doneCurrent()
                if old and old_surface:old.makeCurrent(old_surface)
        except Exception:
            self.close()
            raise
    def supports(self, action):
        group=self.ids.get(action)
        return bool(group and self.groups.get(group))
    def frame(self,state):
        from PySide6.QtGui import QOpenGLContext
        old=QOpenGLContext.currentContext()
        old_surface=old.surface() if old else None
        if not self.ctx.makeCurrent(self.surface):raise RuntimeError("Lost OpenGL context")
        try:
            if not self.fbo.bind():raise RuntimeError("FBO bind failed")
            try:
                gl=self.gl
                gl.glViewport(0,0,self.SIZE,self.SIZE)
                gl.glClearColor(0.,0.,0.,0.)
                gl.glClear(gl.GL_COLOR_BUFFER_BIT|gl.GL_DEPTH_BUFFER_BIT|gl.GL_STENCIL_BUFFER_BIT)
                act_key=(state.action,getattr(state,"action_seq",0))
                if act_key!=self.last_action:
                    group=self.ids.get(state.action,"Idle")
                    if group in self.groups and self.groups[group]:
                        self.model.StartMotion(group,0,3)
                    self.last_action=act_key
                self.model.Update()
                self.model.Draw()
                return self.fbo.toImage()
            finally:self.fbo.release()
        finally:
            self.ctx.doneCurrent()
            if old and old_surface:old.makeCurrent(old_surface)
    def close(self):
        if self.ctx and self.surface and self.surface.isValid() and self.ctx.makeCurrent(self.surface):
            try:
                self.model=None;self.fbo=None
                if self.initialized:self.sdk.dispose();self.initialized=False
            finally:self.ctx.doneCurrent()
        else:self.model=None;self.fbo=None
