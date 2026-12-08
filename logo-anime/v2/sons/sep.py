import torch, soundfile as sf, numpy as np, sys
from demucs.pretrained import get_model
from demucs.apply import apply_model
x,sr=sf.read('ref_audio.wav',dtype='float32'); assert sr==48000
import julius
wav=torch.tensor(x.T); wav44=julius.resample_frac(wav,48000,44100)
m=get_model('htdemucs_ft'); m.eval()
ref=wav44.mean(0); w=(wav44-ref.mean())/ref.std()
with torch.no_grad(): out=apply_model(m,w[None],shifts=4,overlap=0.5,split=True)[0]
out=out*ref.std()+ref.mean()
for i,name in enumerate(m.sources):
    y=julius.resample_frac(out[i],44100,48000).T.numpy(); sf.write(f'stem_{name}.wav',y,48000,subtype='FLOAT')
    print(name, round(20*np.log10(np.sqrt((y**2).mean())+1e-9),1),'dB rms')
