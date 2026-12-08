import numpy as np, json, sys, os
from PIL import Image
C=sys.argv[1]; OUT=sys.argv[2]; FR=sys.argv[3] if len(sys.argv)>3 else 'all'; ACC=sys.argv[4] if len(sys.argv)>4 else '#EDB430'
F=np.load('fields.npz'); G=json.load(open('geo800.json'))
sd={k:F[k] for k in ['ring','turban','beard','arc']}; u=F['u']; rE=F['rE']
DM={k:float(v.max()) for k,v in sd.items()}
un=np.clip((u-37)/284,0,1)
emb=(sd['ring']>-2)|(sd['turban']>-2)|(sd['beard']>-2); rmax=rE[sd['ring']>0].max(); rn=rE/rmax
yy,xx=np.mgrid[0:800,0:800].astype(np.float32)
acc=np.array([int(ACC[i:i+2],16) for i in (1,3,5)])/255
def bez(x1,y1,x2,y2):
    t=np.linspace(0,1,2001); bx=3*x1*t*(1-t)**2+3*x2*t*t*(1-t)+t**3; by=3*y1*t*(1-t)**2+3*y2*t*t*(1-t)+t**3
    return lambda x: np.interp(np.clip(x,0,1),bx,by)
SOFT=bez(.42,0,.18,1); OUTQ=bez(.22,1,.36,1); INOUT=bez(.55,0,.25,1); GROW=bez(.3,0,.1,1)
cl=lambda v:np.clip(v,0,1)
def grow(k,p): return cl(sd[k]-(DM[k]+1)*(1-p)+0.5)          # pousse depuis le squelette
def fill_in(k,p): return cl(sd[k]+0.5)*cl((DM[k]+1)*p-sd[k]+0.5) # remplit depuis le contour
def glyphs(t,t0,span,dur): return grow('arc',GROW((t-(t0+span*un))/dur))
sk=sd['ring']>DM['ring']-1.3; ys,xs=np.nonzero(sk); E0=G['EC']
ta=np.arctan2(ys-E0[1],xs-E0[0]); ra=np.hypot(xs-E0[0],ys-E0[1])
bins=np.linspace(-np.pi,np.pi,721); idx=np.digitize(ta,bins)-1
TH=(bins[:-1]+bins[1:])/2; RHO=np.array([np.median(ra[idx==i]) if (idx==i).any() else np.nan for i in range(720)])
ok=~np.isnan(RHO); RHO=np.interp(TH,TH[ok],RHO[ok],period=2*np.pi)
RHO=np.convolve(np.r_[RHO[-4:],RHO,RHO[:4]],np.ones(9)/9,'valid')
def frame(t):
    white=np.zeros((800,800),np.float32); col=None; acol=None
    if C=='E':   # Éclosion : tout pousse depuis son propre cœur, du visage vers l'extérieur
        white=np.maximum.reduce([grow('beard',GROW((t-0.12)/0.85)),grow('turban',GROW((t-0.38)/0.80)),
            grow('ring',GROW((t-0.62)/0.70)),glyphs(t,0.85,1.10,0.45)])
    if C=='G':   # Gravure : contour au trait fin, puis la matière se remplit vers le cœur
        ang=((np.degrees(np.arctan2(yy-G['EC'][1],xx-G['EC'][0]))+90)%360)  # 0 = haut, sens horaire
        ang=(360-ang)%360/360                                              # anti-horaire (sens de lecture)
        front=SOFT((t-0.10)/1.05)*1.06
        rev=cl((front-ang)/0.035)
        lines=[cl(np.minimum(sd[k]+0.5,2.9-sd[k]))*rev for k in ['ring','turban','beard']]
        fills=[fill_in('ring',SOFT((t-0.80)/0.45)),fill_in('turban',SOFT((t-0.95)/0.80)),fill_in('beard',SOFT((t-1.10)/0.85))]
        white=np.maximum.reduce(lines+fills+[glyphs(t,1.30,1.10,0.45)])
    if C=='H':   # Halqa : un point devient cercle, s'ouvre jusqu'à l'arc, se referme en écusson
        r1=OUTQ((t-0.10)/0.75)*G['Rpx']; m=INOUT((t-0.66)/1.20); w=m**2
        c=np.array(G['CA'])*(1-m)+np.array(G['EC'])*m
        rt=np.median(rE[(sd['ring']>0)&(sd['ring']<1.5)])
        r=r1*(1-m)+rt*m
        rho=np.hypot(xx-c[0],yy-c[1]); th=np.arctan2(yy-c[1],xx-c[0])
        target=np.interp(th,TH,RHO,period=2*np.pi)
        dpol=G['h']-np.abs(rho-(r1*(1-m)+target*m))
        k=np.clip((m-0.82)/0.18,0,1); k=k*k*(3-2*k)
        d=dpol*(1-k)+sd['ring']*k if t>=0.10 else np.full_like(dpol,-9)
        ringA=cl(d+0.5)
        inner=np.maximum(grow('beard',GROW((t-1.45)/0.75)),grow('turban',GROW((t-1.55)/0.75)))
        white=np.maximum(inner,glyphs(t,0.62,1.00,0.40))
        col=acc*(1-m**1.5)+np.ones(3)*m**1.5; acol=ringA
    rgb=np.repeat(white[...,None],3,2); a=white.copy()
    if acol is not None: rgb=col*acol[...,None]+rgb*(1-acol[...,None]); a=acol+a*(1-acol)
    return np.dstack([rgb,a])  # premultiplied
os.makedirs(OUT,exist_ok=True)
frames=range(240) if FR=='all' else [int(x) for x in FR.split(',')]
for f in frames:
    acc4=sum(frame(f/60+(k/4)/120) for k in range(4))/4
    im=Image.fromarray((cl(acc4)*255+.5).astype(np.uint8),'RGBA').resize((200,200),Image.LANCZOS)
    a=np.asarray(im,dtype=np.float32); al=a[...,3:4]; rgb=np.where(al>0,a[...,:3]*255/np.maximum(al,1e-3),0)
    Image.fromarray(np.dstack([np.clip(rgb,0,255),al]).astype(np.uint8),'RGBA').save(f'{OUT}/f{f:04d}.png')
