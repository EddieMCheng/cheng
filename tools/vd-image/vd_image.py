"""Convert graphics to VD form and build byte-filtered training corpora."""
import argparse
import base64
import io
import json
import random
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from PIL import Image, ImageFilter

from compare import CODEC_POLICY, TOLERANCE, compare, digest, error, features, load_image, smoke
from render import PRESET, ROOT, Renderer
from scene import MAX_SHAPES, Camera, Shape, document, serialize
from search import FAMILIES, LIST_VIEWS, baseline, outline_baseline, point_baseline, refine, sample

MAX_INPUT_BYTES=16*1024*1024
Image.MAX_IMAGE_PIXELS=25_000_000


def png(image):
    data=io.BytesIO()
    image.save(data,format='PNG')
    return data.getvalue()


def json_text(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)


def version():
    return {
        'commit': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'html_sha256':digest((ROOT/'eddie/V.html').read_bytes()),
        'preset':PRESET,
    }


def generate(args, renderer):
    smoke(renderer)
    directory=args.output
    directory.mkdir(parents=True,exist_ok=True)
    if (directory/'pairs.jsonl').exists():
        raise ValueError('Use a new output directory to avoid mixing policies or splits')
    meta=version()
    policy=CODEC_POLICY
    accepted=0
    counts=Counter()
    identities=set()
    diagnostics=directory/'decisions.jsonl'
    records=directory/'pairs.jsonl'
    with records.open('x',encoding='utf-8') as pairs, diagnostics.open('x',encoding='utf-8') as log:
        for i in range(args.attempts):
            seed=args.seed+i
            if args.family:
                first=args.seed+(FAMILIES.index(args.family)-args.seed)%len(FAMILIES)
                seed=first+i*len(FAMILIES)
            family,split,shapes=sample(seed)
            view=LIST_VIEWS[0] if family=='list' else Camera()
            clean=renderer.render(shapes,view)
            target=clean
            augmented=seed%11==0 and i>0
            if augmented:
                target=clean.resize((224,224),Image.Resampling.BICUBIC).resize(clean.size,Image.Resampling.BICUBIC)
                target=target.filter(ImageFilter.GaussianBlur(.35))
            report=compare(target,clean,shapes,renderer)
            f=serialize(shapes)
            image=png(target)
            sha=digest(image)
            record={'seed':seed,'family':family,'split':split,'shapes':[s.record() for s in shapes],
                    'f':f,'image_sha256':sha,'augmented':augmented,'renderer':meta,'policy':policy,
                    'comparison':report,'camera':view.values(),'g':view.g()}
            if report['accepted'] and (f,sha) not in identities:
                identities.add((f,sha))
                filename='pair-'+sha+'.png'
                (directory/filename).write_bytes(image)
                record['image']=filename
                pairs.write(json_text(record)+'\n')
                pairs.flush()
                accepted+=1
                counts[split]+=1
            else:
                record['rejection']='duplicate' if report['accepted'] else 'quality' if not report['quality_passed'] else 'bytes'
                # Keep the held-out targets, including rejected cases, for evaluation.
                if split!='train':
                    filename='heldout-'+sha+'.png'
                    (directory/filename).write_bytes(image)
                    record['image']=filename
                counts[record['rejection']]+=1
                counts['rejected_'+report['smallest']['format']]+=1
            log.write(json_text(record)+'\n')
            log.flush()
            if (i+1)%25==0 or i+1==args.attempts or args.accepted==accepted:
                print(f'{i+1} attempts, {accepted} accepted {dict(counts)}',flush=True)
            if args.accepted==accepted:
                break
    summary={'attempts': i+1, 'accepted':accepted,'counts':dict(counts),'renderer':meta,'policy':policy}
    (directory/'summary.json').write_text(json_text(summary)+'\n',encoding='utf-8')


def source(path, renderer):
    if path.stat().st_size>MAX_INPUT_BYTES:
        raise ValueError('Input file exceeds 16 MiB')
    return load_image(path.read_bytes(),path.suffix,renderer)


