"""B-roll per story: raw news clip first (3-4s, lightly edited), stock fallback.

Bagbul rule (2026-12-16): khoborer raw video 3-4 second, halka edit kore
(crop/zoom-pan, color, mute) voice er niche cholbe.

Legal route only -- no TV/press/YouTube rips, ever:
  1. Direct clip URL on the item, only from a public/free host
     (Wikimedia Commons, Internet Archive, Pexels) or with an explicit
     CC0/public-domain licence flag on the item.
  2. Wikimedia Commons video matching the story keywords, licence
     CC0/Public Domain/CC BY/CC BY-SA (NC/ND skipped). BY credit goes in
     the video description footer only -- never on the video/branding,
     so "source dekha jabe na" on screen stays intact.
  3. Internet Archive movie matching the story keywords with a
     publicdomain/CC0/CC BY licenceurl (TV-news collections skipped:
     those are broadcaster uploads with doubtful licence claims).
  4. Stock fallback: Pexels API if PEXELS_API_KEY secret set (owner step,
     free key), else Wikimedia Commons CC0/PD topic clip.
  5. None -> graphic story scene (main.py handles).

Keyword-overlap guard: a "raw" clip must share >=2 story keywords in its
title/description, otherwise it is not this news -- stock is used instead
of showing wrong footage as if it were the event.

Every returned clip is light-edited here: trimmed to RAW_SECONDS, slight
zoom-crop with slow pan, mild color grade, fps 24, audio stripped (mute).
main.py plays it for the first 3-4s of the scene, then crossfades to the
story photo (Ken Burns) for the rest of the voiceover.
"""
import json, os, re, subprocess, urllib.parse, urllib.request

RAW_SECONDS = 3.5          # Bagbul: 3-4 second raw clip
MIN_CLIP_SECONDS = 2.0     # shorter than this is unusable
MAX_DOWNLOAD = 30_000_000

TOPICS = [
    (["যুদ্ধ", "হামলা", "সেনা", "মিসাইল", "বোমা"], "military soldiers"),
    (["ক্রিকেট", "ফুটবল", "খেলা", "ম্যাচ", "গোল"], "stadium sports crowd"),
    (["বৃষ্টি", "ঝড়", "বন্যা", "ঘূর্ণিঝড়", "আবহাওয়া"], "rain storm clouds"),
    (["অর্থনীতি", "বাজার", "টাকা", "ডলার", "ব্যাংক", "শেয়ার"], "stock market city"),
    (["নির্বাচন", "ভোট", "সরকার", "মন্ত্রী", "সংসদ", "বিধানসভা"], "parliament building"),
    (["হাসপাতাল", "রোগ", "চিকিৎসা", "ডাক্তার"], "hospital medical"),
    (["বিমান", "বিমানবন্দর", "ফ্লাইট"], "airplane airport"),
    (["ট্রেন", "রেল"], "train railway"),
    (["আগুন", "অগ্নিকাণ্ড"], "fire flames"),
    (["পুলিশ", "গ্রেপ্তার", "আদালত", "হত্যা", "লাশ"], "police city night"),
    (["প্রযুক্তি", "মোবাইল", "ইন্টারনেট", "এআই"], "technology computer"),
    (["কৃষি", "কৃষক", "ধান", "ফসল"], "farm field agriculture"),
    (["নদী", "সমুদ্র", "জাহাজ"], "river boat"),
    (["স্কুল", "বিশ্ববিদ্যালয়", "ছাত্র", "শিক্ষা"], "university students"),
]
DEFAULT = "city skyline aerial"

_STOP = {"the", "and", "for", "with", "from", "that", "this", "news", "live",
         "video", "watch", "today", "after", "over", "into", "will", "says",
         "bangla", "bengali", "india", "indian", "west", "bengal", "kolkata",
         "html", "amp", "story", "article", "latest", "update", "updates"}
_FREE_HOSTS = ("upload.wikimedia.org", "commons.wikimedia.org",
               "archive.org", "videos.pexels.com")


def query_for(item):
    t = item["title"] + " " + item.get("summary", "")
    for keys, q in TOPICS:
        if any(k in t for k in keys):
            return q
    return DEFAULT


def keywords_for(item):
    """Latin keywords for Commons/Archive search: link slug words first
    (usually English/transliterated), then latin words in title/summary."""
    words = []
    slug = urllib.parse.urlparse(item.get("link", "")).path
    for w in re.split(r"[^a-zA-Z]+", slug):
        w = w.lower()
        if len(w) > 3 and w not in _STOP and not w.isdigit() and w not in words:
            words.append(w)
    for w in re.findall(r"[A-Za-z]{4,}", item["title"] + " " + item.get("summary", "")):
        w = w.lower()
        if w not in _STOP and w not in words:
            words.append(w)
    return words[:6]


