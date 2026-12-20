import io
import json
import os
import shutil
from contextlib import redirect_stdout
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase, skipUnless
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from render import ROOT, Renderer
from text_vd import compile_prompt, compile_scenes, interpret


HAS_NODE = bool(shutil.which(os.environ.get('VD_NODE','node')))


class PromptTraining(TestCase):
    def test_convert_command_still_dispatches_to_the_image_converter(self):
        from vd_image import main

        with patch('vd_image.Renderer'),patch('vd_image.convert') as convert:
            main(['convert','target.png','output'])
        convert.assert_called_once()

    def test_grouping_holds_out_recolors_and_equivalent_values(self):
        from train_prompt import geometry_key

        chart = dict(kind='chart',color='#f96',values=[1,2.5,5])
        self.assertEqual(geometry_key(chart),geometry_key(dict(chart,color='#59f',values=[2,5,10])))
        self.assertNotEqual(geometry_key(chart),geometry_key(dict(chart,values=[2,6,10])))
        shapes = dict(kind='shapes',shape='dot',layout='orbit',count=8)
        self.assertEqual(geometry_key(shapes),geometry_key(dict(shapes,shape='circle')))
        self.assertNotEqual(geometry_key(shapes),geometry_key(dict(shapes,count=9)))

    def test_frozen_holdout_keeps_recolors_out_of_later_shards(self):
        from train_prompt import geometry_key
        from train_structures import separate

        test = dict(split='test',image_sha256='test',
                    recipe=dict(kind='chart',values=[3,6,9],color='#59f'))
        duplicate = dict(split='train',image_sha256='duplicate',
                         recipe=dict(test['recipe'],values=[1,2,3],color='#f96'))
        training = dict(split='train',image_sha256='train',
                        recipe=dict(test['recipe'],values=[2,2,2]))
        corpora = {'added':[duplicate,training],'holdout':[test]}
        with patch('train_structures._rows',side_effect=corpora.__getitem__):
            fitted,checked = separate(['added'],'holdout',1,
                                      {'holdout':[['test',geometry_key(test['recipe'])]]})
        self.assertEqual(fitted,[training])
        self.assertEqual(checked,[test])


@skipUnless(HAS_NODE,'Node.js is required for the shared text compiler checks')
class TextRecipes(TestCase):
    def test_fleet_gap_and_camera_travel_with_the_document(self):
        scene = compile_prompt('Two lanes of four scooters, back lane smaller, leave the second bay empty')
        recipe = scene['recipe']
        self.assertEqual((recipe['lanes'],recipe['count'],recipe['backScale']), (2,4,.75))
        self.assertEqual(recipe['missing'],[[1,2]])
        self.assertEqual(scene['count'],7)
        self.assertIn(';G:'+scene['g']+';F:'+scene['f']+';',scene['document'])
        self.assertEqual(scene['fBytes'],len(scene['f'].encode('utf-8')))

    def test_rejects_invalid_values_and_ignores_script_fields(self):
        for prompt in ('Bar chart with values 2, -4, 9','Seventy triangles in a row', 'Draw a mountain'):
            with self.subTest(prompt=prompt):
                if prompt.startswith('Seventy'):
                    prompt = prompt.replace('Seventy','70')
                with self.assertRaises(ValueError):
                    compile_prompt(prompt)
        row, = compile_scenes([{'recipe':dict(kind='shapes',count=3,g='alert(1)',f='alert(2)')}])
        self.assertNotIn('alert',row['scene']['document'])

    def test_ollama_receives_a_recipe_request(self):
        output = io.BytesIO(json.dumps({'message':{'content':'{"kind":"chart","values":[10,20]}'}}).encode())
        with patch('text_vd.build_opener') as opener:
            opener.return_value.open.return_value = output
            recipe = interpret('Chart 10 and 20','gemma4:e4b')
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url,'http://127.0.0.1:11434/api/chat')
        self.assertEqual(json.loads(request.data)['format'],'json')
        self.assertEqual(recipe,{'kind':'chart','values':[10,20]})


