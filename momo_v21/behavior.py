"""Utility AI over available upstream animations, without an online model."""
from dataclasses import dataclass, asdict
import math, random
MODES=("normal","focus","leisure","night","dnd")
QUIET_MODES=frozenset(("focus","night","dnd"))
PHYSICS=frozenset(("fall","climb","dangled"))
LOCOMOTION=frozenset(("walk","run"))
ACTIONS=frozenset(("idle","sit","study","sleep","mug","peek","walk","run","shy","happy","eat"))
DURATIONS={"idle":(16,30),"sit":(14,26),"study":(25,45),"sleep":(30,55),
           "mug":(18,32),"peek":(12,22),"walk":(12,22),"run":(7,12),"shy":(6,10)}
def clamp(v,lo=0.,hi=100.):
    try:v=float(v)
    except (ValueError,TypeError):v=50.
    if not math.isfinite(v):v=50.
    return max(lo,min(hi,v))

@dataclass
class Needs:
    energy:float=75.
    curiosity:float=50.
    cozy:float=55.
    @classmethod
    def load(cls,d):
        if not isinstance(d,dict):return cls()
        return cls(*(clamp(d.get(k,v)) for k,v in (("energy",75),("curiosity",50),("cozy",55))))
    def advance(self,seconds,action):
        m=clamp(seconds,0,5)/60
        rate={"sleep":2.2,"idle":.35,"sit":.5,"mug":.7,"study":-.32,
              "walk":-1.15,"run":-2.7,"peek":-.35}.get(action,0.)
        self.energy=clamp(self.energy+rate*m)
        self.curiosity=clamp(self.curiosity+(-1.1 if action in ("peek","walk","run") else .27)*m)
    def interact(self):self.cozy=clamp(self.cozy+.3)
    def dump(self):return asdict(self)

@dataclass(frozen=True)
class Context:
    mode:str="normal"
    focus_running:bool=False
    focus_paused:bool=False
    pinned:bool=False
    hour:float=12.
    idle_seconds:float=0.
    near_cursor:bool=False
    on_window:bool=False
    fullness:float=85.
    affection:int=25
    @property
    def quiet(self):
        return self.focus_running or (self.mode=="focus" and not self.focus_paused) or self.mode in ("night","dnd")

@dataclass(frozen=True)
class Decision:
    action:str
    duration:float
    scores:dict

class BehaviorEngine:
    def __init__(self,seed=None):
        self.rng=random.Random(seed);self.last=None;self.history={};self.cooldown={}
    def choose(self,n:Needs,c:Context,now:float):
        if c.focus_running or (c.mode=="focus" and not c.focus_paused):
            return Decision("study",45.,{"study":100.})
        if c.mode=="dnd" or c.pinned:return Decision("idle",35.,{"idle":100.})
        night=c.mode=="night" or c.hour<5.67
        nap=13.5<=c.hour<14.33
        e=clamp(n.energy);q=clamp(n.curiosity);z=clamp(n.cozy)
        scores={"idle":32+z*.12,"sit":22+z*.22,
                "sleep":15+(100-e)*.62+25*night+15*nap+min(20,c.idle_seconds/30),
                "study":27+e*.20-25*night,"mug":18+z*.18+10*night,
                "peek":12+q*.34+(12 if c.on_window else -9)+5*c.near_cursor,
                "walk":10+q*.36+e*.24,"run":6+q*.22+e*.20,
                "shy":10+min(12,max(0,c.affection)/20)+6*c.near_cursor}
        if c.mode=="leisure":scores["walk"]+=10;scores["run"]+=6;scores["peek"]+=8
        inactive=c.idle_seconds>=1800 and c.mode!="leisure"
        if night or inactive or e<18:
            scores.pop("run",None);scores.pop("walk",None)
        if e<12:scores["sleep"]+=30
        scores["idle"]+=(100-clamp(c.fullness))*.07
        for a in scores:
            if a==self.last:scores[a]*=.30
            if now<self.cooldown.get(a,0):scores[a]*=.10
            scores[a]=max(.1,scores[a])
        best=max(scores.values())
        candidates=[a for a,s in scores.items() if s>=best*.60]
        a=self.rng.choices(candidates,weights=[scores[x]**2 for x in candidates],k=1)[0]
        d=self.rng.uniform(*DURATIONS[a])
        self.last=a;self.history[a]=self.history.get(a,0)+1;self.cooldown[a]=now+d+20
        return Decision(a,d,scores)

def allowed_manual(action,c,physical):
    return not physical and action in ACTIONS

def resting_action(c):
    return "study" if c.focus_running or(c.mode=="focus" and not c.focus_paused) else "idle"

def tick_interval(hidden,active,attached,rigged,eco):
    if hidden:return 100
    if active or attached or rigged:return 16
    return 24 if eco else 16
