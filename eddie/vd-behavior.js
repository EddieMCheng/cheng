/* Select a motion and its owner from the *current* authored F. The learner
   ranks bounded choices. Only the compiler below can emit executable rules. */
const VDBehavior=(()=>{
    const form=typeof module==='undefined'?VDForm:require('./vd-form.js');
    const num=form.number;
    const words=s=>s.toLowerCase().match(/[a-z0-9]+/g)||[];
    const colors={red:[1,0,0],green:[0,1,0],blue:[0,0,1],white:[1,1,1],yellow:[1,1,0],cyan:[0,1,1],
        magenta:[1,0,1],purple:[.7,.3,1],pink:[1,.45,.75],orange:[1,.55,.18],teal:[.3,1,.7]};
    const digits='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split(' ');
    const terms=s=>[...new Set(words(s).flatMap((w,i,a)=>i?[w,a[i-1]+' '+w]:[w]))];
    const stem=w=>w.replace(/xes$/,'x').replace(/s$/,'');
    const keyWords=name=>words(name.replace(/([a-z])([A-Z])/g,'$1 $2')).map(stem);
    const safe=id=>/^[A-Za-z_][A-Za-z_0-9]*$/.test(id)&&!/^G_/.test(id)&&!['this','constructor','prototype','__proto__'].includes(id);
    function describe(F,authored){
        const scene=form.parse(F,authored);
        form.sample(scene);
        const parts=[];
        for(const p of scene.groups){
            if(!p.points.length)continue;
            for(const n of [p,...p.children]){
                if(!n.points.length)continue;
                const mins=[Infinity,Infinity,Infinity],maxs=mins.map(v=>-v);
                for(const q of n.points)for(let k=0;k<3;k++){
                    mins[k]=Math.min(mins[k],q[k]);maxs[k]=Math.max(maxs[k],q[k]);
                }
                n.size=Math.max(...maxs.map((v,k)=>v-mins[k]));
                n.center=mins.map((v,k)=>(v+maxs[k])/2);
                n.names=keyWords(n.id);
                n.labels=p===n?p.children.flatMap(x=>keyWords(x.name)):[];
                n.morph=p===n?p.children.some(c=>c.keys):!!n.keys;
                n.radial=p===n&&p.l<=-3&&Math.abs(p.spread.v||p.spread.w||0)>.1;
                const children=n===p?p.children:[n];
                const palette=children.map(c=>['r','g','b'].map(k=>p[k]*c[k]));
                n.color=new Set(palette.map(rgb=>{
                    const peak=Math.max(...rgb);
                    if(!peak)return 'black';
                    return Object.keys(colors).sort((a,b)=>distance(a)-distance(b))[0];
                    function distance(c){return colors[c].reduce((s,v,j)=>s+(v-rgb[j]/peak)**2,0);}
                }));
                n.round=children.some(c=>Math.abs(c.l)>=8&&c.u&&c.spread.v);
                n.box=children.some(c=>Math.abs(c.l)===4&&c.u&&c.spread.v);
                n.line=children.some(c=>Math.abs(c.l)===2);
                parts.push(n);
            }
        }
        if(!parts.length)throw Error('Load or draw a visible F first.');
        return parts;
    }

    // Features shared by the trainer and the browser. Names, including
    // generated aliases, are evidence rather than a required naming scheme.
    function features(n,request,action){
        const t=words(request).map(stem),has=(...args)=>args.some(x=>t.includes(x));
        const f=[];
        if(!n.parent)f.push('group');
        if(t.includes(n.id.toLowerCase()))f.push('exact');
        if(n.names.some(s=>s.length>1&&t.includes(s)))f.push('name');
        if(n.labels.some(s=>s.length>1&&t.includes(s)))f.push('owns');
        if(t.some(x=>n.color.has(x)))f.push('color');
        if(n.radial&&has('wheel','spoke','propeller','blade','sail','rotor','fan','mill','windmill'))f.push('radial');
        if(n.round&&has('wheel','circle','disc','ball','ring','disk','light','dot','sphere'))f.push('round');
        if(n.box&&has('square','box','rectangle','block'))f.push('box');
        if(n.line&&has('rod','bar','arm','line','hand'))f.push('line');
        if(n.morph&&(['morph','flap'].includes(action)||has('wing','fin','petal')))f.push('keyframes');
        if(n.radial&&action==='rotate')f.push('spin');
        if(n.parent&&['rotate','flap','morph','swing'].includes(action))f.push('pivotChild');
        return f;
    }
    const ids=x=>x.map(n=>n.id).slice(0,5).join(', ');
    function choose(parts,request,action,weights,many=false){
        const text=request.toLowerCase(), tokens=words(request);
        const score=n=>features(n,request,action).reduce((s,k)=>s+(weights[k]||0),0);
        const color=tokens.find(x=>Object.hasOwn(colors,x)||x==='black');
        let pool=parts.filter(n=>!color||n.color.has(color));
        if(!pool.length)throw Error('No matching '+color+' part.');
        const specific=pool.filter(n=>features(n,request,action).some(k=>!['group','spin','pivotChild','color'].includes(k)));
        if(specific.length)pool=specific;
        else if(!color&&!(action==='follow'&&/^\s*(follow|track) (my |the )?(finger|mouse|touch|pointer|cursor)/i.test(text))&&!/\b(it|this|object|everything|shape|whole|all|smaller|bigger|larger|left|right|smallest|largest)\b/.test(text))
            throw Error('Name a visible part. Try '+ids(parts.filter(n=>!n.parent))+'.');
        const exact=pool.filter(n=>{
            if(n.id.length===1)return request.match(/[A-Za-z0-9]+/g)?.includes(n.id);
            if(tokens.includes(n.id.toLowerCase()))return true;
            return n.names.length>1&&(' '+tokens.map(stem).join(' ')+' ').includes(' '+n.names.join(' ')+' ');
        });
        const named=pool.filter(n=>features(n,request,action).some(k=>k==='name'||k==='owns'));
        // A mixed-color group owns the matching child, but changing its
        // brightness or scale would also affect the other colors.
        if(color&&!exact.length&&!named.length&&['pulse','blink'].includes(action)){
            const pure=pool.filter(n=>n.color.size===1);
            if(pure.length)pool=pure;
        }
        if(exact.length)pool=exact;
        else if(named.length&&!(many&&action==='between')){pool=named.filter(n=>!n.parent||!named.includes(n.parent));}
        else{
            // A child name such as Sail normally denotes its rotating group.
            pool=pool.filter(n=>!n.parent||!pool.includes(n.parent));
        }
        const rank=/\b(smaller|smallest|small|little|tiny)\b/.test(text)?n=>-n.size:
            /\b(larger|largest|large|big|bigger|biggest)\b/.test(text)?n=>n.size:
            /\b(left|leftmost)\b/.test(text)?n=>-n.center[0]:
            /\b(right|rightmost)\b/.test(text)?n=>n.center[0]:
            /\b(upper|top|highest)\b/.test(text)?n=>n.center[1]:
            /\b(lower|bottom|lowest)\b/.test(text)?n=>-n.center[1]:null;
        if(rank){
            const limit=Math.max(...pool.map(rank));
            pool=pool.filter(n=>rank(n)>=limit-1e-7);
        }
        pool.sort((a,b)=>score(b)-score(a));
        if(!many){
            if(pool.length>1&&score(pool[0])-score(pool[1])<.6)
                throw Error('Which part? Specify a name, size or color. Candidates include '+ids(pool)+'.');
            pool=pool.slice(0,1);
        }
        if(pool.some(n=>!safe(n.id)))throw Error('Give the target a unique alphanumeric name before animating it.');
        return pool;
    }
    function actionFor(text,head){
        const inputs=terms(text).filter(w=>Object.hasOwn(head.weights,w));
        if(!inputs.some(w=>head.cues.includes(w)&&w!=='wings'))throw Error('Try rotate, blink, pulse, swing, morph, flap, bounce or follow my finger.');
        const z=head.classes.map((_,j)=>inputs.reduce((s,t)=>s+head.weights[t][j],0));
        return head.classes[z.indexOf(Math.max(...z))];
    }
    function compile(description,{F,G='',authored},model){
        const text=description.trim().replace(/_/g,' ');
        if(!text||text.length>800||/[={};<>\x00]/.test(text))throw Error('Describe a motion in plain words.');
        const action=actionFor(text,model.action);
        if(/\b(don't|not|never|stop)\b/i.test(text))throw Error('Remove the motion rule to stop it.');
        const parts=describe(F,authored);
        const groups=parts.filter(n=>!n.parent);
        const raw=Array.isArray(G)?G.join(','):G;
        const assigned=new Set();
        for(const rule of raw.split(',')){
            const target=rule.trim().split('=')[0].trim();
            const range=/^(\w*)→(\w*)\.(\w+)$/.exec(target);
            if(range){
                const lo=parts.find(n=>n.id===range[1])?.index??0;
                const hi=parts.find(n=>n.id===range[2])?.index??Infinity;
                for(const n of parts)if(n.index>=lo&&n.index<=hi)assigned.add(n.id+'.'+range[3]);
            }else assigned.add(target);
        }
        const result=[],targets=new Set();
        function put(key,expr){
            if(assigned.has(key))throw Error(key+' already has a rule in G. Remove that rule to replace it.');
            assigned.add(key);result.push(key+'='+expr);
        }
        const numeric=text.toLowerCase().replace(/\b[a-z]+\b/g,w=>digits.includes(w)?String(digits.indexOf(w)):w);
        const duration=/(\d*\.?\d+)\s*(milliseconds?|ms|seconds?|secs?|s|minutes?|mins?)\b/.exec(numeric);
        const seconds=duration?Number(duration[1])*(/^ms|^milli/.test(duration[2])?.001:/^m/.test(duration[2])?60:1):
            /slow/i.test(text)?10:/fast|quick/i.test(text)?2:action==='blink'?1:4;
        if(seconds<.05||seconds>3600)throw Error('Use a period of .05 to 3600 seconds.');
        const period=num(seconds*1000),phase='(time∞'+period+')/'+period,angle='('+phase+'*6.28318530718)';
        const reverse=/\b(counter[ -]?clockwise|anticlockwise|reverse|backwards?|anti-clockwise)\b/i.test(text);
        const sign=reverse?'-':'+';
        const camera=/\b(camera|entire scene|whole scene|everything|view)\b/i.test(text);
        const alternate=/\b(alternate|alternately|alternating|opposite|in turn)\b/i.test(text);
        const both=alternate||/\b(all|both|wings|lights|wheels|fans|rings|balls|dots|petals)\b/i.test(text);
        const role=phrase=>choose(parts,phrase,action,model.owner);
        if(camera){
            if(action!=='rotate')throw Error('Try rotate the entire scene.');
            const axis=/\b(3d|around|vertical|turntable|yaw|in depth)\b/i.test(text)?'Vw':'Vv';
            put(axis,(reverse?'0-':'')+phase);
        }else if(action==='between'){
            const q=/^(.*?)\bbetween\s+(.+)$/i.exec(text);
            if(!q)throw Error('Describe what moves between which two objects.');
            const n=role(q[1])[0],names=q[2].split(/\s+and\s+/i);
            const ends=names.length===2?names.map(t=>role(t)[0]):choose(parts.filter(p=>p!==n),q[2],action,model.owner,true);
            if(ends.length!==2||new Set([n,...ends]).size!==3||[n,...ends].some(p=>p.parent))throw Error('Use one moving group and two distinct guides.');
            for(const [k,key] of ['x','y','z'].entries()){
                const a=ends[0].center[k],b=ends[1].center[k];
                if(Math.abs(b-a)>1e-7)put(n.id+'.'+key,num((a+b)/2+n[key]-n.center[k])+'+('+num((a-b)/2)+')*≝cos'+angle);
            }
            targets.add(n.id);
        }else if(action==='link'){
            link(parts,role,put,angle,sign,targets,raw);
        }else{
            const selected=choose(parts,text.split(/\b(?:twice|half|as fast as)\b/i)[0],action,model.owner,both);
            if(alternate&&selected.length===1&&Math.abs(selected[0].l)<2)throw Error('Select at least two lights to alternate.');
            for(const [index,n] of selected.entries()){
                targets.add(n.id);
                const set=(key,v)=>put(n.id+'.'+key,v);
                const wave='≝sin'+angle;
                switch(action){
                case 'rotate': {
                    const axis=/\b(depth|y axis|vertical axis)\b/i.test(text)||n.spread.w&&!n.spread.v?'w':'v';
                    let delta=phase;
                    if(/\b(twice|half|double)\b/i.test(text)){
                        const sources=groups.filter(p=>p!==n&&assigned.has(p.id+'.'+axis)&&safe(p.id));
                        if(sources.length!==1)throw Error('Give one other rotating parent in G as a speed reference.');
                        const a=sources[0];
                        delta=(/half/i.test(text)?'.5':'2')+'*(D('+a.id+'.'+axis+')-('+num(a[axis])+'))';
                    }
                    set(axis,num(n[axis])+sign+delta);
                    break;
                }
                case 'blink':{
                    const factor='(.5'+(alternate&&index%2?'-':'+')+'.5*≝cos'+angle+')';
                    for(const k of 'rgb'){
                        if(alternate&&selected.length===1){
                            set(k,num(n[k])+'{'+num(n[k])+'*(.5*≝cos('+phase+'*6.28318530718+i*3.14159265359)-.5)}');
                        }else set(k,num(n[k])+'*'+factor);
                    }
                    break;
                }
                case 'pulse': set('u',num(n.u)+'*(1+.2*'+wave+')');break;
                case 'swing': set('v',num(n.v)+sign+'.125*'+wave);break;
                case 'morph':
                case 'flap':
                    if(n.morph)set('d','.5-.5*≝cos'+angle);
                    else if(action==='flap')set('o',num(n.o)+(n.center[0]<0?'-':'+')+'.18*'+wave);
                    else throw Error('Use a drawing with morph endpoints in F.');
                    break;
                case 'bounce':{
                    const key=/\b(horizontal|sideways|left and right)\b/i.test(text)?'x':'y';
                    set(key,num(n[key])+'+'+num((n.size||1)*.35)+'*'+wave);break;
                }
                case 'follow':
                    if(n.parent)throw Error('Choose a parent group to follow the pointer.');
                    // VD maps Mx,My to normalized canvas coordinates. Invert the
                    // native angular projection on the camera-facing plane.
                    follow(set);
                    break;
                default:throw Error('Unsupported motion.');
                }
            }
        }
        if(!result.length)throw Error('No moving parts found.');
        if(!assigned.has('go')&&(!assigned.has('dT')||/\bdT\s*=\s*0(?:,|$)/.test(raw)))result.unshift('go=1');
        const g=result.join(',');
        return {G:g,g,action,targets:[...targets],period:seconds*1000,model:'behavior'};
    }

    function follow(set){
        // Invert the native projection on the camera-facing plane. Keep all
        // terms live when the camera rotates, zooms or changes its origin.
        const sin=k=>'≝sin('+k+'*6.28318530718)',cos=k=>'≝cos('+k+'*6.28318530718)';
        const r='≝sqrt(Mx*Mx+My*My+1e-16)';
        const k='(Vzu*≝tan('+r+'/VP)/('+r+'*Vu))';
        const s=sin('Vv'),c=cos('Vv'),den='(Vu*'+c+'*'+c+'+'+s+'*'+s+')';
        const y='(My*'+cos('Vo')+')',z='(My*'+sin('Vo')+'*'+k+')';
        const a='(('+k+'*(Vu*Mx*'+c+'+'+y+'*'+s+')+Vy*'+s+'*'+c+')/'+den+')';
        set('x','Vx+'+a+'*'+cos('Vw')+'+'+z+'*'+sin('Vw'));
        set('y','Vy+('+k+'*Vu*('+y+'*'+c+'-Mx*'+s+')-Vy*'+s+'*'+s+')/'+den);
        set('z','Vz+'+a+'*'+sin('Vw')+'-'+z+'*'+cos('Vw'));
    }

    function link(parts,role,put,angle,sign,targets,raw){
        const rod=role('rod')[0];
        const wheels=parts.filter(n=>!n.parent&&n!==rod&&n.radial);
        if(wheels.length!==2||rod.parent||!rod.line||wheels.some(n=>!safe(n.id)||!n.spread.v))
            throw Error('Use a named connecting rod and two spoke groups on parallel axles.');
        const [left,right]=wheels.sort((a,b)=>a.x-b.x);
        const dx=right.x-left.x,dy=right.y-left.y;
        const bar=rod.children.find(c=>Math.abs(c.l)===2);
        if(!bar||!dx||Math.abs(dy)>.0001||Math.abs(bar.size-dx)>dx*.015)
            throw Error('The horizontal rod span must match the axle spacing.');
        const radius=Math.min(left.size,right.size)/5;
        const active=wheels.filter(n=>new RegExp('(?:^|,)\\s*'+n.id+'\\.v=').test(raw));
        if(active.length>1)throw Error('Keep one driving wheel and remove the other rotation rule.');
        const driver=active[0]||left;
        if(!active.length)put(driver.id+'.v','.5'+sign+angle+'/6.28318530718');
        const v='D('+driver.id+'.v)';
        put((driver===left?right:left).id+'.v',v);
        const theta='(('+v+'-.5)*6.28318530718)';
        put(rod.id+'.x',num((left.x+right.x)/2+rod.x-bar.center[0])+'+'+num(radius)+'*≝sin'+theta);
        put(rod.id+'.y',num(left.y+rod.y-bar.center[1])+'+'+num(radius)+'*≝cos'+theta);
        for(const n of [rod,...wheels])targets.add(n.id);
    }
    return {compile,terms,describe,features,actionFor};
})();
if(typeof module!=='undefined')module.exports=VDBehavior;
