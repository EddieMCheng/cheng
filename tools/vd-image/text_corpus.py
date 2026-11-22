"""Build a shared prompt/image corpus and fit the small browser routing models."""
from collections import Counter, defaultdict
import json
import math
import random
import re
from contextlib import redirect_stdout
from io import StringIO

import numpy as np
from PIL import Image

from compare import CODEC_POLICY, digest
from text_vd import check_scene, compile_scenes, write_scene

COLORS = ('blue','mint','orange','cyan','yellow','purple','teal','red','pink')
KINDS = ('shapes','chart','fleet')


def described_scene(rng, kind, index, curriculum='standard'):
    color = rng.choice(COLORS)
    recipe = dict(kind=kind,color=color)
    if kind=='shapes':
        shape = rng.choice(('dot','square','ring','triangle','circle'))
        layout = rng.choice(('row','grid','column','orbit'))
        taper = rng.choice(('none','none','smaller','larger'))
        recipe.update(shape=shape,layout=layout,taper=taper)
        if layout=='grid':
            rows, columns = rng.randint(2,4), rng.randint(3,6)
            recipe.update(rows=rows,columns=columns)
            primary = f'A {rows} by {columns} grid of {color} {shape}s'
            secondary = f'Make {rows} rows of {columns} {color} {shape}s'
        else:
            count = rng.randint(4,11)
            recipe['count'] = count
            primary = f'A {layout} of {count} {color} {shape}s'
            secondary = f'Arrange {count} {color} {shape}s in a {layout}'
        suffix = '' if taper=='none' else f', getting {taper}'
        prompts = primary+suffix,secondary+suffix
    elif kind=='chart':
        n = rng.randint(3,7)
        height = rng.randint(15,95)
        # Some charts have repeated levels, so F can reuse one bar geometry.
        values = [height]*n
        if curriculum!='standard':
            n = rng.randint(2,12)
            high = rng.randint(3,12)
            low = rng.randrange(1,high)
            middle = (low+high)//2
            pattern = index%8
            if pattern==0:
                values = [high]*n
            elif pattern==1:
                values = [low if j%2 else high for j in range(n)]
            elif pattern==2:
                values = [high if j<n//2 else low for j in range(n)]
            elif pattern==3:
                values = [low,0,high]*(n//3)+[low,0,high][:n%3]
            elif pattern==4:
                values = [low,high,middle]*(n//3)+[low,high,middle][:n%3]
            elif pattern==5:
                values = list(range(low,low+n))
            elif pattern==6:
                values = [high if j==n//2 else low for j in range(n)]
            else:
                values = [high if j%3==1 else middle for j in range(n)]
        elif index%4 in (1,2):
            for j in range(index%2,n,2):
                values[j] = max(2,int(height*rng.choice((.4,.6)))) if j==index%2 else values[index%2]
        elif index%4==3:
            values[-1] = height*2
        recipe['values'] = values
        data = ', '.join(map(str,values))
        prompts = f'{color.title()} bar chart with values {data}',f'Draw a {color} bar graph of {data}'
    else:
        if curriculum!='standard':
            lanes = rng.choice((2,3,3)) if curriculum=='structured-multilane' else rng.randint(1,3)
            count = rng.randint(2,8)
            missing = [[rng.randint(1,lanes),rng.randint(1,count)]] if index%3!=0 else []
        else:
            lanes = 1 if index%4!=1 else 2
            count = rng.randint(3,8)
            missing = [[1,2]] if index%5==2 else []
        back = .75 if lanes>1 and (rng.choice((True,False)) if curriculum!='standard' else index%3) else 1
        if curriculum=='structured-multilane' and lanes==3:
            # White and pastel ink use fewer channel overrides, leaving F bytes
            # for an additional lane or for the split around an empty bay.
            color = rng.choice(('white','white','#fef','#eff','#ffe',color))
            recipe['color'] = color
        recipe.update(lanes=lanes,count=count,backScale=back,missing=missing)
        suffix = ', make the back lane smaller' if back<1 else ''
        if missing:
            lane,bay = missing[0]
            suffix += ', leave the second bay empty' if curriculum=='standard' else f', leave bay {bay} in lane {lane} empty'
        prompts = (f'{lanes} lanes of {count} scooters in {color}'+suffix,
                   f'Draw {count} scooters per lane across {lanes} lanes in {color}'+suffix)
    return recipe, list(prompts)


def image_features(path):
    with Image.open(path) as image:
        rgb = np.asarray(image.convert('RGB'))
    mask = rgb.max(axis=2)>=27
    bins = mask.reshape(8,32,8,32).sum(axis=(1,3)).ravel()
    area = int(bins.sum())
    occupancy = .5*bins/max(1,area)
    if not area:
        return np.r_[occupancy,0,0,0,0]

    def longest(lines):
        return max((max(np.diff(np.flatnonzero(np.diff(np.r_[False,line,False])))[::2],default=0)
                    for line in lines),default=0)

    ys,xs = np.nonzero(mask)
    box = (np.ptp(xs)+1)*(np.ptp(ys)+1)
    color = rgb[mask].astype(float)
    chroma = color/color.sum(axis=1,keepdims=True)
    return np.r_[occupancy,longest(mask)/256,.5*longest(mask.T)/256,.4*area/box,
                 4*math.sqrt(chroma.var(axis=0).sum())]


def terms(prompt):
    return re.findall(r'[a-z]+',prompt.lower())


def train_routers(rows, directory):
    train = [row for row in rows if row['split']=='train']
    test = [row for row in rows if row['split']=='test']
    vocabulary = sorted({word for row in train for prompt in row['prompts'] for word in terms(prompt)})
    classes = {}
    centroids = {}
    for kind in sorted({row['recipe']['kind'] for row in train}):
        labeled = [row for row in train if row['recipe']['kind']==kind]
        tokens = Counter(word for row in labeled for prompt in row['prompts'] for word in terms(prompt))
        total = sum(tokens.values())+len(vocabulary)
        classes[kind] = dict(prior=math.log(len(labeled)/len(train)),
                             words={word:round(math.log((tokens[word]+1)/total),6) for word in vocabulary})
        centroids[kind] = np.mean([image_features(directory/row['image']) for row in labeled],axis=0).round(8).tolist()
    model = dict(version=1,text=dict(vocabulary=vocabulary,classes=classes),image=centroids,
                 training_scenes=len(train),training_sha256=[row['image_sha256'] for row in train])
    return model,evaluate_routers(test,directory,model)


def evaluate_routers(test, directory, model):
    # Hold out complete scenes and both of their descriptions.
    requests = []
    for row in test:
        request = dict(model=model,features=image_features(directory/row['image']).tolist(),
                       encoding=row.get('encoding','standard'))
        requests.extend(dict(request,prompt=prompt) for prompt in row['prompts'])
    parsed = compile_scenes(requests)
    metrics = []
    offset = 0
    for row in test:
        results = parsed[offset:offset+len(row['prompts'])]
        offset += len(results)
        families = [item.get('text_family') for item in results]
        exact = [item.get('scene',{}).get('f')==row['f'] for item in results]
        metrics.append(dict(id=row['id'],kind=row['recipe']['kind'],image_family=results[0]['image_family'],
                            text_family=families[-1],same_f=exact[-1],text_families=families,exact_prompts=exact))
    return metrics


def evaluate_images(rows, tests, directory, renderer):
    """Run the existing image converter on the same held-out scene pixels."""
    from serve_vd import image_document

    by_id = {row['id']:row for row in rows}
    outcomes = []
    for test in tests:
        case = by_id[test['id']]
        mode = test['image_family'] if test['image_family'] in ('fleet','chart') else 'general'
        with redirect_stdout(StringIO()):
            result = image_document((directory/case['image']).read_bytes(),'png',mode,None,renderer)
        report = result['report']
        outcomes.append(dict(id=test['id'],kind=case['recipe']['kind'],routed_to=mode,report=report))
    (directory/'image-evaluation.json').write_text(json.dumps(outcomes,indent=2)+'\n')
    return dict(cases=len(outcomes),accepted=sum(item['report']['accepted'] for item in outcomes))


def prefer_novel(specs, responses, quotas, corpora):
    from train_prompt import _qualified, geometry_key

    def pattern(recipe):
        kind = recipe['kind']
        if kind=='chart':
            values = recipe['values']
            return kind,len(values),len(set(values)),0 in values
        if kind=='fleet':
            return kind,recipe['lanes'],recipe['count'],bool(recipe['missing'])
        return kind,recipe['layout'],recipe['shape'],recipe['taper']

    previous = [row['recipe'] for path in corpora for row in _qualified(path) if row['split']=='train']
    known = {geometry_key(recipe) for recipe in previous}
    counts = Counter(pattern(recipe) for recipe in previous)
    groups = defaultdict(list)
    for n,(spec,result) in enumerate(zip(specs,responses,strict=True)):
        scene = result['scene']
        recipe = scene['recipe']
        key = geometry_key(recipe)
        # Favor unexplored geometries within families with some compact examples.
        groups[recipe['kind']].append((key in known,-counts[pattern(recipe)],scene['fBytes'],n,key,spec,result))
    selected = []
    for kind,quota in quotas.items():
        group = groups[kind]
        # The first quarter retains sampling across less-proven patterns.
        explorers = group[:quota//4]
        taken = {trial[3] for trial in explorers}
        ordered = explorers+sorted(trial for trial in group if trial[3] not in taken)
        found = set()
        novel = []
        twins = []
        for trial in ordered:
            key = trial[4]
            (twins if key in found else novel).append(trial)
            found.add(key)
        selected.extend((trial[5],trial[6]) for trial in (novel+twins)[:quota])
    return zip(*selected,strict=True)


def generate(args, renderer):
    directory = args.output
    directory.mkdir(parents=True,exist_ok=True)
    if any((directory/file).exists() for file in ('pairs.jsonl','decisions.jsonl','browser-model.json')):
        raise ValueError('Use a fresh output directory for a text corpus.')
    rng = random.Random(args.seed)
    kinds = (('chart','fleet','shapes','chart','fleet') if args.curriculum!='standard' else KINDS)
    encoding = 'compact' if args.curriculum in ('structured-compact','structured-multilane') else 'standard'
    indexes = Counter()
    specs = []
    proposal_count = args.attempts*(4 if args.prefer_novel_from else 1)
    for i in range(proposal_count):
        kind = kinds[i%len(kinds)]
        specs.append(described_scene(rng,kind,indexes[kind],args.curriculum))
        indexes[kind] += 1
    responses = compile_scenes([{'recipe':recipe,'encoding':encoding} for recipe,_ in specs])
    if args.prefer_novel_from:
        quotas = Counter(kinds[i%len(kinds)] for i in range(args.attempts))
        specs,responses = prefer_novel(specs,responses,quotas,args.prefer_novel_from)
    groups = defaultdict(list)
    decisions = []
    seen = set()
    for i,(response,(_,prompts)) in enumerate(zip(responses,specs,strict=True)):
        scene = response['scene']
        report,picture = check_scene(scene,renderer)
        identity = digest(picture.tobytes())
        kind = scene['recipe']['kind']
        record = dict(id=f'text-{i:04}',prompts=prompts,recipe=scene['recipe'],comparison=report,encoding=encoding)
        if report['accepted'] and identity not in seen:
            seen.add(identity)
            folder = directory/record['id']
            write_scene(folder,scene,report,picture)
            image = folder/'image.png'
            record.update(f=scene['f'],g=scene['g'],document=f'{record["id"]}/D_Image_VD.txt',
                          image=f'{record["id"]}/image.png',image_sha256=digest(image.read_bytes()),
                          intent=f'{record["id"]}/intent.svg',policy=CODEC_POLICY)
            groups[kind].append(record)
        elif report['accepted']:
            record['rejection']='duplicate'
        decisions.append(record)
    qualified = []
    for records in groups.values():
        records.sort(key=lambda row:row['image_sha256'])
        tests = max(1,len(records)//4) if len(records)>=2 else 0
        for i,row in enumerate(records):
            row['split'] = 'test' if i<tests else 'train'
            qualified.append(row)
    for file,rows in (('pairs.jsonl',qualified),('decisions.jsonl',decisions)):
        (directory/file).write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
    model,tests = train_routers(qualified,directory)
    (directory/'browser-model.json').write_text(json.dumps(model,ensure_ascii=False,separators=(',',':'))+'\n')
    summary = dict(attempts=len(specs),seed=args.seed,curriculum=args.curriculum,accepted=len(qualified),
                   by_family={kind:len(groups[kind]) for kind in KINDS},
                   train=model['training_scenes'],test=len(tests),test_cases=tests,
                   text_family_correct=sum(row['kind']==row['text_family'] for row in tests),
                   image_family_correct=sum(row['kind']==row['image_family'] for row in tests),
                   text_exact_f=sum(row['same_f'] for row in tests),policy=CODEC_POLICY)
    if args.prefer_novel_from:
        summary['selection_corpora'] = [str(path) for path in args.prefer_novel_from]
    if args.image_test:
        summary['image_to_vd'] = evaluate_images(qualified,tests,directory,renderer)
    (directory/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary
