"""Serve the VD input panel and its same-origin local model endpoints."""
from argparse import Namespace
from contextlib import nullcontext
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit

from render import ROOT, Renderer
from text_vd import check_scene, compile_scenes, interpret

FORMATS = frozenset(('png','jpg','jpeg','gif','webp','avif','jxl','svg','svgz','bmp','tif','tiff','jp2'))
MODES = {'general':None,'mixed':'grouped_mixed','fleet':'wheeled_fleets','fish':'fish_school',
         'bridge':'cable_bridge','radial':'composed_radial','signals':'grouped_signals','chart':None}
FILES = ROOT/'eddie'


def image_document(raw, fmt, mode, checkpoint, renderer=None, shape_model=None, structure_model=None):
    from vd_image import convert, source

    with TemporaryDirectory(prefix='vd-input-') as directory, (nullcontext(renderer) if renderer else Renderer()) as renderer:
        work = Path(directory)
        image_path = work/f'input.{fmt}'
        image_path.write_bytes(raw)
        candidate = None
        if structure_model and mode in ('chart','fleet'):
            from structured_recipes import reconstruct
            candidate = reconstruct(source(image_path,renderer),structure_model,mode,renderer,image_path)
        elif shape_model and mode=='general':
            from prompt_recipes import reconstruct
            candidate = reconstruct(source(image_path,renderer),shape_model,renderer,image_path)
        if candidate is not None:
            scene,_,report = candidate
            if report['accepted']:
                return dict(document=scene['document'],report=report)
        output = work/'result'
        budget = 12
        chart = None
        if mode=='chart':
            from structured_chart import export
            output.mkdir()
            report = export(source(image_path,renderer),image_path,output,renderer,4)
            budget -= report['renders']
            saved = output/'D_Image_VD.txt'
            if saved.is_file():
                report['method'] = 'chart'
                chart = dict(document=saved.read_text(),report=report)
                if report['accepted']:
                    return chart
        args = Namespace(image=image_path,output=output,checkpoint=checkpoint,device='cpu',gemma=None,
                         camera=None,budget=budget)
        if option := MODES[mode]:
            setattr(args,option,True)
        convert(args,renderer)
        report = json.loads((output/'report.json').read_text())
        if chart and not report['accepted'] and chart['report']['f_error'] < report['f_error']:
            return chart
        if chart:
            report['chart_candidate'] = chart['report']
        return dict(document=(output/'D_Image_VD.txt').read_text(),report=report)


class VDHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args,directory=str(ROOT),**kwargs)

    def data(self, value, status=200):
        body = json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

    def static_allowed(self, path):
        if path=='/index.html':
            return True
        if not path.startswith('/eddie/') or '..' in Path(path).parts:
            return False
        relative = Path(path.removeprefix('/eddie/'))
        if any(part.startswith('.') for part in relative.parts):
            return False
        resolved = (FILES/relative).resolve()
        return resolved.is_relative_to(FILES.resolve()) and resolved.is_file()

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path=='/api/vd/capabilities':
            self.data(dict(text=True,image=True,gemma=bool(self.server.gemma),checkpoint=bool(self.server.checkpoint)))
        elif path=='/':
            self.send_response(302)
            self.send_header('Location','/eddie/V.html')
            self.end_headers()
        elif path=='/eddie/Workshop.html':
            # Leave the regular viewer and its offline cache free of workshop controls.
            html=(FILES/'V.html').read_text(encoding='utf-8')
            script=Path(__file__).with_name('workshop.js').read_text(encoding='utf-8')
            inject='<script>window.addEventListener("DOMContentLoaded",()=>{\n'+script+'\n});</script>'
            body=html.replace('</body>',inject+'</body>').encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.static_allowed(path):
            super().do_GET()
        else:
            self.send_error(404)

    def do_HEAD(self):
        if self.static_allowed(unquote(urlsplit(self.path).path)):
            super().do_HEAD()
        else:
            self.send_error(404)

    def body(self, limit, content_type):
        if self.headers.get_content_type()!=content_type:
            raise ValueError(f'Use {content_type} for this request.')
        try:
            length = int(self.headers.get('Content-Length','0'))
        except ValueError as exc:
            raise ValueError('Invalid upload length.') from exc
        if not 0<length<=limit:
            raise ValueError('The request is empty or exceeds the size limit.')
        raw = self.rfile.read(length)
        if len(raw)!=length:
            raise ValueError('The upload did not complete.')
        return raw

    def request_json(self):
        result = json.loads(self.body(16*1024,'application/json'))
        if not isinstance(result,dict):
            raise ValueError('Expected a JSON object.')
        return result

    def do_POST(self):
        location = urlsplit(self.path)
        origin = self.headers.get('Origin')
        if origin and urlsplit(origin).netloc!=self.headers.get('Host'):
            self.data({'error':'Open the input panel on the local VD service to use models.'},403)
            return
        try:
            if location.path=='/api/vd/interpret':
                if not self.server.gemma:
                    raise ValueError('Start the service with --gemma to enable local Gemma.')
                self.data({'recipe':interpret(self.request_json().get('prompt'),self.server.gemma)})
            elif location.path=='/api/vd/check':
                recipe = self.request_json().get('recipe')
                if not isinstance(recipe,dict):
                    raise ValueError('Generate a recipe before checking file sizes.')
                compiled, = compile_scenes([{'recipe':recipe}])
                if 'error' in compiled:
                    raise ValueError(compiled['error'])
                with Renderer() as renderer:
                    report,_ = check_scene(compiled['scene'],renderer)
                self.data(report)
            elif location.path=='/api/vd/convert':
                query = parse_qs(location.query)
                fmt = query.get('format',[''])[0]
                mode = query.get('mode',['general'])[0]
                if fmt not in FORMATS or mode not in MODES:
                    raise ValueError('Choose a supported image format and fitter.')
                raw = self.body(16*1024*1024,'application/octet-stream')
                self.data(image_document(raw,fmt,mode,self.server.checkpoint,
                                         shape_model=getattr(self.server,'shape_model',None),
                                         structure_model=getattr(self.server,'structure_model',None)))
            else:
                self.data({'error':'Unknown VD request.'},404)
        except URLError:
            self.data({'error':'Could not reach local Gemma in Ollama.'},503)
        except (ValueError, OSError, TimeoutError) as exc:
            self.data({'error':str(exc)},400)
        except Exception as exc:
            self.log_error('VD request failed: %s',exc)
            self.data({'error':'VD could not render this input. Check the service terminal for details.'},500)


def serve(host, port, checkpoint=None, gemma=None, shape_model=None, structure_model=None):
    if checkpoint is not None:
        checkpoint = checkpoint.resolve(strict=True)
    if shape_model is not None:
        shape_model = json.loads(shape_model.read_text())
        if shape_model.get('version')!=1 or not shape_model.get('shape') or not shape_model.get('taper'):
            raise ValueError('Choose the shape-model.json from train-prompt.')
    if structure_model is not None:
        structure_model = json.loads(structure_model.read_text())
        if structure_model.get('version')!=1 or not any(key in structure_model for key in ('chart','fleet')):
            raise ValueError('Choose the structure-model.json from train-structures.')
    with ThreadingHTTPServer((host,port),VDHandler) as server:
        server.checkpoint = checkpoint
        server.gemma = gemma
        server.shape_model = shape_model
        server.structure_model = structure_model
        print(f'Open http://{host}:{server.server_port}/eddie/V.html',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
