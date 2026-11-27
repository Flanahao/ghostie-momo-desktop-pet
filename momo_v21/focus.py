"""Independent monotonic clock and single-write completion transaction."""
from dataclasses import dataclass,replace,asdict
import time,math,uuid,copy
KEY="v21_focus"
DURATION=1500

@dataclass(frozen=True)
class Session:
    token:str=""
    status:str="idle"
    remaining:float=0.
    @classmethod
    def load(cls,raw):
        if raw is None:return cls()
        if not isinstance(raw,dict):raise ValueError("Invalid focus record")
        t=raw.get("token","");s=raw.get("status","idle");r=raw.get("remaining",0.)
        if (not isinstance(t,str) or s not in ("idle","running","paused","completed","cancelled")
            or isinstance(r,bool) or not isinstance(r,(int,float)) or not math.isfinite(r)
            or not 0<=r<=DURATION or (s!="idle" and not t)
            or (s in ("idle","completed","cancelled") and r!=0)):
            raise ValueError("Invalid saved focus record; original retained")
        return cls(t,s,float(r))

class Focus:
    def __init__(self,store,clock=time.monotonic):
        self.store=store;self.clock=clock
        self.session=Session.load(store.data.get(KEY));self.deadline=None;self.checkpoint=clock()
        # After restart, require explicit resume from last saved progress.
        if self.session.status=="running":self._commit(replace(self.session,status="paused"))
    @property
    def active(self):return self.session.status in ("running","paused")
    def remaining(self,now=None):
        now=self.clock() if now is None else now
        return max(0.,self.deadline-now) if self.deadline is not None else self.session.remaining
    def _commit(self,s,reward=False):
        d=self.store.data;before=copy.deepcopy(d)
        try:
            d[KEY]=asdict(s)
            if reward and d.get("v21_last_focus_reward")!=s.token:
                d["study_minutes"]=int(d.get("study_minutes",0))+25
                d["affection"]=int(d.get("affection",25))+5
                d["v21_last_focus_reward"]=s.token
            self.store.save()
        except Exception:
            d.clear();d.update(before);raise
        self.session=s
    def start(self,now=None):
        if self.active:return False
        n=self.clock() if now is None else now
        self._commit(Session(uuid.uuid4().hex,"running",DURATION))
        self.deadline=n+DURATION;self.checkpoint=n;return True
    def pause(self,now=None):
        n=self.clock() if now is None else now
        if self.session.status!="running" or self.remaining(n)<=0:return False
        self._commit(replace(self.session,status="paused",remaining=self.remaining(n)))
        self.deadline=None;return True
    def resume(self,now=None):
        if self.session.status!="paused":return False
        n=self.clock() if now is None else now
        self._commit(replace(self.session,status="running"))
        self.deadline=n+self.session.remaining;self.checkpoint=n;return True
    def cancel(self):
        if not self.active:return False
        self._commit(replace(self.session,status="cancelled",remaining=0.))
        self.deadline=None;return True
    def poll(self,now=None):
        n=self.clock() if now is None else now
        if self.session.status!="running":return False
        r=self.remaining(n)
        if r<=0:
            self._commit(replace(self.session,status="completed",remaining=0.),reward=True)
            self.deadline=None;return True
        if n-self.checkpoint>=30:
            self._commit(replace(self.session,remaining=r));self.checkpoint=n
        return False
