"""Learn to rank radial morph hypotheses and calibrate their editable endpoints."""
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
from PIL import Image

from compare import CODEC_POLICY, TOLERANCE, digest
from radial_morph import UNITS, UPPER, hypotheses, wrap

VERSION = 1
# Rank inputs describe the entire band. Calibration inputs describe each endpoint.
INPUTS = (17, 8)
WIDTH = 16


def observations(options):
    rank, endpoints = [], []
    for candidate in options:
        band=candidate.band
        points=np.asarray([band.start,band.end])
        mid=points.mean(axis=0)
        span=np.minimum(np.abs(points[1]-points[0])/UNITS,24)
        rank.append([band.mode=='return',band.count/24,band.stroke/3,
                     *np.minimum(candidate.rms,12),min(candidate.peak,24),
                     *span,np.clip(mid[1]/30,0,2)])
        for distance,radius,tilt,*color in points:
            endpoints.append([band.stroke/3,band.count/24,distance/128,radius/32,
                              tilt*5,max(color)/255,candidate.rms[1],candidate.rms[2]])
    return np.asarray(rank,dtype=np.float32),np.asarray(endpoints,dtype=np.float32)


def network(x, weights):
    mean,std,w1,b1,w2,b2=weights
    return np.tanh(((x-mean)/std)@w1.T+b1)@w2.T+b2


def load(path):
    """Load a numeric checkpoint. Inference only needs the conversion dependencies."""
    keys=('mean','std','w1','b1','w2','b2')
    with np.load(path,allow_pickle=False) as data:
        if int(data['version'])!=VERSION:
            raise ValueError('Unsupported radial morph checkpoint version')
        weights=[]
        for name,n,m in zip(('rank','endpoint'),INPUTS,(1,3),strict=True):
            arrays=[np.array(data[f'{name}_{key}'],dtype=np.float32) for key in keys]
            if [a.shape for a in arrays]!=[(n,),(n,),(WIDTH,n),(WIDTH,),(m,WIDTH),(m,)]:
                raise ValueError('Invalid radial morph checkpoint shape')
            if not all(np.isfinite(a).all() for a in arrays) or np.any(arrays[1]<=0):
                raise ValueError('Invalid radial morph checkpoint parameters')
            weights.append(arrays)

    def decode(marks):
        options=list(hypotheses(marks))
        eligible=[i for i,option in enumerate(options) if option.supported()]
        if not eligible:
            return None
        rank, endpoints=observations(options)
        best=eligible[int(np.argmax(network(rank[eligible],weights[0])))]
        band=options[best].clipped()
        points=np.asarray([band.start,band.end])
        offsets=np.tanh(network(endpoints[best*2:best*2+2],weights[1]))*UNITS[:3]
        points[:,:3]=np.clip(points[:,:3]+offsets,[8,3,0],UPPER[:3])
        return replace(band,start=tuple(points[0]),end=tuple(points[1]))

    return decode


def labels(options, source):
    first=source['angle']/360
    endpoints=np.asarray([source['start'],source['end']],dtype=float)
    count=source['count']
    positive, correction=[], []
    for option in options:
        band=option.band
        delta=wrap(band.first-first)
        forward=abs(delta)<.18/count
        reverse=(band.mode=='return' and not count%2 and abs(abs(delta)-.5)<.18/count)
        positive.append(band.mode==source['mode'] and (forward or reverse))
        target=endpoints[::-1] if reverse else endpoints
        correction.append((target[:,:3]-np.asarray([band.start[:3],band.end[:3]]))/UNITS[:3])
    return np.asarray(positive), np.concatenate(correction).astype(np.float32)


def training_rows(directory, record):
    from composed_radial import detect
    from vd_image import png

    comparison=record['comparison']
    smallest=comparison['smallest']
    f=record['f']
    if (record['split']!='train' or record['subfamily']!='morph' or
        json.dumps(record['policy'],sort_keys=True)!=json.dumps(CODEC_POLICY,sort_keys=True) or
        not comparison['accepted'] or not comparison['quality_passed'] or
        not comparison['size_passed'] or not 0<=comparison['f_error']<=CODEC_POLICY['max_error'] or
        not 0<=smallest['error']<=comparison['f_error']+TOLERANCE or
        not 0<len(f.encode('utf-8'))==comparison['f_bytes']<=smallest['bytes']):
        raise ValueError(f"Ineligible radial morph training pair {record['id']}")
    image_path=(directory/record['image']).resolve()
    if directory not in image_path.parents:
        raise ValueError('Morph training image must be in the corpus directory')
    with Image.open(image_path) as image:
        rgb=image.convert('RGB')
        if rgb.size!=(256,256) or digest(png(rgb))!=record['image_sha256']:
            raise ValueError(f'Morph training image changed: {image_path}')
        pixels=np.asarray(rgb)

    source_bands=record['source_geometry']['bands']
    rows={}

    def observe(marks):
        options=list(hypotheses(marks))
        viable=[i for i,option in enumerate(options) if option.supported()]
        if not viable:
            return None
        best=min(viable,key=lambda i: options[i].error)
        band=options[best].clipped()
        matches=[]
        for i,source in enumerate(source_bands):
            if source['count']!=band.count:
                continue
            positive,correction=labels(options,source)
            if positive[best]:
                midpoint=(source['start'][0]+source['end'][0])/2
                matches.append((abs((band.start[0]+band.end[0])/2-midpoint),i,positive,correction))
        if matches:
            _,i,positive,correction=min(matches,key=lambda match:match[0])
            ranks,endpoints=observations(options)
            rows[i]=(ranks,endpoints,positive,np.clip(correction,-1,1))
        return band

    plan=detect(pixels,observe)
    if plan is None or len(rows)!=len(source_bands):
        raise ValueError(f"Could not match verified morph labels for {record['id']}")
    return list(rows.values())


