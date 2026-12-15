"""Original synth music bed + SFX (no copyright)."""
import os, subprocess
import numpy as np
SR=44100
def save_wav(path,x):
    x=np.clip(x,-0.98,0.98); raw=(x*32767).astype(np.int16).tobytes()
    subprocess.run(["ffmpeg","-y","-v","error","-f","s16le","-ar",str(SR),"-ac","1",
                    "-i","-","-c:a","pcm_s16le",path],input=raw,check=True)
def tone(freq,dur,amp=0.2,attack=0.02,decay=None):
    t=np.arange(int(SR*dur))/SR; env=np.minimum(1,t/max(attack,1e-4))
    if decay: env*=np.exp(-t/decay)
    return amp*env*(np.sin(2*np.pi*freq*t)+0.35*np.sin(4*np.pi*freq*t)+0.12*np.sin(6*np.pi*freq*t))
def make_assets(workdir,seconds=60):
    sting=np.zeros(int(SR*1.6)); t=np.arange(int(SR*0.7))/SR
    sting[:len(t)]+=0.16*np.sin(2*np.pi*(300+900*t/0.7)*t)*(t/0.7)
    for fr in (220,277.18,329.63,440):
        seg=tone(fr,0.9,0.13,0.005,0.35); s=int(SR*0.7); sting[s:s+len(seg)]+=seg
    save_wav(os.path.join(workdir,"sting.wav"),sting)
    rng=np.random.default_rng(3); n=int(SR*0.55)
    whoosh=np.convolve(rng.standard_normal(n),np.ones(60)/60,mode='same')
    whoosh*=np.sin(np.pi*np.arange(n)/n)**2
    save_wav(os.path.join(workdir,"whoosh.wav"),0.5*whoosh/np.max(np.abs(whoosh)))
    chords=[(110,220,261.63,329.63),(87.31,174.61,220,261.63),
            (98,196,261.63,329.63),(98,196,246.94,293.66)]
    bed=np.zeros(int(SR*seconds)); bar=2.0
    for i in range(int(seconds/bar)):
        ch=chords[i%4]; start=int(i*bar*SR)
        for fr in ch:
            seg=tone(fr,bar,0.085,0.35)*np.linspace(0.7,1.0,int(SR*bar))
            end=min(start+len(seg),len(bed)); bed[start:end]+=seg[:end-start]
        for b in range(4):
            s=start+int(b*0.5*SR); seg=tone(ch[0],0.32,0.16,0.005,0.11)
            end=min(s+len(seg),len(bed)); bed[s:end]+=seg[:end-s]
    save_wav(os.path.join(workdir,"bed.wav"),bed)
    # breaking-news alert: two-tone beep + sweep (per item start)
    alert=np.zeros(int(SR*0.9))
    for j,fr in enumerate((880,1318.5)):
        seg=tone(fr,0.22,0.30,0.005,0.12); st=int(SR*(0.05+j*0.28))
        alert[st:st+len(seg)]+=seg
    t=np.arange(int(SR*0.35))/SR
    alert[int(SR*0.55):int(SR*0.55)+len(t)]+=0.14*np.sin(2*np.pi*(500+700*t/0.35)*t)*(1-t/0.35)
    save_wav(os.path.join(workdir,"alert.wav"),alert)
    return bed
