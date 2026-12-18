"""Anchor voice FINAL = Voice A (Bagbul chose 2026-12-15 from A/B/C samples).

Voice A exact recipe (sample: voice-A-clear-deep.mp3):
  Piper bn_BD-google-medium, speaker 0, length-scale 1.15,
  sentence-silence 0.35, clarity EQ, loudnorm -15. NO pitch/bass.
Any other voice needs Bagbul's explicit approval first: edge-tts only runs
when BOTH URONTO_EDGE_VOICE=1 and URONTO_EDGE_APPROVED=1 are set, so an
accidental env var can never silently replace the chosen voice.
"""
import os, re, subprocess, sys
try:
    import control as _ctl
except Exception:
    _ctl=None

VOICE_A = {
    "engine": "piper", "model": "bn_BD-google-medium", "speaker": 0,
    # Clarity pass 2026-12-16 (Bagbul: "kotha poriskar hocche na"):
    # same approved Voice A speaker, slower than the 1.02 Somoy pace
    # (fast pace was swallowing words), longer sentence pauses,
    # lower duration-noise so words do not rush/clip.
    "length_scale": 1.12, "sentence_silence": 0.05,
    # Pace pass 2026-12-16 (Bagbul: "kothao jore, kothao aste"):
    # measured sentence pace varied 6.2-7.9 units/sec. Lower duration
    # noise + per-sentence tempo normalization to a fixed pace below.
    "noise_scale": 0.60, "noise_w_scale": 0.50,
    "target_units_per_sec": 7.4, "pause_sec": 0.35,
    "label": "Voice A piper speaker 0 clear-even-pace (pace pass 2026-12-16)",
}
# Admin panel voice control (Bagbul panel theke speaker/pace bodlabe)
if _ctl:
    try:
        _sp=_ctl.val("voice_speaker")
        if _sp is not None: VOICE_A["speaker"]=int(_sp)
        _pace=str(_ctl.val("voice_pace","anchor"))
        if _pace=="slow": VOICE_A.update(length_scale=1.22,target_units_per_sec=6.8,pause_sec=0.45)
        elif _pace=="fast": VOICE_A.update(length_scale=1.02,target_units_per_sec=8.0,pause_sec=0.25)
    except Exception as e: print("[control] voice setting skip:",e)

def run(cmd, **kw):
    print("+", " ".join(cmd[:6]), "...")
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_ONES = ["শূন্য","এক","দুই","তিন","চার","পাঁচ","ছয়","সাত","আট","নয়","দশ",
         "এগারো","বারো","তেরো","চৌদ্দ","পনেরো","ষোলো","সতেরো","আঠারো",
         "উনিশ","কুড়ি","একুশ","বাইশ","তেইশ","চব্বিশ","পঁচিশ","ছাব্বিশ",
         "সাতাশ","আটাশ","ঊনত্রিশ","ত্রিশ","একত্রিশ","বত্রিশ","তেত্রিশ",
         "চৌত্রিশ","পঁয়ত্রিশ","ছত্রিশ","সাঁইত্রিশ","আটত্রিশ","ঊনচল্লিশ",
         "চল্লিশ","একচল্লিশ","বিয়াল্লিশ","তেতাল্লিশ","চুয়াল্লিশ",
         "পঁয়তাল্লিশ","ছেচল্লিশ","সাতচল্লিশ","আটচল্লিশ","ঊনপঞ্চাশ",
         "পঞ্চাশ","একান্ন","বাহান্ন","তিপ্পান্ন","চুয়ান্ন","পঞ্চান্ন",
         "ছাপ্পান্ন","সাতান্ন","আটান্ন","ঊনষাট","ষাট","একষট্টি","বাষট্টি",
         "তেষট্টি","চৌষট্টি","পঁয়ষট্টি","ছেষট্টি","সাতষট্টি","আটষট্টি",
         "ঊনসত্তর","সত্তর","একাত্তর","বাহাত্তর","তিয়াত্তর","চুয়াত্তর",
         "পঁচাত্তর","ছিয়াত্তর","সাতাত্তর","আটাত্তর","ঊনআশি","আশি",
         "একাশি","বিরাশি","তিরাশি","চুরাশি","পঁচাশি","ছিয়াশি","সাতাশি",
         "আটাশি","ঊননব্বই","নব্বই","একানব্বই","বিরানব্বই","তিরানব্বই",
         "চুরানব্বই","পঁচানব্বই","ছিয়ানব্বই","সাতানব্বই","আটানব্বই","নিরানব্বই"]
