import unittest,tempfile,copy,json,random,sys
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as N
from momo_v21.focus import Focus,Session
from momo_v21.behavior import *
from momo_v21.persistence import *
from momo_v21.integration import V21Mixin
from install_v21 import patch_pet,patch_store,plan,apply,rollback,CompatibilityError

class Store:
    def __init__(self):
        self.data={"affection":25,"hunger":85.,"study_minutes":0,"roam_enabled":True}
        self.fail=False;self.saves=0
    @property
    def hunger(self):return self.data["hunger"]
    @property
    def affection(self):return self.data["affection"]
    def save(self):
        if self.fail:raise OSError("simulated disk failure")
        self.saves+=1

class FocusTests(unittest.TestCase):
    def setUp(self):
        self.s=Store();self.f=Focus(self.s,clock=lambda:0)
    def test_pause_resume(self):
        self.assertTrue(self.f.start(0));self.assertTrue(self.f.pause(100))
        self.assertEqual(self.f.remaining(1000),1400)
        self.f.resume(1000);self.assertFalse(self.f.poll(2399))
        self.assertTrue(self.f.poll(2400));self.assertEqual(self.s.data["study_minutes"],25)
    def test_exactly_once(self):
        self.f.start(0);self.assertTrue(self.f.poll(1500))
        for n in range(1501,1600):self.assertFalse(self.f.poll(n))
        self.assertEqual(self.s.data["study_minutes"],25);self.assertEqual(self.s.affection,30)
        self.assertFalse(Focus(self.s,clock=lambda:0).poll(9000))
    def test_cancel_no_reward(self):
        self.f.start(0);self.assertTrue(self.f.cancel());self.assertFalse(self.f.poll(9000))
        self.assertEqual(self.s.data["study_minutes"],0)
    def test_save_failure_retry(self):
        self.f.start(0);before=copy.deepcopy(self.s.data);self.s.fail=True
        with self.assertRaises(OSError):self.f.poll(1500)
        self.assertEqual(self.s.data,before);self.assertEqual(self.f.session.status,"running")
        self.s.fail=False;self.assertTrue(self.f.poll(1501));self.assertEqual(self.s.data["study_minutes"],25)
    def test_restart_paused(self):
        self.f.start(0);self.f.poll(90)
        f2=Focus(self.s,clock=lambda:2000)
        self.assertEqual(f2.session.status,"paused");self.assertEqual(f2.remaining(9999),1410)
        self.assertFalse(f2.poll(99999))
    def test_two_sessions(self):
        self.f.start(0);self.f.poll(1500);self.f.start(2000);self.f.poll(3500)
        self.assertEqual(self.s.data["study_minutes"],50)
    def test_no_restart_active(self):
        self.f.start(0);t=self.f.session.token
        self.assertFalse(self.f.start(100));self.assertEqual(t,self.f.session.token)
    def test_bad_record(self):
        for x in [{"status":"running","token":"x","remaining":-1},{"status":"oops"},{"status":"paused","remaining":2}]:
            with self.assertRaises(ValueError):Session.load(x)

