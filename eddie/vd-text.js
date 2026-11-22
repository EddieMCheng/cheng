/* Compile bounded scene recipes into ordinary F/G/D. Shared by the viewer and the text CLI. */
const VDText = (() => {
    const palette = {white:'#fff',blue:'#59f',cyan:'#5ef',mint:'#7dc',green:'#7d6',yellow:'#ed7',
        orange:'#f96',red:'#f67',pink:'#f8a',purple:'#c8e',magenta:'#f6e',gray:'#bbb',grey:'#bbb',teal:'#5cb'};
    const numbers = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split(' ');
    const ordinals = 'first second third fourth fifth sixth seventh eighth'.split(' ');
    const size = 256;
    const camera = 'VP=32,Vu=.000244140625,Bb=0,Vx=0,Vy=0,Vz=0,Vw=0,Vo=0,Vzu=1,VF=0';
    const examples = [
        'Three rows of four blue dots, smaller from left to right',
        'Make a yellow bar chart with values 12, 28, 19, 36',
        'Two lanes of four scooters, make the back lane smaller, leave the second bay empty',
        'Rotate an orbit of eight cyan rings every four seconds',
        'A grid of three by four purple squares that rotates with touch'
    ];

    function check(condition, message) {
        if (!condition) throw new Error(message);
    }

    function number(value, places=3) {
        return String(Number(value.toFixed(places))).replace(/^(-?)0\./, '$1.');
    }

    function prop(name, value, spread=0, fallback=0) {
        const base = number(value), span = number(spread);
        if (base === number(fallback) && span === '0') return '';
        return `*${base === '1' ? '' : base}${name}${span === '0' ? '' : '±'+span}`;
    }

    function bound(value, min, max, label, integer=false) {
        check(typeof value === 'number' && Number.isFinite(value) && value>=min && value<=max &&
            (!integer || Number.isInteger(value)), `${label} must be ${integer ? 'an integer' : 'a number'} from ${min} to ${max}.`);
        return value;
    }

    function color(value, fallback) {
        const s = String(value ?? fallback).toLowerCase();
        const hex = Object.hasOwn(palette,s) ? palette[s] : s;
        check(/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/.test(hex), 'Use a named color or a hex color.');
        return hex;
    }

    function channels(hex) {
        let s = hex.slice(1);
        if (s.length===3) s = [...s].map(ch=>ch+ch).join('');
        return [0,2,4].map(i=>parseInt(s.slice(i,i+2),16));
    }

    function ink(hex, base=[255,255,255]) {
        return channels(hex).map((v,i)=>prop('rgb'[i],v/base[i],0,1)).join('');
    }

    function normalizeRecipe(input) {
        check(input && typeof input === 'object' && !Array.isArray(input), 'Expected an object describing a scene.');
        const {kind} = input;
        check(['shapes','chart','fleet'].includes(kind), 'Describe shapes, a numerical bar chart, or lanes of scooters.');
        const motion = input.motion ?? 'none';
        check(['none','spin','touch'].includes(motion), 'Choose still, spin, or touch rotation.');
        const scene = {kind,color:color(input.color,kind==='chart' ? 'yellow' : kind==='fleet' ? 'orange' : 'blue'),motion};
        if (motion==='spin') scene.seconds = bound(input.seconds ?? 5, .5, 60, 'Seconds per turn');
        if (kind==='chart') {
            check(Array.isArray(input.values) && input.values.length>=2 && input.values.length<=12,
                'Give 2 to 12 chart values.');
            scene.values = input.values.map(v=>bound(v,0,1000000,'Chart value'));
            check(Math.max(...scene.values)>0, 'At least one bar needs a positive value.');
        } else if (kind==='fleet') {
            scene.lanes = bound(input.lanes ?? 1,1,3,'Lane count',true);
            scene.count = bound(input.count ?? 4,1,8,'Bays per lane',true);
            scene.backScale = bound(input.backScale ?? 1,.45,1,'Back-lane scale');
            const missing = input.missing ?? [];
            check(Array.isArray(missing) && missing.length<scene.lanes*scene.count, 'Leave at least one scooter.');
            scene.missing = missing.map(pair=>{
                check(Array.isArray(pair) && pair.length===2, 'An empty bay needs a lane and a bay number.');
                return [bound(pair[0],1,scene.lanes,'Empty-bay lane',true),bound(pair[1],1,scene.count,'Empty bay',true)];
            });
            check(new Set(scene.missing.map(pair=>pair.join('/'))).size===scene.missing.length,'List an empty bay only once.');
        } else {
            scene.shape = input.shape ?? 'dot';
            scene.layout = input.layout ?? 'row';
            check(['dot','circle','ring','square','triangle'].includes(scene.shape), 'Choose dots, circles, rings, squares, or triangles.');
            check(['row','column','grid','orbit'].includes(scene.layout), 'Choose a row, column, grid, or orbit.');
            if (scene.layout==='grid') {
                scene.rows = bound(input.rows ?? 3,1,8,'Rows',true);
                scene.columns = bound(input.columns ?? input.count ?? 3,1,8,'Columns',true);
            } else scene.count = bound(input.count ?? 5,1,24,'Shape count',true);
            scene.taper = input.taper ?? 'none';
            check(['none','smaller','larger'].includes(scene.taper),'Use smaller or larger for a size change.');
        }
        return scene;
    }

    function words(text) {
        return text.toLowerCase().match(/[a-z]+/g) ?? [];
    }

    function parse(text, model) {
        check(typeof text==='string' && text.trim() && text.length<=800, 'Enter a prompt of up to 800 characters.');
        let s = text.toLowerCase().replace(/\b[a-z]+\b/g,w=>numbers.includes(w) ? String(numbers.indexOf(w)) : w);
        const tint = s.match(/#[0-9a-f]{3}(?:[0-9a-f]{3})?\b/)?.[0] ?? words(s).find(w=>Object.hasOwn(palette,w));
        const motion = /\b(touch|drag|swipe)\b/.test(s) ? 'touch' : /\b(spin|rotate|rotating|spinning)\b/.test(s) ? 'spin' : 'none';
        const timeout = s.match(/(\d+(?:\.\d+)?)\s*seconds?\b/);
        const style = {color:tint,motion,seconds:timeout ? Number(timeout[1]) : undefined};
        const suggestion = routeText(text,model);
        if (/\b(?:bar chart|bar graph|chart|histogram)\b/.test(s) || suggestion==='chart' && /\bbars?\b/.test(s)) {
            const data = s.replace(/#[0-9a-f]{3,6}\b/g,'').replace(/\d+(?:\.\d+)?\s*seconds?\b/g,'');
            const values = data.match(/-?\d+(?:\.\d+)?/g)?.map(Number) ?? [];
            return normalizeRecipe({kind:'chart',values,...style});
        }
        if (/\bscooters?\b/.test(s)) {
            const lanes = Number(s.match(/(\d+)\s+(?:lanes?|rows?)\b/)?.[1] ?? 1);
            const count = Number(s.match(/(\d+)\s+scooters?\b/)?.[1] ?? s.match(/(\d+)\s+bays?\s+per\s+lane/)?.[1] ?? 4);
            const missing = [];
            const gap = s.match(/\b(first|second|third|fourth|fifth|sixth|seventh|eighth|\d+)\s+bay\b/);
            const reverse = s.match(/\bbay\s+(\d+)\b/);
            if (/\b(empty|vacant|missing|skip)\b/.test(s)) {
                check(gap || reverse,'Say which bay to leave empty, for example “leave the second bay empty”.');
                const clause=s.split(/[,;]/).find(part=>/\b(empty|vacant|missing|skip)\b/.test(part));
                const lane = /\b(?:back|rear)\s+lane\b/.test(clause) ? lanes : Number(clause.match(/lane\s+(\d+)/)?.[1] ?? 1);
                missing.push([lane, gap ? ordinals.includes(gap[1]) ? ordinals.indexOf(gap[1])+1 : Number(gap[1]) : Number(reverse[1])]);
            }
            const backScale = /(?:back|rear)\s+lane\s+(?:is\s+)?smaller|smaller\s+(?:back|rear)\s+lane/.test(s) ? .75 : 1;
            return normalizeRecipe({kind:'fleet',lanes,count,missing,backScale,...style});
        }
        const item = s.match(/\b(dots?|circles?|rings?|squares?|triangles?)\b/);
        check(item,'Try a shape layout, a bar chart with values, or lanes of scooters.');
        const shape = item[1].replace(/s$/,'');
        const dims = s.match(/\b(\d+)\s*(?:by|×|x)\s*(\d+)\b/);
        const rows = s.match(/(\d+)\s+rows?\s+of\s+(\d+)/);
        const layout = dims || rows || /\bgrid\b/.test(s) ? 'grid' : /\b(orbit|around|radial)\b/.test(s) ? 'orbit' :
            /\b(column|vertical)\b/.test(s) ? 'column' : 'row';
        const amount = s.match(new RegExp('(\\d+)\\s+(?:[a-z]+\\s+){0,2}'+item[1]+'\\b'));
        const taper = /\b(smaller|shrink|shrinking|tapered)\b/.test(s) ? 'smaller' : /\b(larger|growing)\b/.test(s) ? 'larger' : 'none';
        const grid = dims ?? rows;
        return normalizeRecipe({kind:'shapes',shape,layout,taper,count:amount ? Number(amount[1]) : undefined,
            rows:grid ? Number(grid[1]) : undefined,columns:grid ? Number(grid[2]) : undefined,...style});
    }

    function move(x, y) {
        return prop('x',x)+prop('y',-y);
    }

    function coords(x, y) {
        return move(x-128,y-128);
    }

    function spread(name, first, last, count, fallback=0) {
        if (count===1) return prop(name,first,0,fallback);
        const e=(last-first)*count/(2*(count-1));
        return prop(name,last-e,e,fallback);
    }

    function positionSpread(start, end, count) {
        return spread('x',start[0]-128,end[0]-128,count)+spread('y',128-start[1],128-end[1],count);
    }

    function polygon(x, y, radius, points, phase) {
        return Array.from({length:points},(_,i)=>{
            const a = Math.PI*2*(phase+i/points);
            return `${number(x+Math.sin(a)*radius,2)},${number(y-Math.cos(a)*radius,2)}`;
        }).join(' ');
    }

    function compose(raw, encoding='standard') {
        const recipe = normalizeRecipe(raw);
        const f=[], svg=[], probes=[];
        let count=0;
        const {kind,color:paint,motion} = recipe;
        const compact=encoding==='compact';
        const probe=(x,y,visible=true)=>probes.push({x,y,visible});

        if (kind==='shapes') {
            const {shape,layout,taper} = recipe;
            const rows = layout==='grid' ? recipe.rows : 1;
            const perRow = layout==='grid' ? recipe.columns : recipe.count;
            const step = perRow===1 ? 0 : Math.min(48,188/(perRow-1));
            const rise = rows===1 ? 0 : Math.min(48,172/(rows-1));
            const radius = Math.min(shape==='dot' ? 10 : 19,.36*(step || 48),.37*(rise || 48),
                layout==='orbit' ? 176/perRow : 22);
            const sides = shape==='square' ? 4 : shape==='triangle' ? 3 : 32;
            const phase = shape==='square' ? .125 : 0;
            const type = shape==='ring' ? 3 : 7;
            const from = taper==='larger' ? .55 : 1, to = taper==='smaller' ? .55 : 1;
            const child = offset=>`mark*-${sides}${move(...offset)}${prop('u',radius)}${prop('v',.5+phase,.5)}*${type}a`;
            const shared=rows>1;
            const rowColor=shared ? '' : ink(paint);
            if (shared) f.push('keys*0=A'+prop('u',radius)+prop('v',.5+phase,.5)+ink(paint));
            for (let j=0;j<rows;j++) {
                const cross=128+(j-(rows-1)/2)*rise;
                const left=128-(perRow-1)*step/2, right=256-left;
                const start=layout==='column' ? [cross,left] : [left,cross];
                const end=layout==='column' ? [cross,right] : [right,cross];
                const name=rows===1 ? 'marks' : `row${j+1}`;
                const groups=perRow===1 ? name : `${name}*-${perRow}`;
                if (layout==='orbit') {
                    const angle=perRow===1 ? '' : '*.5v±.5';
                    // Use the outer radius as a child offset. With size spreads the same transform also moves it inward.
                    f.push(groups+angle+spread('u',perRow===1 ? from : to,from,perRow,1)+rowColor+'='+child([0,-70]));
                } else {
                    const marks=shared ? `A.A*-${sides}*${type}a` : child([0,0]);
                    f.push(groups+positionSpread(start,end,perRow)+spread('u',from,to,perRow,1)+rowColor+'='+marks);
                }
                for (let i=0;i<perRow;i++) {
                    const k=perRow===1?0:i/(perRow-1), scale=from+(to-from)*k;
                    // The negative parent traverses s=1, …, 1/n. Positive v turns the local offset toward +x.
                    const angle=perRow===1 ? 0 : Math.PI*2*i/perRow;
                    const x=layout==='orbit' ? 128-70*scale*Math.sin(angle) : start[0]+(end[0]-start[0])*k;
                    const y=layout==='orbit' ? 128-70*scale*Math.cos(angle) : start[1]+(end[1]-start[1])*k;
                    const r=radius*scale;
                    if (sides===32) svg.push(`<circle cx="${number(x,2)}" cy="${number(y,2)}" r="${number(r,2)}" ${type===3 ? `fill="none" stroke="${paint}"` : `fill="${paint}"`}/>`);
                    else svg.push(`<polygon points="${polygon(x,y,r,sides,phase+(layout==='orbit' ? -i/perRow : 0))}" fill="${paint}"/>`);
                    if (type===3) {
                        probe(x,y-r);
                        probe(x,y,false);
                    } else probe(x,y);
                    count++;
                }
            }
        } else if (kind==='chart') {
            const {values}=recipe, maximum=Math.max(...values);
            const step=196/values.length, width=Math.min(30,step*.64), baseline=207;
            const stacks=[[],[]];
            const equal=new Map();
            function rect(name,offset,h) {
                const span=Math.max(width,h), thin=Math.min(width,h);
                const tilt=Math.acos(thin/span)/(2*Math.PI);
                return `${name}*-4${offset}${prop('u',Math.SQRT2*span/2)}*.125v±.5${prop('w',tilt)}*7a`;
            }
            values.forEach((v,i)=>{
                const x=30+(i+.5)*step, h=145*v/maximum;
                if (h===0) { probe(x,baseline-6,false); return; }
                const y=baseline-h/2, wide=width>h;
                const offset=wide ? move(y-128,128-x) : coords(x,y);
                stacks[Number(wide)].push(rect(`b${i+1}`,offset,h));
                if (!equal.has(h)) equal.set(h,[]);
                equal.get(h).push(x);
                svg.push(`<rect x="${number(x-width/2,2)}" y="${number(baseline-h,2)}" width="${number(width,2)}" height="${number(h,2)}" fill="${paint}"/>`);
                probe(x,y);
                if (h>=9) probe(x,baseline-h+3);
                count++;
            });
            const byteCount=parts=>new TextEncoder().encode(parts.join(',')).length;
            const flat=stacks.map((items,i)=>items.length ? `bars${i}${i ? '*.25v' : ''}${ink(paint)}=${items.join('+')}` : '').filter(Boolean);
            const grouped=[];
            for (const [h,positions] of equal) {
                const n=positions.length, x0=positions[0], x1=positions[n-1], y=baseline-h/2;
                if (!positions.every((x,i)=>n===1 || Math.abs(x-x0-(x1-x0)*i/(n-1))<.01)) { grouped.length=0; break; }
                grouped.push(`bars${grouped.length}${n>1 ? '*-'+n : ''}${positionSpread([x0,y],[x1,y],n)}${width>h ? '*.25v' : ''}${ink(paint)}=${rect('bar','',h)}`);
            }
            let bars=grouped.length && byteCount(grouped)<byteCount(flat) ? grouped : flat;
            if (compact) {
                const keyed=['k*0=A*.707107u*.125v±.5'+ink(paint)];
                for (const [h,positions] of equal) {
                    const x0=positions[0], x1=positions.at(-1), n=positions.length;
                    const even=positions.every((x,i)=>n===1 || Math.abs(x-x0-(x1-x0)*i/(n-1))<.01);
                    const span=Math.max(width,h), tilt=Math.acos(Math.min(width,h)/span)/(2*Math.PI);
                    for (const run of even ? [positions] : positions.map(x=>[x])) {
                        const y=baseline-h/2, repeats=run.length;
                        const position=positionSpread([run[0],y],[run.at(-1),y],repeats);
                        const turn=tilt ? '*'+number(tilt,4)+(width>h?'o':'w') : '';
                        keyed.push('p'+keyed.length+(repeats>1?'*-'+repeats:'')+position+prop('u',span)+turn+'=A.A*-4*7a');
                    }
                }
                if (byteCount(keyed)<byteCount(bars)) bars=keyed;
            }
            f.push(...bars);
            f.push(compact ? 'a=l*-2*100x±200*-81y*1.6a' : 'axis*.6r*.6g*.6b=line*-2*100x±200*-81y*2a');
            svg.push('<path d="M28 209h200" stroke="#999"/>');
        } else {
            const {lanes,count:bays,missing,backScale}=recipe;
            // A single scaffold and two rim keys are reused across lanes and gaps.
            const path=[[-15,0],[5,0],[15,-1],[8,-17],[14,-18]];
            const wheels=[[-15,0,5],[15,-1,5.6]];
            const frameRgb=channels(paint);
            // A lighter shade preserves the frame hue and gives the tires a visible rim.
            const tire='#'+frameRgb.map(v=>Math.round(v*.45+140).toString(16).padStart(2,'0')).join('');
            const strokeTint=ink(tire,frameRgb.map(v=>Math.max(1,v)));
            f.push((compact?'k':'keys')+'*0='+path.map(([x,y],i)=>'ABCDE'[i]+move(x,y)).concat(
                wheels.map(([x,y,r],i)=>'HL'[i]+move(x,y)+prop('u',r)+'*v±.5'+strokeTint)).join('+'));
            // Five samples of A→H visit A through E and leave H as the wheel key.
            const children=(compact?'A→H':'A.B.C.D.E.E')+'*-5*4a+H.H*-24*3a+L.L*-24*3a';
            svg.push(`<defs><g id="s" fill="none"><path d="M${path.map(p=>p.join(' ')).join(' ')}" stroke="${paint}" `+
                'vector-effect="non-scaling-stroke"/>'+wheels.map(([x,y,r])=>`<circle cx="${x}" cy="${y}" r="${r}" stroke="${tire}" `+
                'vector-effect="non-scaling-stroke"/>').join('')+'</g></defs>');
            const step=bays===1 ? 0 : Math.min(57,192/(bays-1));
            const left=128-(bays-1)*step/2;
            const gap=lanes===1 ? 0 : Math.min(77,142/(lanes-1));
            const skips=new Set(missing.map(pair=>pair.join('/')));
            for (let lane=1;lane<=lanes;lane++) {
                const y=141+((lanes+1)/2-lane)*gap;
                const scale=Math.min(1.23,(step || 60)/46)*(lanes===1 ? 1 : 1-(lane-1)/(lanes-1)*(1-backScale));
                let start=-1;
                for (let bay=1;bay<=bays+1;bay++) {
                    const missingHere=skips.has(`${lane}/${bay}`), x=left+(bay-1)*step;
                    if (bay<=bays && !missingHere) {
                        if (start<0) start=bay;
                        svg.push(`<use href="#s" transform="translate(${number(x,2)} ${number(y,2)}) scale(${number(scale)})"/>`);
                        probe(x+12*scale,y-6*scale);
                        probe(x-15*scale,y-5*scale);
                        count++;
                        continue;
                    }
                    if (missingHere) probe(x,y,false);
                    if (start>=0) {
                        const run=bay-start;
                        const a=[left+(start-1)*step,y], b=[x-step,y];
                        const base=frameRgb.map(v=>Math.max(1,v));
                        const tint=base.map((v,i)=>prop('rgb'[i],v/255,0,1)).join('');
                        const name=compact ? `p${lane}${start}` : `lane${lane}_${start}`;
                        f.push(`${name}${run>1 ? '*-'+run : ''}${positionSpread(a,b,run)}${prop('u',scale,0,1)}${tint}=${children}`);
                        start=-1;
                    }
                }
            }
        }

        const behavior = motion==='spin' ? `,dT=.04,Vv=time/${number(recipe.seconds*1000)}∞1` :
            motion==='touch' ? ',dT=0,Vv=Mx/2' : ',dT=0,Vv=0';
        const g=(compact && kind==='chart' ? camera.replace('Bb=0','Bb=1') : camera)+behavior;
        const form=f.join(',');
        const document=`D_Prompt;SW:256;SH:256;VS:2.0;LS:1;VB:0;Vr:0;Vg:0;Vb:0;Va:1;Bb:0;G:${g};F:${form};\n`;
        return {recipe,f:form,g,document,svg:`<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">${svg.join('')}</svg>`,
            probes,count,fBytes:new TextEncoder().encode(form).length};
    }

    function verify(scene, pixels) {
        const stride = pixels.length/(size*size);
        check(stride===3 || stride===4,'Expected RGB or RGBA pixels at 256 × 256.');
        let matched=0;
        for (const {x,y,visible} of scene.probes) {
            let found=false;
            for (let dy=-2;dy<=2;dy++) for (let dx=-2;dx<=2;dx++) {
                const px=Math.round(x)+dx, py=Math.round(y)+dy;
                if (px<0 || py<0 || px>=size || py>=size) continue;
                const index=(py*size+px)*stride;
                if (Math.max(pixels[index],pixels[index+1],pixels[index+2])>27) found=true;
            }
            if (found===visible) matched++;
        }
        return {matched,total:scene.probes.length};
    }

    function routeText(prompt, checkpoint) {
        const model=checkpoint?.text;
        const terms=words(prompt);
        if (!model || !terms.some(term=>model.vocabulary.includes(term))) return null;
        let best=null, score=-Infinity;
        for (const [label,entry] of Object.entries(model.classes)) {
            const value=entry.prior+terms.reduce((sum,term)=>sum+(Object.hasOwn(entry.words,term) ? entry.words[term] : 0),0);
            if (value>score) { score=value; best=label; }
        }
        return best;
    }

    function imageFeatures(pixels, width, height, stride=4) {
        const bins=Array(64).fill(0);
        const columns=Array(width).fill(0);
        const sums=[0,0,0], squares=[0,0,0];
        let total=0;
        let hRun=0, vRun=0, x0=width, x1=-1, y0=height, y1=-1;
        for (let y=0;y<height;y++) {
            let run=0;
            for (let x=0;x<width;x++) {
                const i=(y*width+x)*stride;
                const rgb=[pixels[i],pixels[i+1],pixels[i+2]];
                if ((stride===4 && pixels[i+3]<96) || Math.max(...rgb)<27) {
                    columns[x]=run=0;
                    continue;
                }
                hRun=Math.max(hRun,++run);
                vRun=Math.max(vRun,++columns[x]);
                x0=Math.min(x0,x); x1=Math.max(x1,x); y0=Math.min(y0,y); y1=y;
                bins[Math.floor(y*8/height)*8+Math.floor(x*8/width)]++;
                total++;
                const intensity=rgb[0]+rgb[1]+rgb[2];
                for (let channel=0;channel<3;channel++) {
                    const value=rgb[channel]/intensity;
                    sums[channel]+=value;
                    squares[channel]+=value*value;
                }
            }
        }
        const normalized=bins.map(n=>.5*n/Math.max(1,total));
        if (!total) return normalized.concat(0,0,0,0);
        const variance=squares.reduce((sum,s,i)=>sum+Math.max(0,s/total-(sums[i]/total)**2),0);
        return normalized.concat(hRun/width, .5*vRun/height, .4*total/((x1-x0+1)*(y1-y0+1)), 4*Math.sqrt(variance));
    }

    function routeImage(features, checkpoint) {
        let kind=null, score=Infinity;
        if (!checkpoint?.image || !features.some(Boolean)) return null;
        for (const [label,mean] of Object.entries(checkpoint.image)) {
            const error=mean.reduce((sum,entry,i)=>sum+(entry-features[i])**2,0);
            if (error<score) { score=error; kind=label; }
        }
        return kind;
    }

    return {examples,normalizeRecipe,parse,compose,verify,routeText,imageFeatures,routeImage};
})();

if (typeof module !== 'undefined') module.exports = VDText;