def _overlap(keywords, text):
    text = (text or "").lower()
    return sum(1 for k in keywords if k in text)


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(
        url, headers={"User-Agent": "UrontoBanglaNews/1.0", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout).read()


def _download(url, dest, timeout=60):
    data = _get(url, timeout=timeout)
    if not (100_000 < len(data) <= MAX_DOWNLOAD):
        return None
    open(dest, "wb").write(data)
    return dest


def licence_free(text):
    """No-attribution licences: CC0 / Public Domain / Pexels."""
    t = (text or "").lower()
    if any(x in t for x in ("-nc", "-nd", "noncommercial", "noderiv")):
        return False
    return any(x in t for x in ("cc0", "public domain", "publicdomain",
                                 "pexels", "no restrictions"))


def licence_ok(text):
    """Usable with credit in description footer: free + CC BY / BY-SA.
    NC (non-commercial) and ND (no derivatives -- halka edit is one)
    always skipped."""
    t = (text or "").lower()
    if any(x in t for x in ("-nc", "-nd", "noncommercial", "noderiv",
                             "by-nc", "by-nd")):
        return False
    return licence_free(t) or "cc by" in t or "cc-by" in t or \
        "creativecommons.org/licenses/by" in t


def _credit(dest, title, artist, licence, url):
    """Sidecar credit file; main.py/post.py put these in the video
    description/caption (Bagbul 2026-12-16: jar video use hobe, take
    credit dite hobe -- every clip, not only CC BY)."""
    try:
        line = " — ".join(x for x in [(title or "").replace("File:", "").strip(),
                                       (artist or "").strip(),
                                       (licence or "").strip(), url] if x)
        if line:
            open(dest + ".credit.txt", "w").write("Video credit: " + line)
    except Exception:
        pass


# ---------- raw news clip: legally sourced / public only ----------

def direct_raw(item, dest):
    url = item.get("video_url") or item.get("video") or ""
    if not url.startswith("http"):
        return None
    host = urllib.parse.urlparse(url).netloc.lower()
    if host not in _FREE_HOSTS and not licence_free(item.get("video_licence", "")):
        print(f"[broll] direct clip host {host} not free/public -> skip (copyright)")
        return None
    if _download(url, dest):
        _credit(dest, item.get("video_title") or item["title"],
                item.get("video_credit") or item.get("video_artist") or host,
                item.get("video_licence", ""), url)
        return dest
    return None


def _commons_videos(search, limit=8):
    api = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:video {search}", "gsrnamespace": 6,
        "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata"})
    data = json.loads(_get(api, timeout=20))
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        for ii in p.get("imageinfo", []):
            meta = ii.get("extmetadata") or {}
            lic = ((meta.get("LicenseShortName") or {}).get("value", "") + " " +
                   (meta.get("License") or {}).get("value", ""))
            desc = re.sub(r"<[^>]+>", " ",
                          (meta.get("ImageDescription") or {}).get("value", ""))
            artist = re.sub(r"<[^>]+>", " ",
                            (meta.get("Artist") or {}).get("value", "")).strip()
            out.append({"title": p.get("title", ""), "desc": desc, "licence": lic,
                        "artist": re.sub(r"\s+", " ", artist)[:80],
                        "url": ii.get("url", ""), "size": ii.get("size", 0),
                        "mime": ii.get("mime", "")})
    return out


def wikimedia_raw(item, dest):
    kw = keywords_for(item)
    if len(kw) < 2:
        return None
    for v in _commons_videos(" ".join(kw[:4])):
        if v["mime"] not in ("video/mp4", "video/webm"):
            continue
        if not (200_000 < v["size"] <= MAX_DOWNLOAD):
            continue
        if not licence_ok(v["licence"]):
            continue
        if _overlap(kw, v["title"] + " " + v["desc"]) < 2:
            continue  # not this news -- never pass off wrong footage as raw
        if _download(v["url"], dest):
            _credit(dest, v["title"], v.get("artist"), v["licence"], v["url"])
            print(f"[broll] RAW wikimedia ({v['licence'].strip()}): {v['title'][:70]}")
            return dest
    return None


def archive_raw(item, dest):
    kw = keywords_for(item)
    if len(kw) < 2:
        return None
    q = ('mediatype:movies AND (' + " OR ".join(kw[:4]) + ') AND '
         '(licenseurl:*publicdomain* OR licenseurl:*cc0* OR licenseurl:*licenses/by/*)')
    api = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode({
        "q": q, "fl[]": ["identifier", "title", "licenseurl", "collection"],
        "rows": 6, "output": "json"}, doseq=True)
    docs = (json.loads(_get(api, timeout=20)).get("response") or {}).get("docs") or []
    for d in docs:
        if not licence_ok(d.get("licenseurl", "")):
            continue
        coll = d.get("collection") or []
        if isinstance(coll, str):
            coll = [coll]
        if any(c in ("tvnews", "television", "newsandpublicaffairs") for c in coll):
            continue  # broadcaster uploads, licence claim doubtful
        if _overlap(kw, d.get("title", "")) < 2:
            continue
        meta = json.loads(_get(f"https://archive.org/metadata/{d['identifier']}",
                               timeout=20))
        files = [f for f in meta.get("files", [])
                 if f.get("name", "").lower().endswith((".mp4", ".webm"))
                 and 200_000 < int(f.get("size", 0) or 0) <= MAX_DOWNLOAD]
        files.sort(key=lambda f: int(f.get("size", 0)))
        for f in files[:2]:
            url = ("https://archive.org/download/" + d["identifier"] + "/" +
                   urllib.parse.quote(f["name"]))
            if _download(url, dest):
                _credit(dest, d.get("title", ""), "", d.get("licenseurl", ""),
                        "https://archive.org/details/" + d["identifier"])
                print(f"[broll] RAW archive.org: {d.get('title','')[:70]}")
                return dest
    return None