class BehaviorTests(unittest.TestCase):
    def test_focus_dominates(self):
        d=BehaviorEngine(0).choose(Needs(0,100,100),Context(focus_running=True),0)
        self.assertEqual(d.action,"study")
    def test_pinned_and_dnd(self):
        for c in (Context(pinned=True),Context(mode="dnd")):
            self.assertEqual(BehaviorEngine(1).choose(Needs(),c,0).action,"idle")
        paused_leisure={BehaviorEngine(s).choose(Needs(),Context(focus_paused=True,mode="leisure"),0).action for s in range(50)}
        self.assertIn("walk",paused_leisure)
        self.assertGreater(len(paused_leisure),2)
    def test_night_inactive_no_movement(self):
        for c in (Context(mode="night"),Context(idle_seconds=1800),Context(hour=2)):
            for seed in range(50):
                self.assertNotIn(BehaviorEngine(seed).choose(Needs(),c,0).action,LOCOMOTION)
        reading_walk={BehaviorEngine(s).choose(Needs(),Context(idle_seconds=600),0).action for s in range(50)}
        self.assertIn("walk",reading_walk)
    def test_rng_reproducible(self):
        a,b=BehaviorEngine(123),BehaviorEngine(123)
        for t in range(0,1200,30):self.assertEqual(a.choose(Needs(),Context(),t),b.choose(Needs(),Context(),t))
    def test_needs_clamp(self):
        n=Needs(99.9,99.9,99.9)
        for _ in range(100):n.advance(5,"sleep");n.interact()
        self.assertEqual(n.energy,100);self.assertEqual(n.cozy,100)
        n=Needs(0,0,0)
        for _ in range(100):n.advance(5,"run")
        self.assertEqual(n.energy,0);self.assertEqual(n.curiosity,0)
    def test_no_unavailable_actions(self):
        ai=BehaviorEngine(1)
        for i in range(100):self.assertIn(ai.choose(Needs(),Context(),i*30).action,ACTIONS)
    def test_two_hour_simulated_behavior(self):
        ai=BehaviorEngine(42);n=Needs();now=0;steps=0
        while now<7200:
            d=ai.choose(n,Context(hour=12+(now/3600)),now)
            self.assertIn(d.action,ACTIONS)
            self.assertGreaterEqual(d.duration,5)
            for _ in range(int(d.duration)):n.advance(1,d.action)
            self.assertTrue(0<=n.energy<=100 and 0<=n.curiosity<=100)
            now+=d.duration;steps+=1
        self.assertGreater(steps,80)
    def test_manual_guards(self):
        self.assertFalse(allowed_manual("eat",Context(),True))
        for a in ACTIONS:
            for c in (Context(),Context(pinned=True),Context(focus_running=True),Context(focus_paused=True),Context(mode="dnd")):
                self.assertTrue(allowed_manual(a,c,False))
        self.assertFalse(allowed_manual("unavailable",Context(),False))
    def test_scheduler(self):
        self.assertEqual(tick_interval(True,True,True,True,True),100)
        for args in [(False,True,False,False,True),(False,False,True,False,True),(False,False,False,True,True)]:
            self.assertEqual(tick_interval(*args),16)
        self.assertEqual(tick_interval(False,False,False,False,True),24)
        self.assertEqual(tick_interval(False,False,False,False,False),16)

