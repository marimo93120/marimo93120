import sys,glob,numpy as np
from PIL import Image
d,out=sys.argv[1],sys.argv[2]; import os; os.makedirs(out,exist_ok=True)
for f in range(240):
    acc=np.zeros((800,800,4))
    for k in range(4):
        a=np.asarray(Image.open(f'{d}/f{f:04d}_{k}.png').convert('RGBA'),dtype=float)/255
        a[...,:3]*=a[...,3:4]; acc+=a
    acc/=4
    im=Image.fromarray((np.clip(acc,0,1)*255+.5).astype(np.uint8),'RGBA')  # premultiplied
    im=im.resize((200,200),Image.LANCZOS); a=np.asarray(im,dtype=float)
    al=a[...,3:4]; rgb=np.where(al>0,a[...,:3]*255/np.maximum(al,1e-6),0)
    Image.fromarray(np.dstack([np.clip(rgb,0,255),al]).astype(np.uint8),'RGBA').save(f'{out}/f{f:04d}.png')