def gemma(target, current, shapes, model):
    """Only structured primitive candidates cross from Ollama to the renderer."""
    messages=[{'role':'user',
               'content':('First image is the target. Second is the current render. Suggest an improved complete '
                          'program as {"shapes":[[kind,x,y,u,v,n,r,g,b],...]}. Positions and colors are bytes 0..255. '
                          'Point: u=v=n=0. Line: u,v are other endpoint, n=0. Triangle: u=radius,v=n=0. '
                          'Ring: u=radius,n=0,v=0 outline, 1 fill, 2 cutout. '
                          'Polygon: u=radius,n=3..12 sides,v=2*rotation+fill with rotation in 1/128 turns. Add 16 to n for a filled cutout. '
                          'Repeat: u=positive width,v=end y,n=2..32. Bar: u=half width,v=thickness ratio times 255,n=0. '
                          'Put cutouts before the shapes they subtract from. Prefer compact repetition and at most 32 shapes. Current: '+json_text([s.record() for s in shapes])),
               'images':[base64.b64encode(png(im)).decode() for im in (target,current)]}]
    request=Request('http://127.0.0.1:11434/api/chat',data=json_text(
        {'model':model,'messages':messages,'stream':False,'format':'json',
         'options':{'temperature':.2,'num_predict':2048}}).encode(),headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(request,timeout=120) as response:
        result=json.load(response)
    rows=json.loads(result['message']['content'])['shapes']
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_SHAPES:
        raise ValueError('Unexpected number of Gemma proposals')
    return [Shape(*row) for row in rows]


def inference(checkpoint, device):
    if not checkpoint:
        return None
    from model import load, predict
    net=load(checkpoint,device)
    return lambda target: predict(net,target)


def solve(target, renderer, predict, coach, budget, camera=None):
    starts=[*outline_baseline(target),baseline(target)]
    if predict:
        starts.extend(predict(target))
    coach_status=None
    if coach:
        first=renderer.render(starts[0],camera or Camera())
        try:
            starts.insert(1,gemma(target,first,starts[0],coach))
            coach_status='used'
        except (OSError, ValueError, TypeError, KeyError) as exc:
            coach_status=f'unavailable: {exc}'
        budget-=1
    _,_,shapes,image,view=refine(target,renderer,starts,budget,camera=camera or Camera(),fixed=camera is not None)
    return shapes,image,coach_status,view


def convert(args, renderer):
    smoke(renderer)
    target=source(args.image,renderer)
    if target.getbbox() is None:
        raise ValueError('Input has no visible shape on the black VD canvas; use light or colored artwork')
    predict=inference(args.checkpoint,args.device)
    start=time.monotonic()
    shapes,render,coach,view=solve(target,renderer,predict,args.gemma,args.budget,args.camera)
    report=compare(target,render,shapes,renderer,args.image)
    f=serialize(shapes)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'image.f.txt').write_bytes(f.encode('utf-8'))
    (args.output/'image.g.txt').write_text(view.g()+'\n',encoding='utf-8')
    (args.output/'D_Image_VD.txt').write_text(document(f,view),encoding='utf-8')
    render.save(args.output/'image.png')
    report.update(camera=view.values(),g=view.g(),partial=not report['quality_passed'],coach=coach,seconds=time.monotonic()-start,
                  renderer=version(),policy=CODEC_POLICY,shapes=[s.record() for s in shapes])
    (args.output/'report.json').write_text(json_text(report)+'\n',encoding='utf-8')
    print(json_text(report))