class PersistenceTests(unittest.TestCase):
    def test_atomic_backup_and_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"profile.json"
            atomic_json(p,{"affection":25,"extra":"keep"},valid_profile)
            atomic_json(p,{"affection":30,"extra":"keep"},valid_profile)
            self.assertEqual(read_or_recover(p,valid_profile)["affection"],30)
            p.write_bytes(b"{broken")
            d=read_or_recover(p,valid_profile)
            self.assertEqual(d,{"affection":25,"extra":"keep"})
            self.assertEqual(len(list(p.parent.glob("*.damaged.*"))),1)
    def test_bad_no_backup_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"plan.json";p.write_bytes(b"bad")
            with self.assertRaises(DataError):read_or_recover(p,valid_plan)
            with self.assertRaises(DataError):atomic_json(p,{"days":{}},valid_plan)
            self.assertEqual(p.read_bytes(),b"bad")
    def test_save_failure_preserves_primary(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"profile.json";atomic_json(p,{"affection":25},valid_profile)
            old=p.read_bytes()
            with patch("momo_v21.persistence.os.replace",side_effect=OSError("disk error")):
                with self.assertRaises(OSError):atomic_json(p,{"affection":30},valid_profile)
            self.assertEqual(p.read_bytes(),old)
    def test_invalid_new_data(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"profile.json"
            with self.assertRaises(DataError):atomic_json(p,{"affection":"bad"},valid_profile)
            self.assertFalse(p.exists())
    def test_schema(self):
        self.assertFalse(valid_plan({"days":{"x":[{"title":"no id"}]}}))
        self.assertFalse(valid_profile({"hunger":float("nan")}))
        self.assertTrue(valid_plan({"days":{"x":[{"id":"1","title":"a"}]},"default_template":[]}))
    def test_missing_primary_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"profile.json";atomic_json(p,{"affection":25},valid_profile)
            atomic_json(p,{"affection":26},valid_profile);p.unlink()
            self.assertEqual(read_or_recover(p,valid_profile)["affection"],25)

# Lightweight host contract fixture: NOT a substitute for running actual PySide6.
class Timer:
    def __init__(self):self.i=16
    def interval(self):return self.i
    def setInterval(self,i):self.i=i
class FakeBase:
    def __init__(self):
        self.profile_store=Store();self.roam_enabled=True
        self.state=N(action="idle",facing=1,affection_fx=0.,blink=False,action_seq=0)
        self._dragging=False;self._current_surface=N(kind="taskbar")
        self._hidden_by_fullscreen=False;self._frame_timer=Timer();self.renderer=N(backend_mode="v2")
        self._action_until=0;self._pomodoro_end=None;self._fx=200;self._fy=500
        self._v2_occluders=[];self._last_reminded_task_id=None;self.scale=1
        self.plan_window=N(isVisible=lambda:False,refresh=lambda:None)
        self.bubble=N(hide=lambda:None);self.messages=[];self.updates=0
    def _schedule_next_ai(self,sec):self._action_until=100+sec
    def _check_fullscreen(self,now):pass
    def isVisible(self):return not self._hidden_by_fullscreen
    def update(self):self.updates+=1
    def say(self,text,duration_ms=3600):self.messages.append(text)
    def _on_tick(self):
        if self._hidden_by_fullscreen:return
        if self._pomodoro_end is None and self.roam_enabled and self.state.action not in PHYSICS and 100>=self._action_until:self._pick_next_behavior()
    def _v2_follow(self,now):self._fy+=20
    def play_manual_action(self,a):
        self._pomodoro_end=None;self.state.action=a;self._schedule_next_ai(12)
    def trigger_shy(self):
        self._pomodoro_end=None;self.state.action="shy";self._schedule_next_ai(6)
    def trigger_pat(self):
        self.state.affection_fx=2.6
        if self._pomodoro_end is None:self.state.action="happy"
    def feed_snack(self,k):
        self.state.action="eat";self._schedule_next_ai(4)
    def _on_plan_task_completed(self,t):
        if self._pomodoro_end is None:self.state.action="happy"
    def cleanup(self):pass
class Host(V21Mixin,FakeBase):
    def _v21_sense(self,now):pass

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.p=patch("momo_v21.integration.time.monotonic",return_value=100.)
        self.clock=self.p.start();self.addCleanup(self.p.stop)
        self.h=Host();self.h._v21_focus.clock=lambda:self.clock.return_value
    def test_feed_shy_manual_preserve_focus(self):
        self.h.toggle_pomodoro();deadline=self.h._v21_focus.deadline
        self.h.feed_snack("cocoa");self.assertEqual(self.h.state.action,"eat")
        self.h.trigger_shy();self.h.play_manual_action("mug")
        self.assertEqual(self.h._v21_focus.deadline,deadline)
        self.assertEqual(self.h._pomodoro_end,float("inf"))
        self.h._v21_reconcile(113);self.assertEqual(self.h.state.action,"study")
    def test_pinned_manual_ends(self):
        self.h._toggle_pin(True);self.h.play_manual_action("mug")
        self.assertEqual(self.h.state.action,"mug");self.h._v21_reconcile(113)
        self.assertEqual(self.h.state.action,"idle")
    def test_fall_cannot_be_overwritten(self):
        self.h.state.action="fall";self.h._current_surface=None
        self.h.feed_snack("cocoa");self.h.trigger_shy();self.h.trigger_pat();self.h._toggle_pin(True)
        self.h._on_plan_task_completed("study")
        self.assertEqual(self.h.state.action,"fall")
    def test_hidden_completion(self):
        self.h.toggle_pomodoro();self.h._hidden_by_fullscreen=True
        self.clock.return_value=1600;self.h._on_tick()
        self.assertEqual(self.h.profile_store.data["study_minutes"],25)
        self.assertEqual(self.h._frame_timer.interval(),100)
        self.assertFalse(self.h._v21_pending_reward)
    def test_completion_during_fall(self):
        self.h.toggle_pomodoro();self.h.state.action="fall";self.h._current_surface=None
        self.clock.return_value=1600;self.h._on_tick()
        self.assertEqual(self.h.state.action,"fall")
        self.assertEqual(self.h.profile_store.data["study_minutes"],25)
        self.h._current_surface=N(kind="taskbar");self.h.state.action="idle"
        self.h._v21_reconcile(1601);self.assertEqual(self.h.state.action,"happy")
    def test_repaint_on_follow(self):
        n=self.h.updates;self.h._v2_follow(100);self.assertGreater(self.h.updates,n)
    def test_quiet_suppresses_bubble(self):
        self.h._v21_set_mode("dnd");self.h.say("unsolicited")
        self.assertEqual(self.h.messages,[])
    def test_pause_and_resume_menu_action(self):
        self.h.toggle_pomodoro();self.clock.return_value=200
        self.h.toggle_pomodoro();self.assertEqual(self.h._v21_focus.session.status,"paused")
        self.h.toggle_pomodoro();self.assertEqual(self.h._v21_focus.session.status,"running")
    def test_focus_does_not_move_pinned(self):
        self.h._toggle_pin(True);self.h.toggle_pomodoro();self.h.play_manual_action("run")
        self.assertEqual(self.h.state.action,"run")
        self.assertFalse(self.h.roam_enabled)
        self.assertEqual(self.h._pomodoro_end,float("inf"))
        self.h._v21_reconcile(113)
        self.assertEqual(self.h.state.action,"study")

# Minimal source contract for patcher; uses same checked AST patterns, not a full repo.
PET='from __future__ import annotations\nclass DesktopPetWindow(QWidget):\n    def __init__(self):\n        self._pomodoro_end=None\n        self._frame_timer=None\n        self._hidden_by_fullscreen=False\n        self._action_until=0\n        self._v2_occluders=[]\n        self._current_surface=None\n        self.profile_store=None\n        self.roam_enabled=True\n        self._fx=0\n        self._fy=0\n        self._dragging=False\n        self.renderer=None\n        self._last_reminded_task_id=None\n    def mouseMoveEvent(self,e):\n        if e:\n            self.state.action="dangled"\n            if self._pomodoro_end is not None:\n                self._pomodoro_end = None\n                self.say("pause")\n'
PET += "\n".join("    def "+n+"(self): pass" for n in ("_on_tick","_v2_follow","_pick_next_behavior","_on_minute_tick","build_menu","toggle_pomodoro","_finish_pomodoro","play_manual_action","trigger_shy","trigger_pat","feed_snack","_on_plan_task_completed","_toggle_pin","set_click_through","cleanup","say","_schedule_next_ai","_check_fullscreen"))+"\n"
STATE = 'from __future__ import annotations\nimport os, json\nclass DailyPlanStore:\n    def _load_or_init(self):\n        if os.path.exists(self.json_path):\n            try:\n                with open(self.json_path,"r",encoding="utf-8") as f:\n                    loaded=json.load(f)\n            except Exception: pass\n        if not self._data.get("camp14_injected"):\n            self._save()\n    def _save(self):\n        with open(self.json_path,"w",encoding="utf-8") as f:\n            json.dump(self._data,f)\n        self.export_markdown()\n    def export_markdown(self):\n        lines=["plan"]\n        with open(self.md_path,"w",encoding="utf-8") as f:\n            f.write("\\n".join(lines))\nclass PetProfileStore:\n    def _load(self):\n        if os.path.exists(self.json_path):\n            try:\n                with open(self.json_path,"r",encoding="utf-8") as f:\n                    loaded=json.load(f)\n            except Exception: pass\n        self.save()\n    def save(self):\n        with open(self.json_path,"w",encoding="utf-8") as f:\n            json.dump(self.data,f)\n'
class InstallerTests(unittest.TestCase):
    def fixture(self,repo):
        repo.mkdir()
        (repo/"momo_v2").mkdir()
        for n in ("main.py","momo_v2/qt_renderer.py","momo_v2/win_native.py"):(repo/n).write_text("# fixture")
        (repo/"pet_window.py").write_text(PET,encoding="utf-8")
        (repo/"state_store.py").write_text(STATE,encoding="utf-8")
        (repo/"data").mkdir();(repo/"data/daily_plans.json").write_text("private fixture")
    def test_patch_pet(self):
        p=patch_pet(PET)
        compile(p,"<pet>","exec")
        self.assertIn("class DesktopPetWindow(V21Mixin, _V21BaseDesktopPetWindow)",p)
        self.assertNotIn('self.say("pause")',p)
    def test_patch_store(self):
        s=patch_store(STATE);compile(s,"<store>","exec")
        self.assertIn("atomic_json(self.json_path, self.data, valid_profile)",s)
        self.assertIn("read_or_recover(self.json_path, valid_plan)",s)
    def test_execute_patched_store(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);ns={}
            exec(compile(patch_store(STATE),"<patched fixture>","exec"),ns)
            plan=ns["DailyPlanStore"]()
            plan.json_path=str(r/"plan.json");plan.md_path=str(r/"plan.md")
            plan._data={"days":{},"default_template":[],"camp14_injected":False}
            plan._load_or_init()
            self.assertTrue((r/"plan.json").exists())
            profile=ns["PetProfileStore"]()
            profile.json_path=str(r/"profile.json");profile.data={"affection":25,"hunger":85.}
            profile._load()
            profile.data["extra"]="preserve";profile.save()
            profile.data["affection"]=26;profile.save()
            (r/"profile.json").write_bytes(b"broken")
            loaded=ns["PetProfileStore"]();loaded.json_path=profile.json_path
            loaded.data={"affection":0};loaded._load()
            self.assertEqual(loaded.data["affection"],25)
            self.assertEqual(loaded.data["extra"],"preserve")
    def test_refuse_drift(self):
        with self.assertRaises(CompatibilityError):patch_pet(PET.replace("self._pomodoro_end is not None","True"))
    def test_install_rollback_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);r=d/"repo";self.fixture(r)
            before={str(p.relative_to(r)):p.read_bytes() for p in r.rglob("*") if p.is_file()}
            changes=plan(r);apply(r,changes,d/"backup")
            self.assertTrue((r/"momo_v21/focus.py").exists())
            self.assertEqual((r/"data/daily_plans.json").read_text(),"private fixture")
            rollback(r,d/"backup")
            after={str(p.relative_to(r)):p.read_bytes() for p in r.rglob("*") if p.is_file()}
            self.assertEqual(before,after)
    def test_rollback_refuses_user_edit(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);r=d/"repo";self.fixture(r)
            apply(r,plan(r),d/"backup")
            with (r/"pet_window.py").open("a") as f:f.write("\n# my edit\n")
            with self.assertRaises(CompatibilityError):rollback(r,d/"backup")
            self.assertTrue((r/"pet_window.py").read_text().endswith("# my edit\n"))

if __name__=="__main__":unittest.main()
