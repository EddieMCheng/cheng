function loadVDResult(saved) {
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

/* Native image comparison bridge and offline registration for V.html. */
(() => {
    if (vdImageRender) {
        window.addEventListener('message',function renderCandidates(event) {
            if (window.parent===window || event.source!==window.parent || event.origin!==window.origin || !event.ports[0]) return;
            window.removeEventListener('message',renderCandidates);
            const port=event.ports[0];
            try {
                const {requests}=event.data;
                if (!Array.isArray(requests) || !requests.length || requests.length>24) throw new Error('Invalid VD candidates.');
                const canvas=document.createElement('canvas');
                canvas.width=canvas.height=256;
                const ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
                const pictures=requests.map(request=>{
                    loadVDResult(VDImage.scene(request).document);
                    ctx.drawImage(document.getElementById('glCanvas'),0,0);
                    return ctx.getImageData(0,0,256,256).data.buffer;
                });
                port.postMessage({pictures},pictures);
            } catch (error) {
                port.postMessage({error:error.message});
            } finally {
                port.close();
            }
        });
        return;
    }

    if (!window.VDOffline && window.isSecureContext && location.protocol!=='file:' && 'serviceWorker' in navigator) {
        navigator.serviceWorker.register('vd-offline.js').catch(()=>{});
    }
})();
