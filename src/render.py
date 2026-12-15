"""PIL scene rendering: navy/orange, paper-plane logo, ticker, thumbnail."""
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

_logo=None
def logo_circle(size):
    global _logo
    if _logo is None:
        p=os.path.join(os.path.dirname(__file__),"..","assets","logo.b64")
        _logo=Image.open(io.BytesIO(base64.b64decode(open(p).read()))).convert("RGB")
    im=_logo.resize((size,size))
    mask=Image.new("L",(size,size),0); ImageDraw.Draw(mask).ellipse([0,0,size,size],fill=255)
    out=Image.new("RGBA",(size,size),(0,0,0,0)); out.paste(im,(0,0),mask); return out

def wrap(d,tokens,f,maxw):
    lines=[];cur=[];curw=0;space=d.textlength(" ",font=f)
    for tok in tokens:
        w=d.textlength(tok,font=f); add=w if not cur else space+w
        if cur and curw+add>maxw: lines.append(cur);cur=[tok];curw=w
        else: cur.append(tok);curw+=add
    if cur: lines.append(cur)
    return lines

def draw_lines(d,W,lines,f,y,lh,fill=WHITE,highlight=()):
    space=d.textlength(" ",font=f)
    for line in lines:
        total=sum(d.textlength(t,font=f) for t in line)+space*(len(line)-1)
        x=(W-total)/2
        for tok in line:
            col=ORANGE if tok.strip("।,") in highlight else fill
            d.text((x+3,y+3),tok,font=f,fill=(0,0,0,160))
            d.text((x,y),tok,font=f,fill=col)
            x+=d.textlength(tok,font=f)+space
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

def photo_base(W,H,item,darken=0.55):
    """Story photo as full-bleed background under navy overlay, else base()."""
    ph=fetch_photo((item or {}).get("image",""))
    if ph is None:
        return base(W,H)
    scale=max(W/ph.width,H/ph.height)
    ph=ph.resize((int(ph.width*scale)+1,int(ph.height*scale)+1))
    x=(ph.width-W)//2; y=(ph.height-H)//2
    img=ph.crop((x,y,x+W,y+H))
    img=Image.blend(img,Image.new("RGB",(W,H),NAVY),darken)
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
    W,H=img.size; d=ImageDraw.Draw(img,"RGBA"); s=W/1080
    hh=int(215*s)
    d.rectangle([0,0,W,hh],fill=(4,14,40,235)); d.rectangle([0,hh,W,hh+8],fill=ORANGE+(255,))
    lg=logo_circle(int(165*s)); img.paste(lg,(int(42*s),int(25*s)),lg)
    d.text((int(232*s),int(38*s)),"URONTO BANGLA NEWS",font=F(EN_BOLD,int(57*s)),fill=WHITE)
    d.text((int(235*s),int(112*s)),"WORLD NEWS 24/7",font=F(EN_BOLD,int(40*s)),fill=ORANGE)
    d.rectangle([0,hh+8,W,hh+int(67*s)],fill=(10,30,72,255))
    f=F(EN_BOLD,int(36*s)); tw=d.textlength(datebar,font=f)
    d.text(((W-tw)/2,hh+int(18*s)),datebar,font=f,fill=LIGHT)
    by=hh+int(103*s)
    d.rounded_rectangle([int(48*s),by,int(620*s),by+int(90*s)],radius=16,fill=RED+(255,))
    d.rectangle([int(48*s),by,int(66*s),by+int(90*s)],fill=ORANGE+(255,))
    d.text((int(92*s),by+int(19*s)),breaking,font=F(EN_BOLD,int(46*s)),fill=WHITE)
    return d

