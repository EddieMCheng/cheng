// Refit the two small linear heads using Node alone. Synthetic command labels
// and generated F layouts are not part of the image/F training corpus.
const fs=require('node:fs'),path=require('node:path');
const web=path.resolve(__dirname,'../../eddie');
const reader=require(web+'/vd-behavior.js');
const examples=path.resolve(web,'../.agents/skills/cheng-document-author/examples');
const data={
    rotate:['rotate @','spin @','turn @','make @ rotate','keep @ spinning','make @ go clockwise','@ rotates','revolve @','rotate @ backwards','spin @ faster','turn @ counterclockwise','@ twice as fast','@ half as fast'],
    follow:['follow my finger','make @ follow my mouse','let @ follow the pointer','drag @ with my finger','make @ track touch','move @ with touch','let @ follow cursor','@ follows my finger','make @ follow my finger'],
    blink:['blink @','make @ flash','let @ blink alternately','alternate @','fade @ in and out','make @ flicker','flash @ alternately','make @ blink','@ blinking','blink the lights on @'],
    pulse:['pulse @','increase and decrease the size of @','make @ breathe','make @ pulse','grow and shrink @','pulsate @','scale @ up and down'],
    swing:['swing @','make @ swing','rock @ from side to side','swing @ back and forth','tilt @','wiggle @'],
    flap:['flap @','make @ flap','move the wings on @','make @ beat its wings','flap the wings of @'],
    morph:['morph @','make @ morph','cycle @ between keyframes','interpolate @','blend @','change the shape of @'],
    bounce:['bounce @','move @ up and down','let @ bob','make @ float','move @ sideways','oscillate @','move @ left and right','@ bounces'],
    between:['move @ between two boxes','move @ between the markers','make @ travel between left and right','move @ between the guides','bounce @ between two squares','send @ between two circles'],
    link:['link the rod to both wheels','couple the wheels with the rod','make the connecting rod follow both wheels','keep the rod attached to the wheels','link the two crank pins','make the rod follow both wheels']
};
const cues='rotate rotates spin spinning turn revolve clockwise counterclockwise anticlockwise twice half follow follows drag track touch blink blinking flash flicker fade alternate pulse pulsate breathe grow shrink scale tilt swing rock wiggle flap beat wings morph interpolate blend keyframes bounce bounces bob float oscillate move between link couple attached'.split(' ');
const actions=Object.keys(data),terms=new Set();
let seed=19813;
function rand(){seed=seed*16807%2147483647;return seed/2147483647;}
function pick(arr){return arr[Math.floor(rand()*arr.length)];}
function shuffle(rows){
    for(let i=rows.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[rows[i],rows[j]]=[rows[j],rows[i]];}
    return rows;
}
const names=['the orange wheel','the left assembly','the two lamps','both sails','it','the ball','the smaller disk','the whole scene','my gear','the blue circle','my rotor','the large one'];
const suffix=['',' slowly',' every three seconds',' once in 5 seconds',' quickly',' over 12 seconds'];
const rows=[];
for(const [kind,templates] of Object.entries(data))for(const template of templates){
    for(let i=0;i<36;i++){
        const sentence=pick(['','please ','could you ','now '])+template.replace('@',pick(names))+pick(suffix);
        const features=reader.terms(sentence).filter(t=>t.split(' ').some(x=>cues.includes(x)||['size','finger','sideways','rod','cursor','mouse','opposite','alternately','shape','pointer','speed','down'].includes(x)));
        features.forEach(t=>terms.add(t));
        rows.push({features,j:actions.indexOf(kind)});
    }
}
const weights=Object.fromEntries([...terms].map(k=>[k,actions.map(()=>0)]));
const probabilities=z=>{const a=z.map(v=>Math.exp(v-Math.max(...z))),s=a.reduce((x,y)=>x+y);return a.map(v=>v/s);};
for(let epoch=0;epoch<12;epoch++)for(const r of shuffle(rows)){
    const prob=probabilities(actions.map((_,j)=>r.features.reduce((v,t)=>v+weights[t][j],0)));
    for(const t of r.features)weights[t]=weights[t].map((v,j)=>v*.99997+.09*((j===r.j)-prob[j]));
}
const rnd=v=>+v.toFixed(5);
for(const k of terms)weights[k]=weights[k].map(rnd);
const ranking=[];
function teach(F,req,action,id){
    const parts=reader.describe(F),answers=parts.map(p=>reader.features(p,req,action));
    const j=parts.findIndex(p=>p.id===id);
    if(j<0)throw Error(id);
    ranking.push({answers,j});
}
for(let i=0;i<300;i++){
    const [a,b]=shuffle(['Alpha','Beta','Gamma','Disk','Wheel','Ring','Sun','Hub','BigWheel','Moon']);
    const radial=pick([3,5,7,9,13]);
    const f=a+'*-'+radial+'*-35x*.5v±.5*0g*0b=Sail*-3*13y*7u*v±.5*7a+Line*-2*10y±10*2a,'+
      b+'*35x*0r*0g=Circle*-20*'+(5+i%13)+'u*v±.5*7a,Stand=Box*-4*8u*v±.5*7a';
    teach(f,'spin '+a,'rotate',a);
    teach(f,'turn the blue wheel','rotate',b);
    teach(f,'rotate the red wheel','rotate',a);
    teach(f,'rotate the sails','rotate',a);
    teach(f,'rotate the fan','rotate',a);
    teach(f,'bounce the ball','bounce',b);
    teach(f,'flash the blue ring','blink',b);
    teach(f,'pulse the square','pulse','Stand');
    teach(f,'blink the line','blink','Line');
}
for(const [file,text,action,name] of [['Mill','turn the sails','rotate','Rotor'],['Crank','swing the rod','swing','Rod'],['Wings','flap the upper wings','flap','Upper'],['Crossing','blink the light','blink','Light']]){
    const f=fs.readFileSync(path.join(examples,'D_'+file+'.txt'),'utf8').match(/F:([^;]+)/)[1];
    for(let i=0;i<50;i++)teach(f,text,action,name);
}
const owner={};
for(let epoch=0;epoch<10;epoch++)for(const r of shuffle(ranking)){
    const prob=probabilities(r.answers.map(xs=>xs.reduce((v,t)=>v+(owner[t]||0),0)));
    r.answers.forEach((xs,j)=>xs.forEach(t=>owner[t]=(owner[t]||0)*.99997+.08*((j===r.j)-prob[j])));
}
for(const k in owner)owner[k]=rnd(owner[k]);
const model={action:{classes:actions,weights,cues},owner,training:{action:rows.length,owner:ranking.length}};
fs.writeFileSync(web+'/models/behavior.js','// Generated by train_behavior.cjs\nconst VDBehaviorWeights='+JSON.stringify(model)+';\n');
console.log(model.training,owner);
