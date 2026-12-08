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

from scipy.ndimage import map_coordinates
CORE={k:np.array([xs.mean(),ys.mean()]) for k in ['ring','turban','beard'] for ys,xs in [np.nonzero(sd[k]>(sd[k].max()-2 if k!='ring' else -1))]}
def scaled(k,sc):
    c=CORE[k] if k!='ring' else np.array(G['EC'])
    X=c[0]+(xx-c[0])/sc; Y=c[1]+(yy-c[1])/sc
    return map_coordinates(sd[k],[Y,X],order=1,mode='nearest')*sc
def grow_s(k,p,sc):
    return cl(scaled(k,sc)-(DM[k]*sc+1)*(1-p)+0.5)
def annulus(c,r,h): return h-np.abs(np.hypot(xx-c[0],yy-c[1])-r)
# hex lattice (zellige)
A=24.0
q=(np.sqrt(3)/3*xx-yy/3)/A; r_=(2/3*yy)/A
def hround(q,r):
    x,z=q,r; y=-x-z; rx,ry,rz=np.round(x),np.round(y),np.round(z)
    dx,dy,dz=np.abs(rx-x),np.abs(ry-y),np.abs(rz-z)
    m1=(dx>dy)&(dx>dz); m2=(~m1)&(dy>dz)
    rx=np.where(m1,-ry-rz,rx); ry=np.where(m2,-rx-rz,ry); rz=-rx-ry
    return rx,rz
