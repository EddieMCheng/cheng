import os
import unittest
import gzip
import io
import json
import math
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from compare import compare, competitors, decision, error, features, load_image, smoke
from render import ROOT, Renderer
from scene import Camera, Shape, document, serialize
from search import fit_ring, refine, repeated_fills, sample


def alternative(size,error=0,fmt='PNG'):
    return {'bytes':size,'error':error,'format':fmt}


class ByteGate(unittest.TestCase):
    def test_supplied_svg_is_also_compared_as_svgz(self):
        from types import SimpleNamespace
        image = Image.new('RGB', (256, 256))
        raw = b'<svg xmlns="http://www.w3.org/2000/svg">' + b' ' * 400 + b'</svg>'
        renderer = SimpleNamespace(svg=lambda _: image)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.svg'
            path.write_bytes(raw)
            candidates = competitors(image, None, renderer, path)
            self.assertEqual(next(candidates), ('SVG', 'supplied', raw, image))
            codec, variant, compressed, decoded = next(candidates)
            self.assertEqual((codec, variant, decoded), ('SVGZ', 'supplied-gzip', image))
            self.assertEqual(gzip.decompress(compressed), raw)
            self.assertLess(len(compressed), len(raw))

    def test_camera_does_not_add_to_f_bytes(self):
        f='ring=out*-48*.3u*0v±.5*3a'
        view=Camera(2,.5)
        self.assertIn(';G:VP=2,Vu=.5;F:'+f+';',document(f,view))
        self.assertTrue(decision(f,0,[alternative(len(f.encode('utf-8')))])['accepted'])
        with self.assertRaises(ValueError):
            Camera(float('nan'),1)

    def test_pixel_grid_camera_keeps_scale_and_blending_in_saved_form(self):
        view = Camera(32, .25/(128*32), bb=0)
        self.assertEqual(view.values()['Bb'], 0)
        self.assertAlmostEqual(view.values()['Vu']*32*128, .25, places=8)
        self.assertEqual(view.g(), 'VP=32,Vu=.000061035156,Bb=0')
        self.assertIn(';Bb:0;G:'+view.g()+';F:j=q;', document('j=q',view))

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


class RadialGroups(unittest.TestCase):
    def test_touching_marks_keep_separate_centers(self):
        from cv2 import connectedComponents
        from radial_groups import separate_touching

        y, x = np.indices((256, 256))
        angles = math.tau * np.arange(12) / 12 + .28
        xs, ys = 128 + 22*np.sin(angles), 128 + 22*np.cos(angles)
        squared = (x[:, :, None] - xs)**2 + (y[:, :, None] - ys)**2
        mask = np.any(squared <= 5.35**2, axis=2).astype(np.uint8)
        self.assertLess(connectedComponents(mask)[0]-1, 12)
        labels, _, centers = separate_touching(mask)
        self.assertEqual(len(centers)-1, 12)
        self.assertEqual(set(np.unique(labels)), set(range(13)))

    def test_morph_fit_keeps_the_ramp_seam_and_rejects_a_scrambled_ring(self):
        from radial_morph import Mark, fit_band, wrap

        start=np.array([49,10,.08,225,165,120])
        end=np.array([71,19,.16,110,207,232])
        count=11
        first=.43
        turns=[wrap(first+j/count) for j in range(count)]
        states=[tuple(start+(end-start)*(j+1)/count) for j in range(count)]
        marks=[Mark(i,turn,state,0) for i,(turn,state) in enumerate(zip(turns,states,strict=True))]
        fitted=fit_band(marks[::-1])
        self.assertEqual(fitted.mode,'ramp')
        self.assertAlmostEqual(fitted.first,first)
        np.testing.assert_allclose(fitted.start,start)
        np.testing.assert_allclose(fitted.end,end)
        scrambled=[Mark(i,turn,states[5*i%count],0) for i,turn in enumerate(turns)]
        self.assertIsNone(fit_band(scrambled))
        self.assertIsNone(fit_band(marks[:4]+marks[5:]))

    def test_radial_morph_recovers_petals_joined_only_by_antialiasing(self):
        from cv2 import connectedComponents
        from composed_radial import detect

        scale=4
        y,x=np.ogrid[-128+.5/scale:128:1/scale,-128+.5/scale:128:1/scale]
        rim=abs(np.hypot(x,y)-111)<1
        petals=np.zeros_like(rim)
        for j in range(15):
            t=1-abs(2*(j+1)/15-1)
            angle=math.radians(121.35)+math.tau*j/15
            major=10.15+6.91*t
            minor=major*math.cos(math.tau*(.0787+.065*t))
            along=x*math.sin(angle)-y*math.cos(angle)-(47+19.255*t)
            across=x*math.cos(angle)+y*math.sin(angle)
            petals|=(along/major)**2+(across/minor)**2<=1
        raster=np.where(petals,230,rim*165).reshape(256,scale,256,scale).mean(axis=(1,3)).astype(np.uint8)
        self.assertLess(connectedComponents((raster>25).astype(np.uint8))[0]-1,16)
        _,parts=detect(np.repeat(raster[:,:,None],3,axis=2))
        self.assertEqual([(p.count,p.shape[0]) for p in parts if p.kind=='radial-morph'],[(15,'return')])

    def test_morph_checkpoint_decodes_a_band_and_calibrates_its_geometry(self):
        from morph_model import INPUTS, VERSION, WIDTH, load
        from radial_morph import UNITS, Mark, wrap

        bias=np.array([.2,-.3,.1])
        weights={'version':VERSION}
        for name,inputs,out in zip(('rank','endpoint'),INPUTS,(np.zeros(1),bias),strict=True):
            arrays=dict(mean=np.zeros(inputs),std=np.ones(inputs),w1=np.zeros((WIDTH,inputs)),
                        b1=np.zeros(WIDTH),w2=np.zeros((len(out),WIDTH)),b2=out)
            weights.update({f'{name}_{key}':value for key,value in arrays.items()})
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.npz'
            np.savez_compressed(path,**weights)
            decode=load(path)
        start=np.array([44,10,.07,226,170,120])
        end=np.array([71,19,.16,110,207,232])
        marks=[Mark(j,wrap(.28+j/11),tuple(start+(end-start)*(j+1)/11),0) for j in range(11)]
        band=decode(marks)
        self.assertEqual((band.mode,band.count),('ramp',11))
        self.assertAlmostEqual(band.first,.28)
        offset=np.r_[np.tanh(bias)*UNITS[:3],0,0,0]
        np.testing.assert_allclose(band.start,start+offset)
        np.testing.assert_allclose(band.end,end+offset)
        self.assertIsNone(decode(marks[:-1]))


