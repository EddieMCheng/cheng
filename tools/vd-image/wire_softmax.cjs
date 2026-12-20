// Sparse multinomial logistic regression for the offline wire readers.
let seed=3637;
const random=()=>{seed=seed*16807%2147483647;return seed/2147483647};
function train(rows,n,epochs){
    const map=new Map();
    const records=rows.map(([features,label])=>[features.map(k=>{
        if(!map.has(k))map.set(k,new Float64Array(n));
        return map.get(k);
    }),label]);
    const scores=new Float64Array(n),loss=[];
    for(let epoch=0;epoch<epochs;epoch++){
        for(let i=records.length-1;i>0;i--){
            const j=Math.floor(random()*(i+1));
            [records[i],records[j]]=[records[j],records[i]];
        }
        let sum=0;
        const rate=.32/(1+epoch*.18);
        for(const [inputs,label] of records){
            scores.fill(0);
            for(const row of inputs)for(let k=0;k<n;k++)scores[k]+=row[k];
            let den=0;
            for(let k=0;k<n;k++)den+=scores[k]=Math.exp(scores[k]);
            sum-=Math.log(scores[label]/den);
            for(let k=0;k<n;k++)scores[k]=rate*((k===label?1:0)-scores[k]/den);
            for(const row of inputs)for(let k=0;k<n;k++)row[k]=row[k]*.99997+scores[k];
        }
        loss.push(+(sum/records.length).toFixed(6));
    }
    const weights=Object.create(null);
    for(const [term,row] of map){
        const kept=[];
        for(let k=0;k<n;k++)if(Math.abs(row[k])>.025)kept.push(k,+row[k].toFixed(4));
        if(kept.length)weights[term]=kept;
    }
    return {n,weights,loss};
}
module.exports=train;
