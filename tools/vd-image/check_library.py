"""Replay archived predictions through the combined public API and camera fit."""
import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def verify(library, outputs):
    workshop = outputs/'vd-training-1207-1211/text-workshop/placement-workshop'
    scenes = json.loads((workshop/'predictions.json').read_text())
    motion = []
    for key in ['voted-predictions', 'formation-predictions', 'prior-cases', 'beyond-predictions']:
        for row in json.loads((outputs/'vd-motion-4'/f'{key}.json').read_text()):
            motion.append(dict(text=row['text'], f=row['pred'].get('f'), g=row['pred'].get('g')))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('VD_CHROMIUM'),
                                    args=['--no-sandbox','--disable-background-networking'])
        page = browser.new_page(offline=True)
        page.add_script_tag(path=str(library))
        for name, rows in [('workshop', scenes), ('motion', motion)]:
            failures = page.evaluate("""async samples=>{
                const failures=[];
                for (const {text,f,g} of samples){
                    let scene;
                    try{
                        scene=await VDModel.fromText(text,{names:false});
                    }catch(error){
                        if(f)failures.push([text,error.message]);
                        continue;
                    }
                    if(scene.F!==f || (g&&!scene.G.endsWith(g))){
                        failures.push([text,'unexpected output from '+scene.model]);
                        continue;
                    }
                    VDForm.fit(scene,{Vx:0,Vy:0,Vz:0,Vv:0,Vw:0,Vo:0,Vu:1,Vzu:1,VP:1,SW:831,SH:412});
                }
                return failures;
            }""", rows)
            print(name,len(rows),'of which',sum(not r['f'] for r in rows),'declined, mismatches',len(failures),flush=True)
            if failures:
                raise ValueError(failures[:3])
        page.evaluate("""async()=>{
            for(const text of VDModel.examples){
                const scene=await VDModel.fromText(text);
                if(!scene.F||!scene.D.includes(';F:'+scene.F+';'))throw Error(text);
                VDForm.fit(scene,{Vx:0,Vy:0,Vz:0,Vv:0,Vw:0,Vo:0,Vu:1,Vzu:1,VP:1,SW:393,SH:360});
            }
        }""")
        print('Built-in prompts', page.evaluate('VDModel.examples.length'))
        browser.close()


if __name__ == '__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('library', type=Path)
    args.add_argument('outputs', type=Path)
    p=args.parse_args()
    verify(p.library,p.outputs)
