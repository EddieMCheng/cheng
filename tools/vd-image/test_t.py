"""Native t profiles, serialization, and the offline geometry reader."""
import os
from unittest import TestCase, skipUnless

from render import Renderer


@skipUnless(os.environ.get('VD_IMAGE_BROWSER_TEST'), 'Set VD_IMAGE_BROWSER_TEST=1 for native profile tests')
class ProfileTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.renderer = Renderer().__enter__()
        cls.addClassCleanup(cls.renderer.__exit__, None, None, None)
        cls.renderer.reset()

    def points(self, f, g=''):
        frames = self.renderer.page.evaluate("""async ([f,g])=>{
            D=[]; E=[]; dT=0; F=f; G=g?g.split(','):[];
            const frames=[];
            for(let i=0;i<2;i++){
                dvc=[];await F2DE();DE2B();DE2F();
                const native=dvc.flatMap(row=>row.flatMap((_,j)=>j%6?[]:[row.slice(j,j+3)]));
                const local=g?null:VDForm.sample(VDForm.parse(f));
                frames.push({native,local,F});
            }
            return frames;
        }""", [f,g])
        first = frames[0]['native']
        self.assertTrue(first)
        for points in [frames[1]['native'],frames[0]['local']]:
            if points is None:
                continue
            self.assertEqual(len(first),len(points))
            for p,q in zip(first,points):
                for x,y in zip(p,q):
                    self.assertAlmostEqual(x,y,places=6)
        return first

    def test_ellipse(self):
        points = self.points('P*.2t=K*-96*.8u*v±.5*.3t*3a')
        self.assertEqual(len(points),96)
        for x,y,z in points:
            self.assertAlmostEqual((x/.8)**2+(y/.4)**2,1)
            self.assertEqual(z,0)
        self.assertEqual(self.points('P=K*-16*u*v±.5'),self.points('P*0t=K*-16*u*v±.5*0t'))

    def test_spreads_and_motion(self):
        self.assertEqual(self.points('P*-2*0t±.5=K*-2*u*.25t±.25*2y'),
                         [[0,3,0],[0,2.75,0],[0,2.5,0],[0,2.25,0]])
        self.assertEqual(self.points('P=K*u*2y','P.t=.25,K.t=.5'),[[0,2.25,0]])
        self.assertEqual(self.points('P=K*u*-.5t'),[[0,1.5,0]])

    def test_morph_keys(self):
        for path in ('A.B','A→B'):
            self.assertEqual(self.points('Keys*0=A*u+B*u*t,P*.25t='+path+'*-2'),
                             [[0,.75,0],[0,.25,0]])

    def test_tracks(self):
        keys = 'Keys*0=A+B*2x+C*2y+D*2y*2x+H*4y,'
        self.assertEqual(self.points(keys+'P*-2*0t±.5=A→B.D→C*-2*.25t'),
                         [[.5,.5,0],[1,.5,0],[1.5,1.5,0],[1,1.5,0]])
        self.assertEqual(self.points(keys+'P=A→B.C→D.H→H*-2*.75t±.5'),
                         [[0,1,0],[.5,3,0]])
        self.assertEqual(self.points(keys+'P*t=A→B.H→H*-2*.5t'),
                         [[0,4,0],[0,4,0]])
