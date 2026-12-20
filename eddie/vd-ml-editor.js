/* ML_ exists only in live editor input. Neither updateD nor the file and
   URL loaders invoke prediction. Commit only after the whole request succeeds. */
const VDLive=(()=>{
    const f=document.getElementById('FDiv'),g=document.getElementById('GDiv');
    const status=document.getElementById('mlStatus'),undo=document.getElementById('mlUndo');
    const dirty=new Set(), composing=new Set(), history=[];
    let revision=0, pending=null, saveAfter=null;
    const message=s=>{status.textContent=s;status.hidden=!s;};
    const camera=()=>({Vx,Vy,Vz,Vv,Vw,Vo,Vu,Vzu,VP,SW,SH});
    const snapshot=()=>({F,G:G.slice(),camera:camera(),settings:{Bb,VS,LS,VB,Vr,Vg,Vb,Va,VF,dT}});
    function remember(before,kind){
        history.push({before,kind});
        if(history.length>12)history.shift();
        undo.hidden=false;
    }
    function cancel(clear=false){
        revision++;
        pending=null;saveAfter=null;
        if(clear){history.length=0;undo.hidden=true;message('');dirty.clear();}
        return revision;
    }
    function undoLast(){
        const entry=history.pop();
        if(!entry)return;
        cancel();
        const {before,kind}=entry;
        if(kind!=='F'){G=before.G;inG();}
        if(kind!=='G'){F=before.F;inF();}
        if(kind==='D'){
            window.LsV=[];
            for(const [key,value] of Object.entries({...before.camera,...before.settings}))setVar(key+':'+value);
        }
        dirty.clear();F2DE();go=1;
        undo.hidden=!history.length;
        message('Restored '+kind);
        if(autosave)urlTFG();
    }
    undo.onclick=undoLast;
    const motion=/^\s*ML_(?!\w*(?:\.\w+)?\s*=)/i;
    function isQuery(el,s=editorText(el)){
        return el===f?/^\s*ML_(?![^,\n]*[=*])/i.test(s):s.split(/[,\n]/).some(line=>motion.test(line));
    }
    function edit(el){
        if(!dirty.has(el))return false;
        return isQuery(el);
    }
    function paint(el){
        const s=editorText(el);
        if(!isQuery(el,s))return false;
        const html=el===f?paintToken(s,'#67efd3'):s.split(/(?<=,|\n)/).map(row=>
            motion.test(row)?paintToken(row,'#67efd3'):highlightG(row)).join('');
        renderEditor(el,s,html,getCursorPosition(el));
        return true;
    }
    function behavior(s){
        if(f2deLoading||edit(f))throw Error('Finish the F edit first.');
        const ids=[];
        for(const [name,index] of Object.entries(L))if(Number.isInteger(index)&&!name.startsWith('#')&&!C.includes(name)&&name!=='undefined')ids[index]=name;
        const authored={values:targetD,spreads:targetE,ids};
        const rules=s.split(/,|\n(?=\s*ML_)/);
        if(rules.some(r=>r.trim()&&!motion.test(r)&&!r.includes('=')&&!/^\s*(G_|\/\/)/.test(r)))
            throw Error('Separate G rules with commas. Keep each ML_ request in one rule.');
        let last;
        const clean=rules.filter(r=>!motion.test(r)).join(',');
        let known=clean;
        for(let i=0;i<rules.length;i++){
            if(!motion.test(rules[i]))continue;
            last=VDModel.fromBehavior(rules[i].trim().slice(3),{F,G:known,authored});
            rules[i]=last.G;
            known+=','+last.G;
        }
        if(!last)throw Error('Use ML_ at the start of a rule.');
        return {code:rules.join(',').replace(/\n/g,''),label:last.action+' '+last.targets.join(', ')};
    }
    async function apply(el){
        if(composing.has(el)||pending===el)return;
        if(!edit(el)){
            const changed=dirty.delete(el);
            if(!changed)return;
            cancel(true);
            if(el===f)await outF();else outG();
            go=1;return;
        }
        const ticket=cancel(),before=snapshot(),s=editorText(el),kind=el===f?'F':'G';
        pending=el;
        message('ML · reading '+kind+'…');
        try{
            let label,code;
            if(el===f){
                const scene=await VDModel.fromText(s.trim().slice(3));
                code=VDForm.fit(scene,camera());
                label=scene.model+' · '+new TextEncoder().encode(code).length+' F bytes';
            }else ({code,label}=behavior(s));
            if(ticket!==revision)return;
            if(s!==editorText(el)||F!==before.F||G.join(',')!==before.G.join(',')){
                message('Scene changed. Enter the request again.');return;
            }
            dirty.delete(el);
            if(el===f){
                F=code;inF();await F2DE();
            }else{
                GDiv.textContent=code;outG();
            }
            if(ticket!==revision)return;
            remember(before,kind);message('ML · '+label);
            go=1;
            if(autosave)urlTFG();
            if(saveAfter){const save=saveAfter;saveAfter=null;save();}
            if(document.activeElement===el){
                // Long generated F can scroll the editor over the mobile canvas.
                if(matchMedia('(pointer:coarse)').matches)el.blur();
                window.scrollTo(0,0);
            }
        }catch(e){
            if(ticket!==revision)return;
            if(F!==before.F||G.join(',')!==before.G.join(',')){
                F=before.F;G=before.G;F2DE();inF();inG();
            }
            message(e.message);
        }finally{if(ticket===revision)pending=null;}
    }
    for(const el of [f,g]){
        el.onfocus=()=>{
            if(!dirty.has(el)){
                if(el===f){if(updateF)DE2F();inF();}else inG();
            }
            editFocus=true;
        };
        el.removeAttribute("onfocusout");
        el.onblur=()=>{editFocus=false;apply(el);};
        el.oninput=e=>{
            cancel();dirty.add(el);message('');
            if(composing.has(el)||e.isComposing)return;
            if(!paint(el))(el===f?prettifyF:prettifyG)(e);
        };
        el.oncompositionstart=()=>composing.add(el);
        el.oncompositionend=()=>{
            composing.delete(el);
            el.oninput({});
            if(document.activeElement!==el)apply(el);
        };
        el.onbeforeinput=e=>{
            if(composing.has(el)||e.isComposing||!edit(el))return;
            if(e.inputType==='insertParagraph'||e.inputType==='insertLineBreak'){e.preventDefault();apply(el);}
        };
        el.onpaste=e=>{
            const text=e.clipboardData?.getData('text/plain');
            if(!text||(!isQuery(el,text)&&!edit(el)))return;
            e.preventDefault();
            const r=getSelection().getRangeAt(0);
            r.deleteContents();
            const node=document.createTextNode(text.replace(/\r/g,''));
            r.insertNode(node);r.setStartAfter(node);r.collapse(true);
            el.oninput({});
        };
        el.addEventListener('keydown',e=>{
            if(e.isComposing||composing.has(el)){e.stopPropagation();return;}
            if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&!dirty.size&&history.length){
                e.preventDefault();e.stopPropagation();undoLast();return;
            }
            if(e.key==='Escape'){
                if(dirty.size||pending){
                    e.preventDefault();e.stopPropagation();
                    cancel();dirty.clear();message('');inF();inG();
                }
                return;
            }
            if(e.key==='Enter'&&!e.shiftKey&&(dirty.has(el)||edit(f)||edit(g))){
                e.preventDefault();e.stopPropagation();apply(el);
            }
        });
    }
    function saveWhenReady(save){
        if(pending)saveAfter=save;
        else if(!edit(f)&&!edit(g))save();
    }
    return {cancel,edit,snapshot,remember,saveWhenReady,valid:id=>id===revision};
})();
window.VDLive=VDLive;
