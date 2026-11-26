import unittest, tempfile, json, struct, math
from pathlib import Path
from momo_v2.core import Clip,Library,Player,Rect,follow_surface,subtract_intervals,Perf
from momo_v2.live2d_model import inspect_model
ROOT=Path(__file__).resolve().parents[1]

class TimingTests(unittest.TestCase):
    def test_clip_boundary(self):
        c=Clip("a",("a","b"),(100,200),False)
        self.assertEqual(c.index(0),0);self.assertEqual(c.index(.1),1)
        self.assertEqual(c.index(100),1);self.assertTrue(c.finished(.3))
    def test_loop_boundary(self):
        c=Clip("a",("a","b"),(100,200),True)
        self.assertEqual(c.index(.3),0);self.assertEqual(c.index(.41),1)
    def test_bad_duration(self):
        for d in (0,-1,float("nan"),float("inf")):
            with self.subTest(d=d),self.assertRaises(ValueError):Clip("a",("x",),(d,),True)
    def test_mismatch(self):
        with self.assertRaises(ValueError):Clip("a",("x","y"),(2,),True)
    def test_negative_time(self):
        self.assertEqual(Clip("a",("x","y"),(2,3),True).index(-1),0)
    def test_invalid_time(self):
        with self.assertRaises(ValueError):Clip("a",("x",),(1,),True).index(float("nan"))
    def test_player_resets(self):
        p=Player(Library(ROOT))
        self.assertEqual(p.sample("walk",now=100)[1],0)
        self.assertGreater(p.sample("walk",now=100.2)[1],0)
        self.assertEqual(p.sample("idle",now=100.2)[1],0)
    def test_missing_action(self):
        self.assertIsNone(Player(Library(ROOT)).sample("climb",now=0))
    def test_blink_once_and_resume(self):
        p=Player(Library(ROOT))
        p.sample("idle",now=0)
        self.assertEqual(p.sample("idle",blink=True,now=1)[0].name,"blink")
        self.assertEqual(p.sample("idle",blink=True,now=1.4)[0].name,"idle")
        p.sample("idle",blink=False,now=1.5)
        self.assertEqual(p.sample("idle",blink=True,now=1.8)[0].name,"blink")
    def test_walk_speed(self):
        p=Player(Library(ROOT))
        p.sample("run",now=0)
        self.assertEqual(p.sample("run",speed=2,now=.1)[1],4)
    def test_independent_of_update_count(self):
        p=Player(Library(ROOT));q=Player(Library(ROOT))
        p.sample("walk",now=0);q.sample("walk",now=0)
        for i in range(1,1000):p.sample("walk",now=i*.002)
        self.assertEqual(p.sample("walk",now=2)[1],q.sample("walk",now=2)[1])

class AttachmentTests(unittest.TestCase):
    def test_large_move(self):
        old=Rect(0,10,500,400);new=Rect(130,320,630,710)
        self.assertEqual(follow_surface(old,new,250,10),(380,320.))
    def test_initial_no_false_offset(self):
        self.assertEqual(follow_surface(None,Rect(200,10,600,400),350,10),(350,10.))
    def test_resize_no_support(self):
        self.assertIsNone(follow_surface(Rect(0,10,500,400),Rect(0,10,100,400),250,10))
    def test_disappearing_window(self):
        self.assertIsNone(follow_surface(Rect(0,10,500,400),None,250,10))
    def test_negative_screen_coordinates(self):
        self.assertEqual(follow_surface(Rect(-800,0,-300,500),Rect(-750,15,-250,515),-550,0),(-500,15.))
    def test_occlusion_segments(self):
        self.assertEqual(subtract_intervals(0,100,[(20,40),(60,90)]),[(0,20),(40,60),(90,100)])
        self.assertEqual(subtract_intervals(0,100,[(-10,110)]),[])
    def test_bad_rect(self):
        with self.assertRaises(ValueError):Rect(1,1,1,2)
    def test_perf_percentile(self):
        p=Perf();p.record(0,.002);p.record(.02,.023);p.record(.04,.05)
        r=p.report();self.assertAlmostEqual(r["paint_callback_fps"],50)
        self.assertAlmostEqual(r["p95_paint_ms"],10)

