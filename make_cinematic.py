import math, subprocess as sp, os, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1280, 720, 24
FOG_COL = np.array([70, 100, 96], float)
AMBER = np.array([232, 176, 75], float)
SERIF_B = "C:/Windows/Fonts/georgiab.ttf"
SANS_B  = "C:/Windows/Fonts/arialbd.ttf"

def fbm(w, h, oct=5, seed=0, per=0.55):
    r = np.random.default_rng(seed); acc = np.zeros((h, w)); amp, tot = 1.0, 0.0
    for o in range(oct):
        gw, gh = max(2, w >> (oct - o)), max(2, h >> (oct - o))
        g = r.random((gh, gw))
        acc += np.asarray(Image.fromarray((g*255).astype(np.uint8)).resize((w,h), Image.BICUBIC), float)/255*amp
        tot += amp; amp *= per
    return acc/tot

def vgrad(w, h, top, bot):
    t = np.linspace(0,1,h)[:,None]; row = top[None,:]*(1-t)+bot[None,:]*t
    return np.repeat(row[:,None,:], w, axis=1).astype(np.uint8)

def to_img(a): return Image.fromarray(np.clip(a,0,255).astype(np.uint8))

yy0, xx0 = np.mgrid[0:H, 0:W]
VIG = ((np.sqrt(((xx0/W-0.5)*2)**2 + ((yy0/H-0.5)*2)**2)/math.sqrt(2))**2.4)*0.85