def learn(args, renderer):
    smoke(renderer)
    args.output.mkdir(parents=True,exist_ok=True)
    paths=[args.output/'pairs.jsonl',args.output/'decisions.jsonl']
    for path in paths:
        if path.exists():
            raise ValueError('Use a new output directory for discoveries')
    predict=inference(args.checkpoint,args.device)
    excluded=set()
    if args.holdout:
        for path in args.holdout:
            excluded.add(digest(png(source(path,renderer))))
    seen=set()
    meta=version()
    with paths[0].open('x',encoding='utf-8') as pairs, paths[1].open('x',encoding='utf-8') as decisions:
        for path in args.images:
            target=source(path,renderer)
            image=png(target)
            sha=digest(image)
            if sha in excluded or sha in seen:
                continue
            seen.add(sha)
            budget=args.budget//2
            incumbent,original,_,view=solve(target,renderer,predict,None,budget,args.camera)
            coach_status='renderer-search'
            proposals=[incumbent]
            if args.gemma:
                try:
                    proposals.append(gemma(target,original,incumbent,args.gemma))
                    coach_status=args.gemma
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    coach_status=f'unavailable: {exc}'
            score,size,shapes,render,view=refine(target,renderer,proposals,budget,seed=1,camera=view,fixed=args.camera is not None)
            original_score=error(features(target),original)
            original_size=len(serialize(incumbent).encode('utf-8'))
            improved=(score<original_score-.002 or
                      (score<=original_score+TOLERANCE and size<original_size))
            report=compare(target,render,shapes,renderer,path)
            f=serialize(shapes)
            record={'family':'discovery','split':'train','f':f,'shapes':[s.record() for s in shapes],
                    'image_sha256':sha,'renderer':meta,'policy':CODEC_POLICY,'comparison':report,
                    'coach':coach_status,'camera':view.values(),'g':view.g(),'source_sha256':digest(path.read_bytes()),'improved':improved,
                    'incumbent':{'f_error':original_score,'f_bytes':original_size}}
            if improved and report['accepted']:
                name='pair-'+sha+'.png'
                (args.output/name).write_bytes(image)
                record['image']=name
                pairs.write(json_text(record)+'\n')
            else:
                record['rejection']='no improvement' if not improved else 'quality or bytes'
            decisions.write(json_text(record)+'\n')


def evaluate(args, renderer):
    smoke(renderer)
    files=[(p,p,'real') for p in args.images]
    if args.manifest:
        for record in json.loads(args.manifest.read_text()):
            path=args.manifest.parent/record['image']
            if digest(path.read_bytes())!=record['sha256']:
                raise ValueError(f'Benchmark image changed: {path}')
            files.append((path,path,record['family']))
    if args.dataset:
        records=[json.loads(line) for line in (args.dataset/'decisions.jsonl').read_text().splitlines()]
        files.extend((args.dataset/record['image'],None,record['family'])
                     for record in records if record['split']=='test' and 'image' in record)
    files=files[:args.limit]
    if args.checkpoint:
        from model import training_images
        known=training_images(args.checkpoint)
        if any(digest(png(source(path,renderer))) in known for path,_,_ in files):
            raise ValueError('Evaluation images overlap with checkpoint training data')
    if not files:
        raise ValueError('Specify a corpus with test targets or one or more real evaluation images')
    predictor=inference(args.checkpoint,args.device)
    modes=[('baseline',None,None)]
    if predictor:
        modes.append(('model',predictor,None))
    if args.gemma:
        modes.append(('model+gemma' if predictor else 'baseline+gemma',predictor,args.gemma))
    result=[]
    for path,original,family in files:
        target=source(path,renderer)
        points=point_baseline(target)
        for name,predict,coach in modes:
            start=time.monotonic()
            shapes,render,coach_status,view=solve(target,renderer,predict,coach,args.budget,args.camera)
            seconds=time.monotonic()-start
            result.append({'image':str(path),'family':family,'mode':name,'seconds':seconds,
                           'coach':coach_status,'camera':view.values(),'point_baseline_bytes':len(serialize(points).encode()),
                           'shape_count':len(shapes),**compare(target,render,shapes,renderer,original)})
    metrics={}
    for name,_,_ in modes:
        rows=[r for r in result if r['mode']==name]
        n=len(rows)
        metrics[name]={'count':n, 'mean_error':sum(r['f_error'] for r in rows)/n,
                       'mean_bytes':sum(r['f_bytes'] for r in rows)/n,
                       'mean_seconds':sum(r['seconds'] for r in rows)/n,
                       'pass_rate':sum(r['accepted'] for r in rows)/n}
        metrics[name]['outcomes']=dict(Counter(
            'pass' if r['accepted'] else 'both' if not r['quality_passed'] and not r['size_passed']
            else 'quality' if not r['quality_passed'] else 'bytes' for r in rows))
    args.output.write_text(json_text({'metrics':metrics,'cases':result,'policy':CODEC_POLICY})+'\n',encoding='utf-8')
    print(json_text(metrics))


