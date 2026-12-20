// Portable reader. Scope the two independent classifiers to profile and fitting words.
function everydayReader(model){
    const words=s=>s.toLowerCase().match(/[a-z0-9]+/g)||[];
    function features(s){
        const w=words(s).filter(x=>!['a','an','the','its','with','of'].includes(x));
        return [...new Set(w.concat(w.slice(1).map((x,i)=>w[i]+' '+x)))];
    }
    const scoped=(s,vocabulary)=>features(s).filter(t=>t.split(' ').every(w=>vocabulary.includes(w)));
    if(!model)return {features,scoped};
    const classify=(head,input,otherwise)=>{
        const score=Array(head.n).fill(0);
        let hit=false;
        for(const k of input){
            if(!Object.hasOwn(head.weights,k))continue;
            hit=true;
            const row=head.weights[k];
            for(let j=0;j<row.length;j+=2)score[row[j]]+=row[j+1];
        }
        return hit?score.indexOf(Math.max(...score)):otherwise;
    };
    // Signed turn transport is learned across matched training pairs. A grip, tail,
    // or other attachment is selected separately from the fitted numeric profile.
    function twistReader(model){
        const tokens=t=>t.toLowerCase().match(/[a-z]+/g)||[];
        function feats(text){
            const w=tokens(text);
            return [...new Set(w.concat(w.slice(1).map((v,i)=>w[i]+' '+v)))];
        }
        if(!model)return {feats};
        function classify(head,words,defaultId=0){
            const score=Array(head.n).fill(0);let ok=false;
            for(const word of words){
                if(!Object.hasOwn(head.weights,word))continue;
                const row=head.weights[word];ok=true;
                for(let i=0;i<row.length;i+=2)score[row[i]]+=row[i+1];
            }
            return ok?score.indexOf(Math.max(...score)):defaultId;
        }
        return (text,unturned=false)=>{
            const words=feats(text);
            const i=classify(model.family,words,-1),item=model.items[i];
            if(!item||!(' '+tokens(text).join(' ')+' ').includes(' '+item.name+' '))return null;
            const a=classify(item.shape,words.filter(w=>item.shapes.includes(w)));
            const b=classify(item.part,words.filter(w=>item.parts.includes(w)),1);
            const t=classify(model.sign,words.filter(w=>model.turns.includes(w)))?1:-1;
            const d=words.includes('slim')?42:words.includes('thick')?(model.thickDepth||66):54;
            const profile=item.profiles[a],detail=item.details[b];
            if(!profile||!detail)return null;
            const f=profile.map((v,j)=>{
                if(typeof v==='string')return v;
                let y=v[0]+d*v[1];
                if(t===1&&!unturned&&model.reverse[j])y=-y;
                return String(+y.toFixed(6)).replace(/^(-?)0\./,'$1.');
            }).join('')+','+detail;
            return {f,settings:[item.name,a,b,d,t],key:item.name.replaceAll(' ','-'),name:item.name,style:'outline',casual:true};
        };
    }
    // Local classifier for the direction of a part mention. Labels are fitted using
    // complete admitted shapes. Numeric fields and native geometry stay frozen.
    function speech(model){
     const words=s=>s.toLowerCase().match(/[a-z0-9]+|[.,;]/g)||[];
     function cues(text){
       const w=words(text).filter(x=>!['a','an','the','its','my','this','that','please'].includes(x));
       const n=w.indexOf('focus');
       const left=w.slice(Math.max(0,n-3),n),right=w.slice(n+1,n+4);
       return ['bias',...left.map((t,i)=>(i-left.length)+' '+t),...right.map((t,i)=>(i+1)+' '+t),'L '+left.slice(-2).join(' '),'R '+right.slice(0,2).join(' ')];
     }
     if(!model)return {cues};
     function score(feats){
        const delta=[0,0];
        for(const f of feats){
          const r=model.head.weights[f]||[];
          for(let i=0;i<r.length;i+=2)delta[r[i]]+=r[i+1];
        }return delta[1]-delta[0];
     }
     return text=>{
        const line=' '+words(text).join(' ')+' ';
        const hits=model.names.filter(k=>line.includes(' '+k+' '));
        if(hits.includes('birthday cake')&&hits.includes('candle'))hits.splice(hits.indexOf('candle'),1);
        if(hits.length!==1)return null;
        const key=hits[0],rec=model.items[key];
        const normalized=line.replace(' '+key+' ',' ');
        const styles=rec.styles.map(t=>normalized.includes(' '+t+' '));
        if(styles.every(Boolean))return null;
        const style=styles[1]?1:0,mentions=[];
        const stream=words(normalized),converted=[];
        for(let i=0;i<stream.length;){
           const term=rec.terms.find(t=>t.w.every((v,j)=>v===stream[i+j]));
           if(!term){converted.push(stream[i++]);continue;}
           mentions.push({j:converted.length,id:term.id});
           converted.push('other');i+=term.w.length;
        }
        if(!mentions.length)return null;
        let sum=0;
        for(const {j,id}of mentions){
            const q=converted.slice();q[j]='focus';
            sum+=(id===1?1:-1)*score(cues(q.join(' ')));
        }
        if(Math.abs(sum)<.5)return null;
        const b=Number(sum>0);
        return [key,style,b,78];
     };
    }
    // Explicit trigonometry supplies candidate variables, while regression selects
    // the variable and calibrates the slope for each numeric token in the F value.
    function radialReader(model){
      function basis(n,d){
        const u=(1-d/100)*Math.sin(Math.PI/n),y=(1-d/100)*Math.cos(Math.PI/n);
        return [n,u,y,(1-y)/u];
      }
      function features(text){
        const tokens=text.toLowerCase().match(/[a-z]+/g)||[];
        return [...new Set(tokens.concat(tokens.slice(1).map((w,i)=>tokens[i]+' '+w)))];
      }
      if(!model)return {basis,features};
      function classify(head,w,fallback){
        const scores=Array(head.n).fill(0);let count=0;
        for(const t of w){
          if(!Object.hasOwn(head.weights,t))continue;
          count++;
          const row=head.weights[t];
          for(let j=0;j<row.length;j+=2)scores[row[j]]+=row[j+1];
        }
        return count?scores.indexOf(Math.max(...scores)):fallback;
      }
      return (text,constant=false)=>{
        const terms=features(text),item=model.items[classify(model.subject,terms,-1)];
        if(!item||!terms.includes(item.name))return null;
        const a=classify(item.style,terms.filter(w=>item.shapes.includes(w)),0);
        const b=classify(item.part,terms.filter(w=>item.parts.includes(w)),1);
        if(!item.profiles[a]||!item.details[b])return null;
        const number=text.toLowerCase().match(/\b(\d+|five|six|seven|eight|nine)\b/g)||[];
        const n=number.length===0?7:({five:5,six:6,seven:7,eight:8,nine:9}[number[0]]||Number(number[0]));
        if(n<5||n>9||number.length>1)return null;
        const d=terms.includes('soft')?10:terms.includes('sharp')?30:20;
        const x=basis(n,constant?10:d);
        const body=item.profiles[a].map(v=>typeof v==='string'?v:String(+((v[1]+x[v[0]]*v[2]).toFixed(6))).replace(/^(-?)0\./,'$1.')).join('');
        return {key:item.name.replaceAll(' ','-'),name:item.name,settings:[item.name,a,b,d,n],style:'outline',casual:true,f:body+','+item.details[b]};
      };
    }
    const fluted=model.radial&&radialReader(model.radial);
    // Signed turn transport is learned across matched training pairs. A grip, tail,
    // or other attachment is selected separately from the fitted numeric profile.
    function unevenReader(model){
        const tokens=t=>t.toLowerCase().match(/[a-z]+/g)||[];
        function feats(text){
            const w=tokens(text);
            return [...new Set(w.concat(w.slice(1).map((v,i)=>w[i]+' '+v)))];
        }
        if(!model)return {feats};
        function classify(head,words,defaultId=0){
            const score=Array(head.n).fill(0);let ok=false;
            for(const word of words){
                if(!Object.hasOwn(head.weights,word))continue;
                const row=head.weights[word];ok=true;
                for(let i=0;i<row.length;i+=2)score[row[i]]+=row[i+1];
            }
            return ok?score.indexOf(Math.max(...score)):defaultId;
        }
        return (text,unturned=false,low=false)=>{
            const words=feats(text);
            const signed=model.depths?feats(text.replace(/low profile|high top/gi,'')):words;
            const i=classify(model.family,words,-1),item=model.items[i];
            if(!item||!(' '+tokens(text).join(' ')+' ').includes(' '+item.name+' '))return null;
            const a=classify(item.shape,words.filter(w=>item.shapes.includes(w)));
            const b=classify(item.part,words.filter(w=>item.parts.includes(w)),1);
            const t=classify(model.sign,words.filter(w=>model.turns.includes(w)))?1:-1;
            const c=classify(model.crown,signed.filter(w=>model.levels.includes(w)),1)?1:-1;
            const depth=model.depths||[46,64,82];
            const d=depth[words.includes('slim')?0:words.includes('thick')?2:1];
            const profile=item.profiles[a],detail=item.details[b];
            if(!profile||!detail)return null;
            const f=profile.map((v,j)=>{
                if(typeof v==='string')return v;
                let y=v[0]+d*v[1];
                if(t===1&&!unturned&&model.reverse[j])y=model.depths?y+model.reverse[j]:-y;
                if(c===1&&!low&&model.raise[j])y=model.depths?y+model.raise[j]:-y;
                return String(+y.toFixed(6)).replace(/^(-?)0\./,'$1.');
            }).join('')+','+detail;
            return {f,settings:[item.name,a,b,d,t,c],key:item.name.replaceAll(' ','-'),name:item.name,style:'outline',casual:true};
        };
    }
    const contours=model.contours&&unevenReader(model.contours);
    const asymmetric=model.uneven&&unevenReader(model.uneven);
    const curved=model.arcs&&twistReader(model.arcs);
    const section=model.twisted&&twistReader(model.twisted);
    const clause=model.spoken&&speech(model.spoken);
    const extra=model.tabletop&&everydayReader(model.tabletop);
    // Collapse similar requests across objects into local context around each fitting.
    // The learned head decides which mention is wanted, not the lexical matcher.
    function mentions(text,names){
        const tokens=text.toLowerCase().replace(/\brecord player\b/g,'').match(/[a-z]+|[,.;]/g)||[],tags=names.map(s=>s.split(' '));
        const ids=tokens.map(w=>tags.findIndex(tag=>tag.includes(w)));
        const marks=[];
        let last=-2;
        for(let i=0;i<tokens.length;i++){
            if(ids[i]<0)continue;
            const prev=marks.at(-1);
            if(prev&&prev.id===ids[i]&&i-last===1)prev.end=i;
            else marks.push({start:i,end:i,id:ids[i]});
            last=i;
        }
        if(marks.length!==2||marks[0].id===marks[1].id)return null;
        const keys=[];
        for(const [j,r] of marks.entries()){
            const near=tokens.slice(Math.max(j?marks[0].end+1:0,r.start-5),r.start)
                .filter(w=>!['the','a','an','any','its','my'].includes(w));
            for(let n=1;n<=Math.min(near.length,3);n++){
                keys.push(j+'@'+n+' '+near.at(-n),j+' '+near.at(-n));
            }
            if(near.length>=2)keys.push(j+' '+near.slice(-2).join(' '));
        }
        return {keys:[...new Set(keys)],order:marks.map(m=>m.id)};
    }
    // Each mention contributes its own local evidence for a lower or upper profile.
    function shellMentions(text,dictionary){
        const words=text.toLowerCase().replace(/[-_]/g,' ').match(/[a-z0-9]+|[.,;!?]/g)||[];
        const hits=[];
        for(let i=0;i<words.length;i++){
            const two=words.slice(i,i+2).join(' ');
            const size=dictionary.includes(two)?2:dictionary.includes(words[i])?1:0;
            if(!size)continue;
            const phrase=words.slice(i,i+size).join(' '),keys=[];
            for(const sign of [-1,1]){
                let distance=0;
                for(let j=sign<0?i-1:i+size;j>=0&&j<words.length&&distance<4;j+=sign){
                    const word=words[j];
                    if(/[.,;!?]/.test(word)||dictionary.includes(word))break;
                    if(['is','an','a','the','my','its','be','should','it','of','in'].includes(word))continue;
                    distance++;
                    keys.push(word,sign*distance+' '+word);
                }
            }
            hits.push({phrase,keys:[...new Set(keys)]});
            i+=size-1;
        }
        return hits;
    }
    function shellPair(text,head){
        const mentions=shellMentions(text,head.dictionary);
        if(mentions.length!==2)return null;
        const score=(weights,keys)=>{
            let delta=0;
            for(const k of keys){
                const row=Object.hasOwn(weights,k)?weights[k]:[];
                for(let i=0;i<row.length;i+=2)delta+=row[i]===1?row[i+1]:-row[i+1];
            }
            return delta;
        };
        const profiles=mentions.map(x=>score(head.profile.weights,[x.phrase]));
        if(profiles.some(v=>!v))return null;
        const roles=mentions.map(x=>score(head.owner.weights,x.keys));
        if(roles[0]===roles[1]&&profiles[0]*profiles[1]<0)return null;
        if(roles[0]>roles[1])profiles.reverse();
        return profiles.map(v=>+(v>0));
    }
    function splitShell(text,angle,head,geometry){
        const pair=shellPair(text,head);
        if(!pair)return null;
        const item=geometry.items[classify(geometry.subject,features(text),-1)];
        if(!item||!text.includes(item.name))return null;
        const [a,h]=pair,b=classify(item.fitting,scoped(text,item.partWords),0);
        const d=/\bshallow\b/.test(text)?7:/\bdeep\b/.test(text)?11:9;
        const tray=item.profiles[a],lid=item.profiles[h],part=item.parts[b];
        if(!tray||!lid||!part)return null;
        const rad=angle*Math.PI/180;
        const x=[d,angle,d*Math.sin(rad),d*Math.cos(rad)];
        const decode=form=>form.map(v=>typeof v==='string'?v:String(+((v[1]+v[2]*x[v[0]]).toFixed(6))).replace(/^(-?)0\./,'$1.')).join('');
        const groups=decode(tray).split(',');
        groups[1]=decode(lid).split(',')[1];
        return {f:groups.concat(part).join(','),name:item.name,key:item.name.replaceAll(' ','-'),
            settings:[item.name,a,b,d,angle,h],casual:true,hinged:true};
    }
    // Twisted sections use a repeated parent. Its half-turn and t spread
    // mirror the rails around the height of each individual station.
    // Fitted stations carry (x, centerline, beam, height per percent, twist per degree).
    // Heights are linear. Rotating coordinates first and then interpolating them
    // would contract a section as the grip turns.
    function jointTool(model,input) {
        const s=input.toLowerCase().replace(/^ml_/,'').replaceAll('_',' ');
        const terms=s.match(/[a-z]+/g)||[];
        function role(head){
            let scores=Array(head.n).fill(0),found=false;
            for(const w of new Set(terms)){
                const row=head.weights[w];
                if(!row)continue;
                found=true;
                for(let i=0;i<row.length;i+=2)scores[row[i]]+=row[i+1];
            }
            return found?scores.indexOf(Math.max(...scores)):-1;
        }
        const grip=role(model.grip),blade=role(model.blade);
        if(grip<0||blade<0)return null;
        const numbers=s.match(/[-+−]?\d*\.?\d+(?=\s*(?:percent\b|%))/g)||[];
        const angles=s.match(/[-+−]?\d*\.?\d+(?=\s*(?:degrees?\b|°))/g)||[];
        if(numbers.length>1||angles.length!==1||/\bleft\b/.test(s)&&/\bright\b/.test(s))return null;
        const height=Number(numbers[0]||95);
        let angle=Number(angles[0].replace('−','-'));
        if(/\bleft\b/.test(s))angle=-Math.abs(angle);
        if(!Number.isInteger(height)||height<65||height>125||!Number.isInteger(angle)||Math.abs(angle)>45)return null;
        const tip=model.ends[blade],profile=model.frames[grip];
        const name=tip.name;
        if(model.families.some(n=>n!==name&&terms.includes(n)))return null;
        const num=x=>String(+x.toFixed(7)).replace(/^(-?)0\./,'$1.');
        const field=(x,k)=>+num(x)?'*'+num(x)+k:'';
        const crown=[],port=[],hoops=[];
        for(const [j,[x,y,w,f,k]]of profile.entries()){
            const suffix=String.fromCharCode(65+j),h=f*height,v=k*angle;
            const c=Math.cos(v*2*Math.PI),z=Math.sin(v*2*Math.PI);
            const point=(dy,dz)=>suffix+field(x,'x')+field(dy,'y')+field(dz,'z')+field(y,'u');
            crown.push('C'+point(h*c,h*z));
            port.push('P'+point(-w*z,w*c));
            hoops.push('Band'+suffix+field(x,'x')+field(y,'y')+'*.25w'+field(v,'v')+'=Rim*-16'+field(w,'u')+field(1-h/w,'t')+'*v±.5*3a');
        }
        const rail=profile.some(p=>p[1])?model.offset:model.centered;
        const f=['Spine*0='+crown.concat(port).join('+'),rail,...hoops,tip.f].join(',');
        return {f,name,key:name,settings:[name,grip,tip.part,height,angle],flight:true,casual:true};
    }
    function sectionedObject(text,head,sections=['level','twisted']){
        const item=head.items[classify(head.subject,features(text),-1)];
        if(!item||!text.includes(item.name))return null;
        const hits=text.match(/[-+−]?[\d.]+(?=\s*(?:percent\b|%))/g);
        const height=hits?hits.length===1&&/^\d+$/.test(hits[0])?+hits[0]:0:95;
        if(height<65||height>125)return {error:'Use a whole percentage from 65 to 125.'};
        const a=classify(item.style,scoped(text,item.styleWords),0);
        const b=classify(item.fitting,scoped(text,item.partWords),0);
        const h=classify(head.roll,scoped(text,sections),0);
        const body=item.profiles[a][h],part=item.parts[b];
        if(!body||!part)return {error:'Unavailable body or attachment.'};
        const f=body.map(v=>typeof v==='string'?v:String(+((v[0]+v[1]*height).toFixed(6))).replace(/^(-?)0\./,'$1.')).join('');
        return {f:f+','+part,name:item.name,key:item.name,settings:[item.name,a,b,height,h],
            flight:true,casual:true};
    }
    // Opening angles use explicit degrees. The part, style and numeric F
    // slots are fitted separately on complete, size-qualified constructions.
    function opening(text){
        const {items,subject,intent}=model.hinges;
        const item=items[classify(subject,features(text),-1)];
        if(!item||!text.includes(item.name))return null;
        const hits=text.match(/[-+−]?[\d.]+(?=\s*(degrees?\b|°))/g);
        const angle=hits?.length===1&&/^\d+$/.test(hits[0])?+hits[0]:0;
        if(angle<39||angle>117)return {error:'Use one opening angle from 39 to 117 degrees.'};
        if(model.shells&&shellMentions(text,model.roles.dictionary).length){
            if(angle<44||angle>114)return {error:'Use an opening angle from 44 to 114 degrees for mixed shells.'};
            return splitShell(text,angle,model.roles,model.shells)||
                {error:'Describe both shapes, e.g. faceted base and oval lid.'};
        }
        const a=classify(item.style,scoped(text,item.styleWords),0);
        const pair=mentions(text,item.terms);
        const b=pair?pair.order[classify(intent,pair.keys,-1)]:
            classify(item.fitting,scoped(text,item.partWords),0);
        const d=/\bshallow\b/.test(text)?7:/\bdeep\b/.test(text)?10:8.5;
        const form=item.profiles[a],part=item.parts[b];
        if(!form||!part)return {error:'This hinge or fitting has no trained profile.'};
        const rad=angle*Math.PI/180;
        const x=[d,angle,d*Math.sin(rad),d*Math.cos(rad)];
        const body=form.map(v=>typeof v==='string'?v:String(+((v[1]+v[2]*x[v[0]]).toFixed(6))).replace(/^(-?)0\./,'$1.')).join('');
        return {f:body+','+part,name:item.name,key:item.name.replaceAll(' ','-'),
            settings:[item.name,a,b,d,angle],casual:true,hinged:true};
    }
    // A variation only owns explicit requests for its learned style.
    // Keep bare nouns, earlier wordings and contrastive edits on their original routes.
    const variations=(model.variations||[]).map(pack=>[pack.styles,everydayReader(pack)]);
    const subjects=model.tabletop?.items.map(item=>item.name);
    return text=>{
        if(text===null)return extra?model.menu.concat(extra(null),model.twistMenu,
            ...variations.map(([,reader])=>reader(null))):model.menu;
        if(model.instruments&&/\b(?:violin|banjo|electric bass)\b/i.test(text)){
            const horizontal=model.horizontalStrings&&/\b(?:smooth|faceted|horizontal|lying down)\b/i.test(text);
            const instrument=horizontal?
                sectionedObject(text.toLowerCase(),model.horizontalStrings,['faceted','smooth']):
                sectionedObject(text.toLowerCase(),model.instruments,['flat','arched']);
            if(instrument)return instrument;
        }
        if(model.jointTool&&/\b(?:handle|grip|shaft)\b/i.test(text)&&
            /\b(?:claw|peen|blade|spike|chisel)\b/i.test(text)){
            const query=/\d\s*(?:degrees?\b|°)/i.test(text)?text:
                text+(/\btwisted\b/i.test(text)?' 45 degrees':' 0 degrees');
            const joined=jointTool(model.jointTool,query);
            if(joined)return joined;
            if(/\d\s*(?:degrees?\b|°)/i.test(text))return {error:'Use a grip style, a compatible tool head and a twist from −45 to 45 degrees.'};
        }
        if(model.tools&&/\b(?:hammer|hatchet|pickaxe)\b/i.test(text)){
            const tool=sectionedObject(text.toLowerCase(),model.tools);
            if(tool)return tool;
        }
        if(model.flight&&/\b(?:glider|submarine|shark)\b/i.test(text)){
            const flight=sectionedObject(text.toLowerCase(),model.flight);
            if(flight)return flight;
        }
        if(model.hinges&&/\d\s*(?:degrees?\b|°)/i.test(text)){
            const part=opening(text.toLowerCase());
            if(part)return part;
        }
        if(variations.length){
            const request=words(text).join(' ').replace(/^outlines? +/,'');
            const phrase=' '+request+' ';
            for(const [styles,reader] of variations){
                const shape=reader(request);
                if(shape&&styles[shape.name]?.some(s=>phrase.includes(' '+s+' ')))return {...shape,variation:true};
            }
        }
        if(fluted){
            const noun=words(text).join(' ').replace(/^outlines? +/,'');
            const key=model.radialNames.find(n=>(' '+noun+' ').includes(' '+n+' '));
            if(key&&(key===noun||/\b(?:ribs?|ribbed|fluted?|flutes|grooves?)\b/.test(noun))){
                const object=fluted(noun);
                if(object&&object.name===key)return object;
            }
        }
        if(asymmetric){
            const raw=words(text).join(' ').replace(/^outlines? +/,'');
            const noun=Object.hasOwn(model.unevenAliases,raw)?model.unevenAliases[raw]:raw;
            const key=model.unevenNames.find(n=>(' '+noun+' ').includes(' '+n+' '));
            if(key&&contours&&(noun===key||model.contourTerms[key].some(t=>(' '+noun+' ').includes(' '+t+' ')))){
                const item=contours(noun);
                if(item&&item.name===key)return item;
            }
            if(key&&(key===noun||/\b(?:roll|rolling|crown|lift|raise|upper|lower)\b/.test(noun))){
                const item=asymmetric(noun);
                if(item&&item.name===key)return item;
            }
        }
        if(curved){
            const noun=words(text).join(' ').replace(/^outlines? +/,'');
            const key=model.arcNames.find(n=>(' '+noun+' ').includes(' '+n+' '));
            if(key&&(key===noun||/\b(?:bend|bending|curve|left|right|leftward|rightward|clockwise|counterclockwise)\b/.test(noun))){
                const item=curved(noun);
                if(item&&item.name===key)return {...item,rails:true};
            }
        }
        if(section){
            const noun=words(text).join(' ').replace(/^outlines? +/,'');
            const key=model.twistNames.find(n=>(' '+noun+' ').includes(' '+n+' '));
            if(key&&(key===noun||/\b(?:turn|turned|twist|tilt|left|right|clockwise|counterclockwise)\b/.test(noun))){
                const body=section(noun);
                if(body)return body;
            }
        }
        if(extra&&subjects.some(n=>(' '+words(text).join(' ')+' ').includes(' '+n+' '))){
            const shape=extra(text);
            const contrast=/\b(?:not|rather than|instead of|in place of|omit|without|avoid)\b/i.test(text);
            if(shape&&!contrast)return shape;
            // Keep old simple names and detailed outline commands stable.
            if(clause&&!/\b(?:shallow|fuller|turn|rotate|spin|mesh|wireframe)\b/i.test(text)&&
                    (contrast||!/^outlines?\b/i.test(text))){
                const choice=clause(text);
                if(choice){
                    const [name,a,b]=choice;
                    const [styles,parts]=model.clauseNames[name];
                    const decoded=extra(styles[a]+' '+name+' with '+parts[b]);
                    if(decoded)return decoded;
                }
            }
            if(shape)return shape;
        }
        const tokens=words(text);
        // Keep explicit variant requests with the learned profile and part heads.
        const noun=tokens.join(' ');
        if(model.shortNames&&Object.hasOwn(model.shortNames,noun)&&!model.items.some(x=>x.name===noun)){
            const [pack,request]=model.shortNames[noun];
            return {pack,request};
        }
        if(!tokens.every(w=>model.known.includes(w)))return null;
        const which=classify(model.subject,features(text),-1);
        const item=model.items[which];
        if(!item||!(' '+tokens.join(' ')+' ').includes(' '+item.name+' '))return null;
        // Leave explicit outline adjectives belonging to other subjects
        // with the original outline reader, even if known elsewhere.
        if(tokens[0]==='outline'&&!model.shortNames&&!model.profileDepths){
            const valid=new Set(['outline','a','an','the','with','and','of','shallow','fuller',
                ...words(item.name),...item.styleWords,...item.partWords]);
            if(tokens.some(w=>!valid.has(w)))return null;
        }
        const a=classify(item.style,scoped(text,item.styleWords),0);
        const b=classify(item.fitting,scoped(text,item.partWords),1);
        const depth=model.profileDepths||[66,78,90];
        const d=depth[tokens.includes('shallow')?0:tokens.includes((model.shortNames||model.profileDepths)?'deep':'fuller')?2:1];
        const base=item.profiles[a],part=item.parts[b];
        if(!base||!part)return null;
        const body=base.map(v=>typeof v==='string'?v:String(+((v[0]+v[1]*d).toFixed(7))).replace(/^(-?)0\./,'$1.')).join('');
        return {f:body+','+part,name:item.name,key:item.name.replaceAll(' ','-'),style:'outline',
            settings:[item.name,a,b,d],casual:true};
    };
}
module.exports=everydayReader;