# ---------- stock fallback ----------

def pexels(query, dest):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": query, "per_page": 5, "orientation": "landscape"})
    data = json.loads(_get(url, {"Authorization": key}))
    for v in data.get("videos", []):
        files = sorted(v["video_files"], key=lambda f: abs((f.get("width") or 0) - 1280))
        for f in files:
            if f["file_type"] == "video/mp4" and (f.get("width") or 0) >= 640:
                if _download(f["link"], dest):
                    _credit(dest, query, v.get("user", {}).get("name", ""),
                            "Pexels", v.get("url", ""))
                    return dest
                return None
    return None


def wikimedia(query, dest):
    """Topic stock from Commons, licence-checked (CC0/PD/BY/BY-SA)."""
    cands = [v for v in _commons_videos(query)
             if v["mime"] in ("video/mp4", "video/webm")
             and 200_000 < v["size"] <= MAX_DOWNLOAD
             and licence_ok(v["licence"])]
    for v in cands[:3]:  # search-relevance order, not smallest file
        try:
            if _download(v["url"], dest):
                _credit(dest, v["title"], v.get("artist"), v["licence"], v["url"])
                print(f"[broll] wikimedia stock ({v['licence'].strip()}): "
                      f"{v['title'][:60]}")
                return dest
        except Exception as e:
            print("[broll] wikimedia dl fail", e)
    return None


# ---------- halka edit: 3-4s, zoom-crop pan, color, mute ----------

def probe_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path], capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip())
    except Exception:
        return 0.0


def light_edit(src, dest, size=(1920, 1080), seconds=RAW_SECONDS):
    """Trim to `seconds`, slight zoom-crop with slow pan (halka edit),
    mild color grade, strip audio. Returns dest or None."""
    W, H = size
    dur = probe_duration(src)
    if dur < MIN_CLIP_SECONDS:
        print(f"[broll] clip too short ({dur:.1f}s) -> skip")
        return None
    seg = min(seconds, dur)
    # skip slates/intro logos: start a little in, keep seg inside the clip
    start = max(0.0, min(dur * 0.2, dur - seg)) if dur > seg + 0.5 else 0.0
    zw, zh = int(W * 1.12) // 2 * 2, int(H * 1.12) // 2 * 2
    vf = (f"scale={zw}:{zh}:force_original_aspect_ratio=increase,"
          f"crop={zw}:{zh},"
          f"crop={W}:{H}:x='(in_w-out_w)*(0.32+0.36*t/{seg:.2f})'"
          f":y='(in_h-out_h)*0.42',"
          f"fps=24,eq=contrast=1.06:saturation=1.10:brightness=0.04:gamma=1.08,"
          f"unsharp=5:5:0.6,setsar=1,format=yuv420p")
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}",
           "-t", f"{seg:.2f}", "-i", src, "-vf", vf, "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-movflags", "+faststart", dest]
    try:
        subprocess.run(cmd, check=True, timeout=180)
    except Exception as e:
        print("[broll] light_edit failed:", e)
        return None
    return dest if os.path.exists(dest) and os.path.getsize(dest) > 20_000 else None


def fetch(item, workdir, idx, size=(1920, 1080)):
    """Raw public clip first, stock fallback. Returns a muted, lightly
    edited RAW_SECONDS clip sized `size`, or None -> graphic scene."""
    raw_path = os.path.join(workdir, f"broll{idx}-src.mp4")
    dest = os.path.join(workdir, f"broll{idx}.mp4")
    q = query_for(item)
    sources = [("raw-direct", lambda: direct_raw(item, raw_path)),
               ("raw-wikimedia", lambda: wikimedia_raw(item, raw_path)),
               ("raw-archive", lambda: archive_raw(item, raw_path)),
               ("stock-pexels", lambda: pexels(q, raw_path)),
               ("stock-wikimedia", lambda: wikimedia(q, raw_path))]
    for name, fn in sources:
        # stale sidecar from a previous source/run must not credit wrong clip
        for p in (raw_path + ".credit.txt", dest + ".credit.txt"):
            if os.path.exists(p):
                os.remove(p)
        try:
            if not fn():
                continue
        except Exception as e:
            print(f"[broll] {name} failed: {e}")
            continue
        edited = light_edit(raw_path, dest, size=size)
        if edited:
            if os.path.exists(raw_path + ".credit.txt"):
                os.replace(raw_path + ".credit.txt", dest + ".credit.txt")
            print(f"[broll] item {idx} via {name} "
                  f"({RAW_SECONDS}s halka-edit, mute) query='{q}'")
            return edited
        print(f"[broll] item {idx} {name} clip unusable, next source")
    print(f"[broll] item {idx} query='{q}' no clip -> graphic fallback")
    return None
