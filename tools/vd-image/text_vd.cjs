const {readFileSync} = require('node:fs');
const {compose, parse, routeText, routeImage} = require('../../eddie/vd-text.js');

const requests = JSON.parse(readFileSync(0,'utf8'));
const results = requests.map(request=>{
    const routes = request.features ? {
        text_family:routeText(request.prompt,request.model),
        image_family:routeImage(request.features,request.model)
    } : {};
    try {
        return {...routes,scene:compose(request.recipe ?? parse(request.prompt,request.model),request.encoding)};
    } catch (error) {
        return {...routes,error:error.message};
    }
});
process.stdout.write(JSON.stringify(results));
