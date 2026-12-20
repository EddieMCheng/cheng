/* Native F structure for local inference. No G evaluation or document loading.
   Keep the signed sampling and rotation order in sync with DE2B in V.html. */
const VDForm = (()=>{
    const fields='slipxyzrgbuovwdta', axes=['x','y','z'], tau=2*Math.PI;
    const number=x=>{
        if(!Number.isFinite(x)) throw Error('Invalid VD coordinate.');
        return String(Math.abs(x)<1e-12?0:Number(x.toPrecision(7))).replace(/^(-?)0\./,'$1.').replace('e+','e');
    };
    function parse(F,state){
        if(!F || F.length>200000)throw Error('Provide a loaded F drawing.');
        const nodes=[], groups=[], byName=new Map(), reserved=new Set(fields);
        const text=F.replace(/\s/g,'').replace(/--?>/g,'→');
        for(const row of text.split(',').filter(Boolean)){
            let parent;
            for(const [index,definition] of row.replace('=','+').split('+').entries()){
                const i=nodes.length, child=index>0;
                const n={index:i,raw:definition,name:'',spread:{d:child?.5:0},parent,children:[],
                    l:1,p:1,x:0,y:0,z:0,r:1,g:1,b:1,u:child?0:1,v:0,w:0,o:0,d:child?.5:0,t:0,a:child?1:0};
                const set=new Set();
                for(const field of definition.split('*')){
                    const [value,span]=field.split('±');
                    if(!isNaN(Number(value))){n.l*=Number(value);continue;}
                    const m=/^(-?(?:\d+(?:\.\d*)?|\.\d+)(?:e-?\d+)?)?([pxyzrgbuovwdta])$/i.exec(value);
                    if(!m || !fields.includes(m[2])){
                        n.name+=(n.name?'.':'')+value;
                        continue;
                    }
                    const key=m[2];
                    n[key]=(set.has(key)?n[key]:1)*Number(m[1]??1);
                    if(span!==undefined)n.spread[key]=Number(span);
                    set.add(key);
                }
                // Prefer the interpreter's authored values, including custom CD/CP defaults.
                if(state?.values[i]){
                    for(let j=1;j<fields.length;j++){
                        if(j===2)continue;
                        n[fields[j]]=Number(state.values[i][j]);
                        n.spread[fields[j]]=Number(state.spreads[i][j]||0);
                    }
                    n.name=state.values[i][0];
                }
                const base=String(n.name).split(/[.→]/)[0];
                let key=base,k=0;
                while(reserved.has(key))key=base.split(/_\d+$/)[0]+'_'+k++;
                n.id=state?.ids?.[i]??key;
                reserved.add(n.id);
                byName.set(n.id,n);
                nodes.push(n);
                if(child)parent.children.push(n);
                else {parent=n;groups.push(n);}
            }
        }
        for(const n of nodes){
            if(!n.parent || !/[.→]/.test(n.name))continue;
            const paths=n.name.split('.');
            if(paths.length>1 && paths.every(path=>/^[^→]+→[^→]+$/.test(path))){
                const tracks=paths.map(path=>path.split('→').map(name=>byName.get(name)?.index));
                if(tracks.every(([a,b])=>a!=null && b!=null))n.tracks=tracks;
            }else if(n.name.includes('→')){
                const [a,b]=n.name.split('→').map(x=>byName.get(x)?.index);
                if(a!=null && b!=null && a!==b)n.keys=nodes.slice(Math.min(a,b),Math.max(a,b)+1);
                if(a>b && n.keys)n.keys.reverse();
            }else n.keys=n.name.split('.').map(x=>byName.get(x));
            if(n.keys?.some(v=>!v))n.keys=null;
        }
        return {nodes,groups,byName};
    }
    function repeat(l,fn,limit,parent=false){
        const len=l>0&&l<1?1/l:Math.abs(l);
        if(!Number.isFinite(len)||len>limit)throw Error('Too many repeats to inspect.');
        for(let i=0;i<len;i++)fn(l<0||l<1?(i+(parent?1:0))/len:.5);
    }
    const value=(n,key,t)=>n[key]+(n.spread[key]||0)*(2*t-1);
    function trackReader(nodes,[first,last],d,t){
        const length=Math.abs(last-first),direction=Math.sign(last-first);
        if(!length)return k=>value(nodes[first],k,t);
        const i=Math.max(0,Math.min(length-1,Math.floor(d*length)));
        const j=first+direction*i,mix=d*length-i;
        return k=>(1-mix)*value(nodes[j],k,t)+mix*value(nodes[j+direction],k,t);
    }
    function sample(form){
        let budget=180000;
        for(const p of form.groups){
            p.points=[];
            for(const c of p.children)c.points=[];
            repeat(p.l,s=>{
                const v=value(p,'v',s)*tau,o=-value(p,'o',s)*tau,w=value(p,'w',s)*tau;
                const cv=Math.cos(v),sv=Math.sin(v),co=Math.cos(o),so=Math.sin(o),cw=Math.cos(w),sw=Math.sin(w);
                const u=value(p,'u',s);
                for(const c of p.children){
                    if(--budget<0)throw Error('Drawing is too large to inspect.');
                    if(!(p.a+c.a)||!p.p||!c.p)continue;
                    repeat(c.l,t=>{
                        if(--budget<0)throw Error('Drawing is too large to inspect.');
                        const progress=value(c,'d',t)+value(p,'d',s);
                        let flatten=value(p,'t',s)+value(c,'t',t),get;
                        if(c.tracks){
                            const across=Math.max(0,Math.min(1,flatten))*(c.tracks.length-1);
                            const i=Math.min(c.tracks.length-2,Math.floor(across)),mix=across-i;
                            const a=trackReader(form.nodes,c.tracks[i],progress,t);
                            const b=trackReader(form.nodes,c.tracks[i+1],progress,t);
                            get=k=>(1-mix)*a(k)+mix*b(k);
                            flatten=get('t');
                        }else if(c.keys){
                            const a=c.keys,d=progress*(a.length-1);
                            const i=Math.max(0,Math.min(a.length-2,Math.floor(d)));
                            get=k=>(1-d+i)*value(a[i],k,t)+(d-i)*value(a[i+1],k,t);
                            flatten+=get('t');
                        }else get=k=>value(c,k,t);
                        const r=get('u'),lat=get('o')*tau,az=get('v')*tau,yaw=get('w')*tau;
                        const x0=r*Math.cos(lat)*Math.sin(az),z0=-r*Math.sin(lat);
                        const x=x0*Math.cos(yaw)-z0*Math.sin(yaw)+get('x');
                        const y=r*Math.cos(lat)*Math.cos(az)*(1-flatten)+get('y');
                        const z=z0*Math.cos(yaw)+x0*Math.sin(yaw)+get('z');
                        const x2=x*cv+(y*co-z*so)*sv,z2=z*co+y*so;
                        const pt=[(x2*cw-z2*sw)*u+value(p,'x',s),((y*co-z*so)*cv-x*sv)*u+value(p,'y',s),
                            (z2*cw+x2*sw)*u+value(p,'z',s)];
                        p.points.push(pt);c.points.push(pt);
                    },budget);
                }
            },budget,true);
        }
        return form.groups.flatMap(p=>p.points);
    }

    // The exported motion heads use a small arithmetic vocabulary. Evaluate only
    // this grammar at phase zero to capture attachments in a still F.
    function still(form,g){
        const env=new Map([['time',0]]);
        function math(s){
            let i=0;
            const eat=x=>s.startsWith(x,i)&&(i+=x.length);
            function atom(){
                if(eat('-'))return -atom();
                if(eat('(')){const x=sum();if(!eat(')'))throw Error('Expected )');return x;}
                if(eat('≝sin'))return Math.sin(atom());
                if(eat('≝cos'))return Math.cos(atom());
                const token=/^(?:[\d.]+(?:e-?\d+)?|\w+)/.exec(s.slice(i))?.[0];
                if(!token)throw Error('Unsupported motion term.');
                i+=token.length;
                return env.get(token)??Number(token);
            }
            function product(){
                let v=atom();
                while(true){
                    if(eat('*'))v*=atom();
                    else if(eat('/'))v/=atom();
                    else if(eat('∞'))v%=atom();
                    else return v;
                }
            }
            function sum(){
                let v=product();
                while(true){
                    if(eat('+'))v+=product();
                    else if(eat('-'))v-=product();
                    else return v;
                }
            }
            const result=sum();
            if(i!==s.length||!Number.isFinite(result))throw Error('Cannot determine initial pose.');
            return result;
        }
        for(const rule of g.split(',')){
            const [key,expr]=rule.split('=');
            if(!expr || /^(V\w*|dT|go|Bb)$/.test(key))continue;
            const [id,prop]=key.split('.');
            if(!prop)env.set(key,math(expr));
            else{
                const p=form.byName.get(id);
                if(!p||p.parent||!/^([xyzuvowdtrgb])$/.test(prop))throw Error('Missing motion part '+id);
                p[prop]=math(expr);
            }
        }
    }

    // Rebuild only parent transforms. Child samples, references and spreads
    // stay in their own coordinate systems.
    function serialize(form,scale,shift,names){
        return form.groups.map(p=>{
            let out=(names?.[p.name]??p.name)+(p.l===1?'':'*'+number(p.l));
            for(const key of 'pxyzrgbuovwdta'){
                const scaled='xyzu'.includes(key), delta=shift[axes.indexOf(key)]??0;
                const v=scaled?p[key]*scale+delta:p[key], span=(p.spread[key]||0)*(scaled?scale:1);
                if(!span&&number(v)===('prgbu'.includes(key)?'1':'0'))continue;
                out+='*'+(v===1?'':number(v))+key+(span?'±'+number(span):'');
            }
            return out+(p.children.length?'='+p.children.map(c=>c.raw).join('+'):'');
        }).join(',');
    }
    // A front-facing camera flattens a wire drawing. Bake an oblique pose
    // into the parent transforms only when the viewer has no rotation. A
    // repeated angular sweep needs one composed rotation per instance.
    function orientWire(form,yaw=.08,pitch=.048,cameraOrder=false){
        const c=Math.cos(yaw*tau),s=Math.sin(yaw*tau);
        const ct=Math.cos(pitch*tau),st=Math.sin(pitch*tau);
        function tilt([x,y,z]){
            // Match the yaw followed by pitch of an upright hinge camera.
            if(cameraOrder){
                const b=z*c-x*s;
                return [x*c+z*s,y*ct-b*st,b*ct+y*st];
            }
            const a=z*ct+y*st;
            return [x*c+a*s,y*ct-z*st,a*c-x*s];
        }
        const posed=[];
        for(const p of form.groups){
            const swept=p.spread.w||p.spread.v||p.spread.o;
            const count=swept?Math.abs(p.l):1;
            if(count>128)throw Error('Too many wireframe rotations.');
            for(let i=1;i<=count;i++){
                const q={...p,spread:{...p.spread}};
                // Baking a sweep turns each copy into a single parent.
                // Sample its other spreads at the same phase before posing it.
                if(swept){
                    for(const key of 'pxyzrgbudta'){
                        q[key]=value(p,key,i/count);
                        q.spread[key]=0;
                    }
                }
                const [x,y,z]=tilt(axes.map(k=>q[k]));
                [q.spread.x,q.spread.y,q.spread.z]=tilt(axes.map(k=>q.spread[k]||0));
                Object.assign(q,{x,y,z});
                if(!cameraOrder&&!swept&&!p.w&&!p.v&&!p.o){q.w=-yaw;q.o=-pitch;}
                else{
                    // Compose the original orientation with the view. Fixed
                    // rotations can also have multiple translated copies.
                    const a=value(p,'w',i/count)*tau,b=value(p,'v',i/count)*tau,h=value(p,'o',i/count)*tau;
                    const ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);
                    const [xx,yx,zx]=tilt([ca*cb,-sb,sa*cb]);
                    const oy=Math.cos(h),oz=Math.sin(h);
                    const yy=tilt([ca*sb*oy+sa*oz,cb*oy,sa*sb*oy-ca*oz])[1];
                    const yz=tilt([ca*sb*oz-sa*oy,cb*oz,sa*sb*oz+ca*oy])[1];
                    if(swept)q.l=1;
                    q.v=Math.asin(Math.max(-1,Math.min(1,-yx)))/tau;
                    q.w=Math.atan2(zx,xx)/tau;q.o=Math.atan2(yz,yy)/tau;
                    q.spread.w=q.spread.v=q.spread.o=0;
                }
                posed.push(q);
            }
        }
        return parse(serialize({groups:posed},1,[]));
    }
    function fit(scene,view){
        let form=parse(scene.F);
        if(scene.wire&&!Number(view.Vw)&&!Number(view.Vo)&&!Number(view.Vv))
            form=scene.hinged?orientWire(form,.068,.433,true):orientWire(form);
        still(form,scene.G);
        const points=sample(form);
        if(!points.length)throw Error('No visible geometry.');
        const {Vx,Vy,Vz,Vv,Vw,Vo,Vu,Vzu,VP,SW,SH}=view;
        const center=axes.map((_,i)=>{
            let min=Infinity,max=-Infinity;
            for(const q of points){min=Math.min(min,q[i]);max=Math.max(max,q[i]);}
            return (min+max)/2;
        });
        const [cw,sw,cv,sv,co,so]=[Vw,Vv,Vo].flatMap(a=>[Math.cos(a*tau),Math.sin(a*tau)]);
        const rotated=points.map(pt=>{
            const [x,y,z]=pt.map((v,i)=>v-center[i]), a=x*cw+z*sw, b=z*cw-x*sw;
            const v=y*cv+a*sv;
            // DE2B subtracts world y (unscaled) when computing x5.
            return [a*cv-y*sv/Vu,v*co-b*so,b*co+v*so];
        });
        if(!(+VP>0 && +Vzu>0 && +Vu>0 && +SW>0 && +SH>0))throw Error('Cannot fit this camera.');
        const fits=k=>{
            for(const [x,y,z] of rotated){
                const depth=Vzu/Vu/k-z,h=Math.hypot(x,y);
                // Near a projection pole the nominal width can fit while
                // the outer copies collapse into narrow slivers.
                if(depth<=0 || h>1.3*depth || h && Math.atan2(h,depth)*VP*Math.max(Math.abs(x)*SH/SW,Math.abs(y))/h>.85)return false;
            }
            return true;
        };
        let hi=1;
        while(hi<1e12&&fits(hi))hi*=2;
        while(hi>1e-14&&!fits(hi/2))hi/=2;
        if(hi>=1e12||hi<=1e-14)throw Error('Cannot fit this geometry to the current view.');
        let lo=hi/2;
        for(let i=0;i<20;i++){const k=(hi+lo)/2;if(fits(k))lo=k;else hi=k;}
        // Only label independent moving parents. Never rename a morph key.
        const labels={
            helicopter:['MainRotor','TailRotor'],train:['LeftWheel','RightWheel'],orrery:['Planet','Moon'],
            butterfly:['UpperWing','LowerWing'],daisy:['Petals','Center'],fish:['Tail','Fin'],
            jellyfish:['Bell','Tentacles'],fan:['BladeRotor','Buttons'],steamer:['PaddleWheel','Windows'],
            projector:['Reel','Vents']
        };
        const subject=scene.linked?['train','helicopter','orrery'][scene.family]:scene.subject;
        const names=labels[subject]&&!scene.duo?{Q:labels[subject][0],J:labels[subject][1]}:null;
        const offset=Vy*sv/(Vu*cv*cv+sv*sv);
        const origin=[Number(Vx)+cw*cv*offset,Vy-sv*offset,Number(Vz)+sw*cv*offset];
        const full=serialize(form,lo,origin.map((x,i)=>x-lo*center[i]),names);
        if(!scene.wire || !(scene.style==='outline'||scene.model?.startsWith('wireframe · ')))return full;
        // Bound perspective magnification at the closest vertex. The angular
        // projection is no steeper than a pinhole at the same depth.
        let minDepth=Infinity,span=0;
        for(let i=0;i<points.length;i++){
            minDepth=Math.min(minDepth,Vzu/Vu-lo*rotated[i][2]);
            for(let j=0;j<3;j++)span=Math.max(span,2*lo*Math.abs(points[i][j]-center[j]));
        }
        const pixels=span*VP*SH/2*Math.hypot(1,1/Vu)/minDepth;
        if(!Number.isFinite(pixels)||pixels<=0)return full;
        return compactOutline(full,{sample,parse},Math.max(512,pixels),true);
    }
    // Only for generated, static, deterministic F outlines with the standard defaults.
    // The span sets the display scale. Compare the complete result to the original.
    function compactOutline(f,form,pixels=512,transformsOnly=false){
        if(!(pixels>0 && Number.isFinite(pixels)))throw Error('Invalid display size');
        const original=form.sample(form.parse(f));
        if(!original.length)return f;
        const min=[Infinity,Infinity,Infinity],max=min.map(x=>-x),seen=new Map(),joins=[];
        for(const [i,p] of original.entries()){
            for(let j=0;j<3;j++){
                min[j]=Math.min(min[j],p[j]);max[j]=Math.max(max[j],p[j]);
            }
        }
        const span=Math.max(...max.map((x,j)=>x-min[j]));
        if(!Number.isFinite(span)||!span)return f;
        const scale=pixels/span;
        for(const [i,p] of original.entries()){
            const key=p.map(x=>Math.round(x*scale*1000)).join('/');
            if(seen.has(key))joins.push([seen.get(key),i]);
            else seen.set(key,i);
        }
        const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2])*scale;
        function passes(s){
            const points=form.sample(form.parse(s));
            return points.length===original.length &&
                points.every((p,i)=>dist(p,original[i])<.1) &&
                joins.every(([i,j])=>dist(points[i],points[j])<.01);
        }
        // Reduce like fields together. Keep counts, p, a and color exactly as supplied.
        let best=f;
        for(const group of (transformsOnly?['xyzu','ovw']:['xyz','u','ovw','t','d'])){
            const field=new RegExp('\\*(-?\\d*\\.\\d+|-?\\d+)?(['+group+'])(?:±(-?(?:\\d*\\.)?\\d+))?(?=$|[*,+=])','g');
            const tried=new Set();
            for(let places=0;places<=10;places++){
                function shorter(value){
                    if(!value||!value.includes('.'))return value||'';
                    const n=Number(Number(value).toFixed(places));
                    if(!n&&Number(value))return value;
                    const s=String(n).replace(/^(-?)0\./,'$1.');
                    return s.length<value.length&&!s.includes('e')?s:value;
                }
                const round=s=>s.replace(field,(_,num,k,spread)=>
                    '*'+shorter(num)+k+(spread===undefined?'':'±'+shorter(spread)));
                // Fitting changes only the parents. Keep the learned children untouched.
                const candidate=transformsOnly?best.replace(/[^,=]+(?==)/g,round):round(best);
                if(candidate.length>=best.length||tried.has(candidate))continue;
                tried.add(candidate);
                if(passes(candidate)){best=candidate;break;}
            }
        }
        return best;
    }
    return {parse,sample,fit,number,compactOutline};
})();
if(typeof module!=='undefined')module.exports=VDForm;
