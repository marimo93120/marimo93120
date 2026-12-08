const {chromium}=require('playwright');
const [,,query,outdir,list,sub]=process.argv; const SUB=+(sub||1);
(async()=>{
 const b=await chromium.launch(); const p=await b.newPage({viewport:{width:800,height:800}});
 const errs=[]; p.on('pageerror',e=>errs.push(e.message));
 await p.goto('file:///tmp/claude-0/s/245892533586/scratchpad/v2/outro3.html?bg=transparent&'+query);
 require('fs').mkdirSync(outdir,{recursive:true});
 const frames= list==='all'? Array.from({length:240},(_,i)=>i) : list.split(',').map(Number);
 for(const f of frames) for(let k=0;k<SUB;k++){ await p.evaluate(t=>renderAt(t), f/60 + (SUB>1? (k/SUB)*(1/120):0));
   await p.screenshot({path:`${outdir}/f${String(f).padStart(4,'0')}_${k}.png`,omitBackground:true}); }
 if(errs.length) console.log('ERR',errs); await b.close();
})();
