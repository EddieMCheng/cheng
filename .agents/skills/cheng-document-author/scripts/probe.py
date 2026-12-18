"""Inspect a trusted standalone D document in the checkout's actual V.html.

G can run JavaScript. Review the document before running. This tool is not a sandbox.
"""
import argparse
import io
import os
import json
import shutil
from base64 import b64decode
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

PLAYER = Path(__file__).resolve().parents[4] / "eddie/V.html"
ORIGIN = "https://vd.local/"
VIEWS = [(0, 0), (.07, -.04), (-.09, .055)]

# Keep the author's view first. Apply camera offsets after G and restore them
# after drawing, so a scripted camera cannot silently cancel a side view.
FRAME = """([ms,yaw,pitch,watch,trace])=>{
    time=ms;go=0;
    const run=Gexec, camera=[];
    Gexec=()=>{run();camera.push(Vw,Vo);Vw=Number(Vw)+yaw;Vo=Number(Vo)+pitch};
    try {
        DE2B();
        if(!Bdv.length || !Bdv.every(Number.isFinite) || !Bdc.every(Number.isFinite))
            throw Error('Empty or non-finite vertex/color buffer');
        draw();
        if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL draw failed');
        const values={};
        for(const field of watch){
            const [name,key]=field.split('.');
            const v=D[L[name]]?.[L[key]];
            if(!Number.isFinite(v))throw Error('Missing numeric property '+field);
            values[field]=v;
        }
        const centers={};
        for(const name of trace){
            const copies=[];
            for(let i=0;i<Np.length;i++){
                if(Np[i]!==L[name])continue;
                const sum=[0,0,0], p=dvc[i];
                for(let j=0;j<p.length;j+=6)for(let k=0;k<3;k++)sum[k]+=p[j+k];
                copies.push(sum.map(v=>v*6/p.length));
            }
            if(!copies.length)throw Error('Missing drawing child '+name);
            centers[name]=copies;
        }
        const canvas=document.createElement('canvas');
        canvas.width=V.width;canvas.height=V.height;
        const ctx=canvas.getContext('2d');
        ctx.drawImage(V,0,0);ctx.drawImage(U,0,0);
        return {ms,values,centers,ticking:!!go || Number(dT)>0,vertices:Bdv.length/4,png:canvas.toDataURL().split(',')[1]};
    } finally {Gexec=run;[Vw,Vo]=camera}
}"""


