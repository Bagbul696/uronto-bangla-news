"""Admin panel control: Bagbul panel theke ja bolbe tai hobe.
Panel: https://urontobangla.pages.dev/admin -> Control tab.
Settings public read (no secret): /api/control. Fail-open defaults."""
import json, os, urllib.request
URL=os.environ.get("URONTO_CONTROL_URL","https://urontobangla.pages.dev/api/control")
_cache=None
def get():
    global _cache
    if _cache is not None: return _cache
    try:
        with urllib.request.urlopen(URL,timeout=8) as r:
            _cache=json.load(r).get("control") or {}
    except Exception as e:
        print("[control] panel read fail, default cholbe:",e); _cache={}
    if _cache: print("[control] panel setting:",_cache)
    return _cache
def on(key,default=True):
    v=get().get(key)
    if v is None: return default
    return str(v).lower() not in ("off","no","false","0")
def val(key,default=None): return get().get(key,default)
