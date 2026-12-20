/* The input panel uses the same document loader as saved D files. */
(() => {
    const byId = name=>document.getElementById(name);
    const css=document.createElement('style');
    css.textContent=`#vdInput textarea{width:100%}
	#vdInput{max-width:34rem;margin:.5rem 0;padding:.55rem .75rem;border:1px solid #536076;border-radius:.5rem;background:#182130;color:#f0f3f8;font:1rem/1.4 system-ui,sans-serif}
	#vdInput summary{cursor:pointer;font-weight:650}
	#vdInput label,#vdInput output{display:block;margin:.4rem 0}
	#vdInput textarea{box-sizing:border-box;width:100%;min-height:4.5rem;resize:vertical}
	#vdInput :is(textarea,button,select,input){font:inherit;color:inherit;background:#242f42;border:1px solid #657790;border-radius:.3rem;padding:.35rem;max-width:100%}
	#vdInput button{min-height:2.5rem;margin:.3rem .3rem .3rem 0;cursor:pointer}
	#vdInput button:disabled{opacity:.55;cursor:default}
	#vdInput input[type=file]{box-sizing:border-box;width:100%}
	#vdInput [hidden]{display:none}`;
    document.head.append(css);
    byId('mlFeedback').insertAdjacentHTML('beforebegin',`<details id="vdInput">
		<summary>Generate from text or image</summary>
        <p>This panel replaces the entire scene. To change only F or G, type directly in its editor below.</p>
        <p>Replace the contents of F with <code>ML_red_apple</code>, <code>ML_green_pear</code>, <code>ML_blue_mug_with_square_handle</code>, <code>ML_blue_bicycle</code>, <code>ML_outline arched chair with cushion 20x40</code>, <code>ML_outline travel trailer with right door 36x26x22 radius 4</code>, <code>ML_mesh chair</code>, <code>ML_clean mesh laptop</code> or <code>ML_3D bicycle</code> in F. Then use <code>ML_rotate the whole scene in 3D every 8 seconds</code> in G. Keep other G rules by adding a comma before the request. Press Enter or tap outside.</p>
		<label for="vdPrompt">Describe a VD scene</label>
		<textarea id="vdPrompt" maxlength="800" rows="3" placeholder="A windmill with seven sails"></textarea>
		<label for="vdExamples">Try an example</label>
		<select id="vdExamples"><option value="">Choose a prompt</option></select>
		<label id="vdGemmaOption" hidden><input id="vdGemma" type="checkbox"> Interpret with local Gemma</label>
		<button id="vdGenerate" type="button">Generate VD</button>
		<button id="vdCheck" type="button" hidden>Check file sizes</button>
		<section id="vdImageInput">
			<label for="vdImage">Test an image</label>
			<input id="vdImage" type="file" accept="image/*,.svg,.svgz,.jxl">
			<label for="vdImageMode">Image fitter</label>
			<select id="vdImageMode">
				<option value="auto">Automatic on this device</option>
				<option value="shapes">Shapes</option>
                <option value="chart">Charts</option>
				<option value="fleet">Wheeled fleets</option>
				<optgroup id="vdServiceModes" label="Local VD service" disabled hidden>
					<option value="service-auto">Automatic</option>
					<option value="general">General</option>
					<option value="mixed">Mixed groups</option>
					<option value="service-fleet">Wheeled fleets</option>
					<option value="service-chart">Charts</option>
					<option value="fish">Fish schools</option>
					<option value="bridge">Cable bridges</option>
					<option value="radial">Radial compositions</option>
					<option value="signals">Signal rows</option>
				</optgroup>
			</select>
			<button id="vdConvert" type="button">Convert image</button>
		</section>
		<p>Use separated shapes, bar charts or scooter fleets on a dark background. The browser checks file sizes using its available encoders.</p>
		<output id="vdStatus" aria-live="polite"></output>
		<button id="vdDownload" type="button" disabled>Download generated D</button>
	</details>`);
    const panel=byId('vdInput'), prompt=byId('vdPrompt'), examples=byId('vdExamples');
    const generate=byId('vdGenerate'), convert=byId('vdConvert'), check=byId('vdCheck');
    const download=byId('vdDownload'), status=byId('vdStatus');
    const endpoint=name=>new URL(`../api/vd/${name}`,location.href);
    let capabilities, model=window.VDPromptModel, tried=false, busy=false, latest=null;

    VDModel.examples.forEach((text,i)=>examples.add(new Option(text,String(i))));
    examples.onchange=()=>{
        if (examples.value!=='') prompt.value=VDModel.examples[Number(examples.value)] ?? examples.value;
    };

    async function addOutlineExamples() {
        const objects=await VDModel.outlineObjects();
        const group=document.createElement('optgroup');
        group.label='VD outlines ('+objects.length+')';
        for(const text of objects.sort())group.append(new Option(text,'outline '+text));
        examples.insertBefore(group,examples.querySelector('optgroup'));
    }

    async function addDesignExamples() {
        const objects=await VDModel.designObjects();
        objects.sort(([a],[b])=>a.localeCompare(b));
        const mesh=document.createElement('optgroup'),clean=document.createElement('optgroup');
        for(const [name,...styles] of objects){
            const label=name[0].toUpperCase()+name.slice(1);
            if(styles.includes('all'))mesh.append(new Option(label+' · mesh','mesh '+name));
            if(styles.includes('creases'))clean.append(new Option(label+' · clean','clean mesh '+name));
        }
        mesh.label='Triangle edges ('+mesh.childElementCount+')';
        clean.label='Crease edges ('+clean.childElementCount+')';
        const first=examples.querySelector('optgroup');
        for(const group of [mesh,clean])if(group.childElementCount)examples.insertBefore(group,first);
    }

    async function addEverydayExamples() {
        const options=await VDModel.everydayObjects();
        const group=document.createElement('optgroup');
        group.label='Everyday variations ('+options.length+')';
        for(const text of options)group.append(new Option(text,text));
        examples.append(group);
    }

    async function addWireExamples() {
        const objects=await VDModel.wireObjects();
        const group=document.createElement('optgroup');
        group.label='3D wireframes ('+objects.length+')';
        objects.sort(([a],[b])=>a.localeCompare(b));
        for(const [name,...parts] of objects){
            const label=name[0].toUpperCase()+name.slice(1);
            const extras=parts.length?' with '+parts.join(' and '):'';
            group.append(new Option(label,'3D wireframe of '+name+extras));
        }
        examples.append(group);
    }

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
        // A missing optional pack should leave the existing examples available.
        addOutlineExamples().catch(error=>console.warn('Outline examples unavailable',error));
        addDesignExamples().catch(error=>console.warn('Mesh examples unavailable',error));
        addEverydayExamples().catch(error=>console.warn('Everyday examples unavailable',error));
        addWireExamples().catch(error=>console.warn('Wireframe examples unavailable',error));
        if (window.VDOffline || location.protocol==='file:') return;
        const tasks=await Promise.allSettled([json(endpoint('capabilities')),model || json(new URL('vd-prompt-model.json',location.href))]);
        if (tasks[0].status==='fulfilled') {
            capabilities=tasks[0].value;
            byId('vdServiceModes').hidden=!capabilities.image;
            byId('vdServiceModes').disabled=!capabilities.image;
            byId('vdGemmaOption').hidden=!capabilities.gemma;
            check.hidden=!capabilities.text;
            buttons();
        }
        if (tasks[1].status==='fulfilled') window.VDPromptModel=model=tasks[1].value;
    };

    function buttons() {
        generate.disabled=convert.disabled=busy;
        check.disabled=busy || latest?.scene?.recipe?.motion!=='none';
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

    function commitScene(saved) {
        const before=VDLive.snapshot();
        loadVDResult(saved);
        VDLive.remember(before,'D');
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
        const ticket=VDLive.cancel();
        const scene=byId('vdGemma').checked && capabilities?.gemma
            ? VDText.compose((await post('interpret',{prompt:text})).recipe) : await VDModel.fromText(text);
        if (!VDLive.valid(ticket)) return;
        commitScene(scene.document);
        latest={scene,document:scene.document};
        if (!scene.recipe) {
            status.textContent=scene.model+' · '+scene.fBytes+' F bytes';
            return;
        }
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

    async function chooseServiceImageMode(file,choice) {
        if (choice!=='service-auto') return choice.replace(/^service-/,'');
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
        const choice=byId('vdImageMode').value,ticket=VDLive.cancel();
        if (['auto','chart','fleet','shapes'].includes(choice)) {
            const result=await VDModel.fromImage(file,choice);
            if (!VDLive.valid(ticket)) return;
            commitScene(result.D);
            latest={document:result.D};
            const label={chart:'Chart',fleet:'Fleet',shapes:'Shapes'}[result.recipe.kind];
            const comparison=result.qualified ? 'passes browser size check' : 'smaller browser encoding found';
            status.textContent=[label+' fitted on this device',result.fBytes+' F bytes',
                'visual error '+result.visual.toFixed(3),comparison+' ('+result.limit.bytes+' B '+result.limit.format+')'].join(' · ');
            return;
        }
        if (!capabilities?.image) throw new Error('Start the local VD service for this fitter.');
        const url=endpoint('convert');
        url.searchParams.set('format',file.name.split('.').at(-1).toLowerCase());
        url.searchParams.set('mode',await chooseServiceImageMode(file,choice));
        const result=await json(url,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
        if (!VDLive.valid(ticket)) return;
        commitScene(result.document);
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