def inspect(browser, player, path, period=0, touch=False, watch=(), trace=()):
    text = path.read_text(encoding="utf-8-sig").replace("\n", "")
    fields = dict(piece.split(":", 1) for piece in text.split(";") if ":" in piece)
    if not fields.get("F") or not text.startswith("D_"):
        raise ValueError("Supply a standalone D file with a title and F value")
    issues = []
    context = browser.new_context(offline=True, has_touch=True, viewport={"width": 512, "height": 512})
    try:
        def serve(route):
            url = route.request.url
            if url == ORIGIN + "V.html?D_Probe":
                route.fulfill(path=player, content_type="text/html; charset=utf-8")
            elif url == ORIGIN + "D_Probe.txt":
                route.fulfill(body=text, content_type="text/plain; charset=utf-8")
            else:
                route.abort()
        context.route("**/*", serve)
        page = context.new_page()
        page.on("pageerror", lambda e: issues.append(str(e)))
        page.add_init_script("window.requestAnimationFrame=()=>0")
        page.goto(ORIGIN + "V.html?D_Probe")
        # The player starts with a nonempty default box before the async D load.
        expected = fields["F"].replace("-->", "→").replace("->", "→")
        page.wait_for_function("f => typeof F==='string' && F===f && !f2deLoading && gl",
                               arg=expected, polling=50, timeout=8000)
        page.evaluate("() => {window.vdErrors=[];alertDbg=s=>vdErrors.push(String(s))}")
        # A misspelled target may be silently dropped by Geval.
        issues.extend(page.evaluate(r"""() => {
            const missing=[];
            for(const raw of G){
                const rule=raw.replace(/\n/g,'');
                const m=/^(\w+)(?:→(\w+))?\.(\w+)=/.exec(rule);
                if(!m || m[1]==='this')continue;
                for(const id of [m[1],m[2]]){
                    if(id && (!Number.isInteger(L[id]) || !D[L[id]] || (id.length===1 && C.includes(id))))
                        missing.push('Unknown G target '+id);
                }
                if(![...C,'name','font','align','baseline'].includes(m[3]))
                    missing.push('Unknown property '+m[3]);
            }
            return missing;
        }"""))
        frames, rows = [], []
        times = [round(period*t) for t in (0, .13, .31, .54, .77, .98, 1)] if period else [0]
        if touch:
            times = [0, 0, 0]
        for yaw, pitch in VIEWS:
            images = []
            for j, ms in enumerate(times):
                if touch and j:
                    event = "pointerdown" if j == 1 else "pointerup"
                    page.locator("#uiDiv").dispatch_event(event, {
                        "pointerType": "touch", "clientX": 140, "clientY": 112, "buttons": int(j == 1)})
                row = page.evaluate(FRAME, [ms, yaw, pitch, watch, trace])
                im = Image.open(io.BytesIO(b64decode(row.pop("png")))).convert("RGB")
                row["view"] = len(rows)
                bg = Image.new("RGB", im.size, im.getpixel((0, 0)))
                row["bounds"] = ImageChops.difference(im, bg).getbbox()
                if not row["bounds"]:
                    issues.append(f"Uniform frame in view {len(rows)} at sample {j}")
                images.append(im)
                frames.append(row)
            if period or touch:
                if images[0].tobytes() != images[-1].tobytes():
                    issues.append(f"View {len(rows)} did not return to the start")
                if all(im.tobytes() == images[0].tobytes() for im in images[1:]):
                    issues.append(f"View {len(rows)} never changed")
            rows.append(images)
        if period and not all(f["ticking"] for f in frames):
            issues.append("Loop may stall. Supply go=1 or a positive dT")
        issues.extend(page.evaluate("vdErrors"))
        if page.evaluate("F") != expected:
            issues.append("F changed on load. Check aliases, separators and external references")
        report = dict(file=path.name, f_bytes=len(fields["F"].encode()), g_bytes=len(fields.get("G", "").encode()),
                      period_ms=period, touch=touch, cameras=VIEWS, frames=frames, issues=list(dict.fromkeys(issues)))
        labels = ["released", "pressed", "released"] if touch else [f"{ms} ms" for ms in times]
        w, h = rows[0][0].size
        sheet = Image.new("RGB", (len(times)*(w+2), 24+len(rows)*(h+2)), "#20252a")
        for j, label in enumerate(labels):
            ImageDraw.Draw(sheet).text((j*(w+2)+5, 5), label)
        for k, images in enumerate(rows):
            for j, im in enumerate(images):
                sheet.paste(im, (j*(w+2), 24+k*(h+2)))
        return report, sheet
    finally:
        context.close()


def launch(pw):
    return pw.chromium.launch(executable_path=os.environ.get("VD_CHROMIUM") or shutil.which("chromium"),
                              args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--player", type=Path, default=PLAYER)
    parser.add_argument("--out", type=Path, default=Path("vd-check"))
    parser.add_argument("--watch", nargs="+", default=[], metavar="Name.property")
    parser.add_argument("--centers", nargs="+", default=[], metavar="Child", help="Mean world xyz for each repeated child")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--period-ms", type=int, default=0)
    group.add_argument("--touch", action="store_true", help="Check a momentary hold and release")
    args = parser.parse_args()
    if not args.player.is_file() or args.period_ms < 0:
        parser.error("Provide a valid --player path and nonnegative period")
    with sync_playwright() as pw:
        browser = launch(pw)
        report, sheet = inspect(browser, args.player, args.document, args.period_ms, args.touch, args.watch, args.centers)
        browser.close()
    args.out.mkdir(exist_ok=True, parents=True)
    prefix = args.out / args.document.stem
    sheet.save(prefix.with_suffix(".png"))
    prefix.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(prefix, report["f_bytes"], "F bytes", report["issues"] or "OK")
    raise SystemExit(bool(report["issues"]))
