/* Browser fitters for the shape, chart and scooter recipes in VDText. */
const VDImage = (() => {
    const size=256, area=size*size, maxError=.06, tolerance=.02;
    let previewMarkup;
    // Calibration from the 589-pair chart/fleet checkpoint.
    const chart=[-.65274985,.14369792,.34882655,.13317287];
    const fleetBounds=[[-.04599289,-.01920115,1.49118362,1.80219487],
        [.30827616,-6.47117968,40.81084644,22.6851302]];
    const fleetInks={'#59f':[178,209,255],'#5cb':[178,232,224],'#5ef':[178,247,255],'#7dc':[194,239,232],
        '#c8e':[232,201,247],'#ed7':[247,239,194],'#eff':[247,255,255],'#f67':[255,186,194],
        '#f8a':[255,201,217],'#f96':[255,209,186],'#fef':[255,247,255],'#ffe':[255,255,247],'#fff':[255,255,255]};
    const paint=rgb=>'#'+rgb.map(c=>c.toString(16).padStart(2,'0')).join('');
    const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
    const gcd=(a,b)=>b ? gcd(b,a%b) : a;
    const surface=(side=size)=>{
        const canvas=document.createElement('canvas');
        canvas.width=canvas.height=side;
        const ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
        return {canvas,ctx};
    };
    const pixels=ctx=>ctx.getImageData(0,0,size,size).data;
    const peak=(rgba,i)=>Math.max(rgba[i*4],rgba[i*4+1],rgba[i*4+2]);

    async function withImage(blob, use) {
        const url=URL.createObjectURL(blob);
        try {
            const image=new Image();
            image.src=url;
            await image.decode();
            return use(image);
        } finally {
            URL.revokeObjectURL(url);
        }
    }

    function targetImage(blob) {
        return withImage(blob,image=>{
            const {canvas,ctx}=surface();
            const scale=size/Math.max(image.naturalWidth,image.naturalHeight);
            const w=Math.max(1,Math.round(image.naturalWidth*scale)), h=Math.max(1,Math.round(image.naturalHeight*scale));
            ctx.drawImage(image,Math.floor((size-w)/2),Math.floor((size-h)/2),w,h);
            return {canvas,rgba:pixels(ctx)};
        });
    }

    function foreground(rgba) {
        return Uint8Array.from({length:area},(_,i)=>peak(rgba,i)>27);
    }

    function runs(length, present) {
        const spans=[];
        for (let end=0;end<length;) {
            if (!present(end)) { end++; continue; }
            const start=end++;
            while (end<length && present(end)) end++;
            spans.push([start,end]);
        }
        return spans;
    }

    function chartView(target) {
        const mask=foreground(target.rgba);
        let axis=null;
        for (let y=125;y<247;y++) {
            for (const [left,right] of runs(size,x=>mask[y*size+x])) {
                const width=right-left;
                if (width<124 || width>224 || !left || right===size) continue;
                if (!axis || width>=axis[0]) axis=[width,left,right,y];
            }
        }
        if (!axis) return {rgba:target.rgba,view:null};
        const [width,left,right,y]=axis;
        const zoom=width/200, dx=(left+right)/2-128;
        let ys=0, count=0;
        for (let row=y-2;row<=y+2;row++) {
            if (runs(size,x=>mask[row*size+x]).some(([a,b])=>a===left && b===right)) {
                ys+=row;
                count++;
            }
        }
        const dy=ys/count-(127.5+81*zoom);
        if ((zoom===1 && Math.abs(dx)<=.5 && Math.abs(dy)<=1) || Math.abs(dx)>34 || Math.abs(dy)>34) {
            return {rgba:target.rgba,view:null};
        }
        const {ctx}=surface();
        ctx.setTransform(1/zoom,0,0,1/zoom,128-(128+dx)/zoom,128-(128+dy)/zoom);
        ctx.drawImage(target.canvas,0,0);
        return {rgba:pixels(ctx),view:[zoom,dx,dy]};
    }

    function chartRecipes(rgba) {
        const mask=foreground(rgba);
        let axis=0;
        for (let y=205;y<213;y++) {
            let count=0;
            for (let x=0;x<size;x++) count+=mask[y*size+x];
            axis=Math.max(axis,count);
        }
        if (axis<165) return [];
        const columns=new Uint8Array(size), colors=new Map();
        for (let i=0;i<205*size;i++) {
            if (!mask[i]) continue;
            columns[i%size]=1;
            const p=i*4, color=rgba[p]*65536+rgba[p+1]*256+rgba[p+2];
            colors.set(color,(colors.get(color) || 0)+1);
        }
        const bars=runs(size,x=>columns[x]).filter(([a,b])=>b-a>=3).map(([a,b])=>{
            const center=(a+b)/2, x=Math.floor(center);
            let top=0;
            while (top<205 && !mask[top*size+x]) top++;
            return {center,width:b-a,top};
        });
        if (!bars.length || bars.length>12 || bars.some(bar=>bar.top===205)) return [];
        const color='#'+[...colors].reduce((best,row)=>row[1]>best[1] ? row : best)[0].toString(16).padStart(6,'0');
        const layouts=[];
        for (let n=Math.max(2,bars.length);n<=12;n++) {
            const step=196/n, width=Math.min(30,step*.64);
            const slots=bars.map(bar=>clamp(Math.round((bar.center-30)/step-.5),0,n-1));
            const offsets=bars.map((bar,i)=>Math.abs(bar.center-30-(slots[i]+.5)*step)+Math.abs(bar.width-width)/2);
            if (new Set(slots).size===bars.length && Math.max(...offsets)<=4) {
                layouts.push({n,width,slots,offset:offsets.reduce((a,b)=>a+b,0)/bars.length});
            }
        }
        const candidates=[];
        for (const {n,width,slots,offset} of layouts.sort((a,b)=>a.offset-b.offset).slice(0,2)) {
            const correction=r=>chart[0]+chart[1]*r+chart[2]*r*r+chart[3]*width/30;
            const heights=bars.map(({top})=>{
                let r=clamp((207-top)/145,.001,1);
                for (let i=0;i<2;i++) r=clamp((207-top+correction(r))/145,.001,1);
                return r;
            });
            const max=Math.max(...heights), seen=new Set();
            for (let nMax=1;nMax<=40;nMax++) {
                const integers=heights.map(h=>Math.max(1,Math.round(h/max*nMax)));
                const divisor=integers.reduce(gcd), key=integers.map(i=>i/divisor).join(',');
                if (seen.has(key)) continue;
                seen.add(key);
                const values=Array(n).fill(0);
                let error=0;
                slots.forEach((slot,i)=>{
                    const ratio=integers[i]/nMax;
                    values[slot]=integers[i]/divisor;
                    error+=Math.abs(207-145*ratio+correction(ratio)-bars[i].top);
                });
                candidates.push({score:error/bars.length+.06*nMax+offset,recipe:{kind:'chart',values,color}});
            }
        }
        return candidates.sort((a,b)=>a.score-b.score).slice(0,6);
    }

    function components(rgba,shapes=false) {
        const original=foreground(rgba), mask=shapes?original.slice():original,queue=new Int32Array(area),boxes=[];
        if(shapes)for(let i=0;i<area;i++)if(original[i]){
            const x=i%size,y=Math.floor(i/size);
            for(let yy=Math.max(y-1,0);yy<=Math.min(y+1,255);yy++)
                mask.fill(1,yy*size+Math.max(0,x-1),yy*size+Math.min(size,x+2));
        }
        for (let i=0;i<area;i++) {
            if (!mask[i]) continue;
            queue[0]=i;
            mask[i]=0;
            let right=0,bottom=0,left=size,top=size, tail=1;
            for (let head=0;head<tail;head++) {
                const p=queue[head], x=p%size, y=Math.floor(p/size);
                left=Math.min(left,x); right=Math.max(right,x);
                top=Math.min(top,y); bottom=Math.max(bottom,y);
                for (let yy=Math.max(0,y-1);yy<=Math.min(size-1,y+1);yy++) {
                    for (let xx=Math.max(0,x-1);xx<=Math.min(size-1,x+1);xx++) {
                        const next=yy*size+xx;
                        if (!mask[next]) continue;
                        mask[next]=0;
                        queue[tail++]=next;
                    }
                }
            }
            if(shapes){
                // Fill each scanline between the outer edges to measure rings.
                const extents=new Map();
                let ink=0;
                for(let j=0;j<tail;j++){
                    const q=queue[j];
                    if(!original[q])continue;
                    const x=q%size,y=q>>8,[a,b]=extents.get(y)||[256,0];
                    extents.set(y,[Math.min(a,x),Math.max(b,x)]);ink++;
                }
                if(ink<10)continue;
                let n=0,sx=0,sy=0,r2=0;
                for(const [y,[a,b]] of extents)for(let x=a;x<=b;x++){
                    sx+=x;sy+=y;r2+=x*x+y*y;n++;
                }
                const moment=(r2-(sx*sx+sy*sy)/n)/(n*n);
                boxes.push([sx/n,sy/n,Math.max(1,right-left-1),Math.max(1,bottom-top-1),n,ink,moment,ink/n]);
                if(boxes.length>64)return [];
                continue;
            }
            if (tail>=20) boxes.push([left+(right-left+1)/2,top+(bottom-top+1)/2,right-left+1,bottom-top+1]);
            if (boxes.length>24) return [];
        }
        return boxes;
    }

    // The normalized shape and growth centroids come from the 44 admitted
    // training scenes in train_prompt.py. The independent VD draw decides
    // between nearby hypotheses (a dot and a disc can look very similar).
    const fitted={"shape":{"disc":[0.80508937,1.59553591,1.0],"ring":[0.80443521,1.59322771,0.24177288],"square":[0.97372153,1.66640459,1.0],"triangle":[0.51922928,1.91844544,1.0]},"taper":{"larger":[0.39338072],"none":[-0.00072819],"smaller":[-0.44003111]}};
    function shapeRecipes(rgba){
        const boxes=components(rgba,true);
        const count=boxes.length;
        if(!count)return [];
        const rgb=[0,0,0];
        for(let i=0;i<rgba.length;i+=4)for(let k=0;k<3;k++)rgb[k]=Math.max(rgb[k],rgba[i+k]);
        const color=paint(rgb);
        const bands=i=>boxes.map(b=>b[i]).sort((a,b)=>a-b).reduce((a,v)=>{
            if(!a.length||v-a.at(-1)>3)a.push(v);
            return a;
        },[]).length;
        const rows=bands(1),columns=bands(0);
        const layout=rows===1?'row':columns===1?'column':
            rows*columns===count&&rows<=8&&columns<=8?'grid':'orbit';
        if(layout!=='grid'&&count>24)return [];
        const marks=boxes.map(([x,y,w,h,area,ink,moment,fill])=>{
            const dx=127.5-x,dy=y-127.5;
            const angle=(Math.atan2(dx,-dy)+.12+Math.PI*2)%(Math.PI*2);
            return {area,features:[area/(w*h),10*moment,fill],order:layout==='orbit'?angle:layout==='column'?y:x,
                scale:layout==='orbit'?Math.hypot(dx,dy):Math.sqrt(ink)};
        }).sort((a,b)=>a.order-b.order);
        const s=marks.map(m=>m.scale),peak=Math.max(...s)||1;
        const span=marks.at(-1).order-marks[0].order||1;
        const x=marks.map(m=>(m.order-marks[0].order)/span);
        const mean=x.reduce((a,b)=>a+b)/count;
        const slope=x.reduce((a,v,i)=>a+(v-mean)*s[i]/peak,0)/(x.reduce((a,v)=>a+(v-mean)**2,0)||1);
        const largest=marks.sort((a,b)=>b.area-a.area).slice(0,3);
        const observed=[0,1,2].map(j=>largest.map(m=>m.features[j]).sort((a,b)=>a-b)[Math.floor(largest.length/2)]);
        function rank(centers,values){
            const distance=k=>centers[k].reduce((a,v,i)=>a+(v-values[i])**2,0);
            return Object.keys(centers).sort((a,b)=>distance(a)-distance(b));
        }
        const variants=rank(fitted.shape,observed).flatMap(name=>name==='disc'?['circle','dot']:[name]);
        const guesses=[];
        for(const taper of rank(fitted.taper,[slope]))for(const shape of variants){
            guesses.push({recipe:{kind:'shapes',layout,shape,color,taper,count,rows,columns}});
        }
        return guesses;
    }

    function fleetRecipes(rgba) {
        const boxes=components(rgba);
        if (!boxes.length) return [];
        const rgb=[0,0,0];
        for (let i=0;i<rgba.length;i+=4) for (let c=0;c<3;c++) rgb[c]=Math.max(rgb[c],rgba[i+c]);
        const rounded=rgb.map(c=>clamp(Math.round((c-140)/(.45*17)),0,15)*17);
        const inks={...fleetInks};
        inks[paint(rounded)] ??= rounded.map(c=>Math.floor(c*.45+140.5));
        const colors=Object.entries(inks).map(([color,ink])=>[color,rgb.reduce((s,c,i)=>s+(c-ink[i])**2,0)/100])
            .sort((a,b)=>a[1]-b[1]).slice(0,2);
        const candidates=[];
        for (let lanes=1;lanes<=3;lanes++) for (let count=1;count<=8;count++) {
            if (lanes*count<boxes.length) continue;
            const step=count===1 ? 0 : Math.min(57,192/(count-1));
            const gap=lanes===1 ? 0 : Math.min(77,142/(lanes-1));
            for (const backScale of lanes===1 ? [1] : [.75,1]) {
                const slots=Array.from({length:lanes*count},(_,i)=>{
                    const lane=Math.floor(i/count), bay=i%count;
                    const x=128+(bay-(count-1)/2)*step, y=141+((lanes-1)/2-lane)*gap;
                    const u=Math.min(1.23,(step || 60)/46)*(1-lane/Math.max(1,lanes-1)*(1-backScale));
                    const origin=[x,y,0,0];
                    return origin.map((v,j)=>v+fleetBounds[0][j]+fleetBounds[1][j]*u);
                });
                const used=new Set();
                let score=0;
                for (const box of boxes) {
                    let closest=-1, error=Infinity;
                    slots.forEach((slot,i)=>{
                        const cost=slot.reduce((sum,x,j)=>sum+(x-box[j])**2/4,0);
                        if (cost<error) { error=cost; closest=i; }
                    });
                    if (error>16 || used.has(closest)) break;
                    used.add(closest);
                    score+=error;
                }
                if (used.size!==boxes.length) continue;
                const missing=[];
                slots.forEach((_,i)=>{
                    if (!used.has(i)) missing.push([Math.floor(i/count)+1,i%count+1]);
                });
                for (const [color,error] of colors) {
                    candidates.push({score:score/boxes.length+.3*missing.length+error,
                        recipe:{kind:'fleet',color,lanes,count,backScale,missing}});
                }
            }
        }
        return candidates.sort((a,b)=>a.score-b.score).slice(0,6);
    }

    function scene({recipe,encoding,view}) {
        const compiled=VDText.compose(recipe,encoding);
        if (!view) return compiled;
        const [zoom,dx,dy]=view;
        if (!Array.isArray(view) || view.length!==3 || !view.every(Number.isFinite) ||
            zoom<.5 || zoom>1.5 || Math.abs(dx)>34 || Math.abs(dy)>34) throw new Error('Invalid VD camera.');
        // Fixed chart geometry with a viewport correction in G.
        const g=compiled.g.replace('Vu=.000244140625',`Vu=${(zoom/4096).toFixed(12)}`)
            .replace('Vx=0,Vy=0',`Vx=${(-dx/zoom).toFixed(5)},Vy=${(dy/zoom).toFixed(5)}`);
        const transform=`translate(${128+dx} ${128+dy}) scale(${zoom}) translate(-128 -128)`;
        const svg=compiled.svg.replace('>',`><g transform="${transform}">`).replace('</svg>','</g></svg>');
        return {...compiled,g,svg,document:compiled.document.replace(`;G:${compiled.g};`,`;G:${g};`),
            probes:compiled.probes.map(p=>({...p,x:128+dx+(p.x-128)*zoom,y:128+dy+(p.y-128)*zoom}))};
    }

    function spread(input, minimum=false) {
        const result=new Uint8Array(area);
        for (let y=0;y<size;y++) for (let x=0;x<size;x++) {
            let value=minimum ? 255 : 0;
            for (let yy=Math.max(0,y-1);yy<=Math.min(size-1,y+1);yy++) {
                for (let xx=Math.max(0,x-1);xx<=Math.min(size-1,x+1);xx++) {
                    const sample=input[yy*size+xx];
                    value=minimum ? Math.min(sample,value) : Math.max(sample,value);
                }
            }
            result[y*size+x]=value;
        }
        return result;
    }

    function features(rgba) {
        const mask=Uint8Array.from({length:area},(_,i)=>Math.min(255,4*peak(rgba,i)));
        const rise=spread(mask), fall=spread(mask,true);
        const edge=rise.map((value,i)=>value-fall[i]);
        return {rgba,mask,edge,near:spread(edge)};
    }

    function error(a,b) {
        let union=0, mask=0, edge=0, edges=0, color=0;
        for (let i=0;i<area;i++) {
            const solid=Math.max(a.mask[i],b.mask[i]);
            union+=solid;
            mask+=Math.abs(a.mask[i]-b.mask[i]);
            edges+=a.edge[i]+b.edge[i];
            edge+=Math.max(0,a.edge[i]-b.near[i])+Math.max(0,b.edge[i]-a.near[i]);
            const p=i*4;
            color+=solid*(Math.abs(a.rgba[p]-b.rgba[p])+Math.abs(a.rgba[p+1]-b.rgba[p+1])+Math.abs(a.rgba[p+2]-b.rgba[p+2]));
        }
        return (.45*mask+.30*color/765)/Math.max(255,union)+.25*edge/Math.max(255,edges);
    }

    async function rasterAlternatives(canvas, reference, alternatives, ceiling) {
        const decoded=surface();
        for (const side of [256,128,64]) {
            const small=surface(side);
            small.ctx.drawImage(canvas,0,0,side,side);
            const formats=[['image/png'],['image/jpeg',.25,.55,.85],['image/webp',.25,.55,.85],['image/avif',.25,.55,.85]];
            for (const [type,...qualities] of formats) {
                for (const quality of qualities.length ? qualities : [undefined]) {
                    const blob=await new Promise(resolve=>small.canvas.toBlob(resolve,type,quality));
                    if (blob?.type!==type) break;
                    if (blob.size>ceiling) continue;
                    await withImage(blob,image=>{
                        decoded.ctx.drawImage(image,0,0,size,size);
                        alternatives.push({bytes:blob.size,format:type.slice(6).toUpperCase(),
                            error:error(reference,features(pixels(decoded.ctx)))});
                    });
                }
            }
        }
    }

    async function vectorAlternatives(svg,reference,alternatives) {
        const blob=new Blob([svg],{type:'image/svg+xml'});
        const delta=error(reference,features((await targetImage(blob)).rgba));
        alternatives.push({bytes:blob.size,format:'SVG',error:delta});
        if (typeof CompressionStream==='function') {
            const zipped=await new Response(blob.stream().pipeThrough(new CompressionStream('gzip'))).blob();
            alternatives.push({bytes:zipped.size,format:'SVGZ',error:delta});
        }
    }

    function smallest(alternatives, visual) {
        return alternatives.reduce((best,value)=>value.error<=visual+tolerance && (!best || value.bytes<best.bytes) ? value : best,null);
    }

    async function fit(file,mode,render) {
        if (file.size>16*1024*1024) throw new Error('Choose an image under 16 MB.');
        const target=await targetImage(file).catch(()=>{throw new Error('This browser could not open the image. Try PNG, JPEG, WebP, or SVG.');});
        const proposals=[];
        if (mode==='auto'||mode==='chart') {
            const {rgba,view}=chartView(target);
            proposals.push(...chartRecipes(rgba).map(item=>({...item,view})));
            if (view && !proposals.length) proposals.push(...chartRecipes(target.rgba));
        }
        if (mode==='auto'||mode==='fleet') proposals.push(...fleetRecipes(target.rgba));
        if (mode==='auto'||mode==='shapes') proposals.push(...shapeRecipes(target.rgba));
        if (!proposals.length) throw new Error('No supported chart or scooter fleet or repeated shapes found. Try a dark background and the matching fitter.');
        const requests=[], forms=[], seen=new Set();
        for (const {recipe,view=null} of proposals) for (const encoding of (recipe.kind==='shapes'?['standard']:['compact','standard'])) {
            const request={recipe,view,encoding}, compiled=scene(request);
            const key=compiled.f+';'+compiled.g;
            if (seen.has(key)) continue;
            seen.add(key);
            requests.push(request);
            forms.push(compiled);
        }
        const rendered=[];
        for(let j=0;j<requests.length;j+=24)rendered.push(...await render(requests.slice(j,j+24)));
        const reference=features(target.rgba);
        const ranked=forms.map((form,i)=>{
            const rgba=new Uint8ClampedArray(rendered[i]);
            return {form,rgba,visual:error(reference,features(rgba))};
        }).sort((a,b)=>a.visual-b.visual || a.form.fBytes-b.form.fBytes);
        const best=ranked[0];
        if (best.visual>maxError) throw new Error('The closest fit missed the visual check. Try a centered chart or a clearly separated scooter fleet.');
        const nearby=ranked.slice(1).filter(item=>item.visual<=Math.min(maxError,best.visual+tolerance) &&
                item.form.fBytes<best.form.fBytes)
            .sort((a,b)=>a.form.fBytes-b.form.fBytes || a.visual-b.visual);
        const alternatives=[{bytes:file.size,format:file.name.split('.').at(-1).toUpperCase(),error:0}];
        // The uploaded bytes already provide a comparable upper bound.
        await rasterAlternatives(target.canvas,reference,alternatives,file.size);
        for (const item of [best,...nearby]) {
            const variants=alternatives.slice();
            await vectorAlternatives(item.form.svg,reference,variants);
            let limit=smallest(variants,item.visual);
            if (item.form.fBytes<=limit.bytes && item.visual>0) {
                const {canvas,ctx}=surface();
                ctx.putImageData(new ImageData(item.rgba,size,size),0,0);
                await rasterAlternatives(canvas,reference,variants,limit.bytes);
                limit=smallest(variants,item.visual);
            }
            item.limit=limit;
            if (item.form.fBytes<=limit.bytes) return {scene:item.form,visual:item.visual,limit,qualified:true};
        }
        return {scene:best.form,visual:best.visual,limit:best.limit,qualified:false};
    }

    async function render(requests) {
        const frame=document.createElement('iframe');
        const channel=new MessageChannel();
        const url=window.VDRenderer?null:new URL(location.pathname,location.href);
        frame.hidden=true;
        frame.title='VD candidate renderer';
        if(window.VDRenderer){
            frame.srcdoc=window.VDRenderer;
        }else if (location.protocol==='file:') {
            url.hash='#vd-image-render';
            frame.src=url.href;
        } else {
            // Load through the top page's cache. A separate navigation can miss it offline.
            if (!previewMarkup) {
                const response=await fetch(url);
                if (!response.ok) throw new Error('The browser could not load the VD candidate renderer.');
                previewMarkup=(await response.text()).replace('<head>','<head><meta name="vd-image-render">');
            }
            frame.srcdoc=previewMarkup;
        }
        return new Promise((resolve,reject)=>{
            const timeout=setTimeout(()=>finish(new Error('The browser could not start the VD candidate renderer.')),15000);
            function finish(error,pictures) {
                clearTimeout(timeout);
                channel.port1.close();
                frame.remove();
                if (error) reject(error);
                else resolve(pictures);
            }
            channel.port1.onmessage=({data})=>finish(data.error ? new Error(data.error) : null,data.pictures);
            frame.onload=()=>frame.contentWindow.postMessage({requests},location.origin==='null' ? '*' : location.origin,[channel.port2]);
            document.body.append(frame);
        });
    }

    return {scene,fit,render};
})();