def make_tree(scale, seed):
    r = np.random.default_rng(seed); w, h = int(90*scale), int(150*scale)
    im = Image.new("RGBA",(w,h),(0,0,0,0)); d = ImageDraw.Draw(im)
    base = np.array([8,16,13]); lean = r.uniform(-6,6)*scale
    d.line([(w//2,h),(w//2+int(lean),int(h*0.30))], fill=tuple(base)+(255,), width=max(2,int(7*scale)))
    for i in range(5):
        t = i/4.0; cw = int(w*(0.52-0.36*t)); cy = int(h*(0.34+0.12*t))
        sh = base + np.array([0,6,3])*(1-t)
        d.polygon([(w//2+int(lean*(1-t)),cy-int(h*0.2)),(w//2-cw,cy+int(h*0.1)),(w//2+cw,cy+int(h*0.1))],
                  fill=tuple(np.clip(sh,0,255).astype(int))+(255,))
    return im
TREES = [make_tree(s,100+i) for i,s in enumerate([0.7,0.9,1.15,1.4,1.7,2.0])]

def make_survivor(lit=False):
    body = (38,42,34,255) if lit else (10,14,12,255)
    im = Image.new("RGBA",(60,110),(0,0,0,0)); d = ImageDraw.Draw(im)
    d.ellipse([22,4,38,22], fill=body); d.rounded_rectangle([18,20,42,66],8,fill=body)
    d.rounded_rectangle([40,24,52,52],5,fill=(50,48,38,255) if lit else (16,20,16,255))
    d.line([(24,64),(20,104)],fill=body,width=8); d.line([(36,64),(40,104)],fill=body,width=8)
    d.line([(42,30),(58,40)],fill=body,width=6); d.rectangle([56,36,60,42],fill=(60,58,50,255))
    return im
SURV_BIG = make_survivor(True).resize((87,160), Image.LANCZOS)

def make_infected(lanky=False):
    hgt = 150 if lanky else 120
    im = Image.new("RGBA",(90,hgt),(0,0,0,0)); d = ImageDraw.Draw(im); body=(5,7,6,255)
    if lanky:
        d.ellipse([34,4,52,24],fill=body); d.rounded_rectangle([28,20,60,78],10,fill=body)
        d.line([(34,74),(16,hgt-8)],fill=body,width=7); d.line([(52,74),(72,hgt-6)],fill=body,width=7)
        d.line([(32,34),(10,66)],fill=body,width=6); d.line([(56,34),(80,60)],fill=body,width=6)
        d.ellipse([40,11,45,16],fill=(220,225,200,255)); d.ellipse([48,11,53,16],fill=(220,225,200,255))
    else:
        d.ellipse([30,22,48,42],fill=body); d.rounded_rectangle([22,38,58,92],10,fill=body)
        d.line([(30,88),(22,hgt-6)],fill=body,width=8); d.line([(48,88),(58,hgt-4)],fill=body,width=8)
        d.line([(26,48),(6,78)],fill=body,width=6); d.line([(54,48),(78,72)],fill=body,width=6)
        d.ellipse([35,29,40,34],fill=(220,225,200,255)); d.ellipse([44,29,49,34],fill=(220,225,200,255))
    return im
INF_A, INF_B = make_infected(False), make_infected(True)

def ground_base(w,h,seed,path=True):
    n = fbm(w,h,5,seed)
    img = vgrad(w,h,np.array([9,18,15]),np.array([16,30,24])).astype(float)+(n[...,None]-0.5)*22
    if path:
        d = ImageDraw.Draw(to_img(img))
        for x in range(0,w,8):
            y = h*0.72+40*math.sin(x*0.004+seed)+18*math.sin(x*0.011)
            d.line([(x,y-26),(x+8,y+26)],fill=(38,46,36),width=22)
        img = np.asarray(to_img(img),float)
    return img

def build_ground_strip(seed, obj_fn, td=1.0):
    SW=3600; pim = to_img(ground_base(SW,H,seed)).convert("RGBA")
    r = np.random.default_rng(seed); items=[]
    for x in range(-40,SW+40,int(46/td)):
        if r.random()<0.72: items.append((r.uniform(0.15,0.5),TREES[r.integers(0,3)],int(x+r.integers(-18,18)),int(H*r.uniform(0.30,0.58)),150))
    for x in range(-60,SW+60,int(70/td)):
        if r.random()<0.8: items.append((r.uniform(0.7,1.0),TREES[r.integers(2,6)],int(x+r.integers(-30,30)),int(H*r.uniform(0.62,0.98)),255))
    for zf,spr,x,y,a in sorted(items,key=lambda z:z[0]):
        s = spr.resize((int(spr.width*zf),int(spr.height*zf)),Image.LANCZOS)
        if a<200: s = s.filter(ImageFilter.GaussianBlur(1.2))
        pim.alpha_composite(s,(x,y-s.height))
    obj_fn(pim,r); return pim

def cabin_obj(pim,r):
    d=ImageDraw.Draw(pim); x0,y0=1700,420
    d.rectangle([x0,y0,x0+300,y0+160],fill=(12,12,10,255))
    d.polygon([(x0-24,y0),(x0+150,y0-100),(x0+324,y0)],fill=(8,8,7,255))
    d.rectangle([x0+120,y0+70,x0+175,y0+160],fill=(6,6,5,255))
    d.rectangle([x0+36,y0+46,x0+86,y0+96],fill=(140,100,40,255))
    d.rectangle([x0+210,y0+50,x0+258,y0+96],fill=(30,30,28,255))
    for i in range(5): d.line([(x0,y0+20+i*30),(x0+300,y0+20+i*30)],fill=(16,16,13,255),width=2)
    d.line([(x0+150,y0-100),(x0+150,y0-150)],fill=(10,10,9,255),width=6)
    d.line([(x0+118,y0-128),(x0+182,y0-128)],fill=(10,10,9,255),width=4)
    for tx in (x0-260,x0+500):
        d.line([(tx,610),(tx+12,330)],fill=(9,11,9,255),width=10)
        d.line([(tx+8,430),(tx+70,370)],fill=(9,11,9,255),width=5); d.line([(tx+4,480),(tx-60,420)],fill=(9,11,9,255),width=5)

POND_BOX=(1250,470,2350,660)
def pond_obj(pim,r):
    d=ImageDraw.Draw(pim); x0,y0,x1,y1=POND_BOX
    d.ellipse([x0-26,y0-18,x1+26,y1+18],fill=(20,28,22,255))
    pond=Image.new("RGBA",(x1-x0,y1-y0),(0,0,0,0)); pd=ImageDraw.Draw(pond)
    pd.ellipse([0,0,x1-x0,y1-y0],fill=(20,46,36,235))
    for i in range(70):
        lx,ly=r.integers(8,x1-x0-8),r.integers(8,y1-y0-8)
        pd.ellipse([lx,ly,lx+r.integers(8,20),ly+r.integers(4,9)],fill=(14,34,22,220))
    pim.alpha_composite(pond,(x0,y0)); wf=2880
    d.rectangle([wf,120,wf+130,620],fill=(18,26,30,255)); d.rectangle([wf+45,150,wf+92,610],fill=(110,140,142,185))
    for i in range(6):
        rx=wf+r.integers(-30,150); ry=590+r.integers(0,40)
        d.ellipse([rx,ry,rx+r.integers(30,70),ry+r.integers(16,30)],fill=(14,18,16,255))

def shrine_obj(pim,r):
    d=ImageDraw.Draw(pim); x0,y0=1750,360
    d.rectangle([x0-60,y0+190,x0+260,y0+250],fill=(22,24,22,255)); d.rectangle([x0-30,y0+230,x0+230,y0+260],fill=(18,20,18,255))
    d.rectangle([x0,y0+60,x0+200,y0+200],fill=(26,18,14,255))
    d.polygon([(x0-44,y0+70),(x0+100,y0-30),(x0+244,y0+70)],fill=(120,26,28,255))
    d.polygon([(x0-44,y0+70),(x0+100,y0-30),(x0+244,y0+70),(x0+244,y0+82),(x0+100,y0-18),(x0-44,y0+82)],fill=(96,20,22,255))
    d.rectangle([x0+78,y0+110,x0+122,y0+200],fill=(10,8,7,255))
    for lx in (x0-90,x0+260):
        d.line([(lx,y0+250),(lx,y0+140)],fill=(14,12,10,255),width=6)
        d.rectangle([lx-9,y0+118,lx+9,y0+142],fill=(150,60,30,200))
    for tx in (x0-220,x0+420): d.line([(tx,y0+260),(tx,y0+60)],fill=(24,12,10,255),width=12)
    d.rectangle([x0-240,y0+46,x0+460,y0+66],fill=(24,12,10,255))

def build_aerial():
    AW,AH=2300,1150; g=fbm(AW,AH,5,5)
    pim=to_img(np.array([10,22,18])[None,None,:]+(g[...,None]-0.5)*30).convert("RGBA"); d=ImageDraw.Draw(pim)
    r=np.random.default_rng(99)
    for _ in range(900):
        x,y=r.integers(0,AW),r.integers(0,AH); rad=r.integers(14,44)
        col=[(8,18,14,255),(12,26,20,255),(6,14,12,255),(16,32,24,255)][r.integers(0,4)]
        d.ellipse([x-rad,y-rad*0.8,x+rad,y+rad*0.8],fill=col)
    pts=[(x,AH*0.62+90*math.sin(x*0.0035)+40*math.sin(x*0.009)) for x in range(0,AW,10)]
    d.line(pts,fill=(48,54,40,255),width=16)
    d.ellipse([AW*0.68,AH*0.20,AW*0.80,AH*0.33],fill=(34,70,58,255))
    return pim

CABIN=build_ground_strip(7,cabin_obj); POND=build_ground_strip(21,pond_obj,0.8)
SHRINE=build_ground_strip(42,shrine_obj,0.85); SURV=build_ground_strip(63,lambda p,r:None,1.1)
AERIAL=build_aerial()

CONE=Image.new("RGBA",(760,420),(0,0,0,0)); cd=ImageDraw.Draw(CONE)
for i in range(120):
    t=i/119.0; half=14+150*t; a=int(150*(1-t)**1.4)
    cd.polygon([(10,210-8*(1-t)),(10,210+8*(1-t)),(730,210-half),(730,210+half)],fill=(232,176,75,a))

def rain_layer(n=170,seed=0):
    r=np.random.default_rng(seed); im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    for _ in range(n):
        x=r.integers(-40,W+40); y=r.integers(-40,H); ln=r.integers(14,30)
        d.line([(x,y),(x-5,y+ln)],fill=(140,160,170,r.integers(60,130)),width=1)
    return im
RAIN=rain_layer(); FOG1=fbm(900,480,4,31); FOG2=fbm(900,480,4,77)

def add_glow(arr,cx,cy,radius,color,strength=1.0):
    h,w=arr.shape[:2]; y0,y1=max(0,int(cy-radius)),min(h,int(cy+radius)); x0,x1=max(0,int(cx-radius)),min(w,int(cx+radius))
    if y1<=y0 or x1<=x0: return
    yy,xx=np.mgrid[y0:y1,x0:x1]; d=np.sqrt((xx-cx)**2+(yy-cy)**2)/radius; fall=np.clip(1-d,0,1)**2
    tgt=arr[...,:3] if arr.shape[2]==4 else arr
    tgt[y0:y1,x0:x1]+=fall[...,None]*color[None,None,:]*strength

def fog_overlay(arr,t,speed1=26,speed2=60,a1=0.20,a2=0.13,bias=0.35):
    for fog,sp,al in ((FOG1,speed1,a1),(FOG2,speed2,a2)):
        h,w=fog.shape; ox=int(t*sp)%(w-W)
        sheet=fog[0:H,ox:ox+W]
        if sheet.shape[0]<H or sheet.shape[1]<W: continue
        alpha=sheet[...,None]*al*(np.linspace(0.6,1.0,H)**bias)[:,None,None]
        arr*=(1-alpha); arr+=alpha*FOG_COL[None,None,:]

def compose(pil_img,t,lightning=0.0,fade=1.0,shake=(0,0),red=0.0,fog_kw=None):
    arr=np.asarray(pil_img.convert("RGB"),float)
    if fog_kw: fog_overlay(arr,t,**fog_kw)
    if lightning>0: arr+=lightning*np.array([150,170,190])*0.55
    add_glow(arr,W*0.82,H*0.16,340,np.array([120,140,150]),0.30)
    arr*=(1-VIG[...,None]*0.9)
    arr+=np.random.default_rng(int(t*1000)%(2**31)).normal(0,5.5,arr.shape)
    if red>0:
        yy=np.linspace(0,1,H)[:,None]
        arr[...,0]+=red*90*(0.4+0.6*yy); arr[...,1]*=(1-red*0.35)
    out=to_img(np.clip(arr*fade,0,255))
    if shake!=(0,0): out=out.transform((W,H),Image.AFFINE,(1,0,-shake[0],0,1,-shake[1]))
    d=ImageDraw.Draw(out); d.rectangle([0,0,W,86],fill=(0,0,0)); d.rectangle([0,H-86,W,H],fill=(0,0,0))
    return out

def fade_env(t,dur,fi=0.7,fo=0.7):
    a=min(1.0,t/fi) if fi>0 else 1.0; b=min(1.0,(dur-t)/fo) if fo>0 else 1.0
    return max(0.0,min(a,b))

def scene1(t):
    k=t/12.0; cw=int(1280-120*k); ch=int(720-68*k); cx=250+int(1050*k); cy=120+int(220*k)
    return compose(AERIAL.crop((cx,cy,cx+cw,cy+ch)).resize((W,H),Image.LANCZOS),t,fade=fade_env(t,12,1.0,0.9),
                   fog_kw=dict(speed1=34,speed2=78,a1=0.16,a2=0.12))
def scene2(t):
    k=t/12.0; x=int(2600-1500*(k if k<0.75 else 0.75+(k-0.75)*0.25))
    frame=CABIN.crop((x,0,x+W,H)); d=ImageDraw.Draw(frame,"RGBA")
    fl=0.55+0.45*math.sin(t*9.3)*math.sin(t*3.7)+0.25*math.sin(t*17.1)
    d.rectangle([x+1736,466,x+1786,516],fill=(232,176,75,int(90*max(0.15,fl))))
    out=compose(frame,t,fade=fade_env(t,12),fog_kw=dict(a1=0.30,a2=0.18,speed1=18,speed2=44))
    arr=np.asarray(out,float); add_glow(arr,1761-x,491,130,AMBER,0.5*max(0.15,fl))
    return to_img(np.clip(arr,0,255))
def scene3(t):
    x=int(600+500*(t/9.0)); frame=POND.crop((x,0,x+W,H)).convert("RGBA"); d=ImageDraw.Draw(frame,"RGBA")
    for i in range(4):
        ph=(t*0.5+i*0.25)%1.0; rx=520+i*190-(x-600); ry=555+(i%2)*40; rr=10+90*ph
        d.ellipse([rx-rr,ry-rr*0.35,rx+rr,ry+rr*0.35],outline=(120,160,150,int(110*(1-ph))),width=2)
    wf=2920-x
    for i in range(8):
        sy=(t*260+i*70)%470; d.line([(wf+55,150+sy),(wf+82,150+sy)],fill=(190,215,215,120),width=3)
    d.ellipse([wf-40,560,wf+160,640],fill=(160,190,190,40))
    flash=0.0
    for ct in (2.6,6.1):
        dt=t-ct
        if 0<=dt<0.55: flash=max(flash,math.exp(-dt*9))
    if flash>0:
        d.ellipse([460-(x-600),500,1280-(x-600)+60,610],fill=(200,220,225,int(70*flash)))
    return compose(frame,t,lightning=flash,fade=fade_env(t,9),fog_kw=dict(a1=0.24,a2=0.20,speed1=22,speed2=50))
def scene4(t):
    k=t/11.0; x=int(1150-350*k); frame=SHRINE.crop((x,0,x+W,H)).convert("RGBA"); d=ImageDraw.Draw(frame,"RGBA")
    for i in range(14):
        ex=(i*173+t*30)%W; ey=560-((i*97+t*46)%420)
        d.ellipse([ex,ey,ex+3,ey+3],fill=(230,130,60,int(120+80*math.sin(t*3+i))))
    arr=np.asarray(frame.convert("RGB"),float)
    add_glow(arr,1760-x,500,160,np.array([200,90,50]),0.35); add_glow(arr,1880-x,470,90,np.array([200,90,50]),0.3)
    return compose(to_img(arr),t,fade=fade_env(t,11),fog_kw=dict(a1=0.26,a2=0.16,speed1=15,speed2=38))
def scene5(t):
    k=t/12.0; px=int(2900-2300*k); frame=SURV.crop((px,0,px+W,H)).convert("RGBA")
    sy=600+int(6*math.sin(t*7)); sx=400
    cone=CONE.rotate(-6+4*math.sin(t*0.9),expand=True,resample=Image.BICUBIC)
    frame.alpha_composite(cone,(sx+20,sy-130)); frame.alpha_composite(SURV_BIG,(sx,sy-SURV_BIG.height))
    arr=np.asarray(frame.convert("RGB"),float); add_glow(arr,sx+70,sy-70,280,AMBER,0.55); out=to_img(arr)
    rain_a=min(1.0,max(0.0,(t-5.0)/3.5))
    if rain_a>0: out=Image.blend(out,Image.alpha_composite(out.convert("RGBA"),RAIN).convert("RGB"),rain_a*0.8)
    flash=0.0
    for ct in (7.4,10.2):
        dt=t-ct
        if 0<=dt<0.5: flash=max(flash,math.exp(-dt*8))
    shake=(int(3*math.sin(t*43)),int(2*math.cos(t*37))) if flash>0.3 else (0,0)
    return compose(out,t,lightning=flash,fade=fade_env(t,12,0.5,0.5),shake=shake,
                   fog_kw=dict(a1=0.20+0.15*rain_a,a2=0.14,speed1=28,speed2=64))
def scene6(t):
    dur=8.0; frame=SURV.crop((700,0,700+W,H)).convert("RGBA"); d=ImageDraw.Draw(frame,"RGBA")
    specs=[(200,520,INF_A,1.0),(880,480,INF_B,1.35),(1120,540,INF_A,1.1),(520,430,INF_B,1.7),(70,470,INF_A,1.5)]
    eye_in=min(1.0,max(0.0,(t-1.5)/2.0))
    for ex,ey,spr,z in specs:
        s=spr.resize((int(spr.width*z),int(spr.height*z)),Image.LANCZOS); frame.alpha_composite(s,(ex,ey-s.height))
        if eye_in>0 and z>1.2:
            for gx,gy in ((ex+s.width//2-8,ey-s.height+int(20*z)),(ex+s.width//2+4,ey-s.height+int(20*z))):
                d.ellipse([gx,gy,gx+5,gy+5],fill=(220,225,200,int(230*eye_in)))
    lunging=min(1.0,max(0.0,(t-4.0)/1.6)); lz=1.0+5.2*lunging*lunging
    scare=math.exp(-max(0.0,t-4.1)*2.2) if t>4.0 else 0.0
    lw,lh=int(INF_A.width*lz),int(INF_A.height*lz)
    frame.alpha_composite(INF_A.resize((max(2,lw),max(2,lh)),Image.LANCZOS),(W//2-lw//2+int(30*lunging),int(620+40*lunging)-lh))
    arr=np.asarray(frame,float)
    if t<4.0: add_glow(arr,400+200*math.sin(t),500,180,AMBER,0.35)
    shake=(0,0)
    if t>4.0 and scare>0.02:
        amp=10*scare; shake=(int(amp*math.sin(t*51)),int(amp*math.cos(t*47)))
    fade=fade_env(t,dur,0.4,0.0)
    if t>dur-0.5: fade=max(0.0,(dur-t)/0.5)
    return compose(to_img(arr),t,fade=fade,shake=shake,red=scare*0.8,fog_kw=dict(a1=0.34,a2=0.22,speed1=36,speed2=80))
def spaced_text(d,xy,text,font,fill,sp):
    x,y=xy
    for ch in text: d.text((x,y),ch,font=font,fill=fill); x+=d.textlength(ch,font=font)+sp
def scene7(t):
    dur=14.0; base=np.zeros((H,W,3),float)
    fog_overlay(base,t*0.4,a1=0.10,a2=0.08,speed1=10,speed2=24); base*=0.35
    add_glow(base,W*0.5,H*0.30,300,np.array([140,40,40]),0.55)
    out=to_img(np.clip(base,0,255)); d=ImageDraw.Draw(out,"RGBA")
    title_a=min(1.0,max(0.0,(t-2.0)/3.0))
    if title_a>0:
        f=ImageFont.truetype(SERIF_B,84); txt="WHEN THE WOODS BLEED"
        tw=sum(d.textlength(c,font=f)+6 for c in txt)-6; tx,ty=(W-tw)/2,255; glow=int(120*title_a)
        for ox,oy in ((-3,0),(3,0),(0,-3),(0,3),(-2,-2),(2,2)):
            spaced_text(d,(tx+ox,ty+oy),txt,f,(glow,14,16,90),6)
        spaced_text(d,(tx,ty),txt,f,(int(218*title_a),int(214*title_a),int(202*title_a),255),6)
    tag_a=min(1.0,max(0.0,(t-6.0)/2.0))
    if tag_a>0:
        d.text((W/2,425),"NO RESCUE IS COMING.  THE HORDE NEVER ENDS.",font=ImageFont.truetype(SANS_B,26),
               fill=(172,166,150,int(255*tag_a)),anchor="mm")
    key_a=min(1.0,max(0.0,(t-10.0)/1.5))
    if key_a>0 and (t%1.0)<0.72:
        d.text((W/2,588),"PRESS ANY KEY TO CONTINUE",font=ImageFont.truetype(SANS_B,22),
               fill=(150,150,140,int(220*key_a)),anchor="mm")
    fade=1.0 if t<dur-1.0 else max(0.0,dur-t)
    return compose(out,t,fade=fade,fog_kw=None)

SCENES=[(scene1,12),(scene2,12),(scene3,9),(scene4,11),(scene5,12),(scene6,8),(scene7,14)]
TOTAL=sum(d for _,d in SCENES)

# ---------- audio (synthesized): drone, wind, rain, thunder, crows, heartbeat, stinger
SR=44100; N=int(TOTAL*SR); t_all=np.arange(N)/SR
mix=np.zeros(N)
def env_at(start,dur,a=0.05,r=0.3):
    e=np.zeros(N); i0=int(start*SR); i1=min(N,int((start+dur)*SR))
    if i1<=i0: return e
    seg=np.minimum(1,(np.arange(i1-i0)/SR)/a)*np.exp(-np.maximum(0,np.arange(i1-i0)/SR-r)/max(r,0.01)*0.9)
    e[i0:i1]=seg[:i1-i0]; return e
# low drone D-minor cluster, whole film
for f_,a_ in [(36.7,0.20),(55.0,0.14),(73.4,0.10),(87.3,0.05)]:
    vib=1+0.003*np.sin(2*np.pi*0.13*t_all)
    mix+=a_*np.sin(2*np.pi*f_*vib*t_all+0.3*np.sin(2*np.pi*0.07*t_all))
# uneasy pad swell from scene 3 -> title
pad=env_at(24,54,a=12,r=30)
for f_,a_ in [(146.8,0.05),(174.6,0.045),(220.0,0.04),(233.1,0.035)]:
    mix+=a_*pad*np.sin(2*np.pi*f_*t_all+0.2*np.sin(2*np.pi*0.21*t_all))
# wind
wind=np.convolve(np.random.default_rng(1).normal(0,1,N),np.ones(2200)/2200,mode="same")
mix+=0.05*wind*(0.6+0.4*np.sin(2*np.pi*0.05*t_all))
# crows (scenes 1-4)
def crow(start):
    e=env_at(start,0.7,a=0.02,r=0.15); f0=620+180*np.sin(2*np.pi*3.1*t_all)
    return 0.06*e*np.sin(2*np.pi*f0*t_all+4*np.sin(2*np.pi*7*t_all))*np.random.default_rng(int(start*10)).normal(1,0.15,N).clip(0.6,1.2)
for c in (3.0,15.5,30.2,38.8,42.5): mix+=crow(c)
# rain (scene 5 onward)
rain=np.convolve(np.random.default_rng(2).normal(0,1,N),np.array([1,-0.96]),mode="same")
mix+=0.028*rain*np.clip((t_all-49)/4,0,1)
# thunder rumbles with echo
def thunder(start,amp=0.55):
    rng=np.random.default_rng(int(start*100)); dur=3.5
    burst=rng.normal(0,1,int(dur*SR)); burst=np.convolve(burst,np.ones(1200)/1200,mode="same")
    e=np.exp(-np.arange(int(dur*SR))/SR*2.2)
    sig=np.zeros(N); i0=int(start*SR); seg=burst*e*amp
    if i0+len(seg)<=N: sig[i0:i0+len(seg)]+=seg
    i1=int((start+1.4)*SR)
    if i1+len(seg)<=N: sig[i1:i1+len(seg)]+=seg*0.35
    return sig
mix+=thunder(26.9,0.35)+thunder(51.7)+thunder(54.5,0.5)+thunder(62.2,0.4)
# heartbeat (encounter 56-63)
for hb in np.arange(56.2,63.2,0.82):
    mix+=0.5*np.sin(2*np.pi*58*t_all)*env_at(hb,0.16,a=0.01,r=0.05)
    mix+=0.35*np.sin(2*np.pi*52*t_all)*env_at(hb+0.22,0.14,a=0.01,r=0.05)
# screech sting at the lunge
sc=env_at(60.1,1.4,a=0.01,r=0.4)
mix+=0.10*sc*np.sin(2*np.pi*(1150+350*np.sin(2*np.pi*11*t_all))*t_all)
# title boom at 66s
mix+=0.6*np.sin(2*np.pi*49*t_all)*env_at(66.0,4.0,a=0.02,r=1.2)
mix=np.tanh(mix*1.4)
mix/=np.max(np.abs(mix)); pcm=(mix*32767).astype(np.int16)
import wave
with wave.open(os.path.join(tempfile.gettempdir(), "wtwb_audio.wav"),"wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

# ---------- render + mux
segs=[]
for i,(fn,dur) in enumerate(SCENES):
    p=os.path.join(tempfile.gettempdir(), f"wtwb_seg{i}.mp4")
    proc=sp.Popen(["ffmpeg","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-",
                   "-vf","scale=1920:1080:flags=lanczos","-c:v","libx264","-preset","fast","-crf","18",
                   "-pix_fmt","yuv420p",p],stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    for f in range(int(dur*FPS)):
        proc.stdin.write(np.asarray(fn(f/FPS).convert("RGB"),dtype=np.uint8).tobytes())
    proc.stdin.close(); proc.wait(); segs.append(p)
with open(os.path.join(tempfile.gettempdir(), "wtwb_concat.txt"),"w") as f:
    for p in segs: f.write(f"file '{p}'\n")
sp.run(["ffmpeg","-y","-f","concat","-safe","0","-i",os.path.join(tempfile.gettempdir(), "wtwb_concat.txt"),"-i",os.path.join(tempfile.gettempdir(), "wtwb_audio.wav"),
        "-c:v","copy","-c:a","aac","-b:a","192k","-shortest","WTWB_cinematic.mp4"],check=True)
print("done: WTWB_cinematic.mp4")