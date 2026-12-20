"""Build the portable VD editor and standalone browser library, using only the checkout."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re

WEB = Path(__file__).resolve().parents[2] / 'eddie'
SCRIPTS = re.compile(r'<script src="([^"]+)" defer></script>\s*')


def script(text):
    return '<script>\n'+text.replace('</script',r'<\/script')+'\n</script>\n'


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    source = (WEB/'V.html').read_text(encoding='utf-8')
    base = SCRIPTS.sub('', source)
    assets = {name:(WEB/name).read_text(encoding='utf-8') for name in SCRIPTS.findall(source)}
    # Isolated image ranking needs a native canvas, never another inference pack.
    renderer = base.replace('<head>', '<head><meta name="vd-image-render">')
    renderer = renderer.replace('</body>', ''.join(script(assets[n]) for n in
        ('vd-text.js','vd-image.js','vd-input.js'))+'</body>')
    library = ['window.VDRenderer='+json.dumps(renderer)+';',
               'window.VDPromptModel='+(WEB/'vd-prompt-model.json').read_text(encoding='utf-8')+';']
    library.extend(code for name,code in assets.items() if name not in ('vd-ml-editor.js','vd-input.js'))
    for name, info in json.loads((WEB/'models/manifest.json').read_text()).items():
        data=(WEB/'models'/f'{name}.js').read_bytes()
        if sha256(data).hexdigest()!=info['sha256']:
            raise ValueError(f'Checksum failed for {name}')
        library.append(data.decode())
    library='\n'.join(library)
    portable = script('window.VDOffline=true;')+script(library)+script(assets['vd-ml-editor.js'])+script(assets['vd-input.js'])
    files={'V.Offline.html':base.replace('</body>',portable+'</body>'),'VD.Library.js':library}
    for name,content in files.items():
        data=content.encode()
        (destination/name).write_bytes(data)
        print(name,len(data),sha256(data).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    build(parser.parse_args().destination)