def intro_scene(W,H,datebar):
    img=base(W,H); d=ImageDraw.Draw(img,"RGBA"); s=min(W,H)/1080
    ls=int(560*s); lg=logo_circle(ls); img.paste(lg,((W-ls)//2,int(H*0.18)),lg)
    draw_lines(d,W,[["URONTO","BANGLA","NEWS"]],F(EN_BOLD,int(66*s)),int(H*0.18)+ls+40,int(100*s))
    draw_lines(d,W,[["World","News","24/7"]],F(EN_BOLD,int(54*s)),int(H*0.18)+ls+170,int(72*s),ORANGE)
    draw_lines(d,W,[[datebar]],F(EN_BOLD,int(36*s)),int(H*0.18)+ls+270,int(52*s),LIGHT)
    return img

def story_scene(W,H,item,datebar,idx,total):
    img=photo_base(W,H,item); d=header(img,datebar,f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS")
    s=W/1080
    headline=item["title"]; summary=item.get("summary","")[:320]
    f=F(BN_BLACK,int(64*s)); lines=wrap(d,headline.split(),f,int(W*0.88))
    y=int(H*0.42)
    box_h=len(lines)*int(94*s)+int(70*s)
    d.rounded_rectangle([int(44*s),y,W-int(44*s),y+box_h],radius=30,fill=(3,12,36,232))
    d.rounded_rectangle([int(44*s),y,W-int(44*s),y+12],radius=6,fill=ORANGE+(255,))
    y=draw_lines(d,W,lines,f,y+int(35*s),int(94*s))+int(24*s)
    if summary:
        f2=F(BN_BOLD,int(42*s)); sl=wrap(d,summary.split(),f2,int(W*0.82))
        card_h=len(sl)*int(64*s)+int(70*s)
        if y+card_h < H-140:
            d.rounded_rectangle([int(54*s),y,W-int(54*s),y+card_h],radius=26,fill=WHITE+(255,))
            d.rounded_rectangle([int(54*s),y,int(74*s),y+card_h],radius=10,fill=ORANGE+(255,))
            # dark text, no shadow: reuse draw with fill and cancel shadow by redraw
            yy=y+int(35*s); space=d.textlength(" ",font=f2)
            for line in sl:
                total_w=sum(d.textlength(t,font=f2) for t in line)+space*(len(line)-1)
                x=(W-total_w)/2
                for tok in line:
                    d.text((x,yy),tok,font=f2,fill=DARK); x+=d.textlength(tok,font=f2)+space
                yy+=int(64*s)
            y+=card_h+int(20*s)
    return img

def ticker_strip(headlines):
    text="  উড়ন্ত বাংলা নিউজ  |  সারা বিশ্বের সর্বশেষ খবর  |  "+"  |  ".join(headlines)+"  |  URONTO BANGLA NEWS  |  World News 24/7  |"
    f=F(BN_BOLD,46); fe=F(EN_BOLD,42)
    tmp=Image.new("RGB",(10,10)); td=ImageDraw.Draw(tmp)
    seg_font=lambda seg: fe if all(ord(c)<128 for c in seg) else f
    segs=text.split("  |  ")
    widths=[td.textlength(seg,font=seg_font(seg)) for seg in segs]
    sep=td.textlength("  |  ",font=fe)
    tw=int(sum(widths)+sep*(len(segs)-1))+80
    strip=Image.new("RGBA",(tw,96),(8,10,18,255)); sd=ImageDraw.Draw(strip); x=40
    for i,seg in enumerate(segs):
        sd.text((x,22),seg,font=seg_font(seg),fill=WHITE); x+=widths[i]
        if i<len(segs)-1: sd.text((x,24),"  |  ",font=fe,fill=ORANGE); x+=sep
    out=Image.new("RGBA",(tw*2,96),(8,10,18,255)); out.paste(strip,(0,0)); out.paste(strip,(tw,0))
    return out,tw

def thumbnail(item,datebar,mode):
    W,H=1280,720; img=photo_base(W,H,item,darken=0.45); d=ImageDraw.Draw(img,"RGBA")
    lg=logo_circle(300); img.paste(lg,(60,60),lg)
    d.rectangle([0,600,W,720],fill=RED+(255,))
    d.text((60,632),"URONTO BANGLA NEWS",font=F(EN_BOLD,56),fill=WHITE)
    label="WORLD NEWS" if mode=="world" else ("DESHER NEWS" if mode=="desher" else "BREAKING NEWS")
    d.rounded_rectangle([60,400,60+int(d.textlength(label,font=F(EN_BOLD,44)))+60,478],radius=16,fill=ORANGE+(255,))
    d.text((90,416),label,font=F(EN_BOLD,44),fill=WHITE)
    f=F(BN_BLACK,58); lines=wrap(d,item["title"].split(),f,820)[:4]
    draw_lines(d,1280,[l for l in lines],f,90,80)
    # shift headline right block: redraw simpler is fine (centered)
    return img

def story_overlay(W,H,item,datebar,idx,total):
    """Transparent overlay to place over stock B-roll."""
    img=Image.new("RGBA",(W,H),(0,0,0,0))
    # dark gradient bottom for readability
    d=ImageDraw.Draw(img,"RGBA")
    for y in range(int(H*0.45),H):
        a=int(210*(y-H*0.45)/(H*0.55))
        d.line([(0,y),(W,y)],fill=(3,10,30,a))
    header(img,datebar,f"NEWS {idx}/{total}" if total>1 else "BREAKING NEWS")
    d=ImageDraw.Draw(img,"RGBA"); s=W/1080
    f=F(BN_BLACK,int(60*s)); lines=wrap(d,item["title"].split(),f,int(W*0.88))
    y=int(H*0.60)
    box_h=len(lines)*int(88*s)+int(60*s)
    d.rounded_rectangle([int(44*s),y,W-int(44*s),y+box_h],radius=28,fill=(3,12,36,215))
    d.rounded_rectangle([int(44*s),y,W-int(44*s),y+12],radius=6,fill=ORANGE+(255,))
    y=draw_lines(d,W,lines,f,y+int(30*s),int(88*s))+int(16*s)
    return img
