/* Local VD inference. A prediction contains native values, never editor state. */
const VDModel=(()=>{
    const readers=new Map(),pending=new Map();
    const base=window.VDRenderer?null:new URL('.',document.currentScript.src||document.baseURI);
    async function workerMain(factory){
        let ready;
        onmessage=async({data:{id,bytes,text}})=>{
            try{
                if(bytes){
                    const zip=Uint8Array.from(atob(bytes),c=>c.charCodeAt(0));
                    const stream=new Blob([zip]).stream().pipeThrough(new DecompressionStream('gzip'));
                    ready=new Response(stream).json().then(factory);
                    return;
                }
                postMessage({id,result:(await ready)(text)});
            }catch(e){postMessage({id,error:e.message});}
        };
    }
    function install(name,factory,bytes){
        // Only static, packaged reader functions are code. Requests and weights
        // travel as data, and no document, camera or device access is required.
        readers.set(name,()=>{
            const url=URL.createObjectURL(new Blob(['(',workerMain.toString(),')(',factory.toString(),');'],{type:'text/javascript'}));
            const worker=new Worker(url);
            URL.revokeObjectURL(url);
            let serial=0;
            const waits=new Map();
            worker.onmessage=({data:{id,result,error}})=>{
                const job=waits.get(id);
                waits.delete(id);
                if(job)error?job.reject(Error(error)):job.resolve(result);
            };
            worker.onerror=()=>{
                for(const job of waits.values())job.reject(Error('Unable to start the local reader.'));
                waits.clear();worker.terminate();pending.delete(name);
            };
            worker.postMessage({bytes});
            return text=>new Promise((resolve,reject)=>{
                const id=++serial;
                waits.set(id,{resolve,reject});
                worker.postMessage({id,text});
            });
        });
    }
    async function load(name){
        if(!readers.has(name)&&!base)throw Error('Missing model in offline package.');
        if(!readers.has(name))await new Promise((resolve,reject)=>{
            const script=document.createElement('script');
            script.src=new URL('models/'+name+'.js',base);
            script.onload=resolve;
            script.onerror=()=>reject(Error('Missing local '+name+' model. Check the models directory.'));
            document.head.append(script);
        });
        return readers.get(name)();
    }
    async function predict(name,text){
        if(!pending.has(name))pending.set(name,load(name).catch(e=>{pending.delete(name);throw e;}));
        return (await pending.get(name))(text);
    }
    const examples=[
        ...VDText.examples,
        'A windmill with seven sails',
        'For my pocket compass, put four divisions on the dial. Close it with a hinged lid and leave off the cord ring.',
        'Draw a teal helicopter with 6 main blades. Turn the main rotor counterclockwise. Use three tail rotor turns and a high hover. Loop every 4 seconds.',
        'Draw a blue butterfly with 8 body spots. Start closed and use gentle motion. Move the upper wings twice as fast as the lower wings. Loop every 6 seconds.',
        'Draw an orange locomotive with 10 spokes. Turn the wheels clockwise. Use three puffs of steam and high steam. Loop every 4 seconds.',
        'Draw a film projector with 6 reel spokes and 4 cooling vents. Turn the reel clockwise and pulse the vents. Loop every 4 seconds.',
        'Two wheels with a connecting rod',
        'Five pine trees',
        '3D wireframe of a bicycle with a rear rack and pedals',
        'A wireframe house with a chimney and windows',
        'A 3D teapot with a handle and lid',
        'A wireframe chair with armrests and back slats'
    ];
    const camera='VP=512,Vu=1e33/65536,Vzu=1e33,Bb=0,Vx=0,Vy=0,Vz=0,Vw=0,Vo=0,Vv=0,VF=0';
    function result(scene,model){
        const {f,g}=scene;
        if(!f)throw Error('Describe the count, parts and position. Try an example first.');
        const D=scene.document||'D_Model;SW:256;SH:256;VS:2.0;LS:1;VB:0;Vr:0;Vg:0;Vb:0;Va:1;G:'+g+';F:'+f+';';
        return {...scene,model,F:f,G:g,D,document:D,fBytes:new TextEncoder().encode(f).length};
    }
    function amount(text,pattern,fallback){
        const digits='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split(' ');
        const clean=text.toLowerCase().replace(/\b[a-z]+\b/g,x=>digits.includes(x)?String(digits.indexOf(x)):x);
        const n=Number(clean.match(pattern)?.[1]??fallback);
        if(n<1||n>64)throw Error('Use a count from 1 to 64.');
        return n;
    }
    // Explicit native constructions from the authoring skill. Keep their
    // provenance separate from learned workshop and motion predictions.
    function construction(t){
        let f,g=camera+',dT=0';
        const s=amount(t,/(\d+)\s*(?:seconds?|s)\b/,6)*1000;
        const spin='go=1,turnT=(time∞'+s+')/'+s;
        if(/\bwindmill\b/i.test(t)){
            const n=amount(t,/(\d+)[ -]*(?:sails?|blades?)\b/,5);
            f='Stand*.43r*.57g*.72b=Tower*-3*-65y*84u*.5v±.5*7a+Window*-4*-60y*2z*11u*.125v±.5*7a*.22r*.25g*.32b,'+
              'Rotor*-'+n+'*19y*4z*.5v±.5=Shaft*-2*83y±83*2a+Sail*-3*9x*59y*26u*.25v±.5*7a*.75g*.21b,Hub*19y*6z=Cap*-20*10u*v±.5*7a';
            g+=','+spin+',Rotor.v=.5'+(/counter|anti|backward/i.test(t)?'-':'+')+'turnT';
        }else if(/\b(pines?|pine trees?)\b/i.test(t)){
            const n=amount(t,/(\d+) (?:different(?:ly)? (?:sized? )?)?pines?\b/,5);
            f='Ground*.28r*.5g*.45b=Line*-2*110x±220*-44y*2a,Pines*-'+n+(n===1?'':'*'+VDForm.number(-100/n)+'x±100')+
                '*-44y*.85u±.25=Trunk*-2*36y±36*2a*.66g*.32b+Lower*-3*39y*25u*.5v±.5*7a*.12r*.69g*.48b+Upper*-3*62y*2z*20u*.5v±.5*7a*.37r*.92g*.66b';
        }else if(/\bwheels?\b/i.test(t)&&/\b(rod|crank|coupled)\b/i.test(t)){
            const n=amount(t,/(\d+)[ -]*spokes?\b/,8);
            f='Rims*-2*-46x±92*.26r*.65g=Ring*-48*37u*v±.5*3a+Tire*-48*40u*v±.5*3a,'+
                'Left*-'+n+'*-46x*.5v±.5=West*-2*37y±37*2a,Right*-'+n+'*46x*.5v±.5=East*-2*37y±37*2a,'+
                'Rod*5z*.64g*.18b=Bar*-2*46x±92*2a+PinL*-12*-46x*6u*v±.5*7a+PinR*-12*46x*6u*v±.5*7a';
            g+=','+spin+',thetaT=turnT*6.28318530718,Left.v=.5+turnT,Right.v=.5+turnT,Rod.x=16*≝sin(thetaT),Rod.y=16*≝cos(thetaT)';
        }else if(/\b(?:flywheel|wheel)\b/i.test(t)&&/\bspokes?\b/i.test(t)&&!/\b(steamer|projector|train|locomotive|steam engine|scooter)\b/i.test(t)){
            const n=amount(t,/(\d+)[ -]*spokes?\b/,7);
            f='Wheel*-'+n+'*.5v±.5=Spoke*-2*96y±96*2a+Tip*-12*96y*6u*v±.5*7a*0g*0b,Rim=Edge*-60*96u*v±.5*3a';
            g+=','+spin+',Wheel.v=.5'+(/counter|anti|backward/i.test(t)?'-':'+')+'turnT';
        }
        return f?result({f,g},'native recipe'):null;
    }
    // A single colour before a wire object tints the complete drawing.
    // Keep detail and motion descriptions with their own readers.
    const wireColors={
        red:'*0g*0b',green:'*0r*0b',blue:'*0r*0g',yellow:'*0b',cyan:'*0r',
        magenta:'*0g',orange:'*.5g*0b',purple:'*.6r*.2g',pink:'*.5g*.8b',
        teal:'*0r*.8g*.7b',gold:'*.8g*0b',lime:'*.5r*0b',white:'',
        gray:'*.6r*.6g*.6b',grey:'*.6r*.6g*.6b'
    };
    // A lime wedge is a fitting, even at the beginning of a request.
    const tintAt=(words,i)=>Object.hasOwn(wireColors,words[i])&&
        !(words[i]==='lime'&&words[i+1]==='wedge');
    function tintWire(text,f){
        const words=text.toLowerCase().match(/[a-z0-9]+/g)||[];
        const colors=words.filter((w,i)=>tintAt(words,i));
        if(colors.length!==1)return f;
        const i=words.indexOf(colors[0]);
        if(i===words.length-1||words.slice(0,i).some(w=>!['a','an','the','draw','show','me','make','3d','outline','wireframe','of','please'].includes(w)))return f;
        return f.replace(/=/g,wireColors[colors[0]]+'=');
    }
    // Pure geometric postprocessing, no model parameters and no shape-specific tables.
    // Use the inferred F to find the signed radius, turn and axial endpoints of each hoop.
    function connectRings(f,form,pairOnly=false){
     const shape=form.parse(f);
     form.sample(shape);
     const parent=shape.groups[1],points=parent.points;
     if(points.length!==108||parent.l!==-9)throw Error('Expected nine 12-point rings');
     const fixed=n=>Math.abs(n)<1e-8?'0':String(+n.toFixed(6)).replace(/^(-?)0\./,'$1.');
     const rails=[],paths=[],side=Math.sign(-parent.x);
     for(const [j,label] of [[3,'J'],[9,'Z'],[0,'T'],[6,'N']]){
       if(pairOnly&&j%6===0)continue;
       let prev=0;
       for(let i=0;i<9;i++){
         const [x,y,z]=points[i*12+j],a=x-parent.x,b=parent.y-y;
         const radius=side*Math.hypot(a,b);
         let angle=Math.atan2(side*b,side*a)/(2*Math.PI);
         angle+=Math.round(prev-angle);prev=angle;
         rails.push(label+String.fromCharCode(65+i)+'*'+fixed(radius)+'u'+(fixed(angle)!=='0'?'*'+fixed(angle)+'v':'')+
           (Math.abs(z)>1e-8?'*'+fixed(z)+'z':''));
       }
       paths.push(label+'A→'+label+'I*-9*.5625d±.5625');
     }
     const [keys,rings,...detail]=f.split(',');
     const frame='P*'+fixed(parent.x)+'x*'+fixed(parent.y)+'y*.25v*3a='+paths.join('+');
     return [keys+'+'+rails.join('+'),rings,frame,...detail].join(',');
    }
    // Transform the predicted level stations, borrowing only orientations
    // observed on qualifying centered objects from the other two families.
    function rollBody(source,angles){
        const parsed=VDForm.parse(source);
        const keys=parsed.groups[0].children;
        const section=parsed.groups.find(g=>g.name==='Frame');
        if(!section||keys.length!==14||angles.length!==7)return null;
        const mirror=keys.slice(0,7).every(p=>!p.y);
        const num=n=>String(+n.toFixed(7)).replace(/^(-?)0\./,'$1.');
        const field=(n,key)=>+num(n)?'*'+num(n)+key:'';
        const stations=[],knots=[],paths=[];
        for(const [j,t]of angles.entries()){
            const {x,y,u:height}=keys[j],width=keys[7+j].u;
            const label=String.fromCharCode(65+j);
            stations.push('Band'+label+field(x,'x')+field(y,'y')+'*.25w'+field(t,'v')+'=Rim*'+section.children[j].l+'*'+num(width)+'u'+field(1-height/width,'t')+'*v±.5*3a');
        }
        for(const [i,label]of [...(mirror?'CP':'CPKS')].entries()){
            for(const [j,t]of angles.entries()){
                const {x,y,u:height}=keys[j],width=keys[7+j].u;
                const u=width*Math.sin(i*Math.PI/2),v=height*Math.cos(i*Math.PI/2);
                const angle=t*2*Math.PI,s=Math.sin(angle),c=Math.cos(angle);
                knots.push(label+String.fromCharCode(65+j)+field(x,'x')+field(y+c*v-s*u,'y')+field(c*u+s*v,'z'));
            }
            paths.push(label+'A→'+label+'G*-7*.5833333d±.5833333');
        }
        const rest=source.split(',').slice(parsed.groups.indexOf(section)+1);
        return ['Spine*0='+knots.join('+'),'Rails'+(mirror?'*-2*0o±.5':'')+'*3a='+paths.join('+'),...stations,...rest].join(',');
    }
    async function wire(t,explicit,pack='wire',request=t,part){
        try{part??=await predict(pack,request);}
        catch(error){if(explicit)throw error;return null;}
        if(!explicit&&!part.named)return null;
        const pose=part.hinged?'Vw=.068,Vo=.433':'Vw=.08,Vo=.048';
        const g=camera.replace('/65536','/16384').replace('Vw=0,Vo=0',pose)+',dT=0';
        if(part.flight&&part.angles)part.f=rollBody(part.f,part.angles);
        if(part.rails)part.f=connectRings(part.f,VDForm);
        if(pack==='everyday')part.f=VDForm.compactOutline(part.f,VDForm);
        if(pack==='wire'||part.casual||request!==t)part.f=tintWire(t,part.f);
        const label=pack==='outline'?'outline · '+part.name:
            pack==='design'?(part.style==='all'?'mesh':'crease edges')+' · '+part.name:
            'wireframe · '+part.key.replaceAll('-',' ');
        return result({...part,g,wire:true},label);
    }
    // Label generated parts only. A morph expression is itself a node name,
    // so preserve it and the exact names of all its referenced endpoints.
    function nameParts(scene){
        const {F,settings}=scene;
        if(!/(?:^|[,=+])[PQK](?=[*,=+]|$)/.test(F))return F;
        const key=String(scene.name||scene.key||scene.subject||settings?.[0]||'').replaceAll('-',' ');
        const word=s=>s.replace(/\b[a-z]/g,s=>s.toUpperCase()).replace(/[^A-Za-z]/g,'')||'Shape';
        const title=word(key);
        const rows=F.split(','),labels=rows.map(row=>row.split(/[=+]/).map(s=>s.split('*')[0]));
        const used=new Set(labels.flat()),fixed=new Set();
        for(const tag of used)if(/[.→]/.test(tag))for(const id of tag.split(/[.→]/))fixed.add(id);
        const g=scene.G||'';
        const serial=new Map();
        function fresh(base){
            let next=base,i=serial.get(base)||1;
            while(used.has(next))next=base+(++i);
            serial.set(base,i);used.add(next);return next;
        }
        // The text reader selects the shell and fitting independently.
        const b=Number(settings?.[2])===1;
        const profiles={
            'computer mouse':'Foot Seam Split '+(b?'Cable':'Wheel'),
            'clothes iron':'Sole Grip Bridge '+(b?'Cord':'Dial Dial'),
            'running shoe':'Sole Collar Laces '+(b?'Bow':'Loop'),
            'baseball cap':'Brim Band '+(b?'Buckle':'Button Button'),
            'bike helmet':'Vents Rim '+(b?'Visor':'Strap'),
            mitten:'Thumb Tip Cuff '+(b?'Band':'Loop')
        };
        const parts={
            vase:'Rim','water bottle':'Cap',mug:'Handle','wine glass':'Lip',candle:'Wick Flame',
            'birthday cake':'Candles',pumpkin:'Stalk Leaf',pineapple:'Crown',acorn:'Twig',
            'flower pot':'Sprout Tulip','table lamp':'Shade','soup bowl':b?'Chopsticks':'Spoon',
            saucepan:b?'Grips':'Handle',kettle:'Handle', 'ice cream cone':'Scoop','salt shaker':'Lid',
            surfboard:'Fin',kayak:'Paddle','electric guitar':'Neck Tuners','table tennis bat':'Grip',
            'tropical fish':'Tail',squid:'Arms Tentacles',melon:'Vine Leaf',cupcake:b?'Candle':'Cherry',
            lampshade:b?'Base':'Pendant',umbrella:b?'Shaft Knob':'Shaft Crook',jellyfish:'Tendrils',
            'cocktail glass':b?'Lime':'Straw',banana:'Stem','chili pepper':'Stem Leaf',
            'walking cane':b?'Grip Shaft Strap':'Grip Shaft Foot',cucumber:b?'Tendril':'Blossom',
            saxophone:'Keys Bell Neck','hunting horn':'Tube Mouthpiece Strap',
            'computer mouse':b?'Cable':'Wheel','clothes iron':'Grip','running shoe':b?'Laces Cuff':'Laces Loop',
            'baseball cap':'Brim','bike helmet':b?'Strap':'Visor',mitten:'Thumb'
        };
        const fruit=/^(apple|pear|lemon|strawberry|tomato|eggplant|carrot|onion)$/.test(key);
        const contour=labels[1]?.includes('A→G')&&labels[2]?.includes('H→N');
        const detail=(contour?profiles[key]:parts[key])||(fruit?'Stem':'');
        const names=detail.split(' ');
        const bodies={
            chair:'Seat Legs Back',table:'Top Apron Legs',stool:'Seat Rim Posts Legs',
            bicycle:'RearWheel RearSpokes FrontWheel FrontSpokes Frame SeatPost Saddle Fork Bars',
            car:'Chassis Panels RearWheels FrontWheels Cabin Roof',teapot:'Foot Belly Shoulder Rim Body Spout',
            house:'Walls Posts Roof Gables Ridge Door',airplane:'Hull Fuselage Wings',
            wheelchair:'Seat Legs Back RearWheels Casters Footrest'
        };
        const body=scene.roles?bodies[key]?.split(' '):null;
        let next=0;
        function group(i){
            const tag=labels[i];
            if(scene.roles?.[i]){
                if(key==='Compass'&&scene.roles[i]===key){
                    if(tag.length===5)return 'Case';
                    if(/^P\*-/.test(rows[i]))return 'Marks';
                }
                return word(scene.roles[i]);
            }
            if(body?.[i])return body[i];
            if(tag[0]==='Q'&&rows[i].startsWith('Q*0')){
                const part=i?names[next]||title:title;
                return part+'Keys';
            }
            if(tag.includes('A→I')||tag.includes('A→G'))return title;
            if(tag.some(x=>/^(JA→JI|J→R|H→N)/.test(x)))return 'Sides';
            if(tag.includes('ZA→ZI'))return 'Depth';
            const name=!scene.roles&&names[Math.min(next++,names.length-1)];
            if(name)return name;
            const shape=rows[i].match(/\*-(\d+)(?=\*|$)/)?.[1];
            if(+shape>4&&/v±|w±/.test(rows[i]))return title+'Ring';
            return title+(tag.length>=4?'Frame':tag.length===2?'Edge':'Ribs');
        }
        return rows.map((row,i)=>{
            const role=group(i);
            let child=0;
            return row.replace(/(^|[=+])([PQK])(?=[*+=]|$)/g,(all,sep,id)=>{
                const j=sep?++child:0;
                if(fixed.has(id)||g.includes(id+'.'))return all;
                let name=role;
                if(j){
                    if(fruit&&role==='Stem')name=j>labels[i].length-5&&b?'Leaf':j<=2?'Stalk':'Sepal';
                    else if(key==='kettle'&&role==='Handle')name=j<=5?'Grip':'Spout';
                    else if(role==='Laces')name='Lace';
                    else if(role==='Sides'||role==='Depth')name='Rail';
                    else if(role==='Vents')name='Slot';
                    else if(role==='Cuff')name='Rib';
                    else if(labels[i].some(x=>x==='A→I'))name='Rib';
                    else if(role.endsWith('Keys'))name='Knot';
                    else if(/Wheel|Caster/.test(role))name='Rim';
                    else if(/Spokes/.test(role))name='Spoke';
                    else if(role==='Legs')name='Leg';
                    else if(role==='Handle')name='Grip';
                    else if(role==='Dial'||role==='Button')name='Ring';
                    else if(role.endsWith('Ring'))name='Arc';
                    else name=role.length>8?'Edge':role+'Edge';
                }
                return sep+fresh(name);
            });
        }).join(',');
    }
    async function fromText(input,{names=true}={}){
        const scene=await predictText(input);
        // Keep programs that address their own nodes intact. Static outline
        // readers return their compact, unlabelled prediction on request.
        if(!names||!(scene.wire||scene.model.startsWith('workshop · ')))return scene;
        const f=nameParts(scene);
        if(f===scene.F)return scene;
        const document=scene.D.replace(';F:'+scene.F+';',()=>';F:'+f+';');
        return result({...scene,f,document},scene.model);
    }
    async function predictText(input){
        const t=input.trim().replace(/_/g,' ');
        if(!t||t.length>800)throw Error('Describe a scene in up to 800 characters.');
        if(!/\d/.test(t)&&/\b(airship|blimp|zeppelin|narwhal|whale|hummingbird|hummer bird|nectar bird)\b/i.test(t)&&!/^mesh\b/i.test(t))return wire(t,true,'outline');
        // Resolve short colour requests before the motion and chart readers.
        // Keep explicit wireframe, mesh and dimensioned outline prompts unchanged.
        const terms=t.toLowerCase().trim().split(/\s+/);
        // Accept a single leading colour on either side of the outline prefix.
        const colorAt=/^outlines?$/.test(terms[0])?1:0;
        const tinted=tintAt(terms,colorAt);
        const noun=terms.filter((w,i)=>!tinted||i!==colorAt).join(' ');
        if(/\b(?:glider|submarine|shark)\b/.test(noun)&&
           (/^(?:outlines? )?(?:glider|submarine|shark)$/.test(noun)||
            (!/\b(?:mesh|3d|wireframe)\b/.test(noun)&&/\b(?:twisted|level|percent|racing|trainer|attack|research|reef|tiger)\b/.test(noun)))){
            const part=await predict('everyday',noun);
            if(part?.error)throw Error(part.error);
            if(part?.flight)return wire(t,true,'everyday',noun,part);
        }
        const defaultHinge=/^outlines? (?:laptop|record player|suitcase)$/.test(noun)||
            /^(?:outlines? )?(?:waffle maker|compact mirror|jewelry box)$/.test(noun);
        const mixedHinge=!/\d/.test(noun)&&/\b(?:base|tray|bottom)\b/.test(noun)&&
            /\b(?:lid|cover|top)\b/.test(noun)&&/\b(?:elliptical|oval|faceted|octagonal)\b/.test(noun)&&
            /\b(?:laptop|compact mirror|record player|suitcase|waffle maker|jewelry box)\b/.test(noun);
        if(mixedHinge||defaultHinge||(/\d\s*(?:degrees?\b|°)/i.test(t)&&!/^mesh\b/i.test(t))){
            const part=await predict('everyday',(mixedHinge||defaultHinge)?noun+' open 76 degrees':t);
            if(part?.error)throw Error(part.error);
            if(part?.hinged)return wire(t,true,'everyday',t,part);
        }
        const shaped=terms.length<=23&&!/\b(?:wireframe|mesh|3d)\b|\d/i.test(noun)&&
            /\b(?:computer mouse|clothes iron|running shoe|baseball cap|bike helmet|mitten)\b/.test(noun);
        const casual=terms.length<=18&&!/\b(?:wireframe|mesh|3d)\b|\d/i.test(noun)&&
            /\b(apple|pear|lemon|strawberry|tomato|eggplant|carrot|onion|vase|water bottle|mug|wine glass|candle|birthday cake|pumpkin|pineapple|acorn|flower pot|table lamp|soup bowl|saucepan|kettle|ice cream cone|salt shaker|surfboard|kayak|electric guitar|table tennis bat|tropical fish|squid|banana|chili pepper|walking cane|cucumber|saxophone|hunting horn)\b/.test(noun);
        const short=terms.length<=4&&!/\d/.test(noun)&&(tinted||!/^(?:train|fan|helicopter|fish|butterfly|windmill|scooter|steam engine|jellyfish)$/.test(noun));
        // Numbered ribs are geometric features. Leave ordinary jellyfish motion alone.
        const ribbed=terms.length<=20&&!/\b(?:mesh|wireframe|3d)\b/.test(noun)&&
            /\b(?:melon|cupcake|lampshade|umbrella|jellyfish|cocktail glass)\b/.test(noun)&&
            (/\b(?:ribs?|ribbed|fluted?|flutes|grooves?)\b/.test(noun)||/^outlines? /.test(noun));
        const ordinary=shaped||ribbed||casual||(short&&!/^(?:outline|outlines|wireframe|mesh|3d)\b/.test(terms[0]));
        const profile=terms.length<=18&&!/\b(?:mesh|wireframe|3d)\b|\d/.test(noun)&&
            /\b(?:melon|cupcake|lampshade|umbrella|jellyfish|cocktail glass)\b/.test(noun)&&terms.length>1;
        if(ordinary||profile){
            const entry=await predict('everyday',noun);
            if(ordinary&&entry?.pack)return wire(t,true,entry.pack,entry.request);
            if(entry?.f&&(ordinary||entry.variation))return wire(t,true,'everyday',t,entry);
        }
        if(/^(?:3d +)?outlines?\b/i.test(t))return wire(t,true,'outline');
        if(/^(?:(?:3d|clean|full|crease|triangle|detailed) +)*mesh\b/i.test(t)||
           (/\b(?:designer|detailed)\b/i.test(t)&&/\b(?:3d|wireframe|mesh)\b/i.test(t)))
            return wire(t,true,'design');
        if(/\b(wire[ -]?frames?|wire mesh|wire model|3[ -]?d|three[ -]dimensional)\b/i.test(t))return wire(t,true);
        // A component in a longer description is not necessarily the subject.
        const workshop=/\b(compass|binoculars|magnifier|press|grater|telephone|phone|hydrant|mill|balance|hose reel|stapler|metronome|birdhouse|nesting box)\b/i.test(t);
        const recipe=!workshop&&construction(t);
        if(recipe)return recipe;
        const subject=/\b(daisy|butterfly|jellyfish|fish|steamer(?! trunk)|projector|fan|locomotive|train|steam engine|helicopter|chopper|planet|orrery|solar system)\b/i.exec(t);
        if(subject&&!workshop){
            const name=subject[1].toLowerCase();
            let phrase=t;
            if(!/\b(?:sec(?:onds?)?s?|s)\b/i.test(t)){
                const count=amount(t,/(\d+)\s+(?:(?:main|body|sun|rotor|fan) )?(?:spots?|scales?|petals?|blades?|tentacles?|spokes?|rays?)/,6);
                const fields={fan:['blades','buttons'],projector:['spokes','vents'],steamer:['paddles','windows']}[name];
                if(fields){
                    const defaults=fields.flatMap((w,i)=>t.toLowerCase().includes(w)?[]:[(i?4:6)+' '+w]);
                    phrase=t.replace(/[.!?]$/,'')+(defaults.length?' with '+defaults.join(' and '):'')+'. Spin it clockwise. Loop every 4 seconds.';
                }
                else if(/helicopter|chopper/.test(name))phrase=t+(!/blade/i.test(t)?' with '+count+' main blades':'')+'. Loop every 4 seconds.';
                else if(/train|engine|locomotive/.test(name))phrase=t+(!/spoke/i.test(t)?' with '+count+' spokes':'')+'. Loop every 4 seconds.';
                else if(/planet|orrery|solar/.test(name))phrase=t+(!/ray/i.test(t)?' with '+count+' rays':'')+'. Loop every 4 seconds.';
                else if(['butterfly','daisy','fish','jellyfish'].includes(name))phrase=t+(!/\d|spots|petals|scales|tentacles/i.test(t)?' with '+count+' '+({butterfly:'body spots',daisy:'petals',fish:'scales',jellyfish:'tentacles'})[name]:'')+'. Loop every 4 seconds.';
            }
            const p=await predict('motion',phrase);
            const view=p.duo?[.033,.029]:p.linked?[[.018,.014],[.03,.06],[.044,.02]][p.family]:p.morph?[0,0]:[.08,.048];
            const g=camera.replace('Vw=0,Vo=0','Vw='+view[0]+',Vo='+view[1])+','+p.g;
            return result({...p,g,subject:name},'motion');
        }
        if(/\b(dots?|circles?|rings?|squares?|triangles?|chart|bars?|scooters?|histogram)\b/i.test(t)
            && !workshop){
            return result(VDText.compose(VDText.parse(t,window.VDPromptModel)),'recipe');
        }
        if(!workshop&&t.split(/\s+/).length<=8){
            const shape=await wire(t,false);
            if(shape)return shape;
        }
        const p=await predict('workshop',t);
        if(!p.route||p.error)throw Error(p.error||'Unsupported subject. Try a windmill, a compass with four marks, or eight blue rings.');
        const name=p.name||(p.route==='bird'?'Birdhouse':/suitcase/i.test(t)?'Suitcase':
            /trunk/i.test(t)?'Trunk':/mailbox/i.test(t)?'Mailbox':'Assembly');
        return result({f:p.f,g:camera+',dT=0',name,roles:p.roles},'workshop · '+p.route);
    }
    async function fromImage(file,mode='auto'){
        const {scene,...checks}=await VDImage.fit(file,mode,VDImage.render);
        return {...result(scene,'image · '+scene.recipe.kind),...checks};
    }
    function fromBehavior(text,input){
        return VDBehavior.compile(text,input,VDBehaviorWeights);
    }
    // Ask the installed model for its supported names so the menu stays in sync.
    const everydayObjects=()=>predict('everyday',null);
    const wireObjects=()=>predict('wire',null);
    const designObjects=()=>predict('design',null);
    const outlineObjects=()=>predict('outline',null);
    return {fromText,fromImage,fromBehavior,everydayObjects,wireObjects,designObjects,outlineObjects,examples,install};
})();
window.VDModel=VDModel;