@unittest.skipUnless(os.environ.get('VD_IMAGE_BROWSER_TEST'),'Set VD_IMAGE_BROWSER_TEST=1 for browser tests')
class Browser(unittest.TestCase):
    def test_wheeled_fleets_keeps_both_lanes_in_the_saved_document(self):
        from vd_image import convert

        wheels = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" vector-effect="non-scaling-stroke"/>'
                        for x,y,r in ((-69,0,21),(67,-4,25)))
        motif = ('<defs><g id="s"><g stroke="#9ac" stroke-width="1.5">'+wheels+'</g>'
                 '<path stroke="#ed8" stroke-width="1.6" vector-effect="non-scaling-stroke" '
                 'd="M-69 0L28 0L43 -12L67 -4L34 -76L18 -80L47 -78"/></g></defs>')
        layouts = ((33,87,.31),(95,79,.29),(157,71,.27),(219,63,.25),
                   (39,203,.275),(99,202,.29),(159,201,.305),(219,200,.32))
        instances = ''.join(f'<use href="#s" transform="translate({x} {y}) scale({u:g})"/>'
                            for x,y,u in layouts)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" fill="none">'
               +motif+instances+'</svg>')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp)/'yard.svg'
            source.write_text(svg)
            output = Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,wheeled_fleets=True),renderer)
            report = json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            self.assertEqual(report['method'],'wheeled-fleets')
            self.assertEqual([p['copies'] for p in report['parents']],[4,4])
            self.assertEqual(sorted(i for p in report['parents'] for i in p['objects']),list(range(8)))
            self.assertLessEqual(report['wheeled_fleets_renders'],6)
            f = (output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            self.assertLessEqual(report['f_bytes'],report['smallest']['bytes'])
            self.assertIn('Bb=0',(output/'image.g.txt').read_text())
            with Image.open(output/'image.png') as image:
                saved = (output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),image.tobytes())

    def test_fish_school_exports_colored_fins_and_rejects_missing_eyes(self):
        from fish_school import detect
        from vd_image import convert

        root='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
        fins='<path fill="#6485a7" d="M-.77 0L-1.58-.43 -1.19 0 -1.58.43zM-.55-.27 -.19-.78 .33-.29z"/>'
        body='<ellipse rx="1" ry=".46" fill="#49aead"/>'
        eye='<circle cx=".52" cy="-.1" r=".115" fill="#f0f6dc"/>'
        copies=''.join(f'<use href="#f" transform="translate({33+32*i} {162-12*i}) '
                       f'rotate({1.6-2.3*i:.2f}) scale({11.6-.4*i:.2f})"/>' for i in range(7))
        scene=root+'<defs><g id="f">'+fins+body+eye+'</g></defs>'+copies+'</svg>'
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            self.assertFalse(detect(np.asarray(renderer.svg(scene.replace(eye,'').encode()))))
            source=Path(tmp)/'fish.svg'
            source.write_text(scene)
            output=Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,fish_school=True),renderer)
            report=json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            self.assertEqual(report['method'],'fish-school')
            parent,=report['parents']
            self.assertEqual((parent['copies'],parent['children']),(7,4))
            self.assertEqual(parent['path'],'line')
            self.assertLessEqual(report['fish_school_renders'],3)
            f=(output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            with Image.open(output/'image.png') as preview:
                tail=np.asarray(preview)[155:171,12:23]
                self.assertTrue(np.any(tail[:,:,2]>100))
                self.assertLess(tail[:,:,0].max(),200)
                saved=(output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),preview.tobytes())

    def test_curved_fish_school_exports_a_spiral_and_recovers_a_closed_orbit(self):
        from fish_school import detect
        from vd_image import convert

        def scene(count,radius,growth,step,fixed=False,size=8.4):
            root='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
            fish=('<defs><g id="f"><path fill="#7369a9" d="M-.77 0L-1.66-.49 -1.19 0 -1.66.49z'
                  'M-.55-.27 -.19-.78 .33-.29z"/><ellipse rx="1" ry=".5" fill="#8cb7de"/>'
                  '<circle cx=".52" cy="-.1" r=".115" fill="#f0f6dc"/></g></defs>')
            copies=[]
            for i in range(count):
                theta=206+step*i
                r=radius+growth*i
                x,y=132+r*math.cos(math.radians(theta)),132+r*math.sin(math.radians(theta))
                turn=1 if fixed else theta+82
                copies.append(f'<use href="#f" transform="translate({x:.3f} {y:.3f}) rotate({turn:g}) '
                              f'scale({size*r/radius:.3f})"/>')
            return (root+fish+''.join(copies)+'</svg>').encode()

        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            orbit,=detect(np.asarray(renderer.svg(scene(11,72,0,360/11,size=10.2))))
            self.assertEqual((orbit.turn.path,len(orbit.poses)),('orbit',11))
            self.assertFalse(detect(np.asarray(renderer.svg(scene(6,68,0,28,True)))))
            source=Path(tmp)/'spiral.svg'
            source.write_bytes(scene(6,53,5.6,32))
            output=Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,fish_school=True),renderer)
            report=json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            self.assertEqual(report['method'],'fish-school')
            parent,=report['parents']
            self.assertEqual((parent['path'],parent['copies']),('spiral',6))
            np.testing.assert_allclose(parent['center'],(132,132),atol=1.5)
            x,y,u,_=np.array(parent['pose']).T
            ratio=np.hypot(x-parent['center'][0],y-parent['center'][1])/u
            np.testing.assert_allclose(ratio,ratio[0])
            self.assertLess(report['f_error'],.19)
            f=(output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            with Image.open(output/'image.png') as preview:
                saved=(output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),preview.tobytes())

    def test_growing_fish_export_follows_a_fixed_radius(self):
        from vd_image import convert

        source_svg=('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
                    '<defs><g id="f"><path fill="#6576ad" d="M-.77 0L-1.6-.45 -1.19 0 -1.6.45z'
                    'M-.55-.27 -.19-.78 .33-.29z"/><ellipse rx="1" ry=".47" fill="#79abc7"/>'
                    '<circle cx=".52" cy="-.1" r=".115" fill="#f0f6dc"/></g></defs>')
        for i in range(6):
            angle=18+27*i
            x=132+75*math.cos(math.radians(angle))
            y=126+75*math.sin(math.radians(angle))
            source_svg+=(f'<use href="#f" transform="translate({x:.3f} {y:.3f}) '
                         f'rotate({angle+89}) scale({9.1+.55*i:.2f})"/>')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source=Path(tmp)/'fish.svg'
            source.write_text(source_svg+'</svg>')
            out=Path(tmp)/'result'
            convert(Namespace(image=source,output=out,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,fish_school=True),renderer)
            report=json.loads((out/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            self.assertEqual(report['method'],'fish-school')
            parent,=report['parents']
            self.assertEqual((parent['path'],parent['copies']),('fixed-radius',6))
            self.assertLessEqual(report['fish_school_renders'],3)
            self.assertGreater(np.ptp(np.asarray(parent['pose'])[:,2]),1.8)
            np.testing.assert_allclose(parent['center'],(132,126),atol=1.4)
            f=(out/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            self.assertLessEqual(report['f_bytes'],320)
            with Image.open(out/'image.png') as preview:
                saved=(out/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),preview.tobytes())
            centers=renderer.page.evaluate('''() => Array.from({length:Np.length}, (_,i) => i)
                .filter(i => D[Np[Np.length-1-i]][0]==='body')
                .map(i => {
                    let x=0,y=0,n=0;
                    for(let j=dvi[i];j<dvi[i+1];j+=4){x+=Bdv[j];y+=Bdv[j+1];n++}
                    return [128*(1+x/n),128*(1-y/n)]
                })''')
            self.assertEqual(len(centers),6)
            np.testing.assert_allclose(np.linalg.norm(np.array(centers)-[132,126],axis=1),75,atol=1.5)

    def test_cable_bridge_exports_a_shared_fan_and_rejects_a_bare_pier(self):
        from cable_bridge import detect
        from vd_image import convert

        # Draw from SVG geometry so the detector only sees the rasterized cables.
        root='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
        solids=('<circle cx="59" cy="49" r="16" fill="#e9bb92"/>'
                '<path fill="#a0bdce" d="M18 133H237V140H18zM121.5 36h5v138h-5z"/>')
        lines=''.join(f'M124 36L{124+5.5*j:g} 135' for j in range(-15,16) if j)
        raw=(root+f'<path fill="none" stroke="#c0c5e6" d="{lines}"/>'+solids+'</svg>').encode()
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            bare=renderer.svg((root+solids+'</svg>').encode())
            self.assertIsNone(detect(np.asarray(bare)))
            source=Path(tmp)/'bridge.svg'
            source.write_bytes(raw)
            output=Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,cable_bridge=True),renderer)
            report=json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            self.assertEqual(report['method'],'cable-bridge')
            self.assertLessEqual(report['cable_bridge_renders'],3)
            self.assertEqual([p['fan_counts'] for p in report['parents'] if p['kind']=='bridge-cables'],[[15,15]])
            f=(output/'image.f.txt').read_text()
            self.assertIn('*0d±0*2a',f)
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            with Image.open(output/'image.png') as preview:
                saved=(output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),preview.tobytes())

    def test_mixed_mode_exports_a_stroked_circle_orbit(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        circles = [(128, 128, 49), (128, 128, 104)]
        for i in range(6):
            turn = math.tau * (i / 6 + 1 / 12)
            circles.append((128 + 49 * math.sin(turn), 128 - 49 * math.cos(turn), 49))
        paths = ''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}"/>'
                        for x, y, r in circles)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" '
               'viewBox="0 0 256 256"><g fill="none" stroke="#d4bc69" '
               'stroke-width="2.3">' + paths + '</g></svg>')
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp) / 'orbit.svg'
            source.write_text(svg)
            output = Path(tmp) / 'result'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_mixed=True), renderer)
            report = json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual([(p['kind'],p['copies'],p['children']) for p in report['parents']],
                             [('circle-orbit',6,1),('concentric-ring',1,2)])
            self.assertLessEqual(renderer.renders, 12)
            f = (output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'], len(f.encode('utf8')))
            with Image.open(output/'image.png') as preview:
                saved = (output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_hex_lattice_exports_all_sixty_one_circles_and_two_rims(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        circles = [(21*(q+r/2), 21*math.sqrt(3)*r/2, 21)
                   for q in range(-4, 5) for r in range(-4, 5) if abs(q+r) <= 4]
        circles.extend([(0, 0, 106), (0, 0, 111)])
        paths = ''.join(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}"/>' for x,y,r in circles)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-128 -128 256 256">'
               '<g transform="rotate(28)" fill="none" stroke="#c7e8ee" stroke-width="1.45">'
               + paths + '</g></svg>')
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp) / 'lattice.svg'
            source.write_text(svg)
            output = Path(tmp) / 'result'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_mixed=True), renderer)
            report = json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'], report)
            parent, = report['parents']
            self.assertEqual((parent['layout'],parent['order'],parent['copies'],parent['children']),
                             ('hex-lattice',4,6,13))
            self.assertEqual(sum(6 if s['offset'] else 1 for s in parent['strokes']), len(circles))
            self.assertLessEqual(renderer.renders, 12)
            f = (output/'image.f.txt').read_text()
            self.assertIn('*.5d±0', f)
            self.assertLessEqual(len(f.encode('utf8')), 271)
            with Image.open(output/'image.png') as preview:
                saved = (output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_composed_rosette_exports_both_petal_bands_in_one_scene(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        petals = []
        for count, offset, radius, width, turn, ink in ((10,69,32,14,0,'#83dbbd'),(5,39,24,18,13,'#d899eb')):
            for i in range(count):
                angle = turn+360*i/count
                petals.append(f'<ellipse cy="{-offset}" rx="{width}" ry="{radius}" '
                              f'transform="rotate({angle:g})" stroke="{ink}" fill="none"/>')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-128 -128 256 256">'
               '<g transform="translate(-4 2)" stroke-width="2">'
               '<circle r="114" stroke="#819aa9" fill="none"/>'
               + ''.join(petals) + '<circle r="7" fill="#e2c999"/></g></svg>')
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp)/'ornament.svg'
            source.write_text(svg)
            output = Path(tmp)/'result'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, composed_radial=True),renderer)
            report = json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'], report)
            self.assertEqual(sorted(p['copies'] for p in report['parents'] if p['kind']=='radial-petals'),[5,10])
            self.assertIn('radial-rim',{p['kind'] for p in report['parents']})
            self.assertIn('radial-hub',{p['kind'] for p in report['parents']})
            self.assertLessEqual(renderer.renders,12)
            f = (output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            with Image.open(output/'image.png') as preview:
                self.assertEqual(renderer.render_document((output/'D_Image_VD.txt').read_text(),f).tobytes(),preview.tobytes())

    def test_filled_radial_face_keeps_small_ticks_and_hands(self):
        from vd_image import convert

        points = ''.join(f'<circle cy="-129.6" r="1" transform="rotate({n*6})"/>' for n in range(60))
        hands = ''.join(f'<path d="M0 0V{-reach}" stroke="#fff" stroke-width="{width}" '
                        f'transform="rotate({angle})"/>'
                        for reach,width,angle in ((129.6,1,252),(108,2,148.2),(90,4,102)))
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-180 -180 360 360">'
               '<circle r="162" fill="#505050"/><g fill="#fff">'+points+'</g>'+hands+'</svg>')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source=Path(tmp)/'clock.svg'
            source.write_text(svg)
            output=Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,composed_radial=True),renderer)
            report=json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            parents=report['parents']
            self.assertIn(('radial-ticks',60),[(p['kind'],p['copies']) for p in parents])
            self.assertEqual(sum(p['kind']=='radial-hand' for p in parents),3)
            detail=report['face_detail_error']
            self.assertLess(detail['composed'],detail['regular'])

    def test_radial_morph_recovers_an_out_and_back_sequence_from_a_filled_face(self):
        from vd_image import convert

        step_count=12
        petals=[]
        for i in range(step_count):
            t=1-abs(2*(i+1)/step_count-1)
            offset=48+21*t
            major=9+10*t
            minor=major*math.cos(math.tau*(.08+.10*t))
            ink=f'#{round(229-111*t):02x}{round(187+13*t):02x}{round(129+103*t):02x}'
            petals.append(f'<ellipse cy="{-offset:.3f}" rx="{minor:.3f}" ry="{major:.3f}" '
                          f'fill="{ink}" transform="rotate({23+360*i/step_count:g})"/>')
        ticks=''.join(f'<use href="#tick" transform="rotate({20*i})"/>' for i in range(1,18))
        svg=('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-131 -126 256 256">'
             '<circle r="110" fill="#283542"/><g fill="#c2ccdb">'
             '<circle id="tick" cy="-101" r="1.5"/>'+ticks+'</g>'+''.join(petals)+'</svg>')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source=Path(tmp)/'morph.svg'
            source.write_text(svg)
            output=Path(tmp)/'result'
            convert(Namespace(image=source,output=output,checkpoint=None,device='cpu',gemma=None,
                              budget=12,camera=None,composed_radial=True),renderer)
            report=json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'],report)
            parents=report['parents']
            morphs=[p for p in parents if p['kind']=='radial-morph']
            self.assertEqual([(p['copies'],p['morph']) for p in morphs],[(step_count,'return')])
            self.assertEqual(next(p['ink'] for p in parents if p['kind']=='radial-face'),[40,53,66])
            self.assertLess(report['f_error'],.09)
            self.assertLessEqual(report['composed_radial_renders'],3)
            f=(output/'image.f.txt').read_text()
            self.assertRegex(f,r'\*\.5d±\.5=(m[A-Z])\.n[A-Z]\.\1\*')
            self.assertEqual(report['f_bytes'],len(f.encode('utf-8')))
            with Image.open(output/'image.png') as preview:
                saved=(output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved,f).tobytes(),preview.tobytes())

    def test_lattice_stroke_fit_shares_budget_and_exports_live_g(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        circles = [(26.1*(q+r/2),26.1*math.sqrt(3)*r/2,26.1)
                   for q in range(-3,4) for r in range(-3,4) if abs(q+r)<=3]
        circles.append((0,0,108))
        paths = ''.join(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}"/>' for x,y,r in circles)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
               '<g transform="translate(129 126) rotate(7)" fill="none" stroke="#fbab99" stroke-width="3.35">'
               + paths + '</g></svg>')
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp)/'thick.svg'
            source.write_text(svg)
            reports = []
            bodies = []
            for fit in (False, True):
                output = Path(tmp)/str(fit)
                renderer.renders = 0
                convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                                  budget=12, camera=None, lattice_search=True, fit_lattice_strokes=fit),renderer)
                self.assertLessEqual(renderer.renders,12)
                reports.append(json.loads((output/'report.json').read_text()))
                bodies.append((output/'image.f.txt').read_text())
            baseline, styled = reports
            self.assertTrue(styled['accepted'])
            self.assertLess(styled['f_error'],baseline['f_error']-.04)
            self.assertIn('point_style',styled)
            self.assertEqual(*bodies)
            f = bodies[-1]
            self.assertEqual(styled['f_bytes'],len(f.encode('utf-8')))
            g = (output/'image.g.txt').read_text().strip()
            self.assertIn('VS=',g)
            self.assertIn('VB=',g)
            g_only = 'D_Image_VD;SW:256;SH:256;VS:2.0;LS:1;VB:0;G:'+g+';F:'+f+';\n'
            with Image.open(output/'image.png') as preview:
                self.assertEqual(renderer.render_document((output/'D_Image_VD.txt').read_text(),f).tobytes(),preview.tobytes())
                self.assertEqual(renderer.render_document(g_only,f).tobytes(),preview.tobytes())

    def test_mixed_mode_can_export_an_editable_repeated_outline_grid(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        paths = ''.join(f'<path d="M{x} {y}m0 1a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4'
                        'a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z"/>'
                        for y in (4, 14) for x in (4, 14))
        raw = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
               'viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round">'
               + paths + '</svg>').encode()
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            directory = Path(tmp)
            source = directory / 'outlined-grid.svg'
            source.write_bytes(raw)
            output = directory / 'result'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_mixed=True), renderer)
            report = json.loads((output/'report.json').read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['parents'], [{'kind':'repeated-motif','copies':2,'children':4}])
            self.assertLessEqual(renderer.renders, 12)
            f = (output/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'], len(f.encode('utf8')))
            with Image.open(output/'image.png') as preview:
                saved = (output/'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_mixed_mode_exports_compound_icon_layouts_within_budget(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        stroke = 'fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
        cases = (
            (24, f'<path {stroke} d="M3 6h18 M7 12h10 M10 18h4"/>', [('tapered-bars', 1, 3)]),
            (24, f'<path {stroke} d="M3 6h18 M3 12h10 M3 18h4"/>', [('tapered-bars', 1, 3)]),
            (24, f'<path {stroke} d="M21 6h-18 M21 12h-10 M21 18h-4"/>', [('tapered-bars', 1, 3)]),
            (24, f'<g {stroke}><rect x="8" y="3" width="13" height="7" rx="1"/>'
                 '<rect x="8" y="14" width="13" height="7" rx="1"/><path d="M2 9l3 3-3 3"/></g>',
                 [('repeated-motif', 2, 2), ('chevron', 2, 1)]),
            (24, f'<g {stroke} transform="rotate(90 12 12)"><rect x="8" y="3" width="13" height="7" rx="1"/>'
                 '<rect x="8" y="14" width="13" height="7" rx="1"/><path d="M2 9l3 3-3 3"/></g>',
                 [('repeated-motif', 2, 2), ('chevron', 2, 1)]),
            (16, '<path fill="#fff" fill-rule="evenodd" d="M1.5 0h13Q16 0 16 1.5v13Q16 16 14.5 16h-13'
                 'Q0 16 0 14.5v-13Q0 0 1.5 0zM1 1h4v14H1zM6 1h4v14H6zM11 1h4v14h-4z"/>',
                 [('frame-slots', 3, 1), ('frame-border', 1, 1)]),
        )
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            directory = Path(tmp)
            for i, (size, shapes, expected) in enumerate(cases):
                with self.subTest(case=i, kind=expected[0][0]):
                    source = directory / f'icon{i}.svg'
                    source.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
                                      f'viewBox="0 0 {size} {size}">{shapes}</svg>')
                    output = directory / f'result{i}'
                    renderer.renders = 0
                    convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                                      budget=12, camera=None, grouped_mixed=True), renderer)
                    report = json.loads((output/'report.json').read_text())
                    self.assertTrue(report['accepted'], report)
                    parents = [(p['kind'], p['copies'], p['children']) for p in report['parents']]
                    if expected == [('tapered-bars', 1, 3)]:
                        self.assertIn(parents, [expected, [('tapered-bars', 3, 1)]])
                    else:
                        self.assertEqual(parents, expected)
                    self.assertLessEqual(renderer.renders, 12)
                    f = (output/'image.f.txt').read_text()
                    self.assertEqual(report['f_bytes'], len(f.encode('utf8')))
                    with Image.open(output/'image.png') as preview:
                        saved = (output/'D_Image_VD.txt').read_text()
                        self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_arrow_list_uses_one_constant_height_bar_recipe(self):
        from motif_groups import CAMERA, programs

        shapes = ('<path d="M5 5v14m-3-3 3 3 3-3 M11 6h2 M11 10h5 M11 14h8 M11 18h11" '
                  'fill="none" stroke="#fff" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
               + shapes + '</svg>')
        with Renderer() as renderer:
            target = renderer.svg(svg.encode())
            proposals = [(f,parents) for f,parents in programs(target)
                         if parents[0]['kind']=='arrow-head' and parents[-1]['copies']==4]
            self.assertTrue(proposals)
            f, parents = proposals[0]
            self.assertEqual(parents[-1], {'kind':'bar-stack','copies':4,'children':1})
            self.assertIn('*8a', f)
            image = renderer.render_f(f,CAMERA)
            self.assertLess(error(features(target),image),.23)
            self.assertEqual(renderer.render_document(document(f,CAMERA),f).tobytes(),image.tobytes())

    def test_structured_chart_keeps_segments_ticks_and_partial_status(self):
        from structured_chart import export

        bars = [f'<rect x="{30+20*i}" y="108" width="20" height="12" fill="rgb({220-10*i},{30+14*i},120)"/>'
                for i in range(9)]
        axis = '<path d="M30 121.5h180" stroke="#fff"/>'
        ticks = [f'<path d="M{x} 122v2" stroke="#fff"/>' for x in range(30,211,30)]
        label = '<text x="115" y="145" fill="#fff">50%</text>'
        with Renderer() as renderer, TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / 'chart.svg'
            raw = ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">'
                   + ''.join(bars) + axis + ''.join(ticks) + label + '</svg>').encode()
            source.write_bytes(raw)
            target = renderer.svg(raw)
            report = export(target, source, directory, renderer, 12)
            self.assertEqual(report['detected_segments'], 9)
            self.assertEqual(report['ticks'], 7)
            self.assertTrue(report['axis'])
            self.assertTrue(report['rendered_structure']['preserved'])
            self.assertTrue(report['partial'])
            self.assertFalse(report['accepted'])
            self.assertGreater(report['unresolved_pixels'], 8)
            self.assertLessEqual(report['renders'], 12)
            f = (directory/'image.f.txt').read_text()
            self.assertEqual(report['f_bytes'], len(f.encode('utf8')))
            saved = (directory/'D_Image_VD.txt').read_text()
            with Image.open(directory/'image.png') as preview:
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_mixed_conversion_recovers_outlined_panels_with_a_shared_border(self):
        from panel_groups import CAMERA
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        marks = [f'<rect x="3" y="{y}" width="18" height="8" rx="3" '
                 'fill="none" stroke="#0ff" stroke-width="2"/>' for y in (4, 12)]
        marks.extend(f'<circle cx="7" cy="{y}" r="1" fill="#fff"/>' for y in (8, 16))
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp) / 'outline.svg'
            source.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24">'
                              + ''.join(marks) + '</svg>', encoding='utf-8')
            output = Path(tmp) / 'output'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_mixed=True), renderer)
            report = json.loads((output / 'report.json').read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['parents'], [{'kind': 'outlined-panel', 'copies': 2, 'children': 3}])
            self.assertEqual(report['camera'], CAMERA.values())
            self.assertLessEqual(renderer.renders, 12)
            f = (output / 'image.f.txt').read_text()
            self.assertIn('*0r', f)
            self.assertEqual(len(f.encode('utf-8')), report['f_bytes'])
            with Image.open(output / 'image.png') as preview:
                saved = (output / 'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_mixed_conversion_combines_groups_within_one_budget(self):
        from vd_image import convert

        class CountedRenderer(Renderer):
            renders = 0

            def render_f(self, f, camera):
                self.renders += 1
                return super().render_f(f, camera)

        marks = ['<circle cx="122" cy="74" r="8" fill="#fff"/>']
        for j in range(7):
            for distance, phase, fill in ((23, .03, '#0ff'), (44, .09, '#f0f')):
                a = math.tau * (j/7 + phase)
                x, y = 122 + distance*math.sin(a), 74 - distance*math.cos(a)
                marks.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.5" fill="{fill}"/>')
        for x in (71, 99, 127, 155, 183):
            marks.extend((f'<rect x="{x-2.5}" y="183" width="5" height="12" fill="#ff0"/>',
                          f'<circle cx="{x}" cy="171" r="4" fill="#ff0"/>'))
        with CountedRenderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            source = Path(tmp) / 'mixed.svg'
            source.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">'
                              + ''.join(marks) + '</svg>', encoding='utf-8')
            output = Path(tmp) / 'output'
            convert(Namespace(image=source, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_mixed=True), renderer)
            result = json.loads((output / 'report.json').read_text())
            self.assertTrue(result['accepted'])
            self.assertEqual(result['method'], 'grouped-mixed')
            self.assertEqual(result['parents'], [{'copies': 7, 'children': 2, 'kind': 'radial'},
                                                 {'copies': 5, 'children': 2, 'kind': 'row'}])
            self.assertEqual(result['standalone'], 1)
            self.assertLessEqual(renderer.renders, 12)
            self.assertEqual(result['render_budget']['mixed_used'] + result['render_budget']['regular_limit'], 12)
            f = (output / 'image.f.txt').read_text()
            self.assertEqual(len(f.encode('utf-8')), result['f_bytes'])
            with Image.open(output / 'image.png') as preview:
                saved = (output / 'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_radial_conversion_recovers_parents_from_svg(self):
        from vd_image import convert

        marks = []
        for copies, distance, color, phase in ((5, 29, '#0ff', .04), (5, 46, '#fff', .09),
                                                (8, 68, '#f0f', -.03), (8, 91, '#ff0', .01)):
            for j in range(copies):
                angle = math.tau * (j / copies + phase)
                x = 128 + distance * math.sin(angle)
                y = 128 - distance * math.cos(angle)
                marks.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.5" fill="{color}"/>')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            target = Path(tmp) / 'orbits.svg'
            target.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">'
                              + ''.join(marks) + '</svg>', encoding='utf-8')
            output = Path(tmp) / 'radial'
            convert(Namespace(image=target, output=output, checkpoint=None, device='cpu', gemma=None,
                              budget=12, camera=None, grouped_radial=True), renderer)
            report = json.loads((output / 'report.json').read_text())
            self.assertTrue(report['accepted'])
            self.assertEqual(report['method'], 'grouped-radial')
            self.assertEqual(report['parents'], [{'copies': 5, 'children': 2}, {'copies': 8, 'children': 2}])
            f = (output / 'image.f.txt').read_text()
            self.assertEqual(len(f.encode('utf-8')), report['f_bytes'])
            with Image.open(output / 'image.png') as preview:
                saved = (output / 'D_Image_VD.txt').read_text()
                self.assertEqual(renderer.render_document(saved, f).tobytes(), preview.tobytes())

    def test_grouped_signal_conversion_exports_editable_parents_and_falls_back(self):
        from signal_groups import CAMERA
        from vd_image import convert

        f = ('top*-6*.02x±.68*.28y*.9u±.24*0r=beam*-4*.07u*.125v±.5*.193w*7a+'
             'pip*.14y*-24*.033u*0v±.5*7a,'
             'low*-5*0x±.64*-.29y*.86u±-.27*0g=fin*-3*.077u*.5v±.5*5a+'
             'light*-.14y*-12*.023u*0v±.5*3a')
        with Renderer() as renderer, TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            target = Path(tmp) / 'target.png'
            output = Path(tmp) / 'grouped'
            renderer.render_f(f, CAMERA).save(target)
            options = Namespace(image=target, output=output, checkpoint=None, device='cpu',
                                gemma=None, budget=12, camera=None, grouped_signals=True)
            convert(options, renderer)
            result = json.loads((output / 'report.json').read_text())
            self.assertTrue(result['accepted'])
            self.assertEqual(result['method'], 'grouped-signals')
            self.assertEqual(result['parents'], [{'copies': 6, 'children': 2}, {'copies': 5, 'children': 2}])
            actual_f = (output / 'image.f.txt').read_text()
            self.assertEqual(len(actual_f.encode('utf-8')), result['f_bytes'])
            saved = (output / 'D_Image_VD.txt').read_text()
            with Image.open(output / 'image.png') as preview:
                self.assertEqual(renderer.render_document(saved, actual_f).tobytes(), preview.tobytes())

            options.image = ROOT / 'tools/vd-image/benchmarks/bootstrap-v1/circle.svg'
            options.output = Path(tmp) / 'fallback'
            convert(options, renderer)
            fallback = json.loads((options.output / 'report.json').read_text())
            self.assertEqual(fallback['method'], 'primitives')
            self.assertNotIn('parents', fallback)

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
