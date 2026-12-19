"""PIL scene rendering: premium TV newsroom format (Bagbul approved
2026-12-16: "Abar theke ai gulo use korte dow system ke") — the three
premium studio backgrounds in assets/studio-{1,2,3}.b64 rotate scene
by scene, story photo on the studio screen, lower-third headline bar,
scrolling ticker (ffmpeg, bottom 96px), small logo in one corner only.
Drawn studio remains as fallback if an asset is missing."""
import base64, io, math, os, random
from PIL import Image, ImageDraw, ImageFont

NAVY=(6,20,54); NAVY2=(12,44,102); ORANGE=(255,122,26); RED=(214,24,38)
WHITE=(255,255,255); LIGHT=(205,222,255); DARK=(16,24,48)
FONT_DIRS=["/usr/share/fonts/truetype/noto","/usr/share/fonts/truetype/dejavu","assets/fonts","/tmp/fonts"]
# Ubuntu fonts-noto-core ships only Regular/Bold (no Black/ExtraBold weights):
# fall back through weights so Actions runners never crash on missing Black.
_WEIGHT_FALLBACK=["-Black","-ExtraBold","-Bold","-SemiBold","-Medium","-Regular",""]
def font_path(name):
    stem,ext=os.path.splitext(name)
    cands=[name]
    for w in _WEIGHT_FALLBACK:
        base=stem
        for suf in _WEIGHT_FALLBACK:
            if suf and base.endswith(suf): base=base[:-len(suf)]; break
        cands.append(base+w+ext)
    for c in dict.fromkeys(cands):
        for d in FONT_DIRS:
            p=os.path.join(d,c)
            if os.path.exists(p): return p
    # last resort: any Noto/DejaVu ttf on system
    import glob
    for pat in ("/usr/share/fonts/**/NotoSansBengali*.ttf","/usr/share/fonts/**/DejaVuSans*.ttf","/usr/share/fonts/**/*.ttf"):
        hits=glob.glob(pat,recursive=True)
        if hits: return hits[0]
    return name
def F(name,size): return ImageFont.truetype(font_path(name),size)
BN_BLACK="NotoSansBengali-Black.ttf"; BN_BOLD="NotoSansBengali-Bold.ttf"
EN_BOLD="DejaVuSans-Bold.ttf"

# --- Mixed-script text (tofu fix, Bagbul screenshot 2026-12-16) ---
# NotoSansBengali has NO Latin glyphs: a headline like
# "Kulti Mine Blast: খনি থেকে..." drawn in the Bengali font renders
# the English words as boxes (tofu). Never strip the English and
# never draw it in the Bengali font: segment each string by script
# and draw Latin/digits in DejaVu, Bengali in Noto, same line.
# PIL libraqm shaping stays on for Bengali conjuncts within a run.
_en_font_cache={}
def _en_font(bn_font):
    size=max(10,int(round(bn_font.size*0.92)))  # DejaVu x-height is larger
    if size not in _en_font_cache:
        _en_font_cache[size]=F(EN_BOLD,size)
    return _en_font_cache[size]

def _is_bn(ch):
    return "\u0980" <= ch <= "\u09ff" or ch in "\u200c\u200d"

def _segments(text):
    """[(is_bengali, run), ...]; spaces/punct join the previous run
    so a colon after an English word is drawn in the Latin font."""
    segs=[]
    for ch in text:
        if ch.isalpha() or ch.isdigit():
            bn=_is_bn(ch)
        elif segs:
            bn=segs[-1][0]
        else:
            bn=False
        if segs and segs[-1][0]==bn:
            segs[-1]=(bn,segs[-1][1]+ch)
        else:
            segs.append((bn,ch))
    return segs

def textlength_mixed(d,text,f):
    return sum(d.textlength(run,font=f if bn else _en_font(f))
               for bn,run in _segments(text))

def draw_mixed(d,xy,text,f,fill=WHITE):
    x,y=xy
    for bn,run in _segments(text):
        font=f if bn else _en_font(f)
        # align Latin baseline with Bengali (DejaVu sits slightly high)
        dy=0 if bn else int(f.size*0.06)
        d.text((x,y+dy),run,font=font,fill=fill)
        x+=d.textlength(run,font=font)
    return x

