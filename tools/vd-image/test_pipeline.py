import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from compare import compare, decision, error, features, load_image, smoke
from render import Renderer
from scene import Camera, Shape, document, serialize
from search import fit_ring, refine, repeated_fills, sample


def alternative(size,error=0,fmt='PNG'):
    return {'bytes':size,'error':error,'format':fmt}


class ByteGate(unittest.TestCase):
    def test_camera_does_not_add_to_f_bytes(self):
        f='ring=out*-48*.3u*0v±.5*3a'
        view=Camera(2,.5)
        self.assertIn(';G:VP=2,Vu=.5;F:'+f+';',document(f,view))
        self.assertTrue(decision(f,0,[alternative(len(f.encode('utf-8')))])['accepted'])
        with self.assertRaises(ValueError):
            Camera(float('nan'),1)

    def test_strictly_smaller_rejects_and_utf8_counts(self):
        f='line=ln*0x±1'
        size=len(f.encode('utf-8'))
        self.assertGreater(size,len(f))
        self.assertFalse(decision(f,0,[alternative(size-1)])['accepted'])
        self.assertTrue(decision(f,0,[alternative(size)])['accepted'])

    def test_visual_quality_applies_to_both_sides(self):
        f='ring'
        records=[alternative(1,.13,'SVG'),alternative(9,.10,'JPEG')]
        self.assertTrue(decision(f,.1,records)['accepted'])
        self.assertEqual(decision(f,.1,records)['smallest']['format'],'JPEG')
        self.assertFalse(decision(f,.4,[alternative(9,.4)])['accepted'])

    def test_bounds_and_invalid_shapes(self):
        for invalid in [('repeat',128,128,15,128,255,255,0,0),
                        ('point',300,128,0,0,0,255,0,0),
                        ('G_eval',128,128,0,0,0,255,0,0)]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                Shape(*invalid)
        point=Shape('point',128,128,0,0,0,255,255,255)
        with self.assertRaises(ValueError):
            serialize([point]*33)


