const {chromium}=require('playwright');
const [,,query,outdir,list]=process.argv; // list: "test:f1,f2" or "all"
(async()=>{
 const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1080,height:1920}});
 const errs=[]; p.on('pageerror',e=>errs.push(e.message));
 await p.goto('file:///tmp/claude-0/s/245892533586/scratchpad/v2/outro.html?bg=transparent&'+query);
 require('fs').mkdirSync(outdir,{recursive:true});
 const frames= list==='all'? Array.from({length:200},(_,i)=>i) : list.split(',').map(Number);
 for(const f of frames){ await p.evaluate(t=>renderAt(t),f/50);
   await p.screenshot({path:`${outdir}/f${String(f).padStart(4,'0')}.png`,omitBackground:true}); }
 if(errs.length) console.log('ERR',errs); await b.close();
})();
