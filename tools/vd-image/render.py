"""Render with the checked-out VD interpreter and a fixed viewport."""
import base64
import io
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from scene import SIZE, Camera, serialize

ROOT = Path(__file__).resolve().parents[2]
URL = 'http://vd.test/eddie/V.html'
PRESET = 'front-black-256-v1'
PANEL_ASSETS = {'vd-text.js':'application/javascript','vd-input.js':'application/javascript',
                **dict.fromkeys(['vd-image.js','vd-form.js','vd-behavior.js','vd-ml-editor.js',
                                 'vd-model.js','models/behavior.js','models/wire.js','models/design.js','models/outline.js','models/everyday.js','models/motion.js',
                                 'models/workshop.js'],'application/javascript'),
                'vd-prompt-model.json':'application/json'}


def decode(png):
    with Image.open(io.BytesIO(png)) as image:
        return image.convert('RGB')


class Renderer:
    def __enter__(self):
        self.pw = sync_playwright().start()
        try:
            self.browser = self.pw.chromium.launch(
                executable_path=os.environ.get('VD_CHROMIUM') or None,
                args=['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader',
                      '--enable-unsafe-swiftshader', '--disable-background-networking'],
            )
            self.page = None
            self.calls = 0
            self.source = (ROOT / 'eddie/V.html').read_text(encoding='utf-8')
            return self
        except BaseException:
            self.pw.stop()
            raise

    def __exit__(self, *_):
        try:
            self.browser.close()
        finally:
            self.pw.stop()

    def reset(self, document=None):
        if self.page:
            self.page.close()
        self.page = self.browser.new_page()
        self.page.set_default_timeout(15000)

        def route(request):
            address = request.request.url.split('?')[0]
            base = URL.rsplit('/',1)[0]
            if address == URL:
                request.fulfill(body=self.source, content_type='text/html')
            elif document is not None and address == base + '/D_Image_VD.txt':
                request.fulfill(body=document, content_type='text/plain')
            elif address.startswith(base+'/') and (name := address.removeprefix(base+'/')) in PANEL_ASSETS:
                path = ROOT/'eddie'/name
                if path.is_file():
                    request.fulfill(path=path,content_type=PANEL_ASSETS[name])
                else:
                    request.abort()
            else:
                request.abort()

        self.page.route('**/*', route)
        self.page.add_init_script('window.requestAnimationFrame = () => 0')
        self.page.goto(URL + ('?D_Image_VD' if document is not None else ''))
        self.page.wait_for_function('Boolean(window.gl && window.Gvert && window.Gfrag)', polling=25)
        self.calls = 0

    def render(self, shapes, camera=Camera()):
        return self.render_f(serialize(shapes), camera)

    def render_f(self, f, camera=Camera()):
        if self.page is None or self.calls >= 96:
            self.reset()
        self.calls += 1
        result = self.page.evaluate('''async ({f,size,camera}) => {
            const render = async () => {
                G=[]; GV=[]; Gp=[]; GB=[]; GBd=[]; GD=[]; GE=[];
                D=[]; E=[]; dvc=[]; F=f;
                SW=SH=size; VS=(camera.VS??2).toFixed(3); LS=1; VB=camera.VB??0; Bb=camera.Bb??1; cl=1;
                VP=camera.VP; Vu=camera.Vu; Vzu=1; Vx=Vy=Vz=Vv=Vw=Vo=0; dT=0;
                V.width=V.height=U.width=U.height=size;
                gl.viewport(0,0,size,size); gl.clearColor(0,0,0,1); gl.lineWidth(1);
                Gvert=loadPointVertexShader();
                await F2DE(); DE2B();
                if (Bdv.length > 4096*4 || !Bdv.every(Number.isFinite)) throw Error('Invalid VD vertices');
                draw();
                const error=gl.getError();
                if (error!==gl.NO_ERROR) throw Error('VD WebGL error '+error);
                return V.toDataURL().split(',')[1];
            };
            let watchdog;
            try {
                return await Promise.race([render(),new Promise((_,reject)=>{
                    watchdog=setTimeout(()=>reject(Error('VD render timed out')),4000);
                })]);
            } finally { clearTimeout(watchdog); }
        }''', {'f': f, 'size': SIZE, 'camera': camera.values()})
        return decode(base64.b64decode(result))

    def render_document(self, document, f):
        self.reset(document)
        self.page.wait_for_function('(f) => F === f && !f2deLoading', arg=f, polling=25)
        result = self.page.evaluate('''() => {
            Gexec(); DE2B(); draw();
            return V.toDataURL().split(',')[1];
        }''')
        self.calls = 96
        return decode(base64.b64decode(result))

    def svg(self, data):
        return self.svg_batch([data])[0]

    def svg_batch(self, items):
        if self.page is None:
            self.reset()
        result = self.page.evaluate('''async ({items,size}) => {
            const canvas=document.createElement('canvas');
            canvas.width=canvas.height=size;
            const ctx=canvas.getContext('2d');
            const images=await Promise.all(items.map(async svg => {
                const img=new Image();
                img.src='data:image/svg+xml;base64,'+svg;
                await img.decode();
                return img;
            }));
            return images.map(img => {
                const scale=size/Math.max(img.naturalWidth,img.naturalHeight);
                ctx.fillStyle='#000';
                ctx.fillRect(0,0,size,size);
                const w=Math.max(1,Math.round(img.naturalWidth*scale));
                const h=Math.max(1,Math.round(img.naturalHeight*scale));
                ctx.drawImage(img,Math.floor((size-w)/2),Math.floor((size-h)/2),w,h);
                return canvas.toDataURL().split(',')[1];
            });
        }''', {'items': [base64.b64encode(data).decode() for data in items], 'size': SIZE})
        return [decode(base64.b64decode(item)) for item in result]