def train(directory,checkpoint,epochs,seed):
    import torch
    from torch import nn

    directory=Path(directory).resolve()
    records=[json.loads(line) for line in (directory/'pairs.jsonl').read_text().splitlines()]
    records.sort(key=lambda record:record['id'])
    if len(records)<6 or any(len({r[key] for r in records})!=len(records) for key in ('image_sha256','source_sha256','id')):
        raise ValueError('Morph training needs at least six distinct qualified images')
    rows=[training_rows(directory,record) for record in records]
    rng=np.random.default_rng(seed)
    split=rng.permutation(len(records))
    validation,training=split[:max(2,len(records)//5)],split[max(2,len(records)//5):]
    torch.manual_seed(seed)
    torch.set_num_threads(min(4,torch.get_num_threads()))

    def normalize(arrays):
        x=np.concatenate(arrays)
        return x.mean(axis=0),np.maximum(x.std(axis=0),.045)

    train_rows=[row for i in training for row in rows[i]]
    normalizers=[
        normalize([a for a,_,_,_ in train_rows]),
        normalize([b[np.repeat(c,2)] for _,b,c,_ in train_rows]),
    ]
    rank=nn.Sequential(nn.Linear(INPUTS[0],WIDTH),nn.Tanh(),nn.Linear(WIDTH,1))
    endpoint=nn.Sequential(nn.Linear(INPUTS[1],WIDTH),nn.Tanh(),nn.Linear(WIDTH,3))
    optimizer=torch.optim.AdamW([*rank.parameters(),*endpoint.parameters()],lr=.008)

    def tensors(indices):
        return [(torch.tensor((a-normalizers[0][0])/normalizers[0][1]),
                 torch.tensor((b[np.repeat(c,2)]-normalizers[1][0])/normalizers[1][1]),
                 torch.tensor(c),torch.tensor(d[np.repeat(c,2)]))
                for i in indices for a,b,c,d in rows[i]]

    def measure(items):
        classification,geometry,correct=[],[],[]
        for x,y,positive,target in items:
            scores=rank(x).flatten()
            classification.append(scores.logsumexp(0)-scores[positive].logsumexp(0))
            correct.append(positive[scores.argmax()].float())
            geometry.append(nn.functional.smooth_l1_loss(torch.tanh(endpoint(y)),target))
        return tuple(torch.stack(xs).mean() for xs in (classification,geometry,correct))

    train_items,valid_items=tensors(training),tensors(validation)
    best_loss=float('inf')
    saved=None
    for epoch in range(1,epochs+1):
        rank_loss,geometry_loss,_=measure(train_items)
        loss=rank_loss+geometry_loss
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        with torch.no_grad():
            cls,geo,accuracy=measure(valid_items)
            loss=float(cls+geo)
            if loss<best_loss:
                best_loss=loss
                saved=dict(version=VERSION,epoch=epoch,val_rank_accuracy=float(accuracy),val_loss=loss,
                           training_images=[records[i]['image_sha256'] for i in training],
                           validation_images=[records[i]['image_sha256'] for i in validation],
                           source_images=[r['source_sha256'] for r in records])
                for name,model,(mean,std) in zip(('rank','endpoint'),(rank,endpoint),normalizers,strict=True):
                    saved.update({f'{name}_{key}':value for key,value in
                                  zip(('mean','std','w1','b1','w2','b2'),
                                      (mean,std,*(p.detach().numpy().copy() for p in model.parameters())),strict=True)})
    checkpoint=Path(checkpoint)
    checkpoint.parent.mkdir(parents=True,exist_ok=True)
    with checkpoint.open('wb') as file:
        np.savez_compressed(file,**saved)
    return dict(training_images=len(training),validation_images=len(validation),epoch=saved['epoch'],
                val_rank_accuracy=saved['val_rank_accuracy'],val_loss=saved['val_loss'],seed=seed)
