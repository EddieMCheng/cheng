// Extend an existing VD outline checkpoint with dimensioned native structures.
// node train_proportions.cjs /path/to/VD-Proportions-Training [--install]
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
    ...read('old-predictions-out.json').map(t=>t.text)].map(s=>s.toLowerCase()));
const vocabulary=new Map(bytes('vocabulary.txt').toString().trim().split(/\r?\n/).map(line=>{
    const [key,...v]=line.split('|');
    return [key,v.map(s=>s?s.split(','):[])];
}));
const records=[],seen=new Set();
for(const id of fs.readdirSync(path.join(root,'train')).sort()){
    const folder='train/'+id+'/',r=read(folder+'result.json'),shape=read(folder+'shape.json');
    if(!r.qualified)continue;
    const raw=bytes(folder+'source.glb'),size=Buffer.byteLength(r.f);
    const {mesh,family,width,height,variant}=shape;
    if(!shape.training||r.id!==id||id!==[family,width,height,variant].join('-')||!vocabulary.has(family)||
       held.has(mesh)||seen.has(mesh)||r.mesh!==mesh||sha(raw)!==mesh||r.f!==shape.f||
       !r.local||!r.quality||!r.passed||r.regions.length!==3||!r.regions.every(row=>row.length===3&&
       row.every(([count,ok])=>count>0&&ok))||size>Math.min(r.limit,raw.length,z.gzipSync(raw).length)||
       r.grades.length!==3||!r.grades.every(g=>g.accepted&&g.quality_passed&&g.f_error<=.06&&
       g.f_bytes===size&&size<=g.smallest.bytes))throw Error('Failed admission '+id);
    seen.add(mesh);
    records.push(shape);
}
// Solve a plane for each numeric F token using the four corners. This also
// detects terms for which separable interpolation cannot represent the change.
function fit(rows,name,[x0,x1,y0,y1]){
    const split=f=>f.split(/(-?\d*\.?\d+)/);
    const cells=[[x0,y0],[x1,y0],[x0,y1],[x1,y1]].map(([x,y])=>{
        const item=rows.find(r=>r.width===x&&r.height===y);
        if(!item)throw Error('Missing corner for '+name+' '+x+'x'+y);
        return split(item.f);
    });
    const slots=[];
    if(cells.some(row=>row.length!==cells[0].length))throw Error('Topology change for '+name);
    const pattern=cells[0].map((s,j)=>{
        if(cells.every(row=>row[j]===s))return s;
        const [a,b,c,d]=cells.map(row=>Number(row[j]));
        if(j%2===0||Math.abs(a+d-b-c)>2e-6)throw Error('Nonlinear field in '+name);
        slots.push([a,b-a,c-a]);return '@';
    }).join('');
    return {name,pattern,slots};
}
function classify(rows,vocabulary,n=2){
    const support=new Set(vocabulary.flatMap(terms));
    const features=s=>terms(s).filter(k=>support.has(k));
    return train(rows.map(([s,id])=>[features(s),id]),n,12);
}
const widthWords=[['narrow','slender','slim'],['wide','broad','extra wide']];
const heightWords=[['short','low','low profile'],['tall','high','towering']];
const captions=[],objects=[],names=[],subjects=[],widths=[],heights=[];
for(const [key,[aliases,nouns,cues,...variants]] of vocabulary){
    const eligible=records.filter(t=>t.family===key);
    const w=eligible.map(r=>r.width),h=eligible.map(r=>r.height);
    const range=[Math.min(...w),Math.max(...w),Math.min(...h),Math.max(...h)];
    const forms=variants.map((terms,i)=>fit(eligible.filter(t=>t.variant===i),terms[0],range));
    const labels=[];
    names.push(...aliases);
    for(const row of eligible){
        const x=Number(row.width===range[1]),y=Number(row.height===range[3]);
        for(const alias of aliases)for(const part of variants[row.variant])for(let i=0;i<3;i++){
            const wide=widthWords[x][i],tall=heightWords[y][i];
            const text=[wide+' '+tall+' '+alias+' featuring '+part,
                part+' for a '+tall+' and '+wide+' '+alias,
                'draw the '+alias+' '+row.width+' wide by '+row.height+' high with '+part][i];
            if(exclusions.has(text.toLowerCase()))throw Error('Reserved caption');
            captions.push([row.id,text]);subjects.push([text,objects.length]);labels.push([text,row.variant]);
            if(i!==2){widths.push([text,x]);heights.push([text,y]);}
        }
    }
    const detail=classify(labels,variants.flat());
    objects.push({key,name:aliases[0],nouns:nouns.flatMap(s=>[terms(s).at(-1)]),cues,range,forms,detail});
}
data.proportions={objects,subject:classify(subjects,names,objects.length),
    width:classify(widths,widthWords.flat()),height:classify(heights,heightWords.flat())};
const run=reader(data);
for(const r of records){
    const o=objects.find(o=>o.key===r.family);
    const q=o.name+' with '+o.forms[r.variant].name+' '+r.width+'x'+r.height;
    if(run(q).f!==r.f)throw Error('Failed to reproduce '+q);
}
for(const row of read('old-combinations.json'))if(run(row.text).f!==row.f)throw Error('Old control changed '+row.text);
const raw=JSON.stringify(data),pack=z.gzipSync(raw,{level:9}).toString('base64');
const code="// Generated by train_proportions.cjs from two audited VD outline studies.\nVDModel.install('outline',"+
    reader.toString()+",'"+pack+"');\n";
const meta={bytes:Buffer.byteLength(code),sha256:sha(code),weights_sha256:sha(raw)};
const report={meshes:records.length,captions:new Set(captions.map(t=>t[1])).size,families:objects.length,
    forms:objects.length*2,slots:objects.flatMap(o=>o.forms).reduce((s,p)=>s+p.slots.length,0),
    reserved:sha(bytes('reserved.json')),loss:data.proportions.subject.loss,...meta};
write('eligible.json',records);write('captions.json',captions);write('fit.json',report);write('outline.js',code);
console.log(report);
if(process.argv.includes('--install')){
    const dest=path.resolve(__dirname,'../../eddie/models');
    const config=path.join(dest,'manifest.json'),manifest=JSON.parse(fs.readFileSync(config,'utf8'));
    manifest.outline=meta;
    fs.writeFileSync(path.join(dest,'outline.js'),code);
    fs.writeFileSync(config,JSON.stringify(manifest,null,2)+'\n');
}
