"""Replay the frozen 15-image holdout through the actual offline V library."""
import argparse, json, os
from pathlib import Path
from playwright.sync_api import sync_playwright


def run(editor, corpus):
    rows=json.loads((corpus/'trained/summary.json').read_text())['held_out']
    results=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('VD_CHROMIUM'),args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
        page=browser.new_page(offline=True,is_mobile=True,has_touch=True,viewport=dict(width=393,height=852))
        page.on('pageerror',lambda e: print('Page error', e))
        page.set_content('<input type=file><a>Open</a>')
        page.locator('input').set_input_files(editor)
        page.evaluate("document.querySelector('a').href=URL.createObjectURL(document.querySelector('input').files[0])")
        with page.expect_navigation(wait_until='load'):page.locator('a').tap()
        for row in rows:
            src=corpus/'corpus'/row['id']
            page.locator('#vdImage').set_input_files(src/'image.png')
            pred=page.evaluate("""async()=>{try{
                const r=await VDModel.fromImage(vdImage.files[0]);
                return {F:r.F,kind:r.recipe.kind,visual:r.visual,bytes:r.fBytes,browser:r.qualified};
                }catch(e){return {error:e.message};}}""")
            pred['id']=row['id']
            pred['exact']=pred.get('F')==(src/'image.f.txt').read_text().strip()
            results.append(pred)
            print({k:v for k,v in pred.items() if k!='F'},flush=True)
        browser.close()
    return results

if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('editor',type=Path)
    args.add_argument('corpus',type=Path)
    args.add_argument('report',type=Path)
    p=args.parse_args()
    p.report.write_text(json.dumps(run(p.editor,p.corpus),indent=2,ensure_ascii=False),encoding='utf-8')
