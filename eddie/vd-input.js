/* The input panel uses the same document loader as saved D files. */
(() => {
    const byId = name=>document.getElementById(name);
    const panel=byId('vdInput'), prompt=byId('vdPrompt'), examples=byId('vdExamples');
    const generate=byId('vdGenerate'), convert=byId('vdConvert'), check=byId('vdCheck');
    const download=byId('vdDownload'), status=byId('vdStatus');
    const endpoint=name=>new URL(`../api/vd/${name}`,location.href);
    let capabilities, model=window.VDPromptModel, tried=false, busy=false, latest=null;

    VDText.examples.forEach((text,i)=>examples.add(new Option(text,String(i))));
    examples.onchange=()=>{
        if (examples.value!=='') prompt.value=VDText.examples[Number(examples.value)];
    };

    async function json(url, options) {
        const result=await fetch(url,options);
        if (!result.headers.get('content-type')?.includes('application/json')) throw new Error('The local VD service is unavailable.');
        const body=await result.json();
        if (!result.ok) throw new Error(body.error || 'The VD request failed.');
        return body;
    }

    const post=(name,data)=>json(endpoint(name),{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
    });

    panel.ontoggle=async()=>{
        if (!panel.open || tried) return;
        tried=true;
        if (window.VDOffline || location.protocol==='file:') return;
        const tasks=await Promise.allSettled([json(endpoint('capabilities')),model || json(new URL('vd-prompt-model.json',location.href))]);
        if (tasks[0].status==='fulfilled') {
            capabilities=tasks[0].value;
            byId('vdImageInput').hidden=!capabilities.image;
            byId('vdGemmaOption').hidden=!capabilities.gemma;
            byId('vdServiceHint').hidden=true;
            check.hidden=!capabilities.text;
            buttons();
        }
        if (tasks[1].status==='fulfilled') model=tasks[1].value;
    };

    function buttons() {
        generate.disabled=convert.disabled=busy;
        check.disabled=busy || latest?.scene?.recipe.motion!=='none';
        download.disabled=busy || !latest;
    }

    async function run(message, task) {
        if (busy) return;
        busy=true;
        buttons();
        status.textContent=message;
        try {
            await task();
        } catch (error) {
            status.textContent=error.message;
        } finally {
            busy=false;
            buttons();
        }
    }

    function loadResult(saved) {
        if (!window.gl) throw new Error('VD needs WebGL to draw the scene.');
        const parts=saved.replace(/\r?\n/g,'').split(';').filter(part=>part.includes(':'));
        // D headers may omit default camera and draw settings. Start from the same view as a fresh load.
        Object.assign(window,{VP:1,Vu:1,Vx:0,Vy:0,Vz:0,Vv:0,Vw:0,Vo:0,Vzu:1,VF:1,Bb:1,dT:0,
            Vr:0,Vg:0,Vb:0,Va:1,Mx:0,My:0,touch:0,drag:0,go:1});
        window.gl.clearColor(0,0,0,1);
        window.LsV=[];
        window.updateD(parts);
        window.DE2B();
        window.draw();
        window.go=1;
    }

    function probes(scene) {
        const canvas=document.createElement('canvas');
        canvas.width=canvas.height=256;
        const ctx=canvas.getContext('2d',{willReadFrequently:true});
        ctx.drawImage(byId('glCanvas'),0,0,256,256);
        return VDText.verify(scene,ctx.getImageData(0,0,256,256).data);
    }

    generate.onclick=()=>run('Generating scene…',async()=>{
        const text=prompt.value.trim();
        if (!text) throw new Error('Enter a prompt or choose an example.');
        const recipe=byId('vdGemma').checked && capabilities?.gemma
            ? (await post('interpret',{prompt:text})).recipe : VDText.parse(text,model);
        const scene=VDText.compose(recipe);
        loadResult(scene.document);
        latest={scene,document:scene.document};
        const label=scene.recipe.kind==='fleet' ? 'scooters' : scene.recipe.kind==='chart' ? 'bars' : 'shapes';
        if (scene.recipe.motion==='none') {
            const result=probes(scene);
            status.textContent=`${scene.count} ${label} · ${scene.fBytes} F bytes · ${result.matched}/${result.total} render checks`;
        } else status.textContent=`${scene.count} ${label} · ${scene.fBytes} F bytes · ${scene.recipe.motion==='touch' ? 'Drag across the drawing to turn it' : 'Rotation is running'}`;
    });

    function gate(report) {
        if (!report?.smallest) return `${report.f_bytes} F bytes`;
        const result=report.accepted ? 'Qualifies' : !report.quality_passed || report.structure_passed===false ? 'Visual check needs work' : 'A smaller image encoding qualified';
        return `${result} · ${report.f_bytes} F bytes · ${report.smallest.bytes} B ${report.smallest.format}`;
    }

    check.onclick=()=>run('Checking the rendered scene against image formats…',async()=>{
        const report=await post('check',{recipe:latest.scene.recipe});
        status.textContent=gate(report);
    });

    async function chooseImageMode(file) {
        const choice=byId('vdImageMode').value;
        if (choice!=='auto') return choice;
        if (!model?.image) return 'general';
        const url=URL.createObjectURL(file);
        try {
            const image=new Image();
            image.src=url;
            await image.decode();
            const canvas=document.createElement('canvas');
            canvas.width=canvas.height=256;
            const ctx=canvas.getContext('2d',{willReadFrequently:true});
            const fraction=256/Math.max(image.naturalWidth,image.naturalHeight);
            const w=Math.round(image.naturalWidth*fraction), h=Math.round(image.naturalHeight*fraction);
            ctx.drawImage(image,Math.floor((256-w)/2),Math.floor((256-h)/2),w,h);
            const features=VDText.imageFeatures(ctx.getImageData(0,0,256,256).data,256,256);
            const family=VDText.routeImage(features,model);
            return family==='fleet' || family==='chart' ? family : 'general';
        } catch (_) {
            return 'general';
        } finally {
            URL.revokeObjectURL(url);
        }
    }

    convert.onclick=()=>run('Fitting the image in VD…',async()=>{
        const file=byId('vdImage').files[0];
        if (!file) throw new Error('Choose an image first.');
        const url=endpoint('convert');
        url.searchParams.set('format',file.name.split('.').at(-1).toLowerCase());
        url.searchParams.set('mode',await chooseImageMode(file));
        const result=await json(url,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
        loadResult(result.document);
        latest={document:result.document};
        status.textContent=`${result.report.method || 'general'} · ${gate(result.report)}`;
    });

    download.onclick=()=>{
        if (!latest) return;
        const url=URL.createObjectURL(new Blob([latest.document],{type:'text/plain;charset=utf-8'}));
        const link=document.createElement('a');
        link.href=url;
        link.download='D_Generated.txt';
        link.click();
        setTimeout(()=>URL.revokeObjectURL(url),5000);
    };
    buttons();
})();
