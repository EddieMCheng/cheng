// The same feature extraction and interpolation run in Node and in a browser worker.
function outlineReader(model){
    function terms(text){
        const words=text.toLowerCase().replace(/\b(two|three|four)\b/g,s=>({two:2,three:3,four:4})[s])
            .match(/[a-z]+|\d+/g)||[];
        const features=[...words];
        for(let i=1;i<words.length;i++)features.push(words[i-1]+' '+words[i]);
        return [...new Set(features)];
    }
    function render(part,n){
        let slot=0;
        return part.form.replace(/@/g,()=>{
            const [m,c]=part.lines[slot++];
            return String(m*n+c);
        });
    }
    if(!model)return {terms,render};
    function select(head,features,fallback){
        const scores=new Float64Array(head.n);
        let matched=false;
        for(const word of features){
            if(!Object.hasOwn(head.weights,word))continue;
            const row=head.weights[word];
            for(let i=0;i<row.length;i+=2)scores[row[i]]+=row[i+1];
            matched=true;
        }
        return matched?scores.indexOf(Math.max(...scores)):fallback;
    }
    // Keep established single-object requests in the original head. A new
    // structure requires a matching noun and any required style qualifier.
    function dimensioned(text,tokens){
        const {objects,subject,width,height}=model.proportions;
        const has=word=>tokens.includes(word);
        const item=objects[select(subject,tokens,-1)];
        // An hourglass vase describes a profile, not a sand timer.
        if(item?.key==='timer'&&tokens.includes('vase'))return null;
        if(!item||!item.nouns.some(has)||(item.cues.length&&!item.cues.some(has)))return null;
        const {key,name,range,detail,forms}=item;
        const [left,right,low,high]=range;
        const label=select(detail,tokens,0);
        const pair=text.match(/\b(\d+)\s*[x×]\s*(\d+)\b/i);
        function amount(first,second,head,min,max,index){
            const raw=pair?.[index]??text.match(first)?.[1]??text.match(second)?.[1];
            if(raw!==undefined)return Number(raw);
            const choice=select(head,tokens,-1);
            return choice===-1?(min+max)/2:choice?max:min;
        }
        const w=amount(/\b(\d+)\s*(?:units?\s*)?(?:wide|across)\b/i,/\bwidth\s*(?:of\s*)?(\d+)\b/i,width,left,right,1);
        const h=amount(/\b(\d+)\s*(?:units?\s*)?(?:tall|high)\b/i,/\bheight\s*(?:of\s*)?(\d+)\b/i,height,low,high,2);
        if(w<left||w>right||h<low||h>high)
            throw Error('Try '+name+' from '+left+' to '+right+' wide and '+low+' to '+high+' high.');
        const part=forms[label];
        let slot=0;
        const f=part.pattern.replace(/@/g,()=>{
            const [origin,dx,dy]=part.slots[slot++];
            const value=origin+dx*(w-left)/(right-left)+dy*(h-low)/(high-low);
            return String(Math.round(value*1e6)/1e6).replace(/^(-?)0\./,'$1.');
        });
        return {key,name,style:'outline',width:w,height:h,variant:label,f};
    }
    // Omit measurements from classification, e.g. a dimension of 3 never
    // implies a three-slat chair and a size separator never implies X legs.
    function profile(text){
        const {objects,subject,adjectives}=model.profiles;
        const triplet=text.match(/\b(\d+)\s*[x×]\s*(\d+)\s*[x×]\s*(\d+)\b/i);
        const tokens=terms(text.replace(triplet?.[0]||'',' ').replace(/\d+/g,' '));
        const obj=objects[select(subject,tokens,-1)];
        if(!obj||!obj.nouns.some(x=>tokens.includes(x)))return null;
        const {key,name,detail,ranges,forms}=obj;
        if(!triplet&&['greenhouse','table','chair'].includes(key)&&
            !/\b(depth|deep|shallow|radius|bevel|chamfer)\b/i.test(text))return null;
        const pair=triplet||text.match(/\b(\d+)\s*[x×]\s*(\d+)\b/i);
        const explicit=[
            pair?.[1]??text.match(/\b(\d+)\s*(?:wide|across)\b/i)?.[1]??text.match(/\bwidth\s*(?:of\s*)?(\d+)/i)?.[1],
            pair?.[2]??text.match(/\b(\d+)\s*(?:high|tall)\b/i)?.[1]??text.match(/\bheight\s*(?:of\s*)?(\d+)/i)?.[1],
            triplet?.[3]??text.match(/\b(\d+)\s*deep\b/i)?.[1]??text.match(/\bdepth\s*(?:of\s*)?(\d+)/i)?.[1],
            text.match(/\b(?:radius|chamfer|bevel)\s*(?:of\s*)?(\d+)/i)?.[1]
        ];
        const dims=ranges.map(([lo,hi],i)=>{
            if(explicit[i]!==undefined)return Number(explicit[i]);
            const choice=select(adjectives[i],tokens,-1);
            return choice===-1?(lo+hi)/2:choice?hi:lo;
        });
        if(key==='table'&&tokens.includes('square')&&!explicit[2])dims[2]=dims[0];
        const fields=['width','height','depth',key==='table'?'bevel':'radius'];
        for(const [i,[lo,hi]] of ranges.entries())if(dims[i]<lo||dims[i]>hi)
            throw Error('Try '+name+' '+fields[i]+' from '+lo+' to '+hi+'.');
        const variant=select(detail,tokens,0),form=forms[variant];
        const scale=dims.map((v,i)=>(v-ranges[i][0])/((ranges[i][1]-ranges[i][0])||1));
        let index=0;
        const f=form.pattern.replace(/@/g,()=>{
            const coeff=form.slots[index++];
            const v=scale.reduce((s,t,i)=>s+t*coeff[i+1],coeff[0]);
            return String(Math.round(v*1e6)/1e6).replace(/^(-?)0\./,'$1.');
        });
        const [width,height,depth,radius]=dims;
        return {key,name,style:'outline',width,height,depth,radius,variant,f};
    }
    // Two-dimensional measurements play different roles on a building and a vessel.
    // Keep part and subject words separate from the numbers in the size request.
    function boatTerms(text){
        const clean=text.toLowerCase().replace(/\d+\s*x\s*\d+|\d+\s*(?:deep|depth|across|wide)/g,' ');
        const words=clean.match(/[a-z]+|[.!?,;]/g)||[];
        const sw=new Set(['an','the','a','my','on','with','for','please','its','and','of']);
        const out=[];
        let sign='',left=0;
        for(const [i,w]of words.entries()){
            if(w.match(/^[.!?,;]$/)||['but','and','with','keep','use','add','fit','want'].includes(w)){sign='';left=0;}
            if(['no','lose','without','remove','omit','replace','drop','skip','instead','rather'].includes(w)){sign='!';left=3;continue;}
            if(w.length<2||sw.has(w))continue;
            out.push(sign+w,sign+w+' '+words[i+1]);
            if(w.length>4)for(let n=0;n<=w.length-4;n++)out.push(sign+'#'+w.slice(n,n+4));
            if(left>0&&!--left)sign='';
        }
        return [...new Set(out)];
    }
    function hullTerms(text,head){
        const words=text.toLowerCase().replace(/\b\d+\s*[x×]\s*\d+\b/g,' ')
            .replace(/\b\d+\s*(?:deep|depth|across|wide)/g,' ').match(/[a-z]+/g)||[];
        // A bow or deck adjective alone must never steer the hull section.
        if(!words.some(word=>(word==='bottom'||Object.hasOwn(head.weights,word)) &&
            !/^(?:no|avoid|not|but|skip|choose|over|curved|shaped|straight|broad|narrow)$/.test(word)))return [];
        const terms=new Set();
        for(let n=1;n<=4;n++)
            for(let i=0;i+n<=words.length;i++)terms.add(words.slice(i,i+n).join(' '));
        return [...terms];
    }
    // Transfer the learned appliance rim to travel bodies. Preserve profile
    // heights and attach longitudinal lines at the four half-rim tangents.
    function tangentSection(shell,form,w,h,diameter){
        const fmt=x=>String(Math.round(x*1000)/1000).replace(/^(-?)0\./,'$1.');
        let slot=0;
        const rim=form.pattern.replace(/@/g,()=>{
            const [a,b,c,r]=form.slots[slot++];
            return fmt(a+b*w+c*h+r*diameter);
        });
        const pts=rim.split('=')[1].split('+').map(s=>['x','z'].map(axis=>
            Number(s.split('*').find(v=>v.endsWith(axis)).slice(0,-1))));
        const [key,...loops]=shell.split(',');
        const extra=key.slice(key.search(/\+[TUV]\*/));
        const rails=loops.splice(4).map(p=>{
            if(!p.includes('K*-2'))return p.replace('C.','D.').replace('G.','H.');
            const height=p.match(/\*-?[.\d]+y±-?[.\d]+/)[0];
            const scale=Number(p.split('K*-2*')[1].split('x')[0])/(w/2);
            return p.split('=')[0]+'='+[0,3,4,7].map(i=>
                'K*-2*'+fmt(pts[i][0]*scale)+'x'+height+'*'+fmt(pts[i][1]*scale)+'z').join('+');
        });
        return [rim+extra,...loops,...rails].join(',');
    }
    function assemble(text,bank){
        const pair=text.match(/\b(\d+)\s*[x×]\s*(\d+)\b/i);
        const tokens=text.toLowerCase().replace(pair?.[0]||'',' ')
            .replace(/\b\d+\s*(?:tall|high|deep|across|wide)/g,' ').match(/[a-z]+|\d+/g)||[];
        const features=[...new Set([...tokens,...tokens.slice(1).map((s,i)=>tokens[i]+' '+s)])];
        const {family,cap,variants,names,limits,axis}=bank;
        const k=select(family,features,-1);
        if(k<0||!bank.nouns[k].some(noun=>features.includes(noun)||(bank.taper&&(' '+tokens.join(' ')+' ').includes(' '+noun+' '))))return null;
        // The narrow flying fish uses bend. Wing rise selects the wider construction.
        if(bank.airfoil&&names[k]==='flying fish'&&!/\brise\b/i.test(text))return null;
        // Only the two boat property heads use localized negative cues.
        const cues=bank.boatLanguage?boatTerms(text):features;
        const t=select(cap,cues,-1),v=select(variants[k],cues,-1);
        // Desk lamps also have an older rib-count reader. Preserve its
        // prompts unless the request specifies a supported mount and shade.
        if(bank.lampMounts && k===0 &&
           (t<0 || !bank.lampMounts.some(term=>features.includes(term)) ||
            /\b(?:ribs?|meridians?)\b/i.test(text)))return null;
        if(t<0||v<0)throw Error('Try '+bank.examples[k]+'.');
        const [minW,maxW,minH,maxH]=limits;
        const extent=axis==='depth'?/(\d+)\s*deep\b/i:/(\d+)\s*(?:tall|high)\b/i;
        const length=bank.taper?/(\d+)\s*(?:tall|high|wide)\b/i:bank.rail||bank.spine||bank.nose||bank.ellipse||bank.airfoil?/(\d+)\s*(?:wide|long|across)\b/i:/(\d+)\s*(?:wide|across)\b/i;
        const w=Number(pair?.[1]??text.match(length)?.[1]??(minW+maxW)/2);
        const h=Number(pair?.[2]??text.match(extent)?.[1]??(minH+maxH)/2);
        if(w<minW||w>maxW||h<minH||h>maxH)
            throw Error('Try '+(bank.taper?'height':'width')+' '+minW+' to '+maxW+' and '+axis+' '+minH+' to '+maxH+'.');
        let count;
        if(bank.repeats){
            const unit=bank.repeats[k];
            const request=text.match(/\b(\d+)\s+(vents?|outlets?|window bays?)\b/i);
            count=Number(request?.[1]);
            if(!Number.isInteger(count)||count<3||count>8||
                request[2].toLowerCase().replace(/s?$/,'s')!==unit)
                throw Error('Choose 3–8 '+unit+'.');
        }
        const curvature=bank.roundness?Number(text.match(/\bsquareness\s+(\d+)\b/i)?.[1]):null;
        if(bank.roundness&&(!Number.isInteger(curvature)||curvature<2||curvature>8))
            throw Error('Choose squareness 2 to 8.');
        const taper=bank.taper?Number(text.match(/\btaper\s+([3-7])\b(?!\.\d)/i)?.[1]):null;
        if(bank.taper&&!Number.isInteger(taper))throw Error('Choose taper 3 to 7.');
        const rise=bank.ellipse||bank.airfoil?Number(text.match(/\brise\s+([3-7])\b(?!\.\d)/i)?.[1]):null;
        if((bank.ellipse||bank.airfoil)&&!Number.isInteger(rise))throw Error('Choose rise 3 to 7.');
        const extension=bank.nose?Number(text.match(/\bextension\s+([2-8])\b(?!\.\d)/i)?.[1]):null;
        if(bank.nose&&!Number.isInteger(extension))throw Error('Choose extension 2 to 8.');
        const bend=bank.spine?Number(text.match(/\bbend\s+([2-8])\b(?!\.\d)/i)?.[1]):null;
        if(bank.spine&&!Number.isInteger(bend))throw Error('Choose bend 2 to 8.');
        const diameter=bank.diameter?Number(text.match(/\bcorner diameter\s+([2-8])\b(?!\.\d)/i)?.[1]):null;
        if(bank.diameter&&!Number.isInteger(diameter))throw Error('Choose corner diameter 2 to 8.');
        function draw(form){
            if(bank.taper||bank.spine||bank.nose||bank.ellipse||bank.airfoil){
                // Radial t already multiplies the radius. Other profiles use depth times bend or extension.
                // Keep the same rounding as the compact native trainer.
                let i=0;
                return form.pattern.replace(/@/g,()=>{
                    const [a,b,c,d=0]=form.slots[i++];
                    const value=a+b*w+c*h+d*(taper??rise??h*(bend??extension));
                    const scale=bank.taper?1000:100;
                    return String(Math.round(value*scale)/scale).replace(/^(-?)0\./,'$1.');
                });
            }
            if(bank.roundness||bank.diameter){
                // Hardware uses linear fields. Curved profiles use signed powers.
                let i=0;
                const log=form.mode==='power';
                const x=log?[1,Math.log(w),Math.log(h),1/curvature]:form.mode==='fillet'?[1,w,h,diameter]:[1,w,h];
                return form.pattern.replace(/@/g,()=>{
                    const b=form.slots[i++],a=x.reduce((s,t,j)=>s+t*b[j],0);
                    const value=log?b[4]*Math.exp(a):a;
                    return String(Math.round(value*1000)/1000).replace(/^(-?)0\./,'$1.');
                });
            }
            let slot=0;
            return form.pattern.replace(/@/g,()=>{
                const [a,b,c,u=0,z=0]=form.slots[slot++];
                const value=bank.repeats?a+b*w+c*h+u*count+z*w/(count+1)
                    :a+b*(w-minW)/(maxW-minW)+c*(h-minH)/(maxH-minH);
                return String(Math.round(value*1e6)/1e6).replace(/^(-?)0\./,'$1.');
            });
        }
        const index=k*(bank.profilesPerFamily||0)+t;
        const alternative=bank.back||bank.keel;
        const {bodies,components}=alternative && select(alternative.style,alternative.phrases?hullTerms(text,alternative.style):features,0)===1 ? alternative : bank;
        let shell=draw(components[index]),flat=false;
        if(bank.corners){
            const {head,rim,vocabulary}=bank.corners;
            const words=text.toLowerCase().match(/[a-z]+/g)||[];
            const cues=[...new Set([...words,...words.slice(1).map((w,i)=>words[i]+' '+w)])]
                .filter(w=>vocabulary.includes(w));
            flat=cues.some(w=>!['body','round','all','four'].includes(w))&&select(head,cues,0)===1;
            if(flat)shell=tangentSection(shell,rim,w,h,10-curvature);
        }
        return {key:bank.keys[k],name:names[k],style:'outline',width:w,[axis]:h,
            component:t,variant:v,...(count?{count}:{}),
            ...(bank.roundness?{squareness:curvature}:{}),...(flat?{flat}:{}),
            ...(bank.taper?{taper}:{}),...(bank.ellipse||bank.airfoil?{rise}:{}),...(bank.nose?{extension}:{}),...(bank.spine?{bend}:{}),...(bank.diameter?{diameter}:{}),f:draw(bodies[2*k+v])+','+shell};
    }
    function fluteReader(model){
        function terms(q){
            const t=q.toLowerCase().replace(/\b\d+\s*x\s*\d+\b/g,'').replace(/\b\d+\s*(?:deep|depth|across|long|wide)/g,'').match(/[a-z]+|\d+/g)||[];
            return [...new Set([...t,...t.slice(1).map((w,i)=>t[i]+' '+w)])];
        }
        terms.numbers=q=>{
            const words=q.toLowerCase().match(/[a-z]+|\d+/g)||[];
            return words.flatMap((w,i)=>/^[3-8]$/.test(w)?[[+w,[-2,-1,1,2].map(j=>j+':'+(words[i+j]||''))]]:[]);
        };
        if(!model)return terms;
        return function(q){
            const tokens=terms(q);
            function choose(head){
                const scores=Array(head.n).fill(0);
                let found=false;
                for(const word of tokens){
                    if(!Object.hasOwn(head.weights,word))continue;
                    found=true;
                    const pairs=head.weights[word];
                    for(let i=0;i<pairs.length;i+=2)scores[pairs[i]]+=pairs[i+1];
                }
                if(!found)return null;
                return scores.indexOf(Math.max(...scores));
            }
            const lift=Number(q.match(/\b(?:lift|raise by)\s+([012])\b/i)?.[1]??1);
            const levels=model.heads?.map(choose);
            const mix=levels?.every(x=>x!==null);
            const k=choose(model.family),t=mix?3:choose(model.cap),v=k==null?null:choose(model.variants[k]);
            const pair=q.match(/\b(\d+)\s*x\s*(\d+)\b/i);
            const length=model.curved?/(\d+)\s*(?:long|length|wide)/i:/(\d+)\s*(?:tall|high|wide)/i;
            const w=Number(pair?.[1]??q.match(length)?.[1]??(model.curved?38:23));
            const d=Number(pair?.[2]??q.match(/(\d+)\s*(?:deep|depth)/i)?.[1]??(model.curved?12:16));
            const roles=terms.numbers(q).map(([value,features])=>{
                let score=0;
                for(const f of features){
                    const weights=model.roles.weights[f]||[];
                    for(let i=0;i<weights.length;i+=2)score+=weights[i+1]*(weights[i]===0?1:-1);
                }
                return {value,score};
            }).sort((a,b)=>b.score-a.score);
            const n=roles[0]?.value,h=roles[1]?.value;
            const outside=model.curved?w<32||w>44||d<10||d>14:w<20||w>26||d<14||d>18;
            if(k==null||t==null||v==null||outside||roles.length!==2||roles[0].score===roles[1].score||n>7||h<4)
                return {error:model.curved?'Include subject, body, detail, 32–44 long, 10–14 deep, bend 3–7 and girth 4–8.':'Include subject, body, detail, dimensions, top 3–7 and base 4–8.'};
            function draw(form){
                let i=0;
                const x=form.mode==='section'?(model.yaw?[1,w,d,n,h,d*h]:model.lift?[1,w,d,n,h,lift]:[1,w,d,n,h]):form.mode==='fixedTaper'?[1,w,d,n+h]:[1,w,d];
                return form.pattern.replace(/@/g,()=>{
                    const b=form.slots[i++],a=x.reduce((s,t,j)=>s+t*b[j],0);
                    const value=a;
                    return String(Math.round(value*1e6)/1e6).replace(/^(-?)0\./,'$1.');
                });
            }
            if(mix){
                const forms=model.shells.map(x=>draw(x).split(/(-?\d*\.?\d+)/));
                const shell=forms[0].map((value,i)=>{
                    const ring=model.mappings[(i-1)/2];
                    return ring===undefined?value:forms[levels[ring>>1]][i];
                }).join('');
                return {settings:[k,t,w,d,v,n,h,...levels],f:draw(model.bodies[2*k+v])+','+shell};
            }
            if(model.tilt){
                const angle=choose(model.tilt);
                if(angle==null)return {error:model.yaw?'Choose a clockwise, reverse or alternating twist.':'Choose a forward lean, backward lean or fanned ribs.'};
                let j=0;
                const shell=draw(model.shells[t]).replace(/\^/g,()=>String(+model.turns[angle][j++].toFixed(7)).replace(/^(-?)0\./,'$1.'));
                const raw=draw(model.bodies[2*k+v])+','+shell;
                const form=typeof VDForm==='undefined'?require('../../eddie/vd-form.js'):VDForm;
                const shorten=typeof compactOutline==='undefined'?require('./compact_outline.cjs'):compactOutline;
                return {settings:[k,t,w,d,v,n,h,angle],f:shorten(raw,form)};
            }
            if(model.spine){
                const spine=choose(model.spine);
                if(spine==null)return {error:'Choose a hooked spine, wave spine or arched spine.'};
                const shell=draw(model.bends[spine]).split(/(-?\d*\.?\d+)/).map((x,i)=>{
                    const j=model.fields[(i-1)/2];
                    if(j===undefined)return x;
                    return String(Math.round(model.radii[t][j]*d*1e6)/1e6).replace(/^0\./,'.');
                }).join('');
                return {settings:[k,t,w,d,v,n,h,spine],f:draw(model.bodies[2*k+v])+','+shell};
            }
            if(model.lift)return {settings:[k,t,w,d,v,n,h,lift],f:draw(model.bodies[3*k+v])+','+draw(model.shells[t])};
            return {settings:[k,t,w,d,v,n,h],f:draw(model.bodies[2*k+v])+','+draw(model.shells[t])};
        };
    }
    function sectionReader(model){
        function terms(q){
            const t=q.toLowerCase().replace(/\b\d+\s*x\s*\d+\b/g,'').replace(/\b\d+\s*(?:deep|depth|across|long|wide)/g,'').match(/[a-z]+|\d+/g)||[];
            return [...new Set([...t,...t.slice(1).map((w,i)=>t[i]+' '+w)])];
        }
        if(!model)return terms;
        return function(q){
            const tokens=terms(q);
            function choose(head){
                const scores=Array(head.n).fill(0);
                let found=false;
                for(const word of tokens){
                    if(!Object.hasOwn(head.weights,word))continue;
                    found=true;
                    const pairs=head.weights[word];
                    for(let i=0;i<pairs.length;i+=2)scores[pairs[i]]+=pairs[i+1];
                }
                if(!found)return null;
                return scores.indexOf(Math.max(...scores));
            }
            const k=choose(model.family),t=3,v=k==null?null:choose(model.variants[k]);
            const pair=q.match(/\b(\d+)\s*x\s*(\d+)\b/i);
            const length=model.curved?/(\d+)\s*(?:long|length|wide)/i:/(\d+)\s*(?:tall|high|wide)/i;
            const w=Number(pair?.[1]??q.match(length)?.[1]??(model.curved?38:23));
            const d=Number(pair?.[2]??q.match(/(\d+)\s*(?:deep|depth)/i)?.[1]??(model.curved?12:16));
            const n=Number(q.match(/\btaper\s+(\d+)\b/i)?.[1]);
            if(k==null||v==null||w<20||w>26||d<14||d>18||!Number.isInteger(n)||n<3||n>7)
                return {error:'Specify the object, shape, accessory, dimensions and taper from 3 to 7.'};
            const widths=['foot','waist','shoulder','neck'].map(name=>Number(q.toLowerCase().match(new RegExp('\\b'+name+'(?: to)?\\s+(\\d+)\\b'))?.[1]));
            if(!widths.every(a=>a>=20&&a<=100))return {error:'Specify foot, waist, shoulder and neck from 20 to 100.'};
            const x=[w,d,n,...widths.map(a=>a*d/100)];
            let index=0;
            const shell=model.mask.replace(/@/g,()=>{
                const [j,a,b]=model.slots[index++];
                return String(Math.round((j<0?a:a+b*x[j])*10000)/10000).replace(/^(-?)0\./,'$1.');
            });
            function draw(form){
                let i=0;
                const x=form.mode==='joint'?[1,w,d,d*widths[form.anchor]/100]:form.mode==='section'?[1,w,d,n]:form.mode==='fixedTaper'?[1,w,d]:[1,w,d];
                return form.pattern.replace(/@/g,()=>{
                    const b=form.slots[i++],a=x.reduce((s,t,j)=>s+t*b[j],0);
                    const value=a;
                    return String(Math.round(value*1000)/1000).replace(/^(-?)0\./,'$1.');
                });
            }
            return {settings:[k,t,w,d,v,n,...widths],f:draw(model.bodies[2*k+v])+','+shell};
        };
    }
    // Six visible rings. Two terminal knots keep the azimuth in phase with the
    // eight samples along a seam. They add no visible segments.
    function keyed(f,s){
        const [k,t,w,d,v,n]=s;
        const start=f.indexOf('H*0=');
        if(start<0)throw Error('Six contour keys required');
        const raw=f.slice(start+4).split(',')[0].split('+');
        if(raw.length!==6)throw Error('Missing ring');
        const fmt=a=>String(Math.round(a*1e7)/1e7).replace(/^(-?)0\./,'$1.');
        const slope=(9-n)/50;
        const field=(j,h)=>'*'+fmt(.1+j*slope)+'t±'+fmt(h*slope);
        const keys=Array.from('ABCDEFGN',(key,i)=>{
            const j=Math.min(i,5);
            const point=raw[j].slice(1,raw[j].indexOf('u*')+1);
            if(i<6)return key+point+'*'+fmt(.5-i/8)+'o±.5';
            const r=d/8,x=r*(.1+5*slope)/(.1+i*slope);
            return key+'*'+fmt(w/2)+'x*'+fmt(x)+'u*'+fmt(r-x)+'y*'+fmt(.5-i/8)+'o±.5';
        });
        let front=f.slice(0,start);
        if(k===1){
            const [base,lower,mouth,upper,grip]=front.split(',');
            const circle=line=>{
                const [,y,child]=line.match(/^P\*\.25o\*([.0-9-]+)y=K(.*)$/);
                return 'K*'+fmt(Number(y))+'z'+child;
            };
            const handle=grip.split('=')[1].split('+').map(part=>{
                const [,y,dy,z,dz]=part.match(/^K\*-2\*([-0-9.]+)y±([-0-9.]+)\*([-0-9.]+)z±([-0-9.]+)$/);
                return [+y,+z,+dy,+dz];
            });
            const [a,b,c,e]=handle.at(-1);
            handle.push([a-c,b-e]);
            const path=handle.map(([y,z],i)=>'QRSTU'[i]+'*'+fmt(y)+'y*'+fmt(z)+'z').join('+');
            const delta=v?'.66666667':'.625';
            front='P*.25o='+circle(base)+'+'+circle(mouth)+','+lower+'+'+upper.split('=')[1]+
                ',J*0='+path+',P*-2*w±.5=Q→'+(v?'T':'U')+'*-'+handle.length+'*'+delta+'d±'+delta+'*4a,';
        }
        return front+'H*0='+keys.join('+')+
            ',P*-6*-.25v*.4d±.6'+field(2,3)+'=A→F*-16*0d±0*3a'+
            ',P*-2*-.25v*o±.5=A→N*-8*.57142857d±.57142857'+field(4,4)+'*4a'+
            ',P*-2*-.25v*.25o±.5=A→N*-8*.57142857d±.57142857*4a';
    }
    function shortReader(heads,vocab){
        const [subjects,profiles,angles]=vocab;
        const features=q=>{
            const words=q.toLowerCase().match(/[a-z]+/g)||[];
            return [...new Set(words.flatMap((w,i)=>[w,w+' '+words[i+1],
                ...Array.from({length:Math.max(0,w.length-3)},(_,j)=>'#'+w.slice(j,j+4))]))];
        };
        if(!heads)return features;
        return text=>{
            const tokens=features(text);
            function label(head){
                const z=new Float64Array(head.n);
                let found=false;
                for(const token of tokens){
                    if(!Object.hasOwn(head.weights,token))continue;
                    found=true;
                    const row=head.weights[token];
                    for(let i=0;i<row.length;i+=2)z[row[i]]+=row[i+1];
                }
                return found?z.indexOf(Math.max(...z)):null;
            }
            const family=label(heads.family);
            if(family==null)return null;
            const [detail,section,twist]=[heads.detail[family],heads.section,heads.twist].map(label);
            const resolve=(i,n)=>i==null||i===n?0:i;
            const [names,...parts]=subjects[family],v=resolve(detail,2),s=resolve(section,3),a=resolve(twist,3);
            return {family,fields:[detail,section,twist],query:names[0]+' with '+parts[v][0]+', '+profiles[s][0]+' and '+angles[a][0]+' 38x12 bend 5 girth 6'};
        };
    }
    const casual=model.casual&&shortReader(model.casual.heads,model.casual.vocab);
    function sections(text){
        const q=text.replace(/^(?:3d +)?outlines?\s+/i,'');
        const words=' '+q.toLowerCase().replace(/[^a-z0-9]+/g,' ')+' ';
        for(const bank of model.sections||[]){
            if(bank.cues&&!bank.cues.some(s=>words.includes(' '+s+' ')))continue;
            if(!bank.nouns.some(group=>group.some(n=>words.includes(' '+n+' '))))continue;
            if(!bank.fluted&&!/\b(?:foot|waist|shoulder|neck)(?: to)?\s+\d/i.test(q))continue;
            const output=(bank.fluted?fluteReader:sectionReader)(bank.weights)(q);
            if(!output.f)throw Error(output.error);
            const [k,t,width,depth,variant,a,b]=output.settings,name=bank.nouns[k][0];
            if(!bank.fluted&&k===1&&/\bcompact\b/i.test(q))output.f=keyed(output.f,output.settings);
            return {name,key:name.replaceAll(' ','-'),style:'outline',width,depth,component:t,variant,...(bank.weights.yaw?{settings:output.settings}:{}),
                ...(bank.weights.curved?{bend:a,girth:b,...(bank.weights.tilt?{tilt:output.settings[7]}:bank.weights.spine?{spine:output.settings[7]}:{})}:bank.fluted?{top:a,base:b,...(bank.weights.lift?{lift:output.settings[7]}:{})}:{taper:a,sections:output.settings.slice(6)}),f:output.f};
        }
        return null;
    }
    function examples(){
        const menu=model.families.flatMap(({name,parts})=>parts[0].map((p,i)=>
            name+' with '+p.name+' and '+parts[1][i].name));
        if(model.proportions)for(const item of model.proportions.objects){
            for(const form of item.forms)menu.push(item.name+' with '+form.name);
        }
        if(model.profiles)for(const item of model.profiles.objects){
            const dims=item.ranges.slice(0,3).map(([a,b])=>(a+b)/2).join('x');
            for(const form of item.forms)menu.push(item.name+' with '+form.name+' '+dims);
        }
        for(const group of model.assemblies||[])menu.push(...group.examples);
        for(const group of model.sections||[])menu.push(...group.examples);
        return menu;
    }
    return text=>{
        if(text===null)return examples();
        if(casual&&!/\d/.test(text)&&/\b(airship|blimp|zeppelin|narwhal|whale|hummingbird|hummer bird|nectar bird)\b/i.test(text)){
            const subjects=text.match(/\b(airship|blimp|zeppelin|narwhal|whale|hummingbird|hummer bird|nectar bird)\b/ig);
            if(subjects.length>1)throw Error('Describe one outline at a time.');
            const request=casual(text);
            if(request){
                const shape=sections(request.query);
                if(shape)return {...shape,casual:true};
            }
        }
        const specific=sections(text);
        if(specific)return specific;
        for(const bank of model.assemblies||[]){
            const shape=assemble(text,bank);
            if(shape)return shape;
        }
        if(model.profiles){
            const shape=profile(text);
            if(shape)return shape;
        }
        const tokens=terms(text);
        if(model.proportions){
            const shape=dimensioned(text,tokens);
            if(shape)return shape;
        }
        const item=model.families[select(model.subject,tokens,-1)];
        // A modifier alone (e.g. 'garden' in 'garden bench') is insufficient.
        if(!item||!item.aliases.some(s=>tokens.includes(s)))throw Error('Name an outline object such as a chair, a bottle or a lamp.');
        const {key,name,parts,heads,curved}=item;
        const [a,b]=heads.map(head=>select(head,tokens,0));
        const count=text.toLowerCase().match(/\b(\w+)[ -]+(?:ribs?|meridians?)\b/);
        const n=curved?(count?Number(({six:6,eight:8,twelve:12})[count[1]]||count[1]):8):0;
        if(count&&![6,8,12].includes(n))throw Error('Use 6, 8 or 12 ribs on a curved object.');
        const f=[render(parts[0][a],n),render(parts[1][b],n)].join(',');
        return {key,name,style:'outline',a,b,n,f};
    };
}
module.exports=outlineReader;