class AssetTests(unittest.TestCase):
    def test_all_png_headers(self):
        lib=Library(ROOT)
        self.assertEqual(lib.canvas,(384,384))
        self.assertEqual(len(lib.clips),10)
        for clip in lib.clips.values():
            for file in clip.frames:
                with (ROOT/file).open("rb") as f:head=f.read(29)
                self.assertEqual(head[:8],b"\x89PNG\r\n\x1a\n",file)
                self.assertEqual(struct.unpack(">II",head[16:24]),lib.canvas,file)
                self.assertEqual(head[25],6,file) # RGBA PNG
    def test_anchor_and_aliases(self):
        lib=Library(ROOT)
        self.assertEqual(lib.anchor,(192,345))
        self.assertEqual(lib.resolve("run").name,"walk")
        self.assertEqual(len(lib.resolve("idle").frames),48)
        self.assertEqual(len(lib.resolve("walk").frames),12)
    def test_motion_curves(self):
        ids={p["id"]:p for p in json.loads((ROOT/"live2d/parameter_contract.json").read_text())["parameters"]}
        motions=list((ROOT/"live2d/motions").glob("*.motion3.json"))
        self.assertEqual(len(motions),15)
        for p in motions:
            m=json.loads(p.read_text());meta=m["Meta"]
            self.assertEqual(m["Version"],3);self.assertEqual(meta["CurveCount"],len(m["Curves"]))
            nseg=npts=0
            for c in m["Curves"]:
                self.assertIn(c["Id"],ids)
                seg=c["Segments"];self.assertEqual((len(seg)-2)%3,0)
                times=[seg[0]]+seg[3::3]; vals=[seg[1]]+seg[4::3]
                self.assertEqual(times[0],0);self.assertAlmostEqual(times[-1],meta["Duration"])
                self.assertTrue(all(b>a for a,b in zip(times,times[1:])))
                self.assertTrue(all(v==0 for v in seg[2::3]))
                self.assertTrue(all(ids[c["Id"]]["min"]<=v<=ids[c["Id"]]["max"] for v in vals))
                if meta["Loop"]:self.assertAlmostEqual(vals[0],vals[-1])
                nseg+=len(times)-1;npts+=len(times)
            self.assertEqual(nseg,meta["TotalSegmentCount"]);self.assertEqual(npts,meta["TotalPointCount"])
    def test_psd_header(self):
        p=ROOT/"live2d/artwork/Momo_material_separation_DRAFT.psd"
        with p.open("rb") as f:
            head=f.read(26)
            self.assertEqual(head[:6],b"8BPS\x00\x01")
            for _ in range(2):
                n=struct.unpack(">I",f.read(4))[0];f.seek(n,1)
            n=struct.unpack(">I",f.read(4))[0];self.assertGreater(n,0)
            n=struct.unpack(">I",f.read(4))[0];self.assertGreater(n,0)
            count=abs(struct.unpack(">h",f.read(2))[0])
        meta=json.loads((ROOT/"live2d/artwork/layers.json").read_text())
        self.assertEqual(count,len(meta["stack_top_to_bottom"]))
    def test_no_fake_model(self):
        self.assertEqual(list((ROOT/"live2d/runtime").rglob("*.moc3")),[])
        with self.assertRaises(ValueError):inspect_model(ROOT/"live2d/runtime/Momo.model3.json")

class ModelValidatorTests(unittest.TestCase):
    def test_bad_magic(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/"model.moc3").write_bytes(b"fake"*30)
            (p/"texture.png").write_bytes(b"fixture")
            f=p/"model.model3.json"
            f.write_text(json.dumps({"Version":3,"FileReferences":{"Moc":"model.moc3","Textures":["texture.png"]}}))
            with self.assertRaisesRegex(ValueError,"MOC3"):inspect_model(f)
    def test_missing_texture(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"model.moc3").write_bytes(b"MOC3"+bytes(100))
            f=p/"model.model3.json"
            f.write_text(json.dumps({"Version":3,"FileReferences":{"Moc":"model.moc3","Textures":["missing.png"]}}))
            with self.assertRaisesRegex(ValueError,"referenced"):inspect_model(f)
    def test_path_escape(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"sub").mkdir();(p/"model.moc3").write_bytes(b"MOC3"+bytes(100))
            f=p/"sub/model.model3.json"
            f.write_text(json.dumps({"Version":3,"FileReferences":{"Moc":"../model.moc3","Textures":[]}}))
            with self.assertRaisesRegex(ValueError,"unsafe"):inspect_model(f)

if __name__=="__main__":unittest.main()
