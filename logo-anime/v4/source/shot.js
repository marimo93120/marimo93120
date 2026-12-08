const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1600,height:1600}});
for(const k of ['ring','turban','beard','arc']){await p.goto('file://'+process.cwd()+'/'+k+'.html');await p.screenshot({path:k+'.png',omitBackground:true});}
await b.close();})();
