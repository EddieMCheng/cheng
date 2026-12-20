// Shared feature extraction for the trainer and the offline JS worker.
function wireReader(model) {
    const stop=new Set('a an of and to me my this the show make create model draw please render build in wire wireframe wireframes 3d three dimensional view sketch it outline mesh for can you'.split(' '));
    function tokens(s){return s.toLowerCase().match(/[a-z0-9]+/g)||[]}
    function subject(request){
        const words=tokens(request.replace(/\bcan you\b/gi,'')).filter(w=>!stop.has(w)||w==='can');
        const pairs=words.slice(1).map((w,i)=>words[i]+' '+w);
        return [...new Set([...words,...pairs])];
    }
    function slot(request,parts,index){
        const text=request.toLowerCase().replace(/[-_]/g,' ');
        // Replace *both* accessory phrases before extracting local context.
        let s=text;
        for(const [j,part] of parts.entries()){
            const root=part.replace(/s$/,'');
            s=s.replace(new RegExp('\\b'+root+'s?\\b','g'),j===index?'targetpart':'otherpart');
        }
        const words=s.match(/[a-z0-9]+|[.;,!?]/g)||[];
        const p=words.lastIndexOf('targetpart');
        if(p<0)return ['missing'+index];
        let left=words.slice(0,p),right=words.slice(p+1);
        const boundary=w=>/^[.,;!?]$|^(but|otherpart|and|instead|while|yet|also)$/.test(w);
        let i=left.length;
        while(i&&!boundary(left[i-1]))i--;
        left=left.slice(i).filter(w=>!['a','an','the','its','both','my','their'].includes(w)).slice(-3);
        right=right.slice(0,right.findIndex(boundary)<0?3:right.findIndex(boundary)).slice(0,3);
        return [...new Set(['mentioned',...left.map(w=>'before '+w),...right.map(w=>'after '+w)])];
    }
    function designTerms(text){
        return subject(text.replace(/\b(detailed|designer|crease|creases|clean|edges?|triangles?|triangulated|full)\b/gi,' '));
    }
    if(!model)return {subject,slot,designTerms};
    function classify(head,terms){
        const scores=new Float64Array(head.n);
        let hits=0;
        for(const term of terms){
            if(!Object.hasOwn(head.weights,term))continue;
            hits++;
            const row=head.weights[term];
            for(let j=0;j<row.length;j+=2)scores[row[j]]+=row[j+1];
        }
        const best=Math.max(...scores),id=scores.indexOf(best);
        scores[id]=-Infinity;
        return {id,hits,margin:best-Math.max(...scores)};
    }
    if(model.design)return text=>{
        if(text===null)return model.objects.map(({names,programs})=>[names[0],...Object.keys(programs)]);
        const terms=designTerms(text),choice=classify(model.body,terms);
        const {key,names,programs}=model.objects[choice.id];
        if(!choice.hits||choice.margin<.45||!terms.some(t=>model.subjects.includes(t)))
            throw Error('Try mesh chair, mesh laptop or a detailed mesh from the examples.');
        const style=/\b(crease|creases|clean)\b/i.test(text)?'creases':
            /\b(triangles?|triangulated|full)\b/i.test(text)?'all':(programs.all?'all':'creases');
        if(!programs[style])throw Error('That edge style is unavailable. Try mesh '+names[0]+'.');
        return {key,name:names[0],style,f:programs[style],margin:choice.margin};
    };
    return text=>{
        if(text===null)return model.objects.map(o=>[o.names[0],...o.parts.filter(p=>p.f).map(p=>p.name)]);
        const choice=classify(model.body,subject(text));
        if(!choice.hits||choice.margin<.45)throw Error('Name one object, for example a chair, a bicycle or a teapot.');
        const {key,names:aliases,body,parts}=model.objects[choice.id];
        const fragments=[body],names=parts.map(p=>p.name),roles=body.split(',').map(()=>'');
        let mask=0;
        for(const [i,p] of parts.entries()){
            if(p.f&&classify(model.detail,slot(text,names,i)).id===1){
                mask+=1<<i;fragments.push(p.f);
                roles.push(...p.f.split(',').map(()=>p.name));
            }
        }
        const phrase=' '+tokens(text).join(' ')+' ';
        const named=aliases.some(s=>phrase.includes(' '+s+' '));
        return {key,mask,named,roles,f:fragments.join(','),margin:choice.margin};
    };
}
module.exports=wireReader;
