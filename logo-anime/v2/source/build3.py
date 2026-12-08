import json
D=json.load(open('data.json'))
html=r'''<!doctype html><html><head><meta charset="utf-8"><title>Rajabiya outro v2</title>
<style>html,body{margin:0;width:800px;height:800px;overflow:hidden;background:var(--bg,#000)}svg{position:absolute;left:0;top:0}</style></head><body>
<svg id="s" width="800" height="800" viewBox="0 0 800 800"><defs id="defs"></defs><g id="logo"></g></svg>
<script>
const D=__DATA__;
const P=new URLSearchParams(location.search);
const CON=P.get('c')||'A', ACC=P.get('accent')||'#EDB430', W=+(P.get('w')||448);
document.documentElement.style.setProperty('--bg',P.get('bg')||'#000');
const NS='http://www.w3.org/2000/svg', $=id=>document.getElementById(id);
const BOX='maskUnits="userSpaceOnUse" x="-2500" y="-2000" width="8000" height="7000"';
const SH=(id,d,tr)=>`<g id="${id}"><g transform="${tr||''}translate(0,2624) scale(0.1,-0.1)"><path d="${d}"/></g></g>`;
let defs=SH('ringS',D.ring)+SH('turbanS',D.turban)+SH('beardS',D.beard)+
 `<g id="arcS"><g transform="translate(${D.adx},${D.ady})"><g transform="translate(0,${D.ah}) scale(0.1,-0.1)"><path d="${D.arc}"/></g></g></g>`+
 `<path id="cl" d="${D.cl}"/><path id="clR" d="${D.clRolled}"/><path id="comet" d="${D.comet}"/>`+
 `<filter id="fA" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="40"/></filter>`+
 `<filter id="fS" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8"/></filter>`+
 `<filter id="fInk" x="-20%" y="-20%" width="140%" height="140%"><feMorphology id="ink1" operator="dilate" radius="0"/><feGaussianBlur id="ink2" stdDeviation="0"/></filter>`;
const mask=(id,inner)=>`<mask id="${id}" ${BOX}>${inner}</mask>`;
const strokeMask=(id,href)=>mask(id,`<use href="#${href}" id="${id}_s" fill="none" stroke="#fff" stroke-width="170" stroke-linecap="butt"/>`);
let body='';
if(CON==='A'){
  defs+=mask('mWords','<g filter="url(#fA)">'+D.words.map((w,k)=>`<path id="w${k}" fill="#fff"/>`).join('')+'</g>')
   +strokeMask('mRing','clR')+mask('mIn','<path id="inW" fill="#fff" filter="url(#fA)"/>');
  body=`<g mask="url(#mWords)"><use href="#arcS" fill="#fff"/></g>
   <g mask="url(#mRing)"><use href="#ringS" fill="#fff"/></g>
   <g mask="url(#mIn)"><use href="#turbanS" fill="#fff"/><use href="#beardS" fill="#fff"/></g>
   <use id="gold" href="#comet" fill="none" stroke="${ACC}" stroke-width="52" stroke-linecap="round"/>`;
}
if(CON==='B'){
  defs+=strokeMask('mRing','cl')+strokeMask('mTip','cl')
   +mask('mTur','<rect id="turR" y="-500" width="9000" height="4000" fill="#fff" filter="url(#fS)"/>')
   +mask('mTurE','<rect id="turE" y="-500" width="30" height="4000" fill="#fff"/>')
   +mask('mBea','<rect id="beaR" x="-500" y="-3000" width="4000" height="3000" fill="#fff" filter="url(#fS)"/>')
   +mask('mBeaE','<rect id="beaE" x="-500" width="4000" height="30" fill="#fff"/>')
   +mask('mArc','<path id="arcW" fill="#fff" filter="url(#fA)"/>')+mask('mArcE','<path id="arcE" fill="#fff"/>');
  body=`<g mask="url(#mRing)"><use href="#ringS" fill="#fff"/></g><g mask="url(#mTip)"><use href="#ringS" fill="${ACC}"/></g>
   <g mask="url(#mTur)"><use href="#turbanS" fill="#fff"/></g><g mask="url(#mTurE)"><use href="#turbanS" fill="${ACC}"/></g>
   <g mask="url(#mBea)"><use href="#beardS" fill="#fff"/></g><g mask="url(#mBeaE)"><use href="#beardS" fill="${ACC}"/></g>
   <g mask="url(#mArc)"><use href="#arcS" fill="#fff"/></g><g mask="url(#mArcE)"><use href="#arcS" fill="${ACC}"/></g>`;
}
if(CON==='C'){
  defs+=mask('mAp','<path id="ap" fill="#fff" filter="url(#fA)"/>');
  body=`<g id="stamp" filter="url(#fInk)"><g id="stampFill"><use href="#ringS"/><use href="#turbanS"/><use href="#beardS"/></g></g>
   <g mask="url(#mAp)"><g id="ringTxt"><use href="#arcS" fill="#fff"/></g></g>`;
}

const FL=bez(.42,0,.18,1);
if(CON==='P1'){ // un seul trait : arc -> raccord -> écusson
  defs+=mask('mArc','<path id="arcW" fill="#fff" filter="url(#fA)"/>')+mask('mArcE','<path id="arcE" fill="#fff"/>')
   +strokeMask('mRing','clR')+mask('mIn','<path id="inW" fill="#fff" filter="url(#fA)"/>');
  body=`<g mask="url(#mArc)"><use href="#arcS" fill="#fff"/></g><g mask="url(#mArcE)"><use href="#arcS" fill="${ACC}"/></g>
   <g mask="url(#mRing)"><use href="#ringS" fill="#fff"/></g>
   <g mask="url(#mIn)"><use href="#turbanS" fill="#fff"/><use href="#beardS" fill="#fff"/></g>
   <use id="gold" href="#comet" fill="none" stroke="${ACC}" stroke-width="52" stroke-linecap="round"/>`;
}
if(CON==='P2'){ // un seul balayage circulaire
  defs+=mask('mSw','<path id="sw" fill="#fff" filter="url(#fA)"/>')+mask('mSwE','<path id="swE" fill="#fff"/>');
  body=`<g mask="url(#mSw)"><use href="#arcS" fill="#fff"/><use href="#ringS" fill="#fff"/><use href="#turbanS" fill="#fff"/><use href="#beardS" fill="#fff"/></g>
   <g mask="url(#mSwE)"><use href="#arcS" fill="${ACC}"/><use href="#ringS" fill="${ACC}"/><use href="#turbanS" fill="${ACC}"/><use href="#beardS" fill="${ACC}"/></g>`;
}
if(CON==='P3'){ // la chaîne s'écoule et se pose ; l'écusson monte
  defs+=mask('mTxt','<path id="txW" fill="#fff" filter="url(#fA)"/>')
   +mask('mUp','<rect id="upR" x="-1000" width="4000" height="6000" fill="#fff" filter="url(#fA)"/>')
   +mask('mUpE','<rect id="upE" x="-1000" width="4000" height="28" fill="#fff"/>');
  body=`<g id="rot"><g mask="url(#mTxt)"><use href="#arcS" fill="#fff"/></g></g>
   <g mask="url(#mUp)"><use href="#ringS" fill="#fff"/><use href="#turbanS" fill="#fff"/><use href="#beardS" fill="#fff"/></g>
   <g mask="url(#mUpE)"><use href="#ringS" fill="${ACC}"/><use href="#turbanS" fill="${ACC}"/><use href="#beardS" fill="${ACC}"/></g>`;
}
if(CON==='P4'){ // lumière rasante : une seule bande diagonale
  defs+=mask('mDg','<path id="dg" fill="#fff" filter="url(#fB)"/>')+mask('mDgE','<path id="dgE" fill="#fff"/>')
   +'<filter id="fB" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="110"/></filter>';
  body=`<g mask="url(#mDg)"><use href="#arcS" fill="#fff"/><use href="#ringS" fill="#fff"/><use href="#turbanS" fill="#fff"/><use href="#beardS" fill="#fff"/></g>
   <g mask="url(#mDgE)"><use href="#arcS" fill="${ACC}"/><use href="#ringS" fill="${ACC}"/><use href="#turbanS" fill="${ACC}"/><use href="#beardS" fill="${ACC}"/></g>`;
}

$('defs').innerHTML=defs; $('logo').innerHTML=body;
// ---------- helpers
const clamp=v=>Math.max(0,Math.min(1,v)), seg=(t,a,d)=>clamp((t-a)/d), lerp=(a,b,p)=>a+(b-a)*p;
function bez(x1,y1,x2,y2){return x=>{if(x<=0)return 0;if(x>=1)return 1;let t=x;for(let i=0;i<8;i++){const cx=3*x1*t*(1-t)**2+3*x2*t*t*(1-t)+t**3-x;const dx=3*x1*(1-t)**2+6*(x2-x1)*t*(1-t)+3*(1-x2)*t*t;if(Math.abs(dx)<1e-6)break;t-=cx/dx;t=Math.min(1,Math.max(0,t))}return 3*y1*t*(1-t)**2+3*y2*t*t*(1-t)+t**3}}
const QALAM=bez(.55,0,.15,1), CAM=bez(.45,0,.55,1), SINE=bez(.37,0,.63,1), OUTQ=bez(.22,1,.36,1);
const R=6000;
function wedge(c,a0,a1){if(Math.abs(a1-a0)<1e-3)return 'M0,0';const n=Math.max(8,Math.ceil(Math.abs(a1-a0)/2));let d=`M${c[0]},${c[1]}`;for(let i=0;i<=n;i++){const a=(a0+(a1-a0)*i/n)*Math.PI/180;d+=` L${c[0]+R*Math.cos(a)},${c[1]+R*Math.sin(a)}`}return d+'Z'}
const U=u=>90-u; // arc reading coordinate -> svg angle (deg)
function dashRange(el,from,to){ // show [from,to] along path
  const len=Math.max(0,to-from); el.setAttribute('stroke-dasharray',`${len} 1e6`); el.setAttribute('stroke-dashoffset',-from); el.style.opacity=len>0.5?1:0;}
function hexMix(a,b,p){const h=s=>[1,3,5].map(i=>parseInt(s.slice(i,i+2),16));const A=h(a),B=h(b);return 'rgb('+A.map((v,i)=>Math.round(v+(B[i]-v)*p)).join(',')+')'}
function springX(t,z,f){if(t<=0)return 0;const w=2*Math.PI*f,wd=w*Math.sqrt(1-z*z);return 1-Math.exp(-z*w*t)*(Math.cos(wd*t)+z/Math.sqrt(1-z*z)*Math.sin(wd*t))}
// angle table for a path around emblem centre
function angleTable(path){const L=path.getTotalLength(),N=600,c=D.emC,out=[];let prev=null,acc=0;
  for(let i=0;i<=N;i++){const p=path.getPointAtLength(L*i/N);let a=Math.atan2(p.y-c[1],p.x-c[0])*180/Math.PI;
    if(prev!==null){let d=a-prev;while(d>180)d-=360;while(d<-180)d+=360;acc+=d}else acc=a;prev=a;out.push(acc)}
  return l=>{const x=clamp(l/L)*N,i=Math.floor(x),f=x-i;return i>=N?out[N]:out[i]+(out[i+1]-out[i])*f}}
const BB=D.bbox, MX=(BB[0]+BB[2])/2, MY=(BB[1]+BB[3])/2, S0=W/(BB[2]-BB[0]);
let Lr,Lc,Lt,angR;
if(CON==='A'||CON==='P1'){Lr=$('clR').getTotalLength();Lt=$('comet').getTotalLength();Lc=Lt-Lr;angR=angleTable($('clR'))}
const ARC0=37,ARC1=321,La=D.R*(ARC1-ARC0)*Math.PI/180;
if(CON==='B'){Lr=$('cl').getTotalLength()}
window.renderAt=function(t){
  const s=S0*(1+0.015*CAM(t/4));
  $('logo').setAttribute('transform',`translate(${400-MX*s},${400-MY*s}) scale(${s})`);
  if(CON==='A'){
    D.words.forEach((w,k)=>{const p=QALAM(seg(t,0.12+k*0.17,0.36));const u0=w.u0-2,u1=u0+p*(w.u1-w.u0+4);
      $('w'+k).setAttribute('d',p>0?wedge(D.CA,U(u0),U(u1)):'M0,0')});
    const sg=0.16*Lr, h=QALAM(seg(t,1.80,1.20))*(Lt+sg), tail=h-sg;
    dashRange($('gold'),Math.max(0,tail),Math.min(h,Lt)); if(tail>=Lt)$('gold').style.opacity=0;
    const wh=clamp((tail-Lc)/Lr)*Lr; dashRange($('mRing_s'),0,wh);
    const a0=angR(0),a1=angR(wh); const ov=40*clamp((wh/Lr-0.8)/0.2); $('inW').setAttribute('d',wh>1?wedge(D.emC,a0+30,a1-ov):'M0,0');
  }
  if(CON==='B'){
    const hp=SINE(seg(t,0.30,0.88)), h=hp*Lr, tip=0.06*Lr*(1-seg(t,1.08,0.10));
    dashRange($('mRing_s'),0,h); dashRange($('mTip_s'),Math.max(0,h-tip),h);
    const ex=lerp(1530,330,QALAM(seg(t,0.92,0.58))); $('turR').setAttribute('x',ex); $('turE').setAttribute('x',ex-4);
    const ey=lerp(1130,2390,QALAM(seg(t,1.18,0.68))); $('beaR').setAttribute('y',ey-3000); $('beaE').setAttribute('y',ey-26);
    const pa=QALAM(seg(t,1.86,1.12)), u=lerp(35,322,pa);
    $('arcW').setAttribute('d',pa>0?wedge(D.CA,U(35),U(u)):'M0,0');
    $('arcE').setAttribute('d',pa>0&&pa<1?wedge(D.CA,U(Math.max(35,u-3.2)),U(u)):'M0,0');
  }

  if(CON==='P1'){
    const sg=0.14*Lr, T=La+Lt+sg, d=FL(seg(t,0.12,2.9))*T;
    const ua=ARC0+clamp(d/La)*(ARC1-ARC0);
    $('arcW').setAttribute('d',d>0?wedge(D.CA,U(ARC0-3),U(ua)):'M0,0');
    $('arcE').setAttribute('d',d>0&&d<La?wedge(D.CA,U(Math.max(ARC0,ua-3)),U(ua)):'M0,0');
    const h=d-La, tail=h-sg; dashRange($('gold'),Math.max(0,tail),Math.max(0,Math.min(h,Lt))); if(tail>=Lt||h<=0)$('gold').style.opacity=0;
    const wh=clamp((tail-Lc)/Lr)*Lr; dashRange($('mRing_s'),0,wh);
    const ov=40*clamp((wh/Lr-0.8)/0.2), a0=angR(0),a1=angR(wh); $('inW').setAttribute('d',wh>1?wedge(D.emC,a0+30,a1-ov):'M0,0');
  }
  if(CON==='P2'){
    const p=FL(seg(t,0.12,2.5)), a=92-p*372;
    $('sw').setAttribute('d',p>0?wedge(D.CA,98,a):'M0,0');
    $('swE').setAttribute('d',p>0&&p<1?wedge(D.CA,a+3.5,a):'M0,0');
  }
  if(CON==='P3'){
    const p=FL(seg(t,0.12,2.6)), th=(1-p)*(ARC1-ARC0);
    $('rot').setAttribute('transform',`rotate(${th} ${D.CA[0]} ${D.CA[1]})`);
    $('txW').setAttribute('d',wedge(D.CA,U(ARC0-3+th),U(ARC1+3)));
    const q=FL(seg(t,0.45,2.1)), y=lerp(2700,100,q);
    $('upR').setAttribute('y',y); $('upE').setAttribute('y',y-6); $('upE').style.opacity=q>0&&q<1?1:0;
  }
  if(CON==='P4'){
    const p=FL(seg(t,0.12,2.4)), k=lerp(-1250,4450,p); // position along (1,1)
    const band=(c0,c1)=>{const n=[0.7071,0.7071],tg=[-0.7071,0.7071],L=9000;const P=(c)=>[n[0]*c,n[1]*c];
      const a=P(c0),b=P(c1);return `M${a[0]-tg[0]*L},${a[1]-tg[1]*L} L${a[0]+tg[0]*L},${a[1]+tg[1]*L} L${b[0]+tg[0]*L},${b[1]+tg[1]*L} L${b[0]-tg[0]*L},${b[1]-tg[1]*L}Z`};
    $('dg').setAttribute('d',band(-9000,k)); $('dgE').setAttribute('d',p>0&&p<1?band(k-130,k-100):'M0,0');
  }
  if(CON==='C'){
    const t0=0.30, on=t>=t0, fix=OUTQ(seg(t,t0,0.12));
    $('stamp').style.opacity=on?1:0;
    $('ink1').setAttribute('radius',on?18*(1-fix):0); $('ink2').setAttribute('stdDeviation',on?7*(1-fix):0);
    $('stampFill').setAttribute('fill',hexMix(ACC,'#ffffff',OUTQ(seg(t,t0+0.06,0.5))));
    const sc=1+0.012*(1-fix), c=D.emC; $('stamp').setAttribute('transform',`translate(${c[0]},${c[1]}) scale(${sc}) translate(${-c[0]},${-c[1]})`);
    const rot=14*(1-springX(t-0.42,0.8,0.7));
    $('ringTxt').setAttribute('transform',`rotate(${t<0.42?14:rot} ${D.CA[0]} ${D.CA[1]})`);
    $('ringTxt').style.opacity=OUTQ(seg(t,0.42,0.22));
    $('ap').setAttribute('d',wedge(D.CA,U(37),U(321)));
  }
};
window.render=window.renderAt; renderAt(+(P.get('t')||4)); window.__ready=true;
</script></body></html>'''
open('outro3.html','w').write(html.replace('__DATA__',json.dumps(D)))