def _num_words(n):
    """Bengali number words: Piper reads bare digits unclearly /
    digit-by-digit, full words are pronounced cleanly."""
    if n < 100: return _ONES[n]
    if n < 1000:
        h, r = divmod(n, 100)
        return _ONES[h] + "শো" + (" " + _ONES[r] if r else "")
    if n < 100000:
        th, r = divmod(n, 1000)
        out = _num_words(th) + " হাজার"
        return out + (" " + _num_words(r) if r else "")
    if n < 10000000:
        lk, r = divmod(n, 100000)
        out = _num_words(lk) + " লাখ"
        return out + (" " + _num_words(r) if r else "")
    cr, r = divmod(n, 10000000)
    out = _num_words(cr) + " কোটি"
    return out + (" " + _num_words(r) if r else "")

# English/proper names in WB news: dropping them (old behaviour) broke
# sentences ("IPL Mini Auction" vanished, Bagbul: "kotha thik moto bolte
# parche na"). Say them in Bangla phonetics instead; unknown ALL-CAPS
# acronyms are spelled letter by letter, other unknown English is dropped.
_EN_BN = {
    "ipl": "আইপিএল", "csk": "সিএসকে", "kkr": "কেকেআর", "rcb": "আরসিবি",
    "bcci": "বিসিসিআই", "icc": "আইসিসি", "fifa": "ফিফা", "bjp": "বিজেপি",
    "tmc": "তৃণমূল", "cpm": "সিপিএম", "congress": "কংগ্রেস",
    "mini": "মিনি", "auction": "অকশন", "blast": "বিস্ফোরণ",
    "mine": "খনি", "kulti": "কুলটি", "kolkata": "কলকাতা",
    "india": "ভারত", "indian": "ভারতীয়", "cricket": "ক্রিকেট",
    "football": "ফুটবল", "match": "ম্যাচ", "live": "লাইভ",
    "breaking": "ব্রেকিং", "news": "নিউজ", "update": "আপডেট",
    "youtube": "ইউটিউব", "facebook": "ফেসবুক", "telegram": "টেলিগ্রাম",
    "whatsapp": "হোয়াটসঅ্যাপ", "online": "অনলাইন", "video": "ভিডিও",
    "police": "পুলিশ", "hospital": "হাসপাতাল", "train": "ট্রেন",
    "metro": "মেট্রো", "airport": "বিমানবন্দর", "school": "স্কুল",
    "college": "কলেজ", "university": "বিশ্ববিদ্যালয়",
    "covid": "কোভিড", "dengue": "ডেঙ্গু", "ai": "এআই",
    "mobile": "মোবাইল", "internet": "ইন্টারনেট", "bank": "ব্যাংক",
    "atm": "এটিএম", "upi": "ইউপিআই", "gst": "জিএসটি",
    "pm": "প্রধানমন্ত্রী", "cm": "মুখ্যমন্ত্রী", "mla": "বিধায়ক",
    "mp": "সাংসদ", "dm": "জেলাশাসক", "sp": "পুলিশ সুপার",
}
_LETTER_BN = dict(zip("abcdefghijklmnopqrstuvwxyz",
    "এ বি সি ডি ই এফ জি এইচ আই জে কে এল এম এন ও পি কিউ আর এস টি ইউ ভি ডব্লিউ এক্স ওয়াই জেড".split()))

