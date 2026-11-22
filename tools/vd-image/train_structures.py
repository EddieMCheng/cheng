"""Train the vertical-chart and fleet fitters on frozen, byte-qualified pairs."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

from PIL import Image

from compare import CODEC_POLICY, compare_f, digest
from structured_recipes import fit, reconstruct
from text_vd import write_scene
from train_prompt import _qualified, geometry_key

FAMILIES = ('chart','fleet')


def _write(path, data):
    pending = path.with_suffix('.pending')
    pending.write_text(json.dumps(data,indent=2)+'\n')
    pending.replace(path)


def _rows(path):
    return [row for row in _qualified(path) if row['recipe']['kind'] in FAMILIES]


def separate(corpora, holdout, limit, frozen=None):
    history = {}
    for folder in corpora:
        for row in _rows(folder):
            key = geometry_key(row['recipe'])
            history.setdefault(key,[]).append(row)

    test = []
    seen = set()
    counts = Counter()
    rows = _rows(holdout)
    if frozen:
        by_image = {row['image_sha256']:row for row in rows}
        for image,key in frozen['holdout']:
            row = by_image[image]
            if geometry_key(row['recipe'])!=key or key in seen:
                raise ValueError('The frozen holdout no longer matches the corpus.')
            test.append(row)
            seen.add(key)
    else:
        rows.sort(key=lambda row: (row['split']!='test',row['image_sha256']))
        for row in rows:
            key = geometry_key(row['recipe'])
            kind = row['recipe']['kind']
            if key in history or key in seen or counts[kind]>=limit:
                continue
            test.append(row)
            counts[kind] += 1
            seen.add(key)

    train = [row for key,group in history.items() if key not in seen for row in group if row['split']=='train']
    trained_images = {row['image_sha256'] for row in test}
    unique = []
    for row in train:
        if row['image_sha256'] not in trained_images:
            trained_images.add(row['image_sha256'])
            unique.append(row)
    return unique,test


def _samples(rows):
    for row in rows:
        with Image.open(row['image']) as image:
            yield image,row['recipe']


def _previous(row, image, renderer, geometry):
    from serve_vd import image_document

    path = Path(row['image'])
    with redirect_stdout(StringIO()):
        result = image_document(path.read_bytes(),'png',row['recipe']['kind'],None,renderer)
    report = result['report']
    if report['accepted']:
        document = result['document']
        f = document.split(';F:',1)[1].split(';',1)[0]
        picture = renderer.render_document(document,f)
        report = compare_f(image,picture,f,renderer,path,geometry=geometry)
    return report


def train(args, renderer):
    frozen = json.loads(args.frozen.read_text()) if args.frozen else None
    train,test = separate(args.corpora,args.holdout,args.limit,frozen)
    if not train or not test:
        raise ValueError('Need distinct byte-qualified training and holdout geometries.')
    destination = args.output
    destination.mkdir(parents=True,exist_ok=True)
    model = fit(_samples(train))
    model['training_sha256'] = [row['image_sha256'] for row in train]
    keys = [(row['image_sha256'],geometry_key(row['recipe'])) for row in test]
    split = dict(train=model['training_sha256'],holdout=keys,policy=CODEC_POLICY)
    progression = destination/'outcomes.json'
    outcomes = json.loads(progression.read_text()) if progression.exists() else []
    if outcomes:
        saved = json.loads((destination/'split.json').read_text())
        if json.dumps(saved)!=json.dumps(split) or len(outcomes)>len(test):
            raise ValueError('Resume the evaluation with the original split.')
    _write(destination/'structure-model.json',model)
    _write(destination/'split.json',split)
    baseline = {}
    if args.baseline_from:
        baseline = {r['image_sha256']:r['previous'] for r in json.loads(args.baseline_from.read_text())}
    for row in test[len(outcomes):]:
        kind = row['recipe']['kind']
        path = Path(row['image'])
        with Image.open(path) as source:
            image = source.convert('RGB')
        svg = Path(row['intent']).read_bytes()
        compact = svg.replace(b' width="256" height="256"',b' viewBox="0 0 256 256"',1)
        geometry = [('intent',svg),('viewbox-intent',compact)]
        candidate = reconstruct(image,model,kind,renderer,path,geometry)
        learned = None
        if candidate:
            scene,picture,learned = candidate
            learned.update(same_f=scene['f']==row['f'],
                           same_geometry=geometry_key(scene['recipe'])==geometry_key(row['recipe']))
            if learned['accepted']:
                write_scene(destination/'reconstructions'/row['image_sha256'][:16],scene,learned,picture)
        older = baseline.get(row['image_sha256'])
        if older is None and args.baseline:
            older = _previous(row,image,renderer,geometry)
        outcomes.append(dict(id=row['id'],kind=kind,image_sha256=row['image_sha256'],
                             previous=older,learned=learned))
        _write(progression,outcomes)
    def scores(cases):
        return dict(holdout=len(cases),
            previous=sum(bool(row['previous'] and row['previous']['accepted']) for row in cases)
                if args.baseline or args.baseline_from else None,
            learned=sum(bool(row['learned'] and row['learned']['accepted']) for row in cases),
            same_f=sum(bool(row['learned'] and row['learned']['same_f']) for row in cases),
            same_geometry=sum(bool(row['learned'] and row['learned']['same_geometry']) for row in cases),
            same_pixels=sum(bool(row['learned'] and row['learned']['f_error']==0) for row in cases))

    summary = dict(policy=CODEC_POLICY,qualified_training=len(train),
                   training_geometries=len({geometry_key(row['recipe']) for row in train}),
                   used=model['training_scenes'],
                   families={kind:scores([row for row in outcomes if row['kind']==kind]) for kind in FAMILIES})
    slices = dict(unequal_bars=[],zero_height_bars=[],multiple_lanes=[],empty_bays=[])
    for row,outcome in zip(test,outcomes,strict=True):
        recipe = row['recipe']
        if recipe['kind']=='chart':
            if len(set(recipe['values']))>1:
                slices['unequal_bars'].append(outcome)
            if 0 in recipe['values']:
                slices['zero_height_bars'].append(outcome)
        else:
            if recipe['lanes']>1:
                slices['multiple_lanes'].append(outcome)
            if recipe['missing']:
                slices['empty_bays'].append(outcome)
    summary['slices'] = {name:scores(rows) for name,rows in slices.items()}
    _write(destination/'summary.json',summary)
    return summary
