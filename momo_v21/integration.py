"""V2.1 mixin for the inspected V2 Preview DesktopPetWindow.
The old renderer, physics, Win32 integration and study board remain in charge.
"""
from __future__ import annotations
import copy, logging, random, time
from datetime import datetime
from .behavior import (BehaviorEngine,Needs,Context,MODES,QUIET_MODES,PHYSICS,
                       LOCOMOTION,allowed_manual,resting_action,tick_interval)
from .environment import idle_seconds
from .focus import Focus

log=logging.getLogger(__name__)
MODE_LABELS={"normal":"日常陪伴","focus":"专注陪伴","leisure":"休闲探索","night":"深夜陪伴","dnd":"勿扰模式"}
FOCUS_LABELS={"idle":"开始25分钟专注","running":"暂停专注计时","paused":"恢复专注计时",
              "completed":"开始新的25分钟专注","cancelled":"开始25分钟专注"}

class V21Mixin:
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._v21_focus=Focus(self.profile_store)
        self._v21_needs=Needs.load(self.profile_store.data.get("v21_needs"))
        self._v21_ai=BehaviorEngine()
        self._v21_manual=False
        self._v21_pending_reward=False
        self._v21_idle=0.;self._v21_near=False
        self._v21_last_sense=time.monotonic()
        self._v21_retry_at=0.
        self._v21_focus_mirror()
        self._v21_reconcile(time.monotonic())
    def _v21_mode(self):
        m=self.profile_store.data.get("v21_mode","normal")
        return m if m in MODES else "normal"
    def _v21_context(self):
        n=datetime.now()
        focus=getattr(self,"_v21_focus",None)
        status=focus.session.status if focus else "idle"
        surf=getattr(self,"_current_surface",None)
        return Context(mode=self._v21_mode(),focus_running=status=="running",focus_paused=status=="paused",
            pinned=not self.roam_enabled,hour=n.hour+n.minute/60,
            idle_seconds=getattr(self,"_v21_idle",0.),near_cursor=getattr(self,"_v21_near",False),
            on_window=surf is not None and surf.kind=="window",
            fullness=self.profile_store.hunger,affection=self.profile_store.affection)
    def _v21_physical(self):
        return self._dragging or self.state.action in PHYSICS or self._current_surface is None
    def _v21_focus_mirror(self):
        # Compatibility only. Old timer logic cannot award or cancel sessions.
        self._pomodoro_end=float("inf") if self._v21_focus.session.status=="running" else None
    def _v21_write_profile(self,updates):
        d=self.profile_store.data;old=copy.deepcopy(d)
        try:d.update(updates);self.profile_store.save()
        except Exception:
            d.clear();d.update(old);raise
    def _v21_smart_facing(self,keep_current=False):
        surf=getattr(self,"_current_surface",None)
        fx=getattr(self,"_fx",0.0)
        if surf is not None and hasattr(surf,"left") and hasattr(surf,"right"):
            if fx<surf.left+80:return 1
            if fx>surf.right-80:return -1
        if keep_current and getattr(self.state,"facing",0) in (-1,1):
            return self.state.facing
        return random.choice((-1,1))
    def _v21_pose(self,action,seconds,manual=False):
        if self._v21_physical():return False
        self.state.action=action
        self.state.action_seq=getattr(self.state,"action_seq",0)+1
        if action in LOCOMOTION:self.state.facing=self._v21_smart_facing()
        self._schedule_next_ai(seconds);self._v21_manual=manual
        if self.isVisible():self.update()
        return True
    def _v21_refresh_board(self):
        if self.plan_window.isVisible():self.plan_window.refresh()
    def _v21_sense(self,now):
        elapsed=now-self._v21_last_sense
        if elapsed<1:return
        self._v21_last_sense=now
        self._v21_idle=idle_seconds()
        if self._hidden_by_fullscreen:return
        from PySide6.QtGui import QCursor
        p=QCursor.pos()
        self._v21_near=(abs(p.x()-self._fx)<=170*self.scale and
                        abs(p.y()-(self._fy-85*self.scale))<=140*self.scale)
        self._v21_needs.advance(elapsed,self.state.action)
    def _v21_complete(self):
        self._v21_focus_mirror()
        # No surprise overlay in fullscreen; do not interrupt a fall or a drag.
        self._v21_pending_reward=not self._hidden_by_fullscreen and self.isVisible() and self._v21_mode()!="dnd"
        self._v21_refresh_board()
    def _v21_poll(self,now):
        if now<self._v21_retry_at:return
        try:
            if self._v21_focus.poll(now):self._v21_complete()
        except Exception:
            log.exception("Focus checkpoint/reward failed; will retry, in-memory transaction rolled back")
            self._v21_retry_at=now+2.
        self._v21_focus_mirror()
    def _v21_reconcile(self,now):
        if self._hidden_by_fullscreen:
            self._v21_pending_reward=False;return
        if self._v21_physical():return
        c=self._v21_context()
        if self._v21_pending_reward:
            self._v21_pending_reward=False
            self.state.affection_fx=3.5
            self._v21_pose("happy",3.5,True)
            if self._v21_mode() not in QUIET_MODES:
                super().say("25分钟专注完成啦！一起休息一下吧~",4500)
            return
        if self._v21_manual:
            if now<self._action_until:return
            self._v21_manual=False
            self._v21_pose(resting_action(c),2.0)
            return
        # Forced rest or focus does not depend on roam_enabled.
        if c.focus_running or (c.mode=="focus" and not c.focus_paused) or c.mode=="dnd" or c.pinned:
            target=resting_action(c)
            if self.state.action!=target:self._v21_pose(target,30.)
        elif c.mode=="night" and self.state.action in LOCOMOTION:
            self._v21_pose("idle",2.)
    def _on_tick(self):
        now=time.monotonic()
        # This runs BEFORE upstream's fullscreen early-return.
        self._check_fullscreen(now)
        self._v21_poll(now)
        self._v21_sense(now)
        if self._v21_physical():self._v21_manual=False
        self._v21_reconcile(now)
        super()._on_tick()
        self._v21_reconcile(time.monotonic())
        act=self.state.action
        active=self._dragging or self._v21_manual or act in PHYSICS|LOCOMOTION|{"happy","eat","peek","mug","shy","sit"} or self.state.affection_fx>0 or self.state.blink
        attached=self._current_surface is not None and self._current_surface.kind=="window"
        rigged=getattr(self.renderer,"backend_mode","v2") in ("rig","live2d")
        interval=tick_interval(self._hidden_by_fullscreen,active,attached,rigged,bool(self.profile_store.data.get("v21_eco",False)))
        if self._frame_timer.interval()!=interval:self._frame_timer.setInterval(interval)
    def _v2_follow(self,now):
        prev=(self._fx,self._fy,tuple(self._v2_occluders))
        super()._v2_follow(now)
        # Moving a host window must update its masking even during a slow idle clip.
        if prev!=(self._fx,self._fy,tuple(self._v2_occluders)) and self.isVisible():self.update()
    def _pick_next_behavior(self):
        if self._v21_physical() or self._hidden_by_fullscreen:return
        c=self._v21_context()
        d=self._v21_ai.choose(self._v21_needs,c,time.monotonic())
        # Keep the old window-climb route, but only during an exploratory decision.
        if (d.action in LOCOMOTION and not c.quiet and getattr(self,"window_climb_enabled",False)
                and self._current_surface.kind=="taskbar"
                and any(s.kind=="window" for s in getattr(self,"_surfaces",()))
                and self._v21_needs.energy>=40 and self._v21_ai.rng.random()<.10):
            if self._try_start_climb_screen_edge(self._v21_ai.rng.choice((-1,1))):return
        self._v21_pose(d.action,d.duration)
    def say(self,text,duration_ms=3600):
        # Startup, unsolicited reminders, and other speech all respect quiet mode.
        if hasattr(self,"_v21_focus") and self._v21_context().quiet:return
        return super().say(text,duration_ms)
    def toggle_pomodoro(self):
        now=time.monotonic()
        previous=self._v21_focus.session.status
        self._v21_poll(now)
        f=self._v21_focus
        if previous=="running" and f.session.status=="completed":return
        if f.session.status=="running" and f.remaining(now)<=0:return
        try:
            if f.session.status=="running":f.pause(now)
            elif f.session.status=="paused":f.resume(now)
            else:f.start(now)
        except Exception:
            log.exception("Cannot change focus session")
            return
        self._v21_focus_mirror()
        self._v21_manual=False
        self._v21_pending_reward=False
        if not self._v21_physical():self._v21_pose(resting_action(self._v21_context()),30.)
        if self._v21_mode() not in QUIET_MODES and not self._hidden_by_fullscreen:
            label="专注已开始，Momo 安静陪你学习。" if f.session.status=="running" else "专注已暂停，稍后可以继续。"
            super().say(label,3000)
        self._v21_refresh_board()
    def _finish_pomodoro(self):
        self._v21_poll(time.monotonic())
    def _v21_cancel_focus(self):
        now=time.monotonic()
        self._v21_poll(now)
        if self._v21_focus.session.status=="running" and self._v21_focus.remaining(now)<=0:return
        try:changed=self._v21_focus.cancel()
        except Exception:
            log.exception("Cannot cancel focus session");return
        if changed:
            self._v21_focus_mirror();self._v21_manual=False
            self._v21_pose(resting_action(self._v21_context()),2.)
            self._v21_refresh_board()
    def play_manual_action(self,action):
        if not allowed_manual(action,self._v21_context(),self._v21_physical()):return
        self.state.action_seq=getattr(self.state,"action_seq",0)+1
        if action in LOCOMOTION:self.state.facing=self._v21_smart_facing(keep_current=True)
        try:super().play_manual_action(action)
        finally:self._v21_focus_mirror()
        self._v21_manual=True
        if self.isVisible():self.update()
    def trigger_shy(self):
        if self._v21_physical():return
        self.state.action_seq=getattr(self.state,"action_seq",0)+1
        try:super().trigger_shy()
        finally:self._v21_focus_mirror()
        self._v21_needs.interact();self._v21_manual=True
        if self.isVisible():self.update()
    def feed_snack(self,snack_key):
        if self._v21_physical():return
        self.state.action_seq=getattr(self.state,"action_seq",0)+1
        super().feed_snack(snack_key)
        self._v21_needs.interact();self._v21_manual=True
        if self.isVisible():self.update()
    def trigger_pat(self):
        if self._v21_physical():return
        super().trigger_pat()
        self._v21_needs.interact()
        self._v21_pose("happy",2.6,True)
    def _on_plan_task_completed(self,title):
        # Keep existing board/reward behavior. Protect a physical action from celebration.
        self._pomodoro_end=float("inf")
        try:super()._on_plan_task_completed(title)
        finally:self._v21_focus_mirror()
        if not self._hidden_by_fullscreen and self._v21_mode()!="dnd":self._v21_pose("happy",3.,True)
    def _toggle_pin(self,pinned):
        self._v21_write_profile({"roam_enabled":not pinned})
        self.roam_enabled=not pinned
        if not self._v21_physical():
            self._v21_manual=False
            self._v21_pose(resting_action(self._v21_context()),2.)
    def _v21_set_mode(self,mode):
        if mode not in MODES:return
        self._v21_write_profile({"v21_mode":mode})
        if self._v21_context().quiet:self.bubble.hide()
        self._v21_manual=False
        if not self._v21_physical():self._v21_pose(resting_action(self._v21_context()),2.)
    def _v21_set_eco(self,checked):
        self._v21_write_profile({"v21_eco":bool(checked)})
    def set_click_through(self,enabled):
        super().set_click_through(enabled)
        if self._hidden_by_fullscreen:self.hide()
    def _on_minute_tick(self):
        # Persist a small local preference model; no hunger nag or missed-interaction penalty.
        changes={"v21_needs":self._v21_needs.dump()}
        if not self._hidden_by_fullscreen and self._v21_idle<300 and not self._v21_context().quiet:
            changes["hunger"]=round(max(0.,min(100.,self.profile_store.hunger-.1)),1)
        self._v21_write_profile(changes)
        if self._hidden_by_fullscreen or self._v21_context().quiet:return
        active=self.plan_store.get_current_active_item()
        if active and not active.get("done") and active.get("id")!=self._last_reminded_task_id:
            self._last_reminded_task_id=active.get("id")
            self.say(f"⏰ 计划提醒 [{active.get('time_range','')}]：{active.get('title','')}",5500)
    def build_menu(self,parent=None,include_quit_cb=None,target_menu=None):
        from PySide6.QtGui import QAction,QActionGroup
        menu=super().build_menu(parent,include_quit_cb,target_menu)
        f=self._v21_focus
        for a in menu.actions():
            if a.menu() is None and "番茄钟" in a.text():
                a.setText("📖 "+FOCUS_LABELS[f.session.status]);break
        focus=menu.addMenu("⏳ 专注状态")
        seconds=int(f.remaining()+.999)
        status=focus.addAction(f"{FOCUS_LABELS[f.session.status]} · {seconds//60:02d}:{seconds%60:02d}")
        status.setEnabled(False)
        cancel=focus.addAction("取消本次专注（不记奖励）")
        cancel.setEnabled(f.active);cancel.triggered.connect(self._v21_cancel_focus)
        companion=menu.addMenu("👻 陪伴模式")
        group=QActionGroup(companion);group.setExclusive(True)
        for mode,label in MODE_LABELS.items():
            a=QAction(label,companion);a.setCheckable(True);a.setChecked(self._v21_mode()==mode)
            group.addAction(a);companion.addAction(a)
            a.triggered.connect(lambda _checked=False,m=mode:self._v21_set_mode(m))
        eco=QAction("🌙 静止时进一步节能（可选）",menu);eco.setCheckable(True)
        eco.setChecked(bool(self.profile_store.data.get("v21_eco",False)))
        eco.triggered.connect(self._v21_set_eco);menu.addAction(eco)
        return menu
    def cleanup(self):
        try:
            self._v21_focus.poll()
            if self._v21_focus.session.status=="running":self._v21_focus.pause()
            self._v21_write_profile({"v21_needs":self._v21_needs.dump()})
        except Exception:log.exception("V2.1 shutdown checkpoint failed")
        finally:super().cleanup()