hq,hr=hround(q,r_); cx_=A*np.sqrt(3)*(hq+hr/2); cy_=A*1.5*hr
dxh,dyh=xx-cx_,yy-cy_
hexd=np.maximum.reduce([np.abs(dyh), np.abs(dyh*0.5+dxh*np.sqrt(3)/2), np.abs(dyh*0.5-dxh*np.sqrt(3)/2)])
rnc=np.hypot(cx_-G['EC'][0],cy_-G['EC'][1])/rmax
jit=(np.sin(hq*12.9898+hr*78.233)*43758.5453)%1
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

    if C=='E2':  # Éclosion, contour d'abord
        white=np.maximum.reduce([grow('ring',GROW((t-0.10)/0.75)),grow('turban',GROW((t-0.42)/0.80)),
            grow('beard',GROW((t-0.62)/0.85)),glyphs(t,0.90,1.10,0.45)])
    if C=='E3':  # Éclosion respirée : chaque forme pousse en se posant (0,92 -> 1)
        pb,pt,pr=GROW((t-0.12)/0.95),GROW((t-0.38)/0.90),GROW((t-0.62)/0.80)
        white=np.maximum.reduce([grow_s('beard',pb,0.92+0.08*pb),grow_s('turban',pt,0.92+0.08*pt),
            grow_s('ring',pr,0.96+0.04*pr),glyphs(t,0.85,1.10,0.45)])
    if C=='H2':  # le cercle devient la silsila ; le visage éclot au centre
        r1=OUTQ((t-0.10)/0.75)*G['Rpx']; m=INOUT((t-0.70)/0.95)
        dc=annulus(G['CA'],r1,G['h']*0.8) if t>=0.10 else np.full((800,800),-9.0)
        d=dc*(1-m)+sd['arc']*m; lineA=cl(d+0.5)
        inner=np.maximum.reduce([grow('beard',GROW((t-0.80)/0.85)),grow('turban',GROW((t-1.00)/0.80)),grow('ring',GROW((t-1.20)/0.75))])
        white=inner; col=acc*(1-m**1.2)+np.ones(3)*m**1.2; acol=lineA
    if C=='H3':  # à rebours : l'arc s'écrit, son cercle se détache et se referme en écusson
        txt=glyphs(t,0.10,1.00,0.40)
        hgrow=OUTQ((t-0.85)/0.30); m=INOUT((t-0.95)/1.10)
        c=np.array(G['CA'])*(1-m)+np.array(G['EC'])*m
        rho=np.hypot(xx-c[0],yy-c[1]); th=np.arctan2(yy-c[1],xx-c[0])
        target=np.interp(th,TH,RHO,period=2*np.pi)
        dpol=G['h']*hgrow-np.abs(rho-(G['Rpx']*(1-m)+target*m))
        k=np.clip((m-0.82)/0.18,0,1); k=k*k*(3-2*k)
        d=dpol*(1-k)+sd['ring']*k if t>=0.85 else np.full((800,800),-9.0)
        inner=np.maximum(grow('beard',GROW((t-1.60)/0.75)),grow('turban',GROW((t-1.70)/0.75)))
        white=np.maximum(txt,inner); col=acc*(1-m**1.5)+np.ones(3)*m**1.5; acol=cl(d+0.5)
    if C=='N1':  # Guilloché : lignes concentriques du contour vers le cœur, qui fusionnent
        sp=9.0; out=[]
        for k,t0,du in [('ring',0.10,0.85),('turban',0.35,1.00),('beard',0.55,1.05)]:
            qq=SOFT((t-t0)/du); duty=cl(qq*1.7-0.7*np.clip(sd[k],0,None)/DM[k])
            ph=(np.clip(sd[k],0,None)/sp)%1
            st=cl(np.minimum(ph*sp,(duty-ph)*sp)+0.5)*(duty>0)
            out.append(cl(sd[k]+0.5)*np.maximum(st,cl((duty-0.8)/0.2)))
        white=np.maximum.reduce(out+[glyphs(t,0.95,1.10,0.45)])
    if C=='N2':  # Zellige : tesselles hexagonales qui grandissent depuis leur centre
        dl=0.10+1.05*rnc+0.18*jit; pz=OUTQ((t-dl)/0.38)
        tile=cl(pz*(A*0.95+1.5)-hexd+0.5)
        shape=np.maximum.reduce([cl(sd[k]+0.5) for k in ['ring','turban','beard']])
        white=np.maximum(shape*tile,glyphs(t,1.00,1.05,0.45))

    if C=='IE':   # 1 inversé : silsila, puis visage, toque, contour
        white=np.maximum.reduce([glyphs(t,0.10,0.85,0.40),grow('beard',GROW((t-0.95)/0.85)),
            grow('turban',GROW((t-1.15)/0.80)),grow('ring',GROW((t-1.35)/0.70))])
    if C=='IE2':  # 1A inversé : silsila, puis contour, toque, visage
        white=np.maximum.reduce([glyphs(t,0.10,0.85,0.40),grow('ring',GROW((t-0.95)/0.75)),
            grow('turban',GROW((t-1.20)/0.80)),grow('beard',GROW((t-1.40)/0.85))])
    if C=='IE3':  # 1B inversé : silsila, puis éclosion respirée
        pb,pt,pr=GROW((t-0.95)/0.95),GROW((t-1.15)/0.90),GROW((t-1.35)/0.80)
        white=np.maximum.reduce([glyphs(t,0.10,0.85,0.40),grow_s('beard',pb,0.92+0.08*pb),
            grow_s('turban',pt,0.92+0.08*pt),grow_s('ring',pr,0.96+0.04*pr)])
    if C=='IH':   # 3 inversé : silsila, puis un point devient cercle puis écusson, puis le visage
        sx=OUTQ((t-0.95)/0.75); m=INOUT((t-1.15)/0.85); c=np.array(G['EC'])
        rt=np.median(rE[(sd['ring']>0)&(sd['ring']<1.5)])
        rho=np.hypot(xx-c[0],yy-c[1]); th=np.arctan2(yy-c[1],xx-c[0])
        target=np.interp(th,TH,RHO,period=2*np.pi)
        dpol=G['h']-np.abs(rho-sx*((1-m)*rt+m*target))
        k=np.clip((m-0.82)/0.18,0,1); k=k*k*(3-2*k)
        d=dpol*(1-k)+sd['ring']*k if t>=0.95 else np.full((800,800),-9.0)
        inner=np.maximum(grow('beard',GROW((t-1.55)/0.75)),grow('turban',GROW((t-1.65)/0.75)))
        white=np.maximum(glyphs(t,0.10,0.85,0.40),inner); col=acc*(1-m**1.5)+np.ones(3)*m**1.5; acol=cl(d+0.5)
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
