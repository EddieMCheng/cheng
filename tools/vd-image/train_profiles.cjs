// Extend an existing VD outline checkpoint with dimensioned native structures.
// node train_profiles.cjs /path/to/VD-Profiles-Training [--install]
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),crypto=require('node:crypto');
const reader=require('./outline_reader.cjs'),train=require('./wire_softmax.cjs');
const {terms}=reader(null);
const root=process.argv[2],bytes=p=>fs.readFileSync(path.join(root,p)),read=p=>JSON.parse(bytes(p));
const write=(name,x)=>fs.writeFileSync(path.join(root,name),typeof x==='string'?x:JSON.stringify(x,null,2));
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const original=bytes('previous.js').toString().match(/,'([a-zA-Z0-9+/=]+)'\);\s*$/);
if(!original)throw Error('Missing previous outline checkpoint');
const data=JSON.parse(z.gunzipSync(Buffer.from(original[1],'base64')));
const test=read('reserved.json'),held=new Set(test.map(t=>t.mesh));
const exclusions=new Set([...test.flatMap(t=>t.prompts),...read('external.json').map(t=>t.text),
    ...Object.keys(read('prior.json'))].map(s=>s.toLowerCase()));
const vocabulary=new Map(bytes('vocabulary.txt').toString().trim().split(/\r?\n/).map(line=>{
    const [key,...v]=line.split('|');
    return [key,v.map(s=>s?s.split(','):[])];
}));
const records=[],seen=new Set();
for(const id of fs.readdirSync(path.join(root,'train')).sort()){
    const folder='train/'+id+'/',r=read(folder+'result.json'),shape=read(folder+'shape.json');
    if(!r.qualified)continue;
    const raw=bytes(folder+'source.glb'),size=Buffer.byteLength(r.f);
    const {mesh,family,width,height,depth,radius,variant}=shape;
    if(!shape.training||r.id!==id||id!==[family,width,height,depth,radius,variant].join('-')||!vocabulary.has(family)||
       held.has(mesh)||seen.has(mesh)||r.mesh!==mesh||sha(raw)!==mesh||r.f!==shape.f||
       !r.local||!r.quality||!r.passed||r.regions.length!==5||!r.regions.every(row=>row.length===3&&
       row.every(([count,ok])=>count>0&&ok))||size>Math.min(r.limit,raw.length,z.gzipSync(raw).length)||
       r.grades.length!==3||!r.grades.every(g=>g.accepted&&g.quality_passed&&g.f_error<=.06&&
       g.f_bytes===size&&size<=g.smallest.bytes))throw Error('Failed admission '+id);
    seen.add(mesh);
    records.push(shape);
}
// Learn intercept, width, height, depth and corner effect simultaneously.
// Full rank is required even if one of the extreme examples was rejected.
const dimensions=['width','height','depth','radius'];
const ranges=read('ranges.json');
function fit(rows,name,limits){
    const inputs=rows.map(r=>[1,...dimensions.map((d,i)=>(r[d]-limits[i][0])/(limits[i][1]-limits[i][0]))]);
    const cells=rows.map(r=>r.f.split(/(-?\d*\.?\d+)/));
    if(cells.length<5||cells.some(row=>row.length!==cells[0].length))throw Error('Missing or inconsistent forms for '+name);
    const gram=inputs[0].map((_,i)=>inputs[0].map((_,j)=>inputs.reduce((s,x)=>s+x[i]*x[j],0)));
    function solve(y){
        const m=gram.map((row,i)=>[...row,inputs.reduce((s,x,j)=>s+x[i]*y[j],0)]);
        for(let i=0;i<5;i++){
            const k=m.findIndex((a,k)=>k>=i&&Math.abs(a[i])>1e-8);
            if(k<0)throw Error('Insufficient feature coverage for '+name);
            [m[i],m[k]]=[m[k],m[i]];
            m[i]=m[i].map(v=>v/m[i][i]);
            for(let j=0;j<5;j++)if(j!==i)m[j]=m[j].map((v,b)=>v-m[j][i]*m[i][b]);
        }
        const coeff=m.map(row=>Number(row[5].toFixed(8)));
        if(inputs.some((x,i)=>Math.abs(x.reduce((s,v,j)=>s+v*coeff[j],0)-y[i])>1e-6))
            throw Error('Unsupported nonlinear slot for '+name);
        return coeff;
    }
    const slots=[];
    const pattern=cells[0].map((s,j)=>{
        if(cells.every(row=>row[j]===s))return s;
        if(j%2===0)throw Error('Structural difference in '+name);
        slots.push(solve(cells.map(row=>Number(row[j]))));return '@';
    }).join('');
    return {name,pattern,slots};
}
function classify(rows,vocabulary,n=2){
    const support=new Set(vocabulary.flatMap(terms));
    const features=s=>terms(s).filter(k=>support.has(k));
    return train(rows.map(([s,id])=>[features(s),id]),n,10);
}
const adjectives=[
    [['narrow','slender'],['wide','broad']],
    [['short','low'],['tall','high']],
    [['shallow','slim'],['deep','roomy']],
    [['tight','tight edges'],['generous','large']]
];
const sizes=adjectives.map(()=>[]),captions=[],subjects=[],names=[],objects=[];
for(const [key,[aliases,nouns,...variants]] of vocabulary){
    const rows=records.filter(r=>r.family===key);
    const limits=ranges[key];
    const forms=variants.map((terms,i)=>fit(rows.filter(r=>r.variant===i),terms[0],limits));
    const labels=[];
    names.push(...aliases);
    for(const row of rows){
        const bits=dimensions.map((d,i)=>Number(row[d]===limits[i][1]));
        if(dimensions.some((d,i)=>row[d]!==limits[i][bits[i]]))throw Error('Unexpected fitting point');
        for(const [a,alias] of aliases.entries())for(const [b,part] of variants[row.variant].entries()){
            const [w,h,d,r]=bits.map((n,i)=>adjectives[i][n][(a+b+i)%2]);
            const text=(a+b)%2?part+' on a '+w+' '+h+' '+d+' '+alias+' with '+r+' corners':
                'make a '+d+' '+alias+' with '+part+', '+r+' corners, '+h+' and '+w;
            if(exclusions.has(text.toLowerCase()))throw Error('Reserved caption');
            captions.push([row.id,text]);subjects.push([text,objects.length]);labels.push([text,row.variant]);
            bits.forEach((v,i)=>sizes[i].push([text,v]));
        }
    }
    const detail=classify(labels,variants.flat());
    objects.push({key,name:aliases[0],nouns,ranges:limits,forms,detail});
}
data.profiles={objects,subject:classify(subjects,names,objects.length),
    adjectives:adjectives.map((v,i)=>classify(sizes[i],v.flat()))};