_logo=None
def logo_circle(size):
    global _logo
    if _logo is None:
        p=os.path.join(os.path.dirname(__file__),"..","assets","logo.b64")
        _logo=Image.open(io.BytesIO(base64.b64decode(open(p).read()))).convert("RGB")
    im=_logo.resize((size,size))
    mask=Image.new("L",(size,size),0); ImageDraw.Draw(mask).ellipse([0,0,size,size],fill=255)
    out=Image.new("RGBA",(size,size),(0,0,0,0)); out.paste(im,(0,0),mask); return out

def paste_corner_logo(img):
    """Small channel logo in the top-right corner only (TV-style bug).

    Bagbul's rule (2026-12-16): logo thakbe ak konai — never big in
    front/center of the video. One logo per frame, ~9% of the short
    side, clear of the headline area."""
    W,H=img.size
    size=max(56,int(min(W,H)*0.09)); margin=max(16,int(min(W,H)*0.022))
    lg=logo_circle(size); img.paste(lg,(W-size-margin,margin),lg)
    return img

def wrap(d,tokens,f,maxw):
    lines=[];cur=[];curw=0;space=d.textlength(" ",font=f)
    for tok in tokens:
        w=textlength_mixed(d,tok,f); add=w if not cur else space+w
        if cur and curw+add>maxw: lines.append(cur);cur=[tok];curw=w
        else: cur.append(tok);curw+=add
    if cur: lines.append(cur)
    return lines

def draw_lines(d,W,lines,f,y,lh,fill=WHITE,highlight=()):
    space=d.textlength(" ",font=f)
    for line in lines:
        total=sum(textlength_mixed(d,t,f) for t in line)+space*(len(line)-1)
        x=(W-total)/2
        for tok in line:
            col=ORANGE if tok.strip("।,") in highlight else fill
            draw_mixed(d,(x+3,y+3),tok,f,(0,0,0,160))
            draw_mixed(d,(x,y),tok,f,col)
            x+=textlength_mixed(d,tok,f)+space
        y+=lh
    return y

_photo_cache={}
def fetch_photo(url):
    """Download story photo (og:image/RSS thumbnail). Cached; None on fail
    -> caller falls back to graphic/stock background."""
    if not url or not url.startswith("http"):
        return None
    if url in _photo_cache:
        return _photo_cache[url]
    out=None
    try:
        import urllib.request
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 UrontoBanglaNews/1.0"})
        raw=urllib.request.urlopen(req,timeout=12).read(4000000)
        out=Image.open(io.BytesIO(raw)).convert("RGB")
        if min(out.size)<200:
            out=None
    except Exception as e:
        print("[photo] fetch failed:",e)
    _photo_cache[url]=out
    return out

def screen_box(W,H):
    """Studio big-screen area the story photo sits in."""
    if W>=H: return (int(W*0.13),int(H*0.17),int(W*0.87),int(H*0.69))
    return (int(W*0.055),int(H*0.105),int(W*0.945),int(H*0.70))

_studio_cache={}
_studio_seq=[0]
def _premium_studio(W,H):
    """Approved premium studio background, rotating 1->2->3 per scene
    so every bulletin uses all three. Cover-crop to any aspect
    (16:9 bulletin, 9:16 shorts, cards, thumbnail). None if missing."""
    idx=_studio_seq[0]%3+1; _studio_seq[0]+=1
    if idx not in _studio_cache:
        p=os.path.join(os.path.dirname(__file__),"..","assets",f"studio-{idx}.b64")
        try:
            _studio_cache[idx]=Image.open(io.BytesIO(
                base64.b64decode(open(p).read()))).convert("RGB")
        except Exception as e:
            print(f"[render] premium studio {idx} load failed, drawn fallback:",e)
            _studio_cache[idx]=None
    bg=_studio_cache[idx]
    if bg is None: return None
    scale=max(W/bg.width,H/bg.height)
    im=bg.resize((int(bg.width*scale)+1,int(bg.height*scale)+1))
    x=(im.width-W)//2; y=(im.height-H)//2
    return im.crop((x,y,x+W,y+H))

