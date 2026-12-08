import numpy as np, soundfile as sf, scipy.signal as sg
exec(open('clean.py').read().split('# V2 percussions seules')[0])   # fonctions + pistes découpées (0,70 → 4,70 s)
drum = eq(gate(denoise(dr)), [('hp', 35, 0), ('pk', 95, 1.5), ('pk', 320, -2)])
voc = eq(denoise(vo, 0.7), [('hp', 60, 0), ('pk', 250, -2)])

def lp(x, f, o=2):
    b, a = sg.butter(o, f / (SR / 2))
    return sg.filtfilt(b, a, x, axis=0)

def soften(x, amount, ms=6):
    """Adoucit l'attaque de chaque frappe sans toucher au fond : le gain ne baisse
    que là où l'enveloppe rapide dépasse l'enveloppe lente (les premières ms)."""
    m = np.abs(x).mean(1)
    kf, ks = int(SR * .0015), int(SR * ms / 1000)
    fast = np.convolve(m, np.ones(kf) / kf, 'same')
    slow = np.convolve(m, np.ones(ks) / ks, 'same') + 1e-9
    ratio = np.clip(fast / slow, 1, 8)
    g = 1 / (1 + amount * (ratio - 1))
    g = np.convolve(g, np.ones(48) / 48, 'same')
    return x * g[:, None]

def room(x, ir, wet):
    r = np.stack([sg.fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in range(2)], 1)
    return x + wet * r

irR = sf.read('ir_room.wav')[0]
irF = sf.read('ir_far.wav')[0]
V = {
    'A_etouffe':  lp(soften(drum, 0.6), 2400) + 0.30 * lp(voc, 1800),
    'B_feutre':   lp(soften(drum, 0.8), 3800, 1) + 0.35 * lp(voc, 2600, 1),
    'C_lointain': room(lp(soften(drum, 0.5), 3000) + 0.30 * lp(voc, 2200), irR, 0.45),
    'D_souvenir': room(lp(soften(drum, 0.7), 1700) + 0.25 * lp(voc, 1400), irF, 0.9),
}
for k, x in V.items():
    sf.write(f'disc_{k}.wav', fade(x).astype(np.float32), SR, subtype='FLOAT')
print('ok', list(V))
