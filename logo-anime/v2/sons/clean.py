import numpy as np, soundfile as sf, scipy.signal as sg, noisereduce as nr
SR=48000; A,B=0.70,4.70
def cut(x): return x[int(A*SR):int(B*SR)]
dr=cut(sf.read('stem_drums.wav')[0]); vo=cut(sf.read('stem_vocals.wav')[0]); orig=cut(sf.read('ref_audio.wav')[0])
def env(m,ms=5):
    k=int(SR*ms/1000); return np.sqrt(np.convolve(m**2,np.ones(k)/k,'same'))+1e-9
def gate(x,thr_db=-42,rng_db=-40,att=1,rel=140):
    m=np.abs(x).max(1); e=20*np.log10(env(x.mean(1),3)/np.abs(x).max())
    g=np.where(e>thr_db,1.0,10**(rng_db/20)); a=np.exp(-1/(SR*att/1000)); r=np.exp(-1/(SR*rel/1000))
    out=np.empty_like(g); s=g[0]
    for i,v in enumerate(g): s = a*s+(1-a)*v if v>s else r*s+(1-r)*v; out[i]=s
    return x*out[:,None]
def denoise(x,prop=0.9):
    m=x.mean(1); e=env(m,20); quiet=e<np.percentile(e,25)
    noise=x[quiet]
    return np.stack([nr.reduce_noise(y=x[:,c],sr=SR,y_noise=noise[:,c],stationary=True,prop_decrease=prop,n_fft=4096) for c in range(2)],1)
def eq(x,specs):
    y=x.copy()
    for kind,f,g in specs:
        if kind=='hp': b,a=sg.butter(2,f/(SR/2),'high')
        else:
            A_=10**(g/40); w=2*np.pi*f/SR; al=np.sin(w)/(2*0.9); c=np.cos(w)
            b=[1+al*A_,-2*c,1-al*A_]; a=[1+al/A_,-2*c,1-al/A_]
        y=sg.lfilter(b,a,y,axis=0)
    return y
def fade(x,fo=0.8):
    n=len(x); t=np.arange(n)/SR; g=np.clip((B-A-t)/fo,0,1)**2; g*=np.clip(t/0.004,0,1); return x*g[:,None]
# V2 percussions seules, nettoyées
v2=fade(eq(gate(denoise(dr)),[('hp',35,0),('pk',95,1.5),('pk',320,-2),('pk',3500,1.5)]))
# V3 percussions + voix nettoyées, voix en retrait (-9 dB)
voc=eq(denoise(vo,0.7),[('hp',60,0),('pk',250,-2)])
v3=fade(eq(gate(denoise(dr)),[('hp',35,0),('pk',95,1.5),('pk',320,-2)])+voc*10**(-9/20))
# V4 reconstruction : chaque frappe remplacée par le meilleur exemplaire de sa famille
m=dr.mean(1); e=env(m,10); pk,_=sg.find_peaks(e,height=e.max()*0.12,distance=int(SR*0.12))
L=int(SR*0.32); hits=[]
for p in pk:
    s=max(0,p-int(SR*0.012)); seg=dr[s:s+L]
    if len(seg)<L: continue
    F=np.abs(np.fft.rfft(seg.mean(1)*np.hanning(L))); fr=np.fft.rfftfreq(L,1/SR); cen=(F*fr).sum()/F.sum()
    hits.append((s,e[p],cen))
cens=np.array([h[2] for h in hits]); split=np.median(cens)
cl=lambda c:int(c>split)
clean_score=lambda h: h[1]  # strongest = least bleed relative
best={}
for h in hits:
    k=cl(h[2]); best[k]=max(best.get(k,h),h,key=clean_score)
v4=np.zeros_like(dr); tail=np.exp(-np.arange(L)/(SR*0.09))[:,None]
for s,amp,c in hits:
    bs,ba,_=best[cl(c)]; smp=gate(denoise(dr[bs:bs+L]),-38,-60)*tail; fi=int(SR*0.004); smp[:fi]*=np.linspace(0,1,fi)[:,None]**2
    v4[s:s+L]+=smp*(amp/ba)
v4=fade(eq(v4,[('hp',35,0),('pk',95,1.5),('pk',320,-2),('pk',3500,1.5)]))
print('hits',len(hits),'classes',{k:round(v[2]) for k,v in best.items()})
def lufs_norm(x,name):
    sf.write(f'tmp_{name}.wav',x.astype(np.float32),SR,subtype='FLOAT')
for n,x in [('v2',v2),('v3',v3),('v4',v4),('orig',orig)]: lufs_norm(x,n)
# residual between hits: rms of quietest 30% of 20ms windows relative to peak window
for n,x in [('orig',orig),('v2',v2),('v3',v3),('v4',v4)]:
    e=env(x.mean(1),20)[int(0.15*SR):int(3.1*SR)]; print(n,'résiduel entre frappes',round(20*np.log10(np.percentile(e,30)/e.max()),1),'dB')
