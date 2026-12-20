"""Generate supervised text examples from complete, independently graded programs."""
from pathlib import Path
import hashlib
import json
import random
import re
from wire_objects import OBJECTS

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def norm(text):
    return ' '.join(re.findall('[a-z0-9]+',text.lower()))

def corpus(root,count,augment=True):
    reserved=load(root/'reserved.json')
    hidden={norm(prefix+r['text']) for r in reserved['descriptions'] for prefix in ('','3D wireframe ')}
    blocked={v[k] for v in reserved['combinations'].values() for k in ('mesh','f')}
    records=[];rows={};geometries=set()
    for key,obj in list(OBJECTS.items())[:count]:
        names=obj['names']
        options=obj['parts'][1:]
        allowed=[]
        for mask in range(min(3,1<<len(options))):
            file=Path('cases')/key/str(mask)/'result.json'
            record=load(root/file)
            f=record['f']
            if not record['qualified']:continue
            assert record['key']==key and record['mask']==mask
            assert hashlib.sha256((root/file.parent/'source.glb').read_bytes()).hexdigest()==record['mesh']
            assert record['mesh'] not in blocked and hashlib.sha256(f.encode()).hexdigest() not in blocked
            assert record['mesh'] not in geometries
            geometries.add(record['mesh'])
            assert len(record['grades'])==3 and len(record['regions'])==len(options)
            assert not options or record['regionSources']=='fitting-only'
            assert all(x['f_error']<=.06 and x['f_bytes']==len(f.encode()) and x['accepted']
                       and x['f_bytes']<=min(record['limit'],x['smallest']['bytes']) for x in record['grades'])
            assert all(len(check)==3 and all(n and ok for n,ok in check) for check in record['regions'].values())
            allowed.append(dict(path=str(file),mask=mask,mesh=record['mesh']))
        if not allowed:continue
        indexes={row['mask'] for row in allowed}
        parts=[dict(name=name,f=piece.f if 1<<i in indexes else None) for i,(name,piece) in enumerate(options)]
        label=len(records)
        records.append(dict(key=key,names=names,body=obj['parts'][0][1].f,parts=parts,sources=allowed))
        default=1 if 1 in indexes else min(indexes)
        def add(text,mask):
            assert mask in indexes and norm(text) not in hidden, text
            if text in rows:assert rows[text]==[label,mask],text
            rows[text]=[label,mask]
        for noun in names:
            for prefix in ['','a','render a','wireframe','I need a','please make a','a three dimensional','show a model of a','outline of a','3d','create a wire mesh of the','draw a','make a small','a tall','a wooden','could I have a','a detailed']:
                add((prefix+' '+noun).strip(),default)
            for suffix in ['in wireframe','in 3d','made of thin lines','viewed at an angle','please','as a wire model','on a black background','that I can turn around']:
                add(noun+' '+suffix,default)
        for prefix in ['show','model','make','I want','draw','give me','create','picture','please build','imagine','I am looking for','wireframe of']:
            add(prefix+' '+obj['use'],default)
        if augment:
            # Drop words from the authored use phrases, keeping their order.
            # Ambiguous fragments never supply conflicting subject labels.
            rng=random.Random('wire:'+key)
            words=norm(obj['use']).split()
            for lead in ('looking for','I need something','a thing','draw something'):
                for _ in range(4):
                    short=[w for w in words if rng.random()<.68]
                    if len(short)<3:continue
                    phrase=lead+' '+' '.join(short)
                    if phrase not in rows:add(phrase,default)
        for i,(part,_) in enumerate(options):
            on=1<<i
            if on not in indexes or 0 not in indexes:continue
            for noun in names:
                for clause in ['with the @','including @','with @ fitted','featuring @','and the @','with its @','plus @','complete with @','add the @','include the @','keep the @','give it a @','it has @','show the @','put on the @','its @ is attached','the @ should stay','leave the @ on','I want @']:
                    add(noun+' '+clause.replace('@',part),on)
                for clause in ['without the @','lacking @','no @','omit @','missing @','remove the @','minus its @','skip the @','take off the @','drop its @','leave the @ off','the @ should go','the @ is missing','exclude the @','get rid of the @','delete @','leave out its @','take the @ away']:
                    add(noun+' '+clause.replace('@',part),0)
            if len(options)==2:
                other=options[1-i][0]
                for pos in ['keep','include','add','show','use','with']:
                    for neg in ['remove','without','exclude','no','omit','skip']:
                        add(f'{names[0]} {pos} {part} but {neg} {other}',on)
                        add(f'{neg} the {other}, {pos} the {part} on the {names[0]}',on)
    training=[[s,*r] for s,r in rows.items()]
    random.Random(4902).shuffle(training)
    for name,data in [('eligible',records),('training',training)]:
        (root/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    print(len(records),'subjects,',len(geometries),'admitted,',len(training),'captions')
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('count',type=int,nargs='?',default=len(OBJECTS))
    parser.add_argument('--original',action='store_true',help='Omit the extra partial descriptions')
    args=parser.parse_args()
    corpus(args.directory,args.count,not args.original)
