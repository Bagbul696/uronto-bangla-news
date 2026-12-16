"""Anchor voice FINAL = Voice A (Bagbul chose 2026-12-15 from A/B/C samples).

Voice A exact recipe (sample: voice-A-clear-deep.mp3):
  Piper bn_BD-google-medium, speaker 0, length-scale 1.15,
  sentence-silence 0.35, clarity EQ, loudnorm -15. NO pitch/bass.
Any other voice needs Bagbul's explicit approval first: edge-tts only runs
when BOTH URONTO_EDGE_VOICE=1 and URONTO_EDGE_APPROVED=1 are set, so an
accidental env var can never silently replace the chosen voice.
"""
import os, re, subprocess, sys

VOICE_A = {
    "engine": "piper", "model": "bn_BD-google-medium", "speaker": 0,
    "length_scale": 1.15, "sentence_silence": 0.35,
    "label": "Voice A piper bn_BD-google-medium speaker 0 clear (Bagbul chosen)",
}

def run(cmd, **kw):
    print("+", " ".join(cmd[:6]), "...")
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

def normalize_text(text):
    """Clean bulletin text so Piper pronounces it clearly."""
    t = re.sub(r"https?://\S+", " ", text)
    t = t.replace("।।", "।").replace("..", "।")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s*([।!?])\s*", r"\1 ", t)      # pause after sentence end
    t = re.sub(r"\s*([,;:])\s*", r"\1 ", t)
    return t.strip()

def edge_tts(text, out_mp3):
    r = run([sys.executable, "-m", "edge_tts", "--voice", "bn-BD-PradeepNeural",
             "--rate=-5%", "--pitch=-10Hz", "--text", text, "--write-media", out_mp3])
    ok = r.returncode == 0 and os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 5000
    print("[tts] edge-tts Pradeep:", "OK" if ok else f"FAILED {r.stderr[-300:]}")
    return ok

def piper_tts(text, out_wav, workdir):
    model = os.path.join(workdir, "bn_BD-google-medium.onnx")
    if not os.path.exists(model):
        for cand in (os.environ.get("URONTO_PIPER_MODEL", ""),
                     os.path.join(os.path.dirname(__file__), "..", "models",
                                  "bn_BD-google-medium.onnx")):
            if cand and os.path.exists(cand):
                import shutil; shutil.copy(cand, model)
                if os.path.exists(cand + ".json"):
                    shutil.copy(cand + ".json", model + ".json")
                print("[tts] piper model cache theke nilam")
                break
    if not os.path.exists(model):
        base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/bn/bn_BD/google/medium/"
        for f in ("bn_BD-google-medium.onnx", "bn_BD-google-medium.onnx.json"):
            ok = False
            for attempt in range(3):  # model download retry
                r = run(["curl", "-sL", "--retry", "2", "-o", os.path.join(workdir, f), base + f])
                if r.returncode == 0 and os.path.getsize(os.path.join(workdir, f)) > 1000:
                    ok = True; break
            if not ok:
                print("[tts] piper model download FAILED", f)
                return False
    raw = out_wav + ".raw.wav"
    # Voice A exact: speaker 0, slower, sentence pause (sample recipe)
    r = subprocess.run([sys.executable, "-m", "piper", "--model", model,
                        "--speaker", str(VOICE_A["speaker"]),
                        "--length-scale", str(VOICE_A["length_scale"]),
                        "--sentence-silence", str(VOICE_A["sentence_silence"]),
                        "--output_file", raw],
                       input=text.encode(), capture_output=True)
    if r.returncode != 0 or not os.path.exists(raw):
        print("[tts] piper FAILED", r.stderr[-300:])
        return False
    # clarity EQ: NO pitch drop / bass boost (muffled voice-er karon chilo).
    af = ("aresample=48000,highpass=f=80,equalizer=f=300:width_type=o:width=1:g=-3,"
          "equalizer=f=3000:width_type=o:width=1:g=4,treble=g=2,"
          "acompressor=threshold=-18dB:ratio=2.5,loudnorm=I=-15:TP=-1.5")
    r = run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", af, out_wav])
    if r.returncode != 0:  # last resort: raw piper voice, no processing
        r = run(["ffmpeg", "-y", "-v", "error", "-i", raw, out_wav])
        print("[tts] piper raw fallback:", "OK" if r.returncode == 0 else "FAILED")
    else:
        print("[tts] Voice A piper anchor: OK")
    return r.returncode == 0

def synth(text, out_wav, workdir):
    """Returns voice name used. Raises if both fail. Default = Voice A."""
    text = normalize_text(text)
    mp3 = out_wav + ".mp3"
    if (os.environ.get("URONTO_EDGE_VOICE") == "1"
            and os.environ.get("URONTO_EDGE_APPROVED") == "1"
            and edge_tts(text, mp3)):
        r = run(["ffmpeg", "-y", "-v", "error", "-i", mp3,
                 "-af", "loudnorm=I=-16:TP=-1.5", out_wav])
        if r.returncode == 0:
            print("[tts] WARNING: approved edge voice used instead of Voice A")
            return "edge-tts bn-BD-PradeepNeural (approved override)"
    if piper_tts(text, out_wav, workdir):
        return VOICE_A["label"]
    raise RuntimeError("All TTS routes failed")

def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", path])
    return float(out)
