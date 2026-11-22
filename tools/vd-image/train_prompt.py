"""Retrain and compare prompt/image models on a fresh, grouped holdout."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from fractions import Fraction
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from compare import CODEC_POLICY, compare_f, digest
import prompt_recipes
from text_corpus import evaluate_routers, train_routers
from text_vd import write_scene


def geometry_key(recipe):
    """Keep recolors and proportionally identical charts in the same split."""
    geometry = {key:value for key,value in recipe.items() if key!='color'}
    if recipe['kind']=='chart':
        values = geometry['values']
        maximum = Fraction(str(max(values)))
        geometry['values'] = [str(Fraction(str(value))/maximum) for value in values]
    if recipe['kind']=='fleet':
        geometry['missing'] = sorted(geometry['missing'])
    if recipe.get('shape') in ('dot','circle'):
        geometry['shape'] = 'disc'
    return json.dumps(geometry,sort_keys=True)


def _qualified(corpus):
    policy = json.loads(json.dumps(CODEC_POLICY))
    for line in (corpus/'pairs.jsonl').read_text().splitlines():
        row = json.loads(line)
        report = row['comparison']
        image = corpus/row['image']
        if (row['policy']!=policy or not report['accepted']
                or report['f_bytes']!=len(row['f'].encode('utf-8'))
                or report['f_bytes']>report['smallest']['bytes']
                or row['image_sha256']!=digest(image.read_bytes())):
            raise ValueError(f"Invalid qualified pair {image}")
        yield dict(row,**{key:str((corpus/row[key]).resolve()) for key in ('image','intent','document')})


def split(previous, fresh):
    baseline = list(_qualified(previous))
    incoming = list(_qualified(fresh))
    history = {geometry_key(row['recipe']) for row in baseline}
    seen = set()
    holdouts = []
    for row in incoming:
        key = geometry_key(row['recipe'])
        if row['split']=='test' and key not in history and key not in seen:
            holdouts.append(row)
            seen.add(key)
    blocked = seen | {geometry_key(row['recipe']) for row in baseline if row['split']=='test'}
    training = []
    fingerprints = {row['image_sha256'] for row in holdouts}
    for name,rows in (('previous',baseline),('fresh',incoming)):
        for row in rows:
            identity = row['image_sha256']
            if row['split']=='train' and geometry_key(row['recipe']) not in blocked and identity not in fingerprints:
                training.append(dict(row,id=f'{name}-{row["id"]}'))
                fingerprints.add(identity)
    return training,holdouts


def _metrics(results):
    return dict(
        image_family=sum(row['image_family']==row['kind'] for row in results),
        text_family=sum(label==row['kind'] for row in results for label in row['text_families']),
        text_exact_f=sum(sum(row['exact_prompts']) for row in results),
    )


def _chart_phrasing(row):
    recipe = row['recipe']
    if recipe['kind']!='chart':
        return row
    values = ', '.join(map(str,recipe['values']))
    color = recipe['color']
    prompt = (f'Make bars with heights {values} in {color}' if row['split']=='train'
              else f'Use {color} to draw these vertical bars at {values}')
    return dict(row,prompts=[*row['prompts'],prompt])


def measure_images(tests, old, new, model, directory, renderer):
    from serve_vd import image_document

    results = []
    for row,older,newer in zip(tests,old,new,strict=True):
        image_path = Path(row['image'])
        intent = Path(row['intent'])
        svg = intent.read_bytes()
        compact = svg.replace(b' width="256" height="256"',b' viewBox="0 0 256 256"',1)
        geometry = [('intent',svg),('viewbox-intent',compact)]
        with Image.open(image_path) as source:
            image = source.convert('RGB')
        cache = {}

        def baseline(route):
            mode = route if route in ('fleet','chart') else 'general'
            if mode not in cache:
                with redirect_stdout(StringIO()):
                    result = image_document(image_path.read_bytes(),'png',mode,None,renderer)
                report = result['report']
                document = result['document']
                f = document.split(';F:',1)[1].split(';',1)[0]
                if report['accepted']:
                    picture = renderer.render_document(document,f)
                    report = compare_f(image,picture,f,renderer,image_path,geometry=geometry)
                cache[mode] = dict(report,same_f=f==row['f'],mode=mode)
            return cache[mode]

        reconstruction = None
        if newer['image_family']=='shapes' or row['recipe']['kind']=='shapes':
            candidate = prompt_recipes.reconstruct(image,model,renderer,image_path,geometry)
            if candidate is not None:
                scene,picture,report = candidate
                reconstruction = dict(report,same_f=scene['f']==row['f'])
                if row['recipe']['kind']=='shapes' and report['accepted']:
                    sample = directory/'reconstructions'/row['id']
                    write_scene(sample,scene,report,picture)
                    copyfile(image_path,sample/'target.png')
        previous = baseline(older['image_family'])
        if newer['image_family']=='shapes' and reconstruction and reconstruction['accepted']:
            updated = reconstruction
        else:
            updated = baseline(newer['image_family'])
        results.append(dict(id=row['id'],kind=row['recipe']['kind'],previous=previous,updated=updated,
                            shape_proposal=reconstruction))
        (directory/'image-evaluation.json').write_text(json.dumps(results,indent=2)+'\n')
    return dict(previous=sum(row['previous']['accepted'] for row in results),
                updated=sum(row['updated']['accepted'] for row in results),
                learned_shape_passes=sum(bool(row['shape_proposal'] and row['shape_proposal']['accepted'])
                                         for row in results if row['kind']=='shapes'),
                learned_shape_exact_f=sum(bool(row['shape_proposal'] and row['shape_proposal']['same_f'])
                                          for row in results if row['kind']=='shapes'))


def package(directory, rows):
    with ZipFile(directory/'qualified-pairs.zip','w',compression=ZIP_DEFLATED) as archive:
        manifest = []
        for row in rows:
            record = row.copy()
            for key in ('image','intent','document'):
                path = Path(row[key])
                record[key] = f"{row['id']}/{path.name}"
                archive.write(path,record[key])
            manifest.append(record)
        archive.writestr('pairs.jsonl',''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in manifest))
        for name in ('browser-model.json','shape-model.json','summary.json','image-evaluation.json'):
            path = directory/name
            if path.is_file():
                archive.write(path,name)


def train(previous, fresh, directory, renderer):
    directory.mkdir(parents=True,exist_ok=True)
    if (directory/'summary.json').exists():
        raise ValueError('Use a fresh output directory for training.')
    training,tests = split(previous,fresh)
    if not training or not tests:
        raise ValueError('Both qualified training and fresh held-out scenes are required.')
    training,tests = ([_chart_phrasing(row) for row in group] for group in (training,tests))
    model,new = train_routers(training+tests,directory)
    old_model = json.loads((previous/'browser-model.json').read_text())
    if set(old_model['training_sha256']) & {row['image_sha256'] for row in tests}:
        raise ValueError('The previous checkpoint contains a held-out image.')
    old = evaluate_routers(tests,directory,old_model)

    def shape_samples():
        for row in training:
            if row['recipe']['kind']=='shapes':
                with Image.open(row['image']) as image:
                    yield image,row['recipe']

    shape_model = prompt_recipes.fit(shape_samples())
    shape_model['training_sha256'] = [row['image_sha256'] for row in training if row['recipe']['kind']=='shapes']
    summary = dict(policy=CODEC_POLICY,train=len(training),fresh_train=sum(row['id'].startswith('fresh-') for row in training),
                   previous_train=old_model['training_scenes'],holdout=len(tests),
                   prompts=sum(len(row['prompts']) for row in tests),
                   training_by_family=dict(Counter(row['recipe']['kind'] for row in training)),
                   holdout_by_family=dict(Counter(row['recipe']['kind'] for row in tests)),
                   shape_training=shape_model['training_scenes'],previous=_metrics(old),retrained=_metrics(new),
                   unseen_chart_phrasing=dict(cases=sum(row['kind']=='chart' for row in new),
                       previous=sum(row['exact_prompts'][-1] for row in old if row['kind']=='chart'),
                       retrained=sum(row['exact_prompts'][-1] for row in new if row['kind']=='chart')),
                   held_out=[dict(id=row['id'],sha256=row['image_sha256'],previous=first,retrained=second)
                             for row,first,second in zip(tests,old,new,strict=True)])
    for name,data in (('browser-model.json',model),('shape-model.json',shape_model),('routing-evaluation.json',summary)):
        (directory/name).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
    summary['reconstruction'] = measure_images(tests,old,new,shape_model,directory,renderer)
    (directory/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    package(directory,training+tests)
    return summary