def studio_base(W,H):
    img=_premium_studio(W,H)
    if img is not None: return img
    return _drawn_studio_base(W,H)

def _drawn_studio_base(W,H):
    """Fallback newsroom set: panelled wall, glowing pillars, big
    screen with globe graphic, reflective floor, anchor desk."""
    img=Image.new("RGB",(W,H),NAVY); d=ImageDraw.Draw(img,"RGBA"); u=min(W,H)/1080
    for y in range(H):
        t=y/H; d.line([(0,y),(W,y)],fill=tuple(int((4,12,38)[i]+((14,48,110)[i]-(4,12,38)[i])*t) for i in range(3)))
    # wall panels
    for i in range(1,8):
        x=int(W*i/8); d.line([(x,0),(x,int(H*0.8))],fill=(120,170,255,36),width=max(2,int(3*u)))
    for i in range(1,5):
        y=int(H*i/6); d.line([(0,y),(W,y)],fill=(120,170,255,24),width=max(2,int(2*u)))
    # glowing side pillars
    for px,col in ((int(W*0.035),ORANGE),(int(W*0.965),ORANGE)):
        for k in range(5,0,-1):
            d.rectangle([px-k*int(7*u),int(H*0.06),px+k*int(7*u),int(H*0.8)],fill=col+(14,))
        d.rectangle([px-int(5*u),int(H*0.06),px+int(5*u),int(H*0.8)],fill=col+(230,))
    # big screen
    x0,y0,x1,y1=screen_box(W,H)
    d.rounded_rectangle([x0-int(14*u),y0-int(14*u),x1+int(14*u),y1+int(14*u)],radius=int(26*u),fill=(2,8,26,255),outline=(90,150,255,255),width=max(3,int(5*u)))
    for y in range(y0,y1):
        t=(y-y0)/max(1,y1-y0)
        d.line([(x0,y),(x1,y)],fill=tuple(int((8,30,84)[i]+((20,74,150)[i]-(8,30,84)[i])*t) for i in range(3)))
    # globe on screen
    cx,cy=(x0+x1)//2,(y0+y1)//2; r=int(min(x1-x0,y1-y0)*0.36)
    d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=(140,195,255,170),width=max(3,int(4*u)))
    for k in range(-3,4):
        rx=r*abs(math.cos(k*math.pi/7))+2
        d.ellipse([cx-rx,cy-r,cx+rx,cy+r],outline=(140,195,255,90),width=max(2,int(2*u)))
        yy=cy+k*r/3.4; half=math.sqrt(max(r*r-(yy-cy)**2,0))
        d.line([(cx-half,yy),(cx+half,yy)],fill=(140,195,255,90),width=max(2,int(2*u)))
    d.arc([cx-r-int(60*u),cy-r+int(24*u),cx+r+int(60*u),cy+r+int(84*u)],start=15,end=165,fill=ORANGE+(255,),width=max(6,int(11*u)))
    # floor + desk
    fy=int(H*0.8)
    d.polygon([(0,fy),(W,fy),(W,H),(0,H)],fill=(3,10,30,255))
    d.line([(0,fy),(W,fy)],fill=ORANGE+(200,),width=max(3,int(4*u)))
    for i in range(9):
        x=int(W*i/8); d.line([(x,fy),(int(W/2+(x-W/2)*1.7),H)],fill=(120,170,255,40),width=max(2,int(2*u)))
    dw=int(W*0.34); dy0=int(H*0.755); dy1=int(H*0.865)
    if W>=H: d.polygon([(W//2-dw,dy1),(W//2-dw+int(70*u),dy0),(W//2+dw-int(70*u),dy0),(W//2+dw,dy1)],fill=(6,20,54,255),outline=(90,150,255,220))
    if W>=H: d.rectangle([W//2-dw,dy1-int(16*u),W//2+dw,dy1],fill=ORANGE+(255,))
    return img

def photo_base(W,H,item,darken=0.55):
    """Story photo on the studio big screen; studio set around it.
    No photo -> studio screen keeps its globe graphic."""
    img=studio_base(W,H)
    ph=fetch_photo((item or {}).get("image",""))
    if ph is None:
        return img
    x0,y0,x1,y1=screen_box(W,H); sw,sh=x1-x0,y1-y0
    scale=max(sw/ph.width,sh/ph.height)
    ph=ph.resize((int(ph.width*scale)+1,int(ph.height*scale)+1))
    x=(ph.width-sw)//2; y=(ph.height-sh)//2
    ph=ph.crop((x,y,x+sw,y+sh))
    ph=Image.blend(ph,Image.new("RGB",(sw,sh),NAVY),min(darken,0.22))
    img.paste(ph,(x0,y0))
    d=ImageDraw.Draw(img,"RGBA"); u=min(W,H)/1080
    d.rounded_rectangle([x0-int(14*u),y0-int(14*u),x1+int(14*u),y1+int(14*u)],radius=int(26*u),outline=(90,150,255,255),width=max(3,int(5*u)))
    return img

def base(W,H):
    img=Image.new("RGB",(W,H),NAVY); d=ImageDraw.Draw(img,"RGBA")
    for y in range(H):
        t=y/H; d.line([(0,y),(W,y)],fill=tuple(int(NAVY[i]+(NAVY2[i]-NAVY[i])*t) for i in range(3)))
    for i in range(6):
        x0=int(W*0.7)+i*46
        d.polygon([(x0,0),(x0+22,0),(x0-190,300),(x0-212,300)],fill=(255,122,26,36))
    cx,cy,r=W//2,int(H*0.34),int(min(W,H)*0.28)
    d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=(100,160,255,130),width=4)
    for k in range(-3,4):
        rx=r*abs(math.cos(k*math.pi/7))+2
        d.ellipse([cx-rx,cy-r,cx+rx,cy+r],outline=(100,160,255,70),width=2)
        yy=cy+k*r/3.4; half=math.sqrt(max(r*r-(yy-cy)**2,0))
        d.line([(cx-half,yy),(cx+half,yy)],fill=(100,160,255,70),width=2)
    d.arc([cx-r-70,cy-r+30,cx+r+70,cy+r+100],start=15,end=165,fill=ORANGE+(255,),width=13)
    random.seed(7)
    for _ in range(60):
        x,y=random.randint(0,W),random.randint(0,H); s=random.randint(2,5)
        d.ellipse([x,y,x+s,y+s],fill=(255,255,255,55))
    return img

def header(img,datebar,breaking="BREAKING NEWS"):
    """Slim newsroom top bar: channel name left, date centre-left,
    small logo in the top-right corner only. Kicker label goes to
    the lower third, not a big badge over the picture."""
    W,H=img.size; u=min(W,H)/1080; d=ImageDraw.Draw(img,"RGBA")
    hh=int(104*u)
    d.rectangle([0,0,W,hh],fill=(3,10,32,242))
    d.rectangle([0,hh,W,hh+max(4,int(6*u))],fill=RED+(255,))
    d.rectangle([0,0,int(14*u),hh],fill=ORANGE+(255,))
    d.text((int(36*u),int(16*u)),"URONTO BANGLA NEWS",font=F(EN_BOLD,int(44*u)),fill=WHITE)
    d.text((int(38*u),int(66*u)),datebar,font=F(EN_BOLD,int(27*u)),fill=LIGHT)
    paste_corner_logo(img)
    return ImageDraw.Draw(img,"RGBA")

def _left_lines(d,lines,f,x,y,lh,fill):
    space=d.textlength(" ",font=f)
    for line in lines:
        cx=x
        for tok in line:
            draw_mixed(d,(cx,y),tok,f,fill)
            cx+=textlength_mixed(d,tok,f)+space
        y+=lh
    return y

def lower_third(img,kicker,headline,summary=""):
    """TV lower third above the ticker (bottom 96px reserved):
    red kicker tab, white headline bar (dark Bangla text, left
    aligned), navy summary strip. Angled right edge like a
    newsroom graphic; never covers the corner logo."""
    W,H=img.size; u=min(W,H)/1080; d=ImageDraw.Draw(img,"RGBA")
    margin=int(44*u); bar_w=W-2*margin
    f=F(BN_BLACK,int(54*u)); lines=wrap(d,headline.split(),f,int(bar_w*0.93))[:3]
    lh=int(74*u); head_h=len(lines)*lh+int(36*u)
    sum_lines=[]
    if summary:
        f2=F(BN_BOLD,int(36*u)); sum_lines=wrap(d,summary.split(),f2,int(bar_w*0.93))[:2]
    sum_h=len(sum_lines)*int(50*u)+int(28*u) if sum_lines else 0
    kick_h=int(52*u); total=kick_h+head_h+sum_h
    y=H-108-total  # ticker strip occupies bottom 96px in ffmpeg
    # kicker tab
    fk=F(EN_BOLD,int(34*u)); kw=int(d.textlength(kicker,font=fk))+int(72*u)
    d.polygon([(margin,y),(margin+kw,y),(margin+kw-int(26*u),y+kick_h),(margin,y+kick_h)],fill=RED+(255,))
    d.rectangle([margin,y,margin+int(12*u),y+kick_h],fill=ORANGE+(255,))
    d.text((margin+int(30*u),y+int(7*u)),kicker,font=fk,fill=WHITE)
    # headline bar
    hy=y+kick_h
    d.polygon([(margin,hy),(margin+bar_w,hy),(margin+bar_w-int(34*u),hy+head_h),(margin,hy+head_h)],fill=(248,250,255,250))
    d.rectangle([margin,hy,margin+int(14*u),hy+head_h],fill=ORANGE+(255,))
    _left_lines(d,lines,f,margin+int(38*u),hy+int(16*u),lh,DARK)
    # summary strip
    if sum_lines:
        sy=hy+head_h
        d.polygon([(margin,sy),(margin+bar_w-int(34*u),sy),(margin+bar_w-int(60*u),sy+sum_h),(margin,sy+sum_h)],fill=(6,24,66,248))
        _left_lines(d,sum_lines,f2,margin+int(38*u),sy+int(12*u),int(50*u),WHITE)
    return img

def intro_scene(W,H,datebar):
    """Studio intro: channel name on the big screen, lower-third
    date bar, small logo in one corner only — no big center logo."""
    img=studio_base(W,H); u=min(W,H)/1080
    header(img,datebar)
    x0,y0,x1,y1=screen_box(W,H); d=ImageDraw.Draw(img,"RGBA")
    cy=(y0+y1)//2-int(90*u)
    draw_lines(d,W,[["URONTO","BANGLA","NEWS"]],F(EN_BOLD,int(72*u)),cy,int(96*u))
    draw_lines(d,W,[["World","News","24/7"]],F(EN_BOLD,int(50*u)),cy+int(118*u),int(68*u),ORANGE)
    lower_third(img,"LIVE","উড়ন্ত বাংলা নিউজ","সারা বিশ্বের সর্বশেষ খবর")
    return img

def story_scene(W,H,item,datebar,idx,total):
    """Newsroom story frame: photo on studio screen, slim top bar,
    corner logo, lower-third headline + summary above ticker."""
    img=photo_base(W,H,item)
    header(img,datebar)
    kicker=f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS"
    lower_third(img,kicker,item["title"],(item.get("summary","") or "")[:260])
    return img

def ticker_strip(headlines):
    text="  উড়ন্ত বাংলা নিউজ  |  সারা বিশ্বের সর্বশেষ খবর  |  "+"  |  ".join(headlines)+"  |  URONTO BANGLA NEWS  |  World News 24/7  |"
    f=F(BN_BOLD,46); fe=F(EN_BOLD,42)
    tmp=Image.new("RGB",(10,10)); td=ImageDraw.Draw(tmp)
    segs=text.split("  |  ")
    widths=[textlength_mixed(td,seg,f) for seg in segs]
    sep=td.textlength("  |  ",font=fe)
    tw=int(sum(widths)+sep*(len(segs)-1))+80
    strip=Image.new("RGBA",(tw,96),(8,10,18,255)); sd=ImageDraw.Draw(strip); x=40
    for i,seg in enumerate(segs):
        draw_mixed(sd,(x,22),seg,f,WHITE); x+=widths[i]
        if i<len(segs)-1: sd.text((x,24),"  |  ",font=fe,fill=ORANGE); x+=sep
    out=Image.new("RGBA",(tw*2,96),(8,10,18,255)); out.paste(strip,(0,0)); out.paste(strip,(tw,0))
    return out,tw

def thumbnail(item,datebar,mode,text=None):
    """Growth thumbnail (2026-12-19): one photo, 3-4 HUGE Bangla
    words (>=90px at 1280x720, readable at 160x90), high contrast.
    Old version drew the full headline at 58px — unreadable small."""
    W,H=1280,720; img=photo_base(W,H,item,darken=0.45)
    d=ImageDraw.Draw(img,"RGBA")
    # dark gradient left/bottom for contrast
    for y in range(H):
        a=int(190*max(0,(y-H*0.35)/(H*0.65)))
        d.line([(0,y),(W,y)],fill=(3,10,30,a))
    label="WORLD NEWS" if mode=="world" else ("DESHER NEWS" if mode=="desher" else "BREAKING NEWS")
    d.rounded_rectangle([48,44,48+int(d.textlength(label,font=F(EN_BOLD,40)))+56,44+66],radius=14,fill=RED+(255,))
    d.text((76,58),label,font=F(EN_BOLD,40),fill=WHITE)
    words=(text or item["title"]).split()[:4]
    size=132
    while size>90:
        f=F(BN_BLACK,size)
        lines=wrap(d,words,f,W-120)
        if len(lines)<=2 and all(textlength_mixed(d," ".join(l),f)<=W-120 for l in lines):
            break
        size-=8
    f=F(BN_BLACK,size); lines=wrap(d,words,f,W-120)[:2]
    lh=int(size*1.22); y=H-70-len(lines)*lh
    for line in lines:
        txt=" ".join(line)
        for dx,dy in ((-4,0),(4,0),(0,-4),(0,4),(-4,4),(4,4)):
            draw_mixed(d,(60+dx,y+dy),txt,f,(0,0,0))
        draw_mixed(d,(60,y),txt,f,(255,214,64))
        y+=lh
    paste_corner_logo(img)
    return img

def caption_png(text,W,H):
    """Burned-in caption band for Shorts (<=8 words/screen): big
    Bangla text on a dark pill above the ticker. Transparent PNG
    overlaid with ffmpeg enable=between(t,...)."""
    img=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(img,"RGBA")
    u=min(W,H)/1080; f=F(BN_BLACK,int(58*u))
    lines=wrap(d,text.split(),f,W-int(120*u))[:2]
    lh=int(76*u); bh=len(lines)*lh+int(36*u)
    y=H-96-bh-int(24*u)
    d.rounded_rectangle([int(36*u),y,W-int(36*u),y+bh],radius=int(24*u),fill=(3,10,30,225))
    yy=y+int(18*u)
    for line in lines:
        txt=" ".join(line); tw=textlength_mixed(d,txt,f)
        draw_mixed(d,((W-tw)/2,yy),txt,f,WHITE); yy+=lh
    return img

_anchor_cache={}
def anchor_image(which=1):
    """Chosen presenter (Bagbul 2026-12-17: Anchor 1 male navy /
    Anchor 4 female maroon, India background). Voice A is male, so
    live presentation uses Anchor 1 — voice gender must match."""
    if which not in _anchor_cache:
        p=os.path.join(os.path.dirname(__file__),"..","assets",f"anchor-{which}.b64")
        try:
            _anchor_cache[which]=Image.open(io.BytesIO(
                base64.b64decode(open(p).read()))).convert("RGB")
        except Exception as e:
            print(f"[render] anchor {which} load failed:",e)
            _anchor_cache[which]=None
    return _anchor_cache[which]

def live_story_scene(W,H,item,datebar,idx,total):
    """Real-TV live frame (Bagbul 2026-12-19 'Live Ta Real A Jano
    Ase'): studio set, Anchor 1 presenter box right, story photo
    screen left, LIVE badge + fresh clock header, lower-third
    headline above ticker, corner logo. Presenter is a still frame
    (zero-cost GitHub render cannot lip-sync continuously) — voice
    presentation + graphics carry the live feel."""
    img=studio_base(W,H); u=min(W,H)/1080
    if H>W:
        return _live_story_scene_vertical(W,H,item,datebar,idx,total)
    # story photo screen (left ~62%)
    ph=fetch_photo((item or {}).get("image",""))
    sx0,sy0=int(W*0.035),int(H*0.16); sx1,sy1=int(W*0.63),int(H*0.66)
    if ph is not None:
        sw,sh=sx1-sx0,sy1-sy0
        scale=max(sw/ph.width,sh/ph.height)
        p2=ph.resize((int(ph.width*scale)+1,int(ph.height*scale)+1))
        x=(p2.width-sw)//2; y=(p2.height-sh)//2
        img.paste(p2.crop((x,y,x+sw,y+sh)),(sx0,sy0))
    d=ImageDraw.Draw(img,"RGBA")
    d.rounded_rectangle([sx0-int(10*u),sy0-int(10*u),sx1+int(10*u),sy1+int(10*u)],
                        radius=int(22*u),outline=(90,150,255,255),width=max(3,int(5*u)))
    # presenter box (right)
    anc=anchor_image(1)
    ax0,ay0=int(W*0.655),int(H*0.16); ax1,ay1=int(W*0.965),int(H*0.66)
    if anc is not None:
        aw,ah=ax1-ax0,ay1-ay0
        scale=max(aw/anc.width,ah/anc.height)
        a2=anc.resize((int(anc.width*scale)+1,int(anc.height*scale)+1))
        x=(a2.width-aw)//2; y=max(0,int((a2.height-ah)*0.18))
        img.paste(a2.crop((x,y,x+aw,y+ah)),(ax0,ay0))
        d=ImageDraw.Draw(img,"RGBA")
        d.rounded_rectangle([ax0-int(10*u),ay0-int(10*u),ax1+int(10*u),ay1+int(10*u)],
                            radius=int(22*u),outline=ORANGE+(255,),width=max(3,int(5*u)))
    header(img,datebar)
    # LIVE badge top-left under header
    d=ImageDraw.Draw(img,"RGBA")
    by=int(118*u)
    d.rounded_rectangle([int(36*u),by,int(36*u)+int(190*u),by+int(58*u)],radius=int(12*u),fill=RED+(255,))
    d.ellipse([int(56*u),by+int(18*u),int(56*u)+int(22*u),by+int(40*u)],fill=WHITE+(255,))
    d.text((int(92*u),by+int(8*u)),"LIVE",font=F(EN_BOLD,int(36*u)),fill=WHITE)
    kicker=f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS"
    lower_third(img,kicker,item["title"],(item.get("summary","") or "")[:260])
    return img

def _live_story_scene_vertical(W,H,item,datebar,idx,total):
    """Reel-format live frame (Bagbul 2026-12-19: live Reel-e hobe,
    boro na — view Reel-e asbe). 9:16: header+clock, LIVE badge,
    Anchor 1 presenter top, story photo middle, lower-third
    headline above ticker, corner logo."""
    img=studio_base(W,H); u=W/1080
    header(img,datebar)
    d=ImageDraw.Draw(img,"RGBA")
    by=int(122*u)
    d.rounded_rectangle([int(36*u),by,int(36*u)+int(200*u),by+int(62*u)],radius=int(12*u),fill=RED+(255,))
    d.ellipse([int(58*u),by+int(20*u),int(58*u)+int(24*u),by+int(44*u)],fill=WHITE+(255,))
    d.text((int(98*u),by+int(9*u)),"LIVE",font=F(EN_BOLD,int(38*u)),fill=WHITE)
    # presenter top box
    anc=anchor_image(1)
    ax0,ay0=int(W*0.04),int(H*0.115); ax1,ay1=int(W*0.96),int(H*0.40)
    if anc is not None:
        aw,ah=ax1-ax0,ay1-ay0
        scale=max(aw/anc.width,ah/anc.height)
        a2=anc.resize((int(anc.width*scale)+1,int(anc.height*scale)+1))
        x=(a2.width-aw)//2; y=max(0,int((a2.height-ah)*0.15))
        img.paste(a2.crop((x,y,x+aw,y+ah)),(ax0,ay0))
        d=ImageDraw.Draw(img,"RGBA")
        d.rounded_rectangle([ax0-int(8*u),ay0-int(8*u),ax1+int(8*u),ay1+int(8*u)],
                            radius=int(20*u),outline=ORANGE+(255,),width=max(3,int(5*u)))
    # story photo middle
    ph=fetch_photo((item or {}).get("image",""))
    sx0,sy0=int(W*0.04),int(H*0.425); sx1,sy1=int(W*0.96),int(H*0.665)
    if ph is not None:
        sw,sh=sx1-sx0,sy1-sy0
        scale=max(sw/ph.width,sh/ph.height)
        p2=ph.resize((int(ph.width*scale)+1,int(ph.height*scale)+1))
        x=(p2.width-sw)//2; y=(p2.height-sh)//2
        img.paste(p2.crop((x,y,x+sw,y+sh)),(sx0,sy0))
        d=ImageDraw.Draw(img,"RGBA")
        d.rounded_rectangle([sx0-int(8*u),sy0-int(8*u),sx1+int(8*u),sy1+int(8*u)],
                            radius=int(20*u),outline=(90,150,255,255),width=max(3,int(5*u)))
    kicker=f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS"
    lower_third(img,kicker,item["title"],(item.get("summary","") or "")[:200])
    return img

def story_overlay(W,H,item,datebar,idx,total):
    """Transparent newsroom overlay over stock B-roll: slim top bar,
    corner logo, lower-third headline above the ticker."""
    img=Image.new("RGBA",(W,H),(0,0,0,0))
    d=ImageDraw.Draw(img,"RGBA")
    for y in range(int(H*0.55),H):
        a=int(150*(y-H*0.55)/(H*0.45))
        d.line([(0,y),(W,y)],fill=(3,10,30,a))
    header(img,datebar)
    kicker=f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS"
    lower_third(img,kicker,item["title"],(item.get("summary","") or "")[:260])
    return img

def headline_top_overlay(W,H,item,datebar,idx,total):
    """Reference-reel format (Bagbul 2026-12-16): NO voiceover.
    Raw clip fills frame, big headline text band on TOP, BREAKING tag,
    corner logo, short summary strip at bottom above ticker."""
    img=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(img,"RGBA")
    u=min(W,H)/1080
    # top headline band
    band_h=int(H*0.30) if H>W else int(H*0.24)
    d.rectangle([0,0,W,band_h],fill=(6,16,44,238))
    d.rectangle([0,band_h,W,band_h+int(10*u)],fill=RED+(255,))
    d.rectangle([int(36*u),int(30*u),int(360*u),int(30*u)+int(58*u)],fill=RED+(255,))
    d.text((int(56*u),int(40*u)),"BREAKING",font=F(EN_BOLD,int(38*u)),fill=WHITE)
    f=F(BN_BLACK,int(64*u))
    lines=wrap(d,item["title"].split(),f,W-int(90*u))[:4]
    y=int(112*u)
    for line in lines:
        draw_mixed(d,(int(42*u),y)," ".join(line),f,WHITE)
        y+=int(82*u)
    paste_corner_logo(img)
    # bottom summary strip
    summ=(item.get("summary","") or "")[:220]
    if summ:
        sh=int(H*0.16)
        d.rectangle([0,H-96-sh,W,H-96],fill=(3,10,30,225))
        f2=F(BN_BOLD,int(40*u))
        lines=wrap(d,summ.split(),f2,W-int(90*u))[:3]
        y=H-96-sh+int(24*u)
        for line in lines:
            draw_mixed(d,(int(42*u),y)," ".join(line),f2,LIGHT)
            y+=int(54*u)
    return img