const run=reader(data);
for(const r of records){
    const o=objects.find(o=>o.key===r.family);
    const q=o.name+' with '+o.forms[r.variant].name+' '+r.width+'x'+r.height+'x'+r.depth+' radius '+r.radius;
    const t=run(q);
    if(t.f!==r.f)throw Error('Failed to reproduce '+q);
}
for(const [q,f] of Object.entries(read('prior.json'))){
    let out=null;
    try{out=run('outline '+q).f;}catch{}
    if(out!==f)throw Error('Old control changed '+q);
}
const raw=JSON.stringify(data),pack=z.gzipSync(raw,{level:9}).toString('base64');
const code="// Generated by train_profiles.cjs from audited VD outline studies.\nVDModel.install('outline',"+
    reader.toString()+",'"+pack+"');\n";
const meta={bytes:Buffer.byteLength(code),sha256:sha(code),weights_sha256:sha(raw)};
const report={meshes:records.length,captions:new Set(captions.map(t=>t[1])).size,families:objects.length,
    forms:objects.length*2,slots:objects.flatMap(o=>o.forms).reduce((s,p)=>s+p.slots.length,0),
    reserved:sha(bytes('reserved.json')),loss:data.profiles.subject.loss,...meta};
write('eligible.json',records);write('captions.json',captions);write('fit.json',report);write('outline.js',code);
console.log(report);
if(process.argv.includes('--install')){
    const dest=path.resolve(__dirname,'../../eddie/models');
    const config=path.join(dest,'manifest.json'),manifest=JSON.parse(fs.readFileSync(config,'utf8'));
    manifest.outline=meta;
    fs.writeFileSync(path.join(dest,'outline.js'),code);
    fs.writeFileSync(config,JSON.stringify(manifest,null,2)+'\n');
}