def _en_word(m):
    w = m.group(0)
    low = w.lower().strip(".-")
    if low in _EN_BN:
        return " " + _EN_BN[low] + " "
    if w.isupper() and 2 <= len(w) <= 6:  # acronym: spell it out
        return " " + " ".join(_LETTER_BN[c] for c in low if c in _LETTER_BN) + " "
    return " "

def normalize_text(text):
    """Clean bulletin text so Piper pronounces every word clearly.
    English names become Bangla phonetics, numbers become Bengali words
    (১৮ -> আঠারো, ৩.৫ -> তিন দশমিক পাঁচ), symbols become words,
    brackets/quotes/colons that break prosody are removed."""
    t = re.sub(r"https?://\S+", " ", text)
    t = re.sub(r"#\S+", " ", t)
    t = t.replace("°C", " ডিগ্রি সেলসিয়াস ").replace("°", " ডিগ্রি ")
    t = re.sub(r"[A-Za-z][A-Za-z0-9_.-]*", _en_word, t)
    t = t.replace("₹", " টাকা ").replace("%", " শতাংশ ")
    # decimals first: ৩.৫ must not collapse into ৩৫
    def _dec(m):
        a, b = m.group(1), m.group(2)
        tr = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
        return (_num_words(int(a.translate(tr))) + " দশমিক " +
                " ".join(_ONES[int(c)] for c in b.translate(tr)))
    t = re.sub(r"([০-৯0-9]+)[.]([০-৯0-9]+)", _dec, t)
    t = re.sub(r"[০-৯0-9]+(?:[.,][০-৯0-9]+)?",
               lambda m: _num_words(int(re.sub(r"[^0-9]",
                   "", m.group(0).translate(
                       str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))))
               if len(re.sub(r"[^0-9০-৯]", "", m.group(0))) <= 9 else " ", t)
    t = re.sub(r"[\(\)\[\]\{\}<>\"\'“”‘’«»]", " ", t)
    t = t.replace(":", ",").replace(";", ",").replace("—", ", ").replace("–", ", ")
    t = t.replace("।।", "।").replace("..", "।").replace("|", "।")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s*([।!?])\s*", r"\1 ", t)
    t = re.sub(r"\s*([,])\s*", r"\1 ", t)
    t = re.sub(r"(,\s*){2,}", ", ", t)
    return t.strip(" ,")

def split_sentences(text):
    """One sentence per Piper call = clear prosody, no mumbling run-on."""
    out = []
    for sent in re.split(r"(?<=[।!?])\s+", text):
        sent = sent.strip()
        while len(sent) > 110:  # short chunks = clear words, no rush
            cut = sent.rfind(",", 0, 110)
            if cut < 40: cut = 110
            out.append(sent[:cut].strip() + "।")
            sent = sent[cut:].strip(" ,")
        if len(sent) > 3:
            out.append(sent)
    return out or [text]

def _speech_units(sent):
    """Syllable-ish count: Bengali letters without vowel signs/marks.
    Raw char count overweights matra-heavy words and skews pace math."""
    import unicodedata
    return max(1, sum(1 for c in sent
                      if unicodedata.category(c) not in ("Mn", "Mc", "Me")
                      and not c.isspace() and c not in "।,!?"))

