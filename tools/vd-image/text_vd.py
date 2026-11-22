"""Interpret text as a bounded VD recipe and verify the rendered scene."""
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np

from compare import CODEC_POLICY, compare_f, digest, error, features

COMPILER = Path(__file__).with_suffix('.cjs')
SCHEMA = (
    'Return one JSON object. Choose one of these shapes: '
    '{"kind":"shapes", "shape":"dot|circle|ring|triangle|square", '
    '"layout":"row|column|grid|orbit", "count":5, "rows":3, "columns":4, "taper":"none|smaller|larger"}; '
    '{"kind":"chart", "values":[12,20,35]}; '
    '{"kind":"fleet", "lanes":2, "count":4, "backScale":.75, "missing":[[1,2]]}. '
    'Fleet lanes and bays are one-based. Lane 1 is the front lane in the description. '
    'The missing pairs specify [lane,bay]. Each recipe can use color as a name or hex code, '
    'motion as none, spin, or touch, and seconds per turn for spin. '
    'For grids use 1–8 rows and columns, otherwise use 1–24 shapes. '
    'For fleets use 1–3 lanes and 1–8 bays. Use only the described recipe fields. '
    'If the request cannot be represented, return {"kind":"unsupported"}.'
)


def interpret(prompt, model):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt)>800:
        raise ValueError('Enter a prompt of up to 800 characters.')
    request = Request('http://127.0.0.1:11434/api/chat', data=json.dumps({
        'model':model,'stream':False,'format':'json',
        'messages':[{'role':'system','content':SCHEMA},{'role':'user','content':prompt}],
        'options':{'temperature':0,'num_predict':512},
    }).encode(), headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(request, timeout=90) as response:
        body = json.load(response)
    try:
        recipe = json.loads(body['message']['content'])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError('Gemma did not return a scene recipe.') from exc
    if not isinstance(recipe,dict):
        raise ValueError('Gemma did not return a scene recipe.')
    return recipe


def compile_scenes(requests):
    """Use the same compiler as the browser panel."""
    try:
        result = subprocess.run([os.environ.get('VD_NODE','node'),str(COMPILER)],
                                input=json.dumps(requests),text=True,capture_output=True,check=True,timeout=25)
    except FileNotFoundError as exc:
        raise ValueError('Node.js is required for the text CLI and full codec check.') from exc
    compiled = json.loads(result.stdout)
    return compiled


def compile_prompt(prompt, gemma=None, model=None):
    request = {'prompt':prompt,'model':model}
    if gemma:
        request['recipe'] = interpret(prompt,gemma)
    result, = compile_scenes([request])
    if 'error' in result:
        raise ValueError(result['error'])
    return result['scene']


def adjusted_view(scene, zoom, dx, dy):
    """Move a still scene through G while keeping its source F and intent in sync."""
    if not all(map(math.isfinite,(zoom,dx,dy))) or not .5<=zoom<=1.5:
        raise ValueError('Expected a finite, bounded view.')
    g = scene['g']
    adjusted = g.replace('Vu=.000244140625',f'Vu={zoom/4096:.12f}',1)
    adjusted = adjusted.replace('Vx=0,Vy=0',f'Vx={-dx/zoom:.5f},Vy={dy/zoom:.5f}',1)
    document = scene['document'].replace(';G:'+g+';',';G:'+adjusted+';')
    header,body = scene['svg'].split('>',1)
    transform = f'translate({128+dx:.5f} {128+dy:.5f}) scale({zoom:.5f}) translate(-128 -128)'
    svg = f'{header}><g transform="{transform}">{body.removesuffix("</svg>")}</g></svg>'
    probes = [dict(probe,x=128+dx+(probe['x']-128)*zoom,y=128+dy+(probe['y']-128)*zoom)
              for probe in scene['probes']]
    return dict(scene,document=document,svg=svg,g=adjusted,probes=probes)


def verify_probes(scene, image):
    visible = np.asarray(image).max(axis=2)>27
    matched = 0
    for probe in scene['probes']:
        x,y = (int(probe[axis]+.5) for axis in ('x','y'))
        found = visible[max(0,y-2):y+3,max(0,x-2):x+3].any()
        matched += bool(found)==probe['visible']
    return {'matched':matched,'total':len(scene['probes'])}


def check_scene(scene, renderer):
    f = scene['f']
    picture = renderer.render_document(scene['document'],f)
    probes = verify_probes(scene,picture)
    report = dict(f_bytes=len(f.encode('utf-8')),recipe=scene['recipe'],elements=scene['count'],
                  structural_checks=probes, structure_passed=(probes['matched']==probes['total']))
    if scene['recipe']['motion']!='none':
        report.update(accepted=None, quality_passed=None, size_passed=None, byte_check='still scenes')
        return report,picture
    raw = scene['svg'].encode()
    target = renderer.svg(raw)
    with TemporaryDirectory(prefix='vd-intent-') as directory:
        source = Path(directory)/'intent.svg'
        source.write_bytes(raw)
        compact = raw.replace(b' width="256" height="256"',b' viewBox="0 0 256 256"',1)
        geometry = [('viewbox-intent',compact)]
        gate = compare_f(target,picture,f,renderer,source,geometry=geometry)
    gate['accepted'] = bool(gate['accepted'] and report['structure_passed'])
    report.update(gate)
    return report,picture


def write_scene(destination, scene, report, image):
    destination.mkdir(parents=True,exist_ok=True)
    for filename,key in (('image.f.txt','f'),('image.g.txt','g'),('D_Image_VD.txt','document'),('intent.svg','svg')):
        (destination/filename).write_text(scene[key],encoding='utf-8')
    image.save(destination/'image.png')
    (destination/'report.json').write_text(json.dumps(report,indent=2)+'\n')


def export(prompt, destination, renderer, gemma=None, model=None):
    scene = compile_prompt(prompt,gemma,model)
    report,picture = check_scene(scene,renderer)
    report.update(prompt=prompt, interpreter='gemma' if gemma else 'built-in', policy=CODEC_POLICY,
                  intent_sha256=digest(scene['svg'].encode()))
    write_scene(destination,scene,report,picture)
    return report