@unittest.skipUnless(os.environ.get('VD_IMAGE_BROWSER_TEST'),'Set VD_IMAGE_BROWSER_TEST=1 for browser tests')
class Browser(unittest.TestCase):
    def test_list_repeats_a_bullet_and_tilted_bar_under_one_parent(self):
        from render import ROOT
        from search import list_fills
        with Renderer() as renderer:
            path=ROOT/'tools/vd-image/benchmarks/bootstrap-v1/list-ul.svg'
            target=load_image(path.read_bytes(),path.suffix,renderer)
            shapes,view=list_fills(target,Camera(32,.031))[0]
            f=serialize(shapes)
            self.assertTrue(f.startswith('list*-3'))
            self.assertEqual(f.count('='),1)
            self.assertEqual(f.count('+'),1)
            self.assertIn('w*7a',f)
            image=renderer.render(shapes,view)
            self.assertEqual(renderer.render_document(document(f,view),f).tobytes(),image.tobytes())
            self.assertTrue(compare(target,image,shapes,renderer,path)['accepted'])

    def test_morph_endpoints_and_parent_phase(self):
        with Renderer() as renderer:
            renderer.reset()
            results=renderer.page.evaluate('''async () => {
                const keys='keys=lo*-.1x*0g*0b*0a+mid*.19y*0r*0b*0a+hi*.1x*0r*0g*0a,';
                const forms=[
                    'path=lo.mid.hi*-5*.5d±.5*4a',
                    'path=lo->hi*-5*.5d±.5*4a',
                    'path=lo.hi.mid*-5*.625d±.625*4a',
                    'path=hi→lo*-5*.625d±.625*4a',
                    'tiles*-5*-.12x±.6*.375d±.625=lo→hi*0d±0',
                    'tiles*-5*-.12x±.6*.225d±.375=lo→hi*-5*.25d±.25*4a',
                ];
                const results=[];
                for (const form of forms) {
                    G=[]; GV=[]; Gp=[]; GD=[]; GE=[]; D=[]; E=[]; dvc=[];
                    F=keys+form;
                    await F2DE(); DE2B(); draw();
                    if (gl.getError()!==0||!Bdv.every(Number.isFinite)) throw Error('Invalid morph');
                    DE2F();
                    const rgb=dvc.flatMap((v,n)=>D[Np[n]][16]>0
                        ? Array.from({length:v.length/6},(_,i)=>v.slice(i*6+3,i*6+6).map(x=>+x.toFixed(3))) : []);
                    results.push({rgb,f:F});
                }
                return results;
            }''')
            rgb=[r['rgb'] for r in results]
            self.assertEqual(rgb[0],[[1,0,0],[.6,.4,0],[.2,.8,0],[0,.8,.2],[0,.4,.6]])
            self.assertEqual(rgb[0],rgb[1])
            self.assertIn('=lo→hi',results[1]['f'])
            self.assertEqual(rgb[2][::2],[[1,0,0],[0,0,1],[0,1,0]])
            self.assertEqual(rgb[3],[[0,0,1],[0,.5,.5],[0,1,0],[.5,.5,0],[1,0,0]])
            self.assertEqual(rgb[4],rgb[3][::-1])
            self.assertEqual(rgb[5][::5],[[1,0,0],[.7,.3,0],[.4,.6,0],[.1,.9,0],[0,.8,.2]])
            self.assertEqual(rgb[5][-1],[0,0,1])

    def test_draw_modes_and_offset_strip_document(self):
        with Renderer() as renderer:
            renderer.reset()
            counts=renderer.page.evaluate('''async () => {
                G=[]; GV=[]; Gp=[]; GD=[]; GE=[];
                const counts=[];
                for (let a=1;a<=12;a++) {
                    F='study=sample*-12*.35u*.25v*0w±1.5*0y±.36*'+a+'a';
                    await F2DE(); DE2B(); draw();
                    if (!Bdv.every(Number.isFinite)||gl.getError()!==0) throw Error('Invalid geometry');
                    counts.push(Bdv.length/4);
                }
                return counts;
            }''')
            self.assertEqual(counts,[12]*7+[11,10,18,16,14])
            from render import ROOT
            source=(ROOT/'eddie/D_Offset_Strips.txt').read_text()
            f=source.split('F:',1)[1].replace('\n','').strip(';')
            image=renderer.render_document(source,f)
            self.assertIsNotNone(image.crop((0,0,128,256)).getbbox())
            self.assertIsNotNone(image.crop((128,0,256,256)).getbbox())

    def test_parent_size_and_turn_spreads_round_trip(self):
        with Renderer() as renderer:
            for seed,axis in ((7,'u'),(8,'v')):
                with self.subTest(axis=axis):
                    parts=sample(seed)[2]
                    f=serialize(parts)
                    parent,child=f.split('=')
                    self.assertIn(axis+'±',parent)
                    image=renderer.render(parts)
                    self.assertIsNotNone(image.getbbox())
                    self.assertEqual(image.tobytes(),renderer.render_document(document(f),f).tobytes())
                    score,_,fitted,_,_=refine(image,renderer,[[parts[0]]],budget=24)
                    parent,child=serialize(fitted).split('=')
                    self.assertIn(axis+'±',parent)
                    self.assertNotIn(',',child)
                    self.assertLess(score,.05)

    def test_filled_dots_emit_one_parent_with_even_centers(self):
        with Renderer() as renderer:
            shapes=[Shape('ring',x,128,12,1,0,255,255,255) for x in (80,128,176)]
            f=serialize(shapes)
            self.assertIn('ring*-3',f)
            self.assertEqual(f.count('='),1)
            image=renderer.render(shapes)
            self.assertEqual(image.tobytes(),renderer.render_document(document(f),f).tobytes())
            fit=repeated_fills(image,Camera(4,.25))
            self.assertTrue(fit)
            parts,view=fit[0]
            self.assertIn('*-3',serialize(parts))
            self.assertLess(error(features(image),renderer.render(parts,view)),.27)

    def test_convex_fills_and_rotated_polygon(self):
        with Renderer() as renderer:
            def render(kind,v,n):
                return renderer.render([Shape(kind,128,128,40,v,n,255,255,255)])
            self.assertEqual(render('ring',0,0).getpixel((128,128)),(0,0,0))
            self.assertEqual(render('ring',1,0).getpixel((128,128)),(255,255,255))
            diamond,square=render('polygon',1,4),render('polygon',33,4)
            self.assertEqual(square.getpixel((128,128)),(255,255,255))
            self.assertEqual(square.getpixel((101,101)),(255,255,255))
            self.assertEqual(diamond.getpixel((101,101)),(0,0,0))
            cut=Shape('ring',128,128,25,2,0,255,255,255)
            disk=Shape('ring',128,128,40,1,0,255,255,255)
            band=renderer.render([cut,disk])
            self.assertEqual(band.getpixel((128,128)),(0,0,0))
            self.assertEqual(band.getpixel((160,128)),(255,255,255))

    def test_inferred_camera_matches_target_and_round_trips(self):
        with Renderer() as renderer:
            shapes=[Shape('ring',183,162,40,0,0,255,255,255)]
            view=Camera(2,.5)
            target=renderer.render(shapes,view)
            fixed=refine(target,renderer,[shapes],budget=3,fixed=True)
            score,_,parts,render,inferred=refine(target,renderer,[shapes],budget=3)
            self.assertLess(score,fixed[0])
            self.assertEqual(inferred,view)
            f=serialize(parts)
            self.assertEqual(renderer.render_document(document(f,inferred),f).tobytes(),render.tobytes())

    def test_render_and_document_loader(self):
        with Renderer() as renderer:
            smoke(renderer)
            for seed in (0,1,2,3,4,5):
                with self.subTest(seed=seed):
                    shapes=sample(seed)[2]
                    f=serialize(shapes)
                    image=renderer.render(shapes)
                    self.assertIsNotNone(image.getbbox())
                    self.assertEqual(renderer.render(shapes).tobytes(),image.tobytes())
                    self.assertEqual(renderer.render_document(document(f),f).tobytes(),image.tobytes())

    def test_triangle_renders_a_filled_shape(self):
        with Renderer() as renderer:
            image=renderer.render([Shape('triangle',128,128,40,0,0,255,255,255)])
            self.assertGreater(sum(pixel[0]>0 for pixel in image.getdata()),1000)

    def test_fit_ring_uses_vds_projection(self):
        with Renderer() as renderer:
            original=Shape('ring',108,164,35,0,0,0,255,255)
            image=renderer.render([original])
            ring=fit_ring(np.asarray(image).max(axis=2)>40,(0,255,255))
            self.assertIsNotNone(ring)
            self.assertLess(error(features(image),renderer.render([ring])),.14)

    def test_supplied_tiny_image_is_a_real_comparator(self):
        shapes=sample(2)[2]
        with Renderer() as renderer, TemporaryDirectory() as tmp:
            image=renderer.render(shapes)
            path=Path(tmp)/'target.webp'
            image.save(path,format='WEBP',lossless=True)
            result=compare(image,image,shapes,renderer,path)
            self.assertEqual(result['f_error'],0)
            self.assertLessEqual(result['smallest']['bytes'],path.stat().st_size)


if __name__=='__main__':
    unittest.main()
