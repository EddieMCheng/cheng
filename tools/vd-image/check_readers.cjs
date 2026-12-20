// Compare the portable JS inference heads with the frozen native test predictions.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=process.argv[2], models={};
const json=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
global.VDModel={install(key,build,data){
    models[key]=build(JSON.parse(require('node:zlib').gunzipSync(Buffer.from(data,'base64'))));
}};
for(const name of ['workshop','motion'])require('../../eddie/models/'+name+'.js');
const workshop=json('vd-training-1207-1211/text-workshop/placement-workshop/predictions.json');
for(const row of workshop){
    const result=models.workshop(row.text);
    assert.equal(result.route,row.route,row.text);
    assert.equal(result.f||null,row.f,row.text);
}
const motion=['voted-predictions','formation-predictions','prior-cases','beyond-predictions'].flatMap(n=>json('vd-motion-4/'+n+'.json'));
for(const row of motion){
    const result=models.motion(row.text);
    for(const [key,value] of Object.entries(row.pred))assert.deepEqual(result[key],value,row.text+' '+key);
}
console.log('Workshop predictions:',workshop.length,'Motion predictions:',motion.length);
