"""Free stock B-roll per topic. No press/TV clips.
Primary: Pexels API if PEXELS_API_KEY secret set (owner step, free key).
Fallback: Wikimedia Commons free videos (no key). Else None -> graphic card."""
import json, os, urllib.parse, urllib.request

TOPICS = [
    (["যুদ্ধ", "হামলা", "সেনা", "মিসাইল", "বোমা"], "military soldiers"),
    (["ক্রিকেট", "ফুটবল", "খেলা", "ম্যাচ", "গোল"], "stadium sports crowd"),
    (["বৃষ্টি", "ঝড়", "বন্যা", "ঘূর্ণিঝড়", "আবহাওয়া"], "rain storm clouds"),
    (["অর্থনীতি", "বাজার", "টাকা", "ডলার", "ব্যাংক", "শেয়ার"], "stock market city"),
    (["নির্বাচন", "ভোট", "সরকার", "মন্ত্রী", "সংসদ"], "parliament building"),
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

def query_for(item):
    t = item["title"] + " " + item.get("summary", "")
    for keys, q in TOPICS:
        if any(k in t for k in keys):
            return q
    return DEFAULT

def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "UrontoBanglaNews/1.0", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout).read()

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
                open(dest, "wb").write(_get(f["link"], timeout=60))
                return dest
    return None

def wikimedia(query, dest):
    api = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:video {query}", "gsrnamespace": 6, "gsrlimit": 8,
        "prop": "imageinfo", "iiprop": "url|size|mime"})
    data = json.loads(_get(api))
    pages = (data.get("query") or {}).get("pages") or {}
    cands = []
    for p in pages.values():
        for ii in p.get("imageinfo", []):
            if ii.get("mime") in ("video/mp4", "video/webm") and 200_000 < ii.get("size", 0) < 25_000_000:
                cands.append(ii)
    cands.sort(key=lambda ii: ii["size"])
    for ii in cands[:3]:
        try:
            open(dest, "wb").write(_get(ii["url"], timeout=60))
            if os.path.getsize(dest) > 100_000:
                print(f"[broll] wikimedia: {ii['url'].split('/')[-1][:60]}")
                return dest
        except Exception as e:
            print("[broll] wikimedia dl fail", e)
    return None

def fetch(item, workdir, idx):
    q = query_for(item)
    dest = os.path.join(workdir, f"broll{idx}.mp4")
    for fn in (pexels, wikimedia):
        try:
            if fn(q, dest):
                print(f"[broll] item {idx} query='{q}' via {fn.__name__}")
                return dest
        except Exception as e:
            print(f"[broll] {fn.__name__} failed: {e}")
    print(f"[broll] item {idx} query='{q}' no clip -> graphic fallback")
    return None