def positive(text):
    value=int(text)
    if value<1:
        raise argparse.ArgumentTypeError('Expected a positive integer')
    return value


def main(argv: Sequence[str] | None = None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    render=commands.add_parser('render',help='Render a JSON array of typed shapes')
    render.add_argument('shapes',type=Path)
    render.add_argument('output',type=Path)
    render.add_argument('--camera',nargs=2,type=float,metavar=('VP','VU'))
    gen=commands.add_parser('generate',help='Generate and filter a procedural corpus')
    gen.add_argument('output',type=Path)
    gen.add_argument('--attempts',type=positive,default=1000)
    gen.add_argument('--accepted',type=positive,default=20000)
    gen.add_argument('--seed',type=int,default=0)
    gen.add_argument('--family',choices=FAMILIES,help='Generate a focused corpus from one recipe family')
    fit=commands.add_parser('train',help='Train a VD model from random weights')
    fit.add_argument('dataset',type=Path)
    fit.add_argument('checkpoint',type=Path)
    fit.add_argument('--discoveries',type=Path,nargs='*',default=[])
    fit.add_argument('--epochs',type=positive,default=10)
    fit.add_argument('--batch',type=positive,default=32)
    fit.add_argument('--seed',type=int,default=0)
    fit.add_argument('--device',default='cpu')
    conv=commands.add_parser('convert',help='Fit and test compact F against modern image formats')
    conv.add_argument('image',type=Path)
    conv.add_argument('output',type=Path)
    ev=commands.add_parser('evaluate',help='Compare converter modes on held-out targets')
    ev.add_argument('output',type=Path)
    ev.add_argument('images',type=Path,nargs='*')
    ev.add_argument('--dataset',type=Path)
    ev.add_argument('--manifest',type=Path,help='Evaluate a fixed set of labeled, hash-checked graphics')
    ev.add_argument('--limit',type=positive,default=50)
    discovery=commands.add_parser('learn',help='Store improvements verified by the same renderer and byte filter')
    discovery.add_argument('output',type=Path)
    discovery.add_argument('images',type=Path,nargs='+')
    discovery.add_argument('--holdout',type=Path,nargs='*',default=[])
    for p in (conv,ev,discovery):
        p.add_argument('--checkpoint',type=Path)
        p.add_argument('--gemma',nargs='?',const='gemma4:e4b')
        p.add_argument('--device',default='cpu')
        p.add_argument('--camera',nargs=2,type=float,metavar=('VP','VU'),help='Use fixed G camera values instead of fitting them')
        p.add_argument('--budget',type=positive,default=24)
    args=parser.parse_args(argv)
    if getattr(args,'camera',None) is not None:
        try:
            args.camera=Camera(*args.camera)
        except ValueError as exc:
            parser.error(str(exc))
    if getattr(args,'gemma',None) and args.budget<2:
        parser.error('--gemma needs a render budget of at least two')
    if args.command=='learn' and args.budget<4:
        parser.error('learn needs a render budget of at least four')
    if args.command=='train':
        from model import train
        train(args.dataset,args.checkpoint,args.epochs,args.batch,args.device,args.seed,args.discoveries)
        return
    with Renderer() as renderer:
        if args.command=='render':
            shapes=[Shape(*row) for row in json.loads(args.shapes.read_text())]
            renderer.render(shapes,args.camera or Camera()).save(args.output)
            sys.stdout.write(serialize(shapes)+'\n')
        else:
            {'convert':convert,'evaluate':evaluate,'generate':generate,'learn':learn}[args.command](args,renderer)


if __name__=='__main__':
    main()