def _even_pace(chunk, sent):
    """Natural anchor pace (Bagbul 2026-12-16, ref ABP Suman De):
    jore jaygay jore, aste jaygay aste - NOT robotic even pace.
    Short punchy/headline sentences run faster, long explanatory ones
    slower; only extreme rush/drag is pulled back (60% toward target,
    so natural variation survives). Trim Piper's variable edge silence
    first so pauses are controlled, not random."""
    units = _speech_units(sent)
    if units <= 22:
        target = 7.9   # headline/punch line: energetic, faster
    elif units >= 45:
        target = 7.0   # long explanation: measured, slower
    else:
        target = VOICE_A["target_units_per_sec"]
    out = chunk + ".pace.wav"
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_threshold=-45dB,"
            "areverse")
    r = run(["ffmpeg", "-y", "-v", "error", "-i", chunk, "-af", trim, out])
    if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 2000:
        return chunk
    try:
        dur = duration(out)
    except Exception:
        return out
    if dur < 0.4:
        return out
    actual = units / dur
    # partial correction only: keep 40% of natural deviation
    factor = (target / actual) ** 0.6
    factor = max(0.85, min(1.18, factor))
    print(f"[tts] pace {actual:.2f} units/s target {target} -> factor {factor:.2f}")
    if abs(factor - 1.0) < 0.03:
        return out
    out2 = chunk + ".pace2.wav"
    r = run(["ffmpeg", "-y", "-v", "error", "-i", out,
             "-af", f"atempo={factor:.3f}", out2])
    if r.returncode == 0 and os.path.exists(out2) and os.path.getsize(out2) > 2000:
        return out2
    return out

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
    # Per-sentence synthesis (Bagbul 2026-12-16: kotha poriskar hocche na).
    # Long paragraphs make Piper mumble; short sentences stay clear.
    chunks = []
    for n, sent in enumerate(split_sentences(text)):
        cp = f"{out_wav}.chunk{n}.wav"
        r = subprocess.run([sys.executable, "-m", "piper", "--model", model,
                            "--speaker", str(VOICE_A["speaker"]),
                            "--length-scale", str(VOICE_A["length_scale"]),
                            "--sentence-silence", str(VOICE_A["sentence_silence"]),
                            "--noise-scale", str(VOICE_A["noise_scale"]),
                            "--noise-w-scale", str(VOICE_A["noise_w_scale"]),
                            "--output_file", cp],
                           input=sent.encode(), capture_output=True)
        if r.returncode == 0 and os.path.exists(cp) and os.path.getsize(cp) > 2000:
            chunks.append((_even_pace(cp, sent), sent))
        else:
            print("[tts] chunk failed, skipped:", sent[:50])
    if not chunks:
        print("[tts] piper FAILED all chunks")
        return False
    if len(chunks) == 1:
        import shutil; shutil.copy(chunks[0][0], raw)
    else:
        # Anchor-style pauses: longer breath after a short punchy line
        # (let it land), shorter inside flowing explanation.
        lst = out_wav + ".concat.txt"
        with open(lst, "w") as f:
            for i, (c, sent) in enumerate(chunks):
                if i:
                    prev = chunks[i - 1][1]
                    pause = 0.50 if _speech_units(prev) <= 22 else VOICE_A["pause_sec"]
                    sil = f"{out_wav}.sil{i}.wav"
                    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                         "-i", "anullsrc=r=22050:cl=mono", "-t",
                         str(pause), sil])
                    if os.path.exists(sil):
                        f.write(f"file '{os.path.abspath(sil)}'\n")
                f.write(f"file '{os.path.abspath(c)}'\n")
        r = run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                 "-i", lst, "-c", "copy", raw])
        if r.returncode != 0:
            print("[tts] concat FAILED")
            return False
    # clarity EQ: NO pitch drop / bass boost (muffled voice-er karon chilo).
    af = ("aresample=48000,highpass=f=85,"
          "equalizer=f=300:width_type=o:width=1:g=-3,"
          "equalizer=f=2800:width_type=o:width=1:g=4,"
          "equalizer=f=6000:width_type=o:width=1:g=2,"
          "acompressor=threshold=-20dB:ratio=2.5:attack=5:release=180,"
          # loudnorm upsamples to 192kHz; without this the voice wav
          # (and every segment AAC, 96kHz) mismatches slate audio
          # and live joins glitch/cut (Bagbul 2026-12-18)
          "loudnorm=I=-14:TP=-1.5,aresample=48000")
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
