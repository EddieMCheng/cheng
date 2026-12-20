/* Cache the editor, renderer and local ML readers together. */
const cacheName='vd-input-'+self.registration.scope+'-v47';
const assets=['V.html','F_Oval.txt','D_Oval.txt','vd-text.js','vd-image.js','vd-input.js','vd-form.js','vd-model.js','vd-behavior.js','vd-ml-editor.js',
    'models/behavior.js','models/wire.js','models/design.js','models/outline.js','models/everyday.js','models/workshop.js','models/motion.js','vd-prompt-model.json']
    .map(name=>new URL(name,self.registration.scope).href);

self.addEventListener('install',event=>{
    event.waitUntil(caches.open(cacheName).then(cache=>cache.addAll(assets)));
});

self.addEventListener('activate',event=>{
    const prefix='vd-input-'+self.registration.scope+'-v';
    event.waitUntil((async()=>{
        for (const name of await caches.keys()) {
            if (name.startsWith(prefix) && name!==cacheName) await caches.delete(name);
        }
        await self.clients.claim();
    })());
});

self.addEventListener('fetch',event=>{
    if (event.request.method!=='GET') return;
    const url=new URL(event.request.url);
    url.search='';
    if (!assets.includes(url.href)) return;
    event.respondWith((async()=>{
        const cache=await caches.open(cacheName);
        try {
            const response=await fetch(event.request);
            if (response.ok && !new URL(event.request.url).search) {
                try { await cache.put(url.href,response.clone()); } catch (_) { /* Storage may be full. */ }
            }
            return response;
        } catch (_) {
            return await cache.match(url.href) || Response.error();
        }
    })());
});
