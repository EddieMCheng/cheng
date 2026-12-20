// Bundle audited interchangeable parts into the existing offline VD outline reader.
// Run with the extracted study root and optionally --install.
const fs=require('fs'),path=require('path'),z=require('zlib'),crypto=require('crypto');
const reader=require('./outline_reader.cjs');
const root=path.resolve(process.argv[2]),dir=path.join(root,'workshop');
const read=name=>JSON.parse(fs.readFileSync(path.join(root,name+'.json')));
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const previous=fs.readFileSync(path.join(dir,'previous.js'),'utf8');
const model=JSON.parse(z.gunzipSync(Buffer.from(previous.match(/,'([a-zA-Z0-9+/=]+)'\);\s*$/)[1],'base64')));
// Compare against the actual frozen bundle, including its original routing rules.
let prior;
require('node:vm').runInNewContext(previous,{VDModel:{install(_,fn){prior=fn({...model});}}});
model.assemblies=[];
const inputs=[],prompts=[],checks=[];
const studies=[
    ['roofs','roofs',[24,36,18,32],'depth'],
    ['pouring','spouts',[18,26,20,30],'height']
];
if(fs.existsSync(path.join(root,'lighting')))studies.push(['lighting','shades',[24,36,12,20],'depth']);
if(fs.existsSync(path.join(root,'strings')))studies.push(['strings','shells',[16,24,4,10],'depth']);
if(fs.existsSync(path.join(root,'vault')))studies.push(['vault','shells',[16,24,4,10],'depth']);
if(fs.existsSync(path.join(root,'hulls')))studies.push(['hulls','shells',[16,24,4,10],'depth']);
if(fs.existsSync(path.join(root,'frames')))studies.push(['frames','shells',[16,24,4,10],'depth']);
if(fs.existsSync(path.join(root,'rail')))studies.push(['rail','shells',[32,48,12,18],'depth']);
if(fs.existsSync(path.join(root,'transit')))studies.push(['transit','shells',[32,48,12,18],'depth']);
if(fs.existsSync(path.join(root,'seams')))studies.push(['seams','shells',[20,30,12,20],'depth']);
if(fs.existsSync(path.join(root,'worktops')))studies.push(['worktops','shells',[20,30,12,20],'depth']);
if(fs.existsSync(path.join(root,'fins')))studies.push(['fins','shells',[20,40,6,14],'depth']);
if(fs.existsSync(path.join(root,'streamline')))studies.push(['streamline','shells',[28,40,8,14],'depth']);
if(fs.existsSync(path.join(root,'t-shell')))studies.push(['t-shell','shells',[20,26,14,18],'depth']);
if(fs.existsSync(path.join(root,'t-wings')))studies.push(['t-wings','shells',[20,26,28,36],'depth']);
if(fs.existsSync(path.join(root,'taper')))studies.push(['taper','shells',[20,26,14,18],'depth']);
const phrases=fs.existsSync(path.join(root,'channel','filtered.json'));
for(const [study,parts,limits,axis] of studies){
    const load=n=>read(study+'/'+n);
    const controls=load('test'),eligible=load('eligible'),weights=load('weights'),audit=load('audit');
    const fit=load('fit'),predictions=load('predictions');
    const trials=load('browser');
    if(trials.errors.length||trials.parity!==predictions.length||
        audit.groups[0].visual!==controls.length||!audit.groups[0].full||
        hash(fs.readFileSync(path.join(root,study,'weights.json')))!==fit.weights)
        throw Error('Review incomplete '+study);
    for(const r of eligible){
        const folder=study+'/train/'+r.id;
        const g=read(folder+(r.folder?'/'+r.folder:'')+'/result');
        const raw=fs.readFileSync(path.join(root,folder,'source.glb'));
        const size=Buffer.byteLength(r.f);
        if((['t-shell','t-wings','taper'].includes(study))&&(![3,7].includes(r.settings[5])||g.regions.length!==6||
           !g.regions.every(a=>a.length===3&&a.every(([n,ok])=>n&&ok))))throw Error('Invalid ellipse '+folder);
        if(study==='streamline'&&(![2,8].includes(r.settings[5])||g.regions.length!==6||
           !g.regions.every(a=>a.length===3&&a.every(([n,ok])=>n&&ok))))throw Error('Invalid machine '+folder);
        if((study==='seams'||study==='worktops'||study==='fins')&&(![2,4,8].includes(r.settings[5])||g.regions.length!==6||
           !g.regions.every(a=>a.length===3&&a.every(([n,ok])=>n&&ok))))throw Error('Invalid profile '+folder);
        if(study==='transit'&&(![3,5,7].includes(r.settings[5])||g.regions.length!==6||
           !g.regions.every(a=>a.length===3&&a.every(([n,ok])=>n&&ok))))throw Error('Invalid repetition '+folder);
        if(!r.training||r.mesh!==hash(raw)||r.mesh!==g.mesh||!g.qualified||g.f!==r.f||
            g.grades.length!==3||!g.grades.every(x=>x.accepted&&x.f_bytes===size&&x.smallest.bytes>=size)||
            Math.min(raw.length,z.gzipSync(raw).length)<size||!g.local||
            controls.some(c=>c.settings[0]===r.settings[0]&&c.settings[1]===r.settings[1]))throw Error('Invalid '+folder);
    }
    const [subjects,styles]=load('vocab');
    const names=subjects.map(s=>s[0][0]);
    const examples=subjects.map((s,k)=>names[k]+' with '+s[1][0]+' and '+styles[0][0]);
    const keys=names.map(s=>s.replaceAll(' ','-'));
    const bank={...weights,names,keys,nouns:subjects.map(s=>s[0]),examples,
        limits,axis,components:weights[parts]};
    if(study==='lighting')bank.lampMounts=subjects[0].slice(1).flat();
    // A different learned profile for every instrument and silhouette.
    if(study==='rail'||study==='transit')bank.rail=true;
    if(study==='seams'){
        bank.roundness=true;
        if(fs.existsSync(path.join(root,'corners'))){
            const {base,rim,head,vocabulary}=read('corners/model');
            if(JSON.stringify(base)!==JSON.stringify(weights)||
                read('corners/fit').hash!==hash(fs.readFileSync(path.join(root,'corners/model.json')))||
                read('corners/browser').parity!==108)throw Error('Check corner model');
            bank.corners={rim,head,vocabulary};
        }
        examples.forEach((q,i)=>examples[i]=q+' squareness 5');
    }
    if(study==='taper'){
        bank.taper=true;
        examples.forEach((q,i)=>examples[i]=q+' 23x16 taper 5');
    }
    if(study==='t-wings'){
        bank.airfoil=true;
        examples.forEach((q,i)=>examples[i]=q+' 23x32 rise 5');
    }
    if(study==='t-shell'){
        bank.ellipse=true;
        examples.forEach((q,i)=>examples[i]=q+' 23x16 rise 5');
    }
    if(study==='streamline'){
        bank.nose=true;
        examples.forEach((q,i)=>examples[i]=q+' 33x12 extension 5');
    }
    if(study==='fins'){
        bank.spine=true;
        examples.forEach((q,i)=>examples[i]=q+' 26x9 bend 5');
    }
    if(study==='worktops'){
        bank.diameter=true;
        examples.forEach((q,i)=>examples[i]=q+' corner diameter 5');
    }
    if(study==='transit'){
        bank.repeats=['vents','outlets','window bays'];
        examples.forEach((q,i)=>examples[i]=q+' with 6 '+bank.repeats[i]);
    }
    if(study==='strings'||study==='hulls'||study==='rail')bank.profilesPerFamily=styles.length;
    if(study==='hulls' && fs.existsSync(path.join(root,'dock-talk','spoken.json'))){
        const spoken=read('dock-talk/spoken');
        for(const key of ['family','shells','bodies'])
            if(JSON.stringify(spoken[key])!==JSON.stringify(weights[key]))
                throw Error('Unexpected boat geometry or subject change');
        bank.boatLanguage=true;
        bank.variants=spoken.variants;
        bank.cap=spoken.cap;
    }
    delete bank[parts];
    if(study==='frames'){
        const boats=model.assemblies.find(b=>b.boatLanguage);
        const {style,flat,curve}=read(phrases?'channel/filtered':'deep-water/predictor');
        if(!boats || JSON.stringify(flat)!==JSON.stringify(read('hulls/weights')) ||
           JSON.stringify(curve)!==JSON.stringify({bodies:bank.bodies,shells:bank.components}))
            throw Error('Hull selector and fitted parts differ');
        boats.keel={style,phrases,bodies:bank.bodies,components:bank.components};
        boats.examples.push(...examples.map(q=>'deep vee '+q));
    }else if(study==='vault'){
        // Reuse the established subject, body and headstock readers. Only
        // the back style and the new numeric F constructions are added.
        const instruments=model.assemblies.find(b=>b.profilesPerFamily);
        const {style,flat,curve}=read('back-transfer/predictor');
        if(!instruments || JSON.stringify(flat)!==JSON.stringify(read('strings/weights')) ||
           JSON.stringify(curve)!==JSON.stringify({bodies:bank.bodies,shells:bank.components}))
            throw Error('Back selector and fitted parts differ');
        instruments.back={style,bodies:bank.bodies,components:bank.components};
        instruments.examples.push(...examples.map(q=>'carved '+q));
    }else if(bank.taper||bank.airfoil||bank.ellipse||bank.nose||bank.spine||bank.repeats||bank.roundness||bank.diameter)model.assemblies.unshift(bank);
    else model.assemblies.push(bank);
    inputs.push(...predictions.map(p=>({...p,study})));
    checks.push({study,eligible:eligible.length,inputs:predictions.length});
}
if(model.assemblies.some(bank=>bank.corners)){
    for(const p of read('corners/predictions'))inputs.push({...p,study:'corners'});
}
// Preserve the original named profiles when individual section depths are absent.
model.sections=[];
for(const study of ['flutes-linked','handles','measured','loft-series','skyforms','offset-keels','section-tilt','bend-transfer','curved-rails','crescent-paths']){
    if(!fs.existsSync(path.join(root,study)))continue;
    const load=n=>read(study+'/'+n);
    const weights=load('weights'),subjects=load('vocab')[0],fit=load('fit'),eligible=load('eligible');
    const cases=load('predictions'),held=new Set(load('test').map(r=>r.mesh));
    if(hash(fs.readFileSync(path.join(root,study,'weights.json')))!==fit.weights||
       !load('audit').groups.every(g=>g.full&&g.properties===fit.settings&&g.local===fit.settings)||
       load('browser').parity!==cases.length||load('browser').errors.length)throw Error(study);
    for(const row of eligible){
        const folder=study+'/train/'+row.id;
        const raw=fs.readFileSync(path.join(root,folder,'source.glb'));
        const g=read(folder+'/result'),size=Buffer.byteLength(row.f);
        if(!row.training||held.has(row.mesh)||hash(raw)!==row.mesh||row.mesh!==g.mesh||g.f!==row.f||
           !g.qualified||Math.min(raw.length,z.gzipSync(raw).length)<size||
           g.grades.length!==3||!g.grades.every(c=>c.accepted&&c.f_bytes===size&&c.smallest.bytes>=size&&c.f_error<=.06)||
           g.regions.length!==({'flutes-linked':7,skyforms:7,'loft-series':8,'offset-keels':9,'section-tilt':8,'bend-transfer':7,'curved-rails':7,'crescent-paths':7,handles:11,measured:6})[study]||
           !g.regions.every(a=>a.length===3&&a.every(([n,ok])=>n&&ok)))throw Error('Invalid '+folder);
    }
    if(study==='handles'&&!load('contacts').every(r=>r.after.length===4&&r.after.every(e=>e<=.001)))throw Error('Joints');
    if(study!=='measured'){
        const curved=['offset-keels','section-tilt','bend-transfer','curved-rails','crescent-paths'].includes(study);
        const fluted=curved||['flutes-linked','skyforms','loft-series'].includes(study);
        const examples=subjects.map(([aliases,parts])=>aliases[0]+' with '+parts[0]+
            (curved?' and '+load('vocab')[1][1][0]+(study==='offset-keels'?' and reverse twist':study==='section-tilt'?' and backward lean':study==='bend-transfer'?' on a hooked spine':'')+' 38x12 bend 5 girth 6':study==='loft-series'?' and hourglass body 23x16 top 5 base 6 lift 1':study==='skyforms'?' and column body 23x16 top 5 base 6':fluted?' and fluted waist 23x16 top 5 base 6':' 23x16 taper 5 foot 75 waist 65 shoulder 95 neck 50'));
        const bank={study,fluted,weights,examples,nouns:subjects.map(s=>s[0])};
        if(study==='loft-series'){
            weights.lift=true;
            bank.cues=[...load('vocab')[1].flat(),...subjects.flatMap(s=>s.slice(1).flat())];
        }
        if(curved){
            weights.curved=true;
            weights.yaw=study==='offset-keels';
            bank.cues=weights.yaw||study==='section-tilt'?load('vocab')[1].flat().map(x=>x.replace(/[^a-z0-9]+/g,' ')):study==='bend-transfer'?load('spines').flat():[...load('vocab')[1].flat(),...subjects.flatMap(s=>s.slice(1).flat())];
        }
        model.sections.push(bank);
    }
    // Old amphora sources have detached hardware. They remain reporting-only.
    const rows=cases.filter(p=>study!=='measured'||p.output.settings[0]!==1);
    inputs.push(...rows.map(p=>({...p,study})));
    checks.push({study,eligible:eligible.length,inputs:rows.length});
}
if(fs.existsSync(path.join(root,'triads'))){
    const bank=model.sections.find(r=>r.fluted);
    const {heads,mappings,...earlier}=read('triads/weights');
    const audit=read('triads/audit'),cases=read('triads/predictions');
    const eligible=read('triads/eligible'),report=read('triads/browser');
    if(!bank||JSON.stringify(earlier)!==JSON.stringify(bank.weights)||
        JSON.stringify(eligible)!==JSON.stringify(read('flutes-linked/eligible'))||
        hash(fs.readFileSync(path.join(root,'triads','weights.json')))!==read('triads/fit').weights||
        !audit.groups.every(r=>r.properties===18&&r.visual===18&&r.local===18&&r.full>0)||
        report.errors.length||report.parity!==cases.length)throw Error('Check independent sections');
    Object.assign(bank.weights,{heads,mappings});
    bank.examples.push('milk churn with side grips, rounded foot, sloping middle, broad collar 23x16 top 5 base 6');
    inputs.push(...cases.map(p=>({...p,study:'triads'})));
    checks.push({study:'triads',eligible:eligible.length,inputs:cases.length,reused:'flutes-linked'});
}
if(fs.existsSync(path.join(root,'keyed'))){
    const rows=read('keyed/predictions');
    if(JSON.stringify(read('keyed/weights'))!==JSON.stringify(read('handles/weights'))||
       !read('keyed/audit').groups.every(g=>g.full===12&&g.local===12)||
       !read('keyed/contacts').every(r=>r.after.length===4&&r.after.every(e=>e<.001))||
       read('keyed/browser').parity!==rows.length)throw Error('Check compact export');
    model.sections.find(b=>b.study==='handles').examples.push('compact amphora with high handles 23x16 taper 5 foot 65 waist 82 shoulder 91 neck 53');
    inputs.push(...rows.map(p=>({...p,text:'compact '+p.text,study:'keyed'})));
    checks.push({study:'keyed',inputs:rows.length,reused:'handles',encoding:true});
}
if(fs.existsSync(path.join(root,'sky-mix'))){
    const bank=model.sections.find(r=>r.study==='skyforms');
    const {heads,mappings,...earlier}=read('sky-mix/weights');
    const audit=read('sky-mix/audit'),cases=read('sky-mix/predictions');
    const eligible=read('sky-mix/eligible'),report=read('sky-mix/browser');
    if(!bank||JSON.stringify(earlier)!==JSON.stringify(bank.weights)||
        JSON.stringify(eligible)!==JSON.stringify(read('skyforms/eligible'))||
        hash(fs.readFileSync(path.join(root,'sky-mix','weights.json')))!==read('sky-mix/fit').weights||
        !audit.groups.every(r=>r.properties===18&&r.visual===18&&r.local===18&&r.full>0)||
        report.errors.length||report.parity!==cases.length)throw Error('Check independent sections');
    Object.assign(bank.weights,{heads,mappings});
    bank.examples.push('model rocket with swept fins, flared skirt, straight middle and round crown 23x16 top 5 base 6');
    inputs.push(...cases.map(p=>({...p,study:'sky-mix'})));
    checks.push({study:'sky-mix',eligible:eligible.length,inputs:cases.length,reused:'skyforms'});
}
if(fs.existsSync(path.join(root,'short-keels','short-weights.json'))){
    if(!model.sections.some(s=>s.study==='offset-keels'))throw Error('Missing asymmetric sections');
    model.casual={heads:read('short-keels/short-weights'),vocab:read('offset-keels/vocab')};
}
const run=reader(model);
const earlier=read('workshop/prior-requests');
const get=(reader,text)=>{try{return reader('outline '+text).f;}catch{return null;}};
for(const text of earlier)if(get(prior,text)!==get(run,text))throw Error('Previous prompt changed '+text);
for(const p of inputs){
    const prompt='outline '+p.text;
    const r=run(prompt);
    if(studies.slice(0,-1).some(([previousStudy])=>previousStudy===p.study) &&
       get(prior,p.text)!==r.f)throw Error('Existing assembly changed '+p.text);
    if(r.f!==p.output.f)throw Error('Reader differs on '+p.text);
    if(!p.set)prompts.push({prompt,key:p.study+'-'+p.id,f:r.f,style:'outline'});
}
if(studies.some(([name])=>name==='vault')){
    for(const row of read('back-transfer/predictions')){
        row.texts.forEach((text,i)=>{
            const output=row.programs[row.choices[i]];
            if(get(run,text)!==output.f)throw Error('Back selector differs on '+text);
            inputs.push({text,output});
        });
    }
}
if(model.assemblies.some(b=>b.boatLanguage)){
    for(const {text,current,set} of read('dock-talk/predictions')){
        if(get(run,text)!==(current.f||null))throw Error('Boat result changed '+text);
        if(!set&&current.f)inputs.push({text,output:current});
    }
}
if(phrases){
    const settings=read('channel/reserved'),rows=read('channel/revised');
    const ref=read('deep-water/predictions');
    for(const r of rows){
        const frozen=ref[r.i],choice=frozen.programs[r.choice];
        if(frozen.mesh!==settings[r.i].mesh||r.q!==settings[r.i].texts[r.j]||
            r.f!==choice.f||get(run,r.q)!==r.f)throw Error('Hull phrase mismatch '+r.q);
        if(r.j<4){
            const old=frozen.programs[frozen.choices[r.j]];
            if(old.f!==choice.f && (old.choice===frozen.style||choice.choice!==frozen.style))
                throw Error('Lost prior hull interpretation '+r.q);
        }
        inputs.push({text:r.q,output:choice});
    }
}else if(model.assemblies.some(b=>b.keel)){
    for(const row of read('deep-water/predictions')){
        row.texts.forEach((text,i)=>{
            const output=row.programs[row.choices[i]];
            if(get(run,text)!==output.f)throw Error('Hull selector differs on '+text);
            inputs.push({text,output});
        });
    }
}
for(const q of run(null))run('outline '+q);
const raw=JSON.stringify(model);
const blob=z.gzipSync(raw,{level:9}).toString('base64');
// A worker has no CommonJS or live VDForm. Bundle the same deterministic sampler.
let factory=reader.toString();
if(model.sections.some(b=>b.weights.tilt)){
    const geometry=fs.readFileSync(path.join(__dirname,'../../eddie/vd-form.js'),'utf8').split("if(typeof module")[0];
    const compact='const compactOutline=VDForm.compactOutline;';
    factory=factory.replace("function outlineReader(model){",s=>s+"\n"+geometry+"\n"+compact+"\n");
}
const code="// Generated by combine_outlines.cjs from graded native VD programs.\nVDModel.install('outline',"+
    factory+",'"+blob+"');\n";
const meta={bytes:Buffer.byteLength(code),sha256:hash(code),weights_sha256:hash(raw)};
const write=(name,x)=>fs.writeFileSync(path.join(dir,name+'.json'),JSON.stringify(x,null,2));
write('menu-out',prompts);
write('predictions',inputs.map(p=>({text:p.text,output:run('outline '+p.text)})));
write('combined',{...meta,checks,retained:earlier.length,examples:run(null).length});
fs.writeFileSync(path.join(dir,'outline.js'),code);
if(process.argv.includes('--install')){
    const dest=path.resolve(__dirname,'../../eddie/models');
    const file=path.join(dest,'outline.js'),manifestPath=path.join(dest,'manifest.json');
    if(![previous,code].includes(fs.readFileSync(file,'utf8')))throw Error('Outline checkpoint changed');
    const manifest=JSON.parse(fs.readFileSync(manifestPath));
    manifest.outline=meta;
    fs.writeFileSync(file,code);
    fs.writeFileSync(manifestPath,JSON.stringify(manifest,null,2)+'\n');
}
console.log(meta,checks);