@skipUnless(os.environ.get('VD_IMAGE_BROWSER_TEST'),'Set VD_IMAGE_BROWSER_TEST=1 for browser tests')
class InputPanel(TestCase):
    @skipUnless(HAS_NODE,'Node.js is required for the shared text compiler checks')
    def test_chart_and_fleet_fit_and_download_offline(self):
        from text_vd import adjusted_view

        recipes = [
            dict(kind='chart',values=[6,0,2,6,2],color='yellow'),
            dict(kind='fleet',color='cyan',lanes=3,count=4,backScale=.75,missing=[[1,2],[3,4]]),
        ]
        scenes = [r['scene'] for r in compile_scenes([dict(recipe=p,encoding='compact') for p in recipes])]
        scenes[0] = adjusted_view(scenes[0],.83,9,-13)
        handler = partial(SimpleHTTPRequestHandler,directory=str(ROOT))
        with ThreadingHTTPServer(('127.0.0.1',0),handler) as server, Renderer() as renderer, \
                TemporaryDirectory() as directory:
            runner = Thread(target=server.serve_forever,daemon=True)
            runner.start()
            page = renderer.browser.new_page(viewport={'width':420,'height':740})
            page.route('https://www.youtube.com/**',lambda route:route.abort())
            page.add_init_script('window.requestAnimationFrame = () => 0')
            requests = []
            page.on('request',lambda request:requests.append(request.method))
            try:
                for scene in scenes:
                    picture = renderer.render_document(scene['document'],scene['f'])
                    picture.save(Path(directory)/(scene['recipe']['kind']+'.png'))
                page.goto(f'http://127.0.0.1:{server.server_port}/eddie/V.html')
                page.wait_for_function('Boolean(navigator.serviceWorker.controller)',polling=25,timeout=15000)
                page.context.set_offline(True)
                page.reload()
                # First use of these readers happens after the network was cut.
                for field, text, label in [
                    ('F', 'ML_3D wireframe of a house', 'wireframe · house'),
                    ('F', 'ML_clean mesh laptop', 'crease edges · laptop'),
                    ('F', 'ML_For my pocket compass, put four divisions on the dial. Close it with a hinged lid and leave off the cord ring.', 'workshop'),
                    ('F', 'ML_a blue butterfly', 'motion'),
                    ('G', 'ML_make the wings flap', 'flap UpperWing, LowerWing'),
                ]:
                    el=page.locator('#'+field+'Div')
                    el.fill(text)
                    el.press('Enter')
                    page.wait_for_function("!mlStatus.textContent.startsWith('ML · reading')", polling=25, timeout=25000)
                    self.assertIn(label, page.locator('#mlStatus').text_content())
                self.assertEqual(page.locator('#vdInput,#vdPrompt,#vdImage,#mlHint').count(),0)
                # The optional workshop can reuse the cached image and text libraries.
                page.add_script_tag(path=str(Path(__file__).with_name('workshop.js')))
                page.locator('#vdInput summary').click()
                for mode,label in (('auto','Chart'),('fleet','Fleet')):
                    kind=label.lower()
                    page.select_option('#vdImageMode',mode)
                    page.locator('#vdImage').set_input_files(Path(directory)/(kind+'.png'))
                    page.click('#vdConvert')
                    page.wait_for_function("!document.querySelector('#vdConvert').disabled",polling=25,timeout=25000)
                    status=page.locator('#vdStatus').inner_text()
                    self.assertIn(label+' fitted on this device',status)
                    self.assertIn('passes browser size check',status)
                    form=page.evaluate('F')
                    self.assertIn(f'{len(form.encode())} F bytes',status)
                    if kind=='chart':
                        self.assertNotEqual(page.evaluate('Vu'),.000244140625)
                    else:
                        self.assertEqual(form,scenes[1]['f'])
                    with page.expect_download() as pending:
                        page.click('#vdDownload')
                    saved=Path(directory)/(kind+'.txt')
                    pending.value.save_as(saved)
                    self.assertIn(';F:'+form+';',saved.read_text())
                blank=Path(directory)/'blank.png'
                Image.new('RGB',(256,256)).save(blank)
                page.select_option('#vdImageMode','auto')
                page.locator('#vdImage').set_input_files(blank)
                page.click('#vdConvert')
                page.wait_for_function("!document.querySelector('#vdConvert').disabled",polling=25,timeout=25000)
                self.assertIn('No supported chart or scooter fleet',page.locator('#vdStatus').inner_text())
                self.assertEqual(page.evaluate('F'),form)
                page.select_option('#vdExamples','0')
                page.click('#vdGenerate')
                self.assertIn('12/12 render checks',page.locator('#vdStatus').inner_text())
                self.assertNotIn('POST',requests)
                self.assertEqual(page.locator('iframe[title="VD candidate renderer"]').count(),0)
            finally:
                page.close()
                server.shutdown()
                runner.join(timeout=5)

    @skipUnless(HAS_NODE,'Node.js is required for compact recipe checks')
    def test_compact_chart_and_fleet_admit_new_layouts(self):
        from compare import error,features
        from text_vd import check_scene

        recipes = [
            dict(kind='chart',values=[9,3,9,3,9],color='blue'),
            dict(kind='fleet',color='cyan',lanes=1,count=3,missing=[[1,2]]),
        ]
        with Renderer() as renderer:
            for recipe in recipes:
                with self.subTest(kind=recipe['kind']):
                    older,newer = compile_scenes([dict(recipe=recipe,encoding=encoding)
                                                 for encoding in ('standard','compact')])
                    before,a = check_scene(older['scene'],renderer)
                    after,b = check_scene(newer['scene'],renderer)
                    self.assertFalse(before['accepted'])
                    self.assertTrue(after['accepted'])
                    self.assertLess(after['f_bytes'],before['f_bytes'])
                    self.assertLess(error(features(a),b),.01)

    @skipUnless(HAS_NODE,'Node.js is required for repeated-shape recipes')
    def test_learned_image_recipe_reconstructs_an_unseen_shape_row(self):
        from prompt_recipes import fit
        from serve_vd import image_document
        from text_vd import check_scene

        requests = [{'recipe':dict(kind='shapes',shape='triangle',count=n,color=color)}
                    for n,color in ((5,'orange'),(9,'blue'))]
        first,second = [result['scene'] for result in compile_scenes(requests)]
        with Renderer() as renderer:
            comparison,train_image = check_scene(first,renderer)
            self.assertTrue(comparison['accepted'])
            model = fit([(train_image,first['recipe'])])
            raw = io.BytesIO()
            renderer.render_document(second['document'],second['f']).save(raw,format='PNG')
            result = image_document(raw.getvalue(),'png','general',None,renderer,model)
        self.assertEqual(result['report']['method'],'learned-shapes')
        self.assertTrue(result['report']['accepted'])
        self.assertEqual(result['report']['f_bytes'],len(second['f'].encode('utf-8')))
        self.assertIn(';F:'+second['f']+';',result['document'])

    def test_static_panel_generates_verifies_downloads_and_moves(self):
        with Renderer() as renderer, TemporaryDirectory() as directory:
            renderer.reset()
            page = renderer.page
            page.set_viewport_size({'width':420,'height':740})
            self.assertEqual(page.locator('#vdInput,#vdPrompt,#vdImage,#mlHint').count(),0)
            page.add_script_tag(path=str(Path(__file__).with_name('workshop.js')))
            page.locator('#vdInput summary').click()
            page.select_option('#vdExamples','0')
            page.click('#vdGenerate')
            page.wait_for_function("document.querySelector('#vdStatus').textContent.includes('12/12 render checks')")
            form = page.evaluate('F')
            self.assertIn('A.A*-32*7a',form)
            with page.expect_download() as pending:
                page.click('#vdDownload')
            saved = Path(directory)/'D.txt'
            pending.value.save_as(saved)
            self.assertIn(';F:'+form+';',saved.read_text())

            page.select_option('#vdExamples','3')
            page.click('#vdGenerate')
            page.wait_for_function("document.querySelector('#vdStatus').textContent.includes('Rotation is running')")
            spin = page.evaluate('''() => {
                time=0;DE2B();let a=Bdv.slice(0,4);
                time=1000;DE2B();return [Vv, a.join(',')!==Bdv.slice(0,4).join(',')];
            }''')
            self.assertEqual(spin,[.25,True])

            page.select_option('#vdExamples','4')
            page.click('#vdGenerate')
            page.wait_for_function("document.querySelector('#vdStatus').textContent.includes('Drag across the drawing')")
            result = page.evaluate('''() => {
                uiDiv.dispatchEvent(new PointerEvent('pointerdown',{clientX:100,clientY:100}));
                uiDiv.dispatchEvent(new PointerEvent('pointermove',{clientX:192,clientY:100,buttons:1}));
                DE2B();return Vv;
            }''')
            self.assertAlmostEqual(result,.25,places=5)

    @skipUnless(HAS_NODE,'Node.js is required for the full codec check')
    def test_local_service_loads_images_and_checks_a_text_scene(self):
        from serve_vd import VDHandler

        with ThreadingHTTPServer(('127.0.0.1',0),VDHandler) as server, Renderer() as renderer, \
                TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            server.checkpoint = None
            server.gemma = None
            runner = Thread(target=server.serve_forever,daemon=True)
            runner.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(base+'/eddie/Workshop.html',timeout=5) as response:
                    self.assertIn(b'id="vdInput"',response.read())
                with urlopen(base+'/eddie/V.html',timeout=5) as response:
                    self.assertNotIn(b'id="vdInput"',response.read())

                def send(path,data,fmt):
                    request = Request(base+'/api/vd/'+path,data=data,headers={'Content-Type':fmt})
                    with urlopen(request,timeout=60) as response:
                        return json.load(response)

                with self.assertRaises(HTTPError) as missing:
                    urlopen(base+'/.git/config',timeout=5)
                self.assertEqual(missing.exception.code,404)

                report = send('check',b'{"recipe":{"kind":"shapes","shape":"ring","count":8,"layout":"orbit","color":"cyan"}}','application/json')
                self.assertTrue(report['structure_passed'],report)
                self.assertTrue(report['accepted'],report)
                self.assertLessEqual(report['f_bytes'],report['smallest']['bytes'])

                scene = compile_prompt('One row of five blue dots')
                target = renderer.render_document(scene['document'],scene['f'])
                image = Path(directory)/'input.png'
                target.save(image)
                converted = send('convert?format=png&mode=general',image.read_bytes(),'application/octet-stream')
                form = converted['document'].split(';F:',1)[1].split(';',1)[0]
                self.assertEqual(len(form.encode('utf-8')),converted['report']['f_bytes'])
                self.assertTrue(renderer.render_document(converted['document'],form).getbbox())
            finally:
                server.shutdown()
                runner.join(timeout=5)
