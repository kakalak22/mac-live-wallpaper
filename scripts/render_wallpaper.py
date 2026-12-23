"""Deterministic 20-second loop (3 minutes with clouds) over a still image; source geometry remains fixed.

Effects (--effects, comma list): rain, snow, water, stars, petals, fireflies, clouds. Fog and neon shimmer are on unless clouds are used.
Water ripples everything below --horizon unless --water-mask (white = water) limits it to the real water surface.
Rain falls over the whole frame unless --rain-mask (white = outdoors, e.g. window glass) limits where it shows.
Petals fall from the blossom canopies marked by --petal-mask (white), in the blossoms' own colour.
Fireflies wander and blink over the grass/bushes marked by --firefly-mask (white).
Clouds: the source has an empty sky; clouds painted on flat blue sheets (--cloud-far, --cloud-near) drift behind
everything outside the rough sky area in --cloud-mask (white). Slow drift needs a longer loop: CLOUD_N frames.
Every moving part repeats with a period that divides the loop, so its last frame leads into frame 0 (checked by --preview).
"""
import argparse, json, math, multiprocessing, os, subprocess, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageChops, ImageFilter

W, H, FPS, N = 3840, 2160, 30, 600
CLOUD_N = 5400  # multiple of N; clouds move whole pixels per frame, so a strip v*CLOUD_N px wide loops exactly
FW, FH = 960, 540
EFFECTS = {'rain', 'snow', 'water', 'stars', 'petals', 'fireflies', 'clouds'}

def prepare(source, horizon, water_mask=None):
    image = Image.open(source).convert('RGB')
    print('source:', image.size, flush=True)
    base = ImageOps.fit(image, (W,H), method=Image.Resampling.LANCZOS)
    small = np.asarray(base.resize((FW,FH)), dtype=np.float32)/255
    lum = small.mean(axis=2)
    sat = small.max(axis=2)-small.min(axis=2)
    # Only bright colored emitters contribute to the restrained neon modulation.
    glow = small*np.clip((sat-.12)*2,0,1)[:,:,None]*np.clip((small.max(axis=2)-.25)*2,0,1)[:,:,None]
    neon = Image.fromarray(np.uint8(np.clip(glow*255,0,255))).resize((W,H),Image.Resampling.BILINEAR)
    yy,xx = np.mgrid[0:FH,0:FW].astype(np.float32)
    xx/=FW; yy/=FH
    # Mid-distance atmosphere is strongest in the city basin, weaker on the roof.
    fogmask = np.exp(-((yy-.49)/.26)**2)*(0.5+0.5*np.clip(1-lum,0,1))
    rng = np.random.default_rng(82417)
    modes=[]
    for _ in range(23):
        kx=int(rng.integers(1,5)); ky=int(rng.integers(-4,5))
        phase=2*np.pi*(kx*xx+ky*yy)+rng.uniform(0,2*np.pi)
        modes.append((phase, int(rng.choice([-2,-1,1,2])), float(rng.uniform(.3,1)/(kx*kx+ky*ky+1)**.6)))
    drops=[]
    for count,life,length,width,brightness in [(1300,60,11,1,16),(650,75,22,1,25),(180,100,37,2,35)]:
        for _ in range(count):
            drops.append((rng.uniform(-W*.08,W*1.08),rng.uniform(0,1),life,length,width,brightness*rng.uniform(.5,1)))
    # Snow: lives divide N; sway is a function of fall progress, so it loops too.
    flakes=[]
    for count,life,radius,brightness in [(500,600,2,120),(220,600,3,160),(60,600,4,190)]:  # life must divide N; 600 = ~3.7 px/frame, slow enough to read as smooth
        for _ in range(count):
            flakes.append((rng.uniform(-W*.03,W*1.03),rng.uniform(0,1),life,radius,brightness*rng.uniform(.6,1),
                           rng.uniform(6,18),rng.uniform(0,2*np.pi)))
    # Stars: dark AND smooth (no nearby edges, i.e. open sky, not buildings) pixels above the horizon,
    # each twinkling at an integer number of cycles per loop.
    gy,gx=np.gradient(lum)
    edges=np.asarray(Image.fromarray(np.uint8(np.clip((np.abs(gx)+np.abs(gy))*1000,0,255))).filter(ImageFilter.BoxBlur(4)))/1000
    yh_small=int(horizon*FH)
    # Open sky = dark, edge-free region connected to the top border (flat dark walls are not).
    mask=Image.fromarray(np.uint8(((lum<.22)&(edges<.006))*255)[:yh_small]).copy()  # Pillow 12 shares the numpy buffer; floodfill needs its own
    for x in range(0,FW,4):
        if mask.getpixel((x,0))==255:
            ImageDraw.floodfill(mask,(x,0),100)
            big=(np.asarray(mask)==100).sum()>=.03*FW*yh_small  # small dark patches touching the top are structures
            ImageDraw.floodfill(mask,(x,0),128 if big else 64)
    cy,cx=np.nonzero(np.asarray(mask)==128)
    pick=rng.choice(len(cy),size=min(350,len(cy)),replace=False) if len(cy) else []
    stars=[(cx[i]*W/FW+rng.uniform(0,4),cy[i]*H/FH+rng.uniform(0,4),float(rng.uniform(1,2.2)),
            float(rng.uniform(70,200)),int(rng.integers(1,3)),float(rng.uniform(0,2*np.pi))) for i in pick]
    # Meteor starts on the highest-placed star so it begins in open sky; none without sky.
    meteor=min(stars,key=lambda s:s[1])[:2] if len(stars)>=50 else None
    mask=ImageOps.fit(Image.open(water_mask).convert('L'),(W,H),method=Image.Resampling.LANCZOS) if water_mask else None
    water=water_field(horizon,mask)
    return base,neon,fogmask,modes,drops,flakes,stars,meteor,water

def water_field(horizon, mask=None, size=(W,H)):
    """Per-pixel source coordinates below the horizon; ripples stronger and longer toward the viewer.
    `mask` (L image, white = water) limits the ripple to the water surface; None ripples everything below the horizon."""
    w,h=size; yh=int(horizon*h); rows=h-yh
    wy,wx=np.mgrid[0:rows,0:w].astype(np.float32)
    depth=(wy+1)/rows
    weight=None
    if mask is not None:
        # Feathered so ripples fade out at the shoreline instead of cutting off in a hard line.
        m=mask.convert('L').resize(size,Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(4))
        weight=np.asarray(m,np.float32)[yh:,:,None]/255
    return (yh, 1+7*depth**1.5, 2*np.pi*wy/(12+45*depth)+.8*np.sin(2*np.pi*wx/900), wy, wx, weight)

def apply_water(a, theta, field):
    yh,amp,phase,wy,wx,weight=field
    h,w=a.shape[:2]
    sx=np.clip(wx+amp*np.sin(phase-6*theta),0,w-1).astype(np.int32)
    sy=np.clip(wy+.25*amp*np.sin(phase*.7+4*theta),0,h-yh-1).astype(np.int32)+yh
    out=a.copy(); rippled=a[sy,sx]
    if weight is None: out[yh:]=rippled
    else: out[yh:]=np.rint(a[yh:]*(1-weight)+rippled*weight).astype(np.uint8)
    return out

def mask_layer(layer, mask):
    """Keeps `layer` only where `mask` (L, white = show) is white; None keeps it everywhere."""
    return layer if mask is None else ImageChops.multiply(layer, mask.convert('RGB'))

def petal_field(source, mask, size=(W,H)):
    """Petals that start on white `mask` pixels (blossom canopy), coloured like the blossoms under the mask."""
    w,h=size
    src=np.asarray(ImageOps.fit(source.convert('RGB'),size),np.float32)
    ys,xs=np.nonzero(np.asarray(ImageOps.fit(mask.convert('L'),size))>127)
    if not len(xs): raise ValueError('petal mask has no white (blossom) pixels')
    under=src[ys,xs]; luma=under@np.array([.299,.587,.114],np.float32)
    base=np.median(under[luma>=np.median(luma)],axis=0)   # brighter half: the blossoms, not shadowed branches
    rng=np.random.default_rng(11)
    petals=[]
    for _ in range(260):
        i=rng.integers(len(xs)); life=int(rng.choice([200,300,600]))   # divides N -> exact loop
        near=rng.uniform(.5,1.6)                                       # nearer = bigger, faster, drifts farther
        petals.append(dict(x0=int(xs[i]),y0=int(ys[i]),p=rng.uniform(),life=life,near=near,
                           drift=rng.uniform(.25,.55)*w*near*life/N, fall=rng.uniform(.25,.5)*h*near*life/N,
                           flut=rng.uniform(.0074,.02)*h*near, fk=int(rng.integers(1,4)), ph=rng.uniform(0,2*math.pi),
                           spin=int(rng.integers(2,6)), size=rng.uniform(.002,.0033)*h*near,
                           col=tuple(int(c) for c in np.clip(base*rng.uniform(.9,1.1),0,255))))
    return petals

def draw_petals(img, index, petals):
    """Draws each petal drifting, fluttering and tumbling; it fades in at the branch and out as it lands."""
    index%=N
    w,h=img.size
    over=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(over)
    ring=np.linspace(0,2*math.pi,9)[:-1]
    for q in petals:
        pr=(q['p']+index/q['life'])%1
        x=q['x0']+q['drift']*pr+q['flut']*(math.sin(2*math.pi*q['fk']*pr+q['ph'])-math.sin(q['ph']))   # flutter starts at 0: leaves from its branch
        y=q['y0']+q['fall']*pr
        fade=min(1,pr/.08,(1-pr)/.25)
        flip=math.cos(2*math.pi*q['spin']*pr+q['ph'])   # turns edge-on and back
        L,wd=q['size']*1.6,q['size']*(.25+.75*abs(flip))
        ang=math.pi*q['spin']*pr+q['ph']; ca,sa=math.cos(ang),math.sin(ang)
        pts=[(x+L*math.cos(t)*ca-wd*math.sin(t)*sa, y+L*math.cos(t)*sa+wd*math.sin(t)*ca) for t in ring]
        shade=.75+.25*abs(flip)
        d.polygon(pts,fill=tuple(int(c*shade) for c in q['col'])+(int(230*fade),))
    return Image.alpha_composite(img.convert('RGBA'),over).convert('RGB')

def firefly_field(mask, size=(W,H)):
    """Fireflies that wander around white `mask` pixels (grass, bushes)."""
    w,h=size
    ys,xs=np.nonzero(np.asarray(ImageOps.fit(mask.convert('L'),size))>127)
    if not len(xs): raise ValueError('firefly mask has no white pixels')
    rng=np.random.default_rng(13)
    flies=[]
    for _ in range(140):
        i=rng.integers(len(xs)); near=rng.uniform(.6,1.5)
        flies.append(dict(x0=int(xs[i]),y0=int(ys[i]),p=rng.uniform(),life=int(rng.choice([100,150,200,300])),   # divides N
                          on=rng.uniform(.3,.5),near=near,ax=rng.uniform(.006,.018)*h*near,ay=rng.uniform(.004,.012)*h*near,
                          kx=int(rng.integers(1,4)),ky=int(rng.integers(1,4)),phx=rng.uniform(0,2*math.pi),phy=rng.uniform(0,2*math.pi),
                          r=rng.uniform(.0011,.002)*h*near))
    return flies

def draw_fireflies(img, index, flies):
    """Screens each firefly's glow (soft halo + core) onto img; it lights up, fades and stays dark for the rest of its blink."""
    index%=N
    t=2*math.pi*index/N
    layer=Image.new('RGB',img.size); d=ImageDraw.Draw(layer); rings=[]
    for f in flies:
        pr=(f['p']+index/f['life'])%1
        if pr>=f['on']: continue
        glow=math.sin(math.pi*pr/f['on'])**2*min(1,.55+.35*f['near'])
        x=f['x0']+f['ax']*(math.sin(f['kx']*t+f['phx'])-math.sin(f['phx']))
        y=f['y0']+f['ay']*(math.sin(f['ky']*t+f['phy'])-math.sin(f['phy']))
        for k,b in ((6,.12),(3.5,.3),(2,.6),(1,1)):
            rr=f['r']*k; rings.append((glow*b,(x-rr,y-rr,x+rr,y+rr)))
    for g,box in sorted(rings,key=lambda r:r[0]):   # dimmest first: a faint halo never covers a brighter core
        d.ellipse(box,fill=(int(200*g),int(255*g),int(110*g)))
    return ImageChops.screen(img.convert('RGB'),layer)

def cut_clouds(sheet):
    """Cuts each separate cloud out of a flat blue sheet, as premultiplied RGBA arrays in reading order."""
    a=np.asarray(sheet.convert('RGB'),np.float32); h,w=a.shape[:2]
    bg=np.median(np.concatenate([a[:8].reshape(-1,3),a[-8:].reshape(-1,3)]),0)
    if bg[2]-bg[0]<120: raise ValueError('cloud sheet needs a flat, strongly blue backdrop')
    blue=a[...,2]-a[...,0]; full=bg[2]-bg[0]
    body=np.asarray(Image.fromarray(np.uint8((blue<85)*255)).filter(ImageFilter.MinFilter(2*max(1,w//130)+1)))>0   # well inside the clouds
    own=min(60,np.percentile(blue[body],75)+4) if body.any() else 30   # how blue these clouds are themselves: white ones a little, sunset ones not
    mix=np.clip((blue-own)/(full-own),0,1)                             # share of backdrop in each pixel, taken out below so no blue fringe is left
    cover=1-mix; grey=np.clip((full-blue)/(full-85),0,1)
    soft=np.asarray(Image.fromarray(np.uint8(grey*255)).filter(ImageFilter.GaussianBlur(w/84)),np.float32)/255
    al=np.maximum(np.clip((cover-.07)/.9,0,1),grey*np.clip((soft-.55)/.4,0,1))[...,None]   # solid inside, feathery only at the rim
    pure=np.clip((a-mix[...,None]*bg)/np.maximum(cover,.05)[...,None],0,255)
    rgba=np.dstack([pure*al,al*255]).round().astype(np.uint8)
    # Label on a small, widened mask so loose wisps stay with their cloud.
    q=4; small=Image.fromarray(np.uint8((rgba[...,3]>12)*255)).resize((w//q,h//q),Image.Resampling.BOX).point(lambda v:255*(v>60)).filter(ImageFilter.MaxFilter(5))
    sprites=[]
    while True:
        ys,xs=np.nonzero(np.asarray(small)==255)
        if not len(ys): break
        ImageDraw.floodfill(small,(int(xs[0]),int(ys[0])),128)
        one=np.asarray(small)==128; small=small.point(lambda v:0 if v==128 else v)
        if one.sum()<.002*one.size: continue
        cut=rgba*np.asarray(Image.fromarray(one).resize((w,h),Image.Resampling.NEAREST))[...,None]
        ys,xs=np.nonzero(cut[...,3]>4)
        sprites.append(cut[ys.min():ys.max()+1,xs.min():xs.max()+1])
    if not sprites: raise ValueError('cloud sheet has no clouds')
    return sprites

def sky_matte(source, mask, size=(W,H)):
    """0..1 weight of open sky: white in the rough `mask` and coloured like the sky around it, so leaves and poles stay in front."""
    w,h=size; q=max(1,h//270)
    rough=ImageOps.fit(mask.convert('L'),size)
    if not np.asarray(rough).max()>127: raise ValueError('cloud mask has no white pixels')
    a=np.asarray(ImageOps.fit(source.convert('RGB'),size),np.float32)
    rough=np.asarray(rough.filter(ImageFilter.GaussianBlur(h/1080)),np.float32)/255
    def blur(x):   # wide but low, as sky colour changes mostly with height; by hand because Pillow cannot blur float images
        x=np.asarray(Image.fromarray(np.float32(x)).resize((w//q,h//q),Image.Resampling.BOX))
        for r in (4,48):   # down, then across
            c=np.cumsum(np.pad(x,((r+1,r),(0,0))),0,dtype=np.float64); x=((c[2*r+1:]-c[:-2*r-1])/(2*r+1)).T
        return np.asarray(Image.fromarray(np.float32(x)).resize(size,Image.Resampling.BILINEAR))
    matte=rough
    for _ in range(3):   # each pass estimates the local sky colour from what still counts as sky
        n=blur(matte)+1e-4
        far=np.max([np.abs(a[...,c]-blur(a[...,c]*matte)/n) for c in range(3)],0)
        matte=rough*(1-np.clip((far-18)/30,0,1))
    return matte

def cloud_layers(source, mask, far, near, horizon, size=(W,H)):
    """Two endless strips of clouds: distant and middle ones low over the horizon, nearer ones higher up and twice as fast."""
    w,h=size; matte=sky_matte(source,mask,size); hy=int(horizon*h)
    rows=int(np.nonzero(matte.max(1)>.02)[0].max())+1
    a=np.asarray(ImageOps.fit(source.convert('RGB'),size),np.float32)
    low=matte[max(0,hy-h//8):hy]>.9; haze=a[max(0,hy-h//8):hy][low].mean(0) if low.any() else np.array([255,255,255],np.float32)
    strips={}
    # base = where a cloud's flat bottom sits, as a fraction of the sky's height; scale 1 = as wide as it is on its sheet.
    for sheet,v,gap,bases,scale,tint in ((far,1,.0,(.93,.84,.97,.78),.65,.22),(near,1,.04,(.72,.6,.8,.66),.62,.12),(near,2,-.05,(.46,.3,.6,.38,.52,.27,.56),1.2,0)):
        T=v*CLOUD_N; c=strips.setdefault(v,np.zeros((rows,T,4),np.float32)); sprites=cut_clouds(sheet); placed=[]; used=0
        while True:   # line clouds up with a gap (or, below 0, an overlap) after each until the strip is full
            k=len(placed); s=sprites[k%len(sprites)]
            if k//len(sprites)%2: s=s[:,::-1]                          # a repeat is mirrored
            base=bases[k%len(bases)]*hy; z=scale*w/sheet.width*(.9+.2*(k*.618%1)); z=min(z,.95*base/s.shape[0])   # never cut off at the top
            tw,th=max(1,round(s.shape[1]*z)),max(1,round(s.shape[0]*z))
            used+=tw+gap*w
            if placed and used>T: break
            placed.append((s,base,tw,th))
        uneven=np.array([1+.6*math.sin(k*2.4) for k in range(len(placed))]); gaps=(T-sum(p[2] for p in placed))*uneven/uneven.sum(); left=0
        for (s,base,tw,th),space in zip(placed,gaps):
            i=np.dstack([np.asarray(Image.fromarray(np.ascontiguousarray(s[...,b])).resize((tw,th),Image.Resampling.BICUBIC),np.float32) for b in range(4)])
            i[...,:3]=np.minimum(i[...,:3],i[...,3:]); i[...,:3]=i[...,:3]*(1-tint)+i[...,3:]/255*haze*tint
            y=round(base)-th; i=i[:max(0,rows-y)]
            xs=(np.arange(tw)+round(left))%T; left+=tw+space; d=c[y:y+len(i)]
            d[:,xs]=i+d[:,xs]*(1-i[...,3:]/255)
    return [(v,c.round().astype(np.uint8)) for v,c in strips.items()],np.uint16(matte[:rows,:,None]*256)

def draw_clouds(img, index, layers):
    """Slides both strips a whole number of pixels to the right and lays them over the sky."""
    strips,m=layers; out=np.array(img.convert('RGB')); w=out.shape[1]; rows=len(m); o=out[:rows].astype(np.uint16)
    for v,strip in strips:
        T=strip.shape[1]; x=-v*index%T
        c=strip[:,x:x+w] if x+w<=T else np.concatenate([strip[:,x:],strip[:,:x+w-T]],1)
        c=(c*m+128)>>8
        o=(o*(255-c[...,3:])+127)//255+c[...,:3]
    out[:rows]=np.minimum(o,255)
    return Image.fromarray(out)

def renderer(source, effects, horizon, water_mask=None, rain_mask=None, petal_mask=None, firefly_mask=None, cloud_mask=None, cloud_far=None, cloud_near=None):
    base,neon,fogmask,modes,drops,flakes,stars,meteor,water=prepare(source, horizon, water_mask)
    # Feathered like the water mask so rain fades out at window frames instead of cutting off.
    rainmask=ImageOps.fit(Image.open(rain_mask).convert('L'),(W,H),method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(4)) if rain_mask else None
    petals=petal_field(Image.open(source),Image.open(petal_mask),(W,H)) if 'petals' in effects else None
    flies=firefly_field(Image.open(firefly_mask),(W,H)) if 'fireflies' in effects else None
    sky=cloud_layers(Image.open(source),Image.open(cloud_mask),Image.open(cloud_far),Image.open(cloud_near),horizon) if 'clouds' in effects else None
    def frame(index):
        step=index; index=index%N
        theta=2*math.pi*index/N
        clouds=np.zeros((FH,FW),np.float32)
        for phase,freq,amp in modes:
            clouds += np.sin(phase-freq*theta)*amp
        clouds=np.clip(.45+clouds*.17,0,1)*fogmask
        # Dark blue/cyan haze: low contrast, with no global exposure pumping.
        fog=np.uint8(np.clip(clouds[:,:,None]*np.array([17,29,37],np.float32),0,255))
        fogimg=Image.fromarray(fog).resize((W,H),Image.Resampling.BILINEAR)
        amount=.036+.018*math.sin(theta*2+.7)+.008*math.sin(theta*7)
        lit=neon.point(lambda v: round(v*amount))
        out=draw_clouds(base,step,sky) if sky else ImageChops.add(base,lit)
        if 'water' in effects:
            out=Image.fromarray(apply_water(np.asarray(out),theta,water))
        if not sky: out=ImageChops.screen(out,fogimg)   # daylight: city haze and neon would only dirty the clouds
        overlay=Image.new('RGB',(W,H))
        draw=ImageDraw.Draw(overlay)
        if 'stars' in effects:
            for x,y,r,b,k,ph in stars:
                v=int(b*(.75+.25*math.sin(k*theta+ph)))
                draw.ellipse((x-r,y-r,x+r,y+r),fill=(v,v,min(255,int(v*1.1))))
            t=(index-int(N*.3))/18  # one meteor per loop, finished long before wrap-around
            if meteor and 0<=t<=1:
                mx,my=meteor; hx,hy=mx-600*t,my+260*t
                for s in range(12):
                    f=s/12; v=int(230*(1-f)*math.sin(math.pi*t))
                    draw.line((hx+50*f,hy-22*f,hx+50*(f+1/12),hy-22*(f+1/12)),fill=(v,v,v),width=3)
        if 'rain' in effects:
            margin=90
            rain=Image.new('RGB',(W,H)); rdraw=ImageDraw.Draw(rain)
            for x0,p,life,length,width,b in drops:
                progress=(p+index/life)%1
                y=progress*(H+2*margin)-margin
                x=x0-.11*y
                edge=min(1,max(0,(y+margin)/70),max(0,(H+margin-y)/70))
                brightness=int(b*edge)
                rdraw.line((x,y,x-3*length/20,y+length),fill=(int(brightness*.67),int(brightness*.85),brightness),width=width)
            overlay=ImageChops.lighter(overlay,mask_layer(rain,rainmask))
        if 'snow' in effects:
            margin=20
            for x0,p,life,r,b,sway,ph in flakes:
                progress=(p+index/life)%1
                y=progress*(H+2*margin)-margin
                x=x0+sway*math.sin(4*math.pi*progress+ph)
                v=int(b)
                draw.ellipse((x-r,y-r,x+r,y+r),fill=(v,v,v))
        out=ImageChops.screen(out,overlay)
        if petals: out=draw_petals(out,index,petals)
        return draw_fireflies(out,index,flies) if flies else out
    return frame

def render_args(args):
    """The options of a parsed command, minus the paths and --preview, to repeat it as the full render."""
    return [x for k,v in args.items() if v is not None and k not in ('source','output','preview') for x in ('--'+k.replace('_','-'),str(v))]

def start_worker(*args):
    global worker_frame
    worker_frame=renderer(*args)

def worker_bytes(index): return worker_frame(index).tobytes()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('source');ap.add_argument('output'); ap.add_argument('--preview',action='store_true')
    ap.add_argument('--effects',default='rain',help='comma list of: '+','.join(sorted(EFFECTS)))
    ap.add_argument('--horizon',type=float,default=.6,help='fraction of image height where sky meets ground/water (0..1)')
    ap.add_argument('--rain-mask',help='PNG same framing as source; white = where rain may show (outdoors, window glass), black = indoors')
    ap.add_argument('--water-mask',help='PNG same framing as source; white = water surface that may ripple, black = everything else')
    ap.add_argument('--petal-mask',help='PNG same framing as source; white = blossom canopy where petals start')
    ap.add_argument('--firefly-mask',help='PNG same framing as source; white = grass/bushes where fireflies fly')
    ap.add_argument('--cloud-mask',help='PNG same framing as source; white = sky (rough is fine around leaves), black = everything else')
    ap.add_argument('--cloud-far',help='distant clouds painted on a flat blue sheet')
    ap.add_argument('--cloud-near',help='nearer clouds painted on a flat blue sheet')
    args=ap.parse_args()
    effects=set(filter(None,args.effects.split(',')))
    if not effects<=EFFECTS: ap.error(f'unknown effects: {sorted(effects-EFFECTS)}')
    if not .05<=args.horizon<=.95: ap.error('--horizon must be between 0.05 and 0.95')
    if args.water_mask and 'water' not in effects: ap.error('--water-mask needs the water effect')
    if args.water_mask and not Path(args.water_mask).is_file(): ap.error(f'no such file: {args.water_mask}')
    if args.rain_mask and 'rain' not in effects: ap.error('--rain-mask needs the rain effect')
    if args.rain_mask and not Path(args.rain_mask).is_file(): ap.error(f'no such file: {args.rain_mask}')
    if 'petals' in effects and not args.petal_mask: ap.error('petals needs --petal-mask')
    if args.petal_mask and 'petals' not in effects: ap.error('--petal-mask needs the petals effect')
    if args.petal_mask and not Path(args.petal_mask).is_file(): ap.error(f'no such file: {args.petal_mask}')
    if 'fireflies' in effects and not args.firefly_mask: ap.error('fireflies needs --firefly-mask')
    if args.firefly_mask and 'fireflies' not in effects: ap.error('--firefly-mask needs the fireflies effect')
    if args.firefly_mask and not Path(args.firefly_mask).is_file(): ap.error(f'no such file: {args.firefly_mask}')
    clouds=[args.cloud_mask,args.cloud_far,args.cloud_near]
    if 'clouds' in effects and not all(clouds): ap.error('clouds needs --cloud-mask, --cloud-far and --cloud-near')
    if any(clouds) and 'clouds' not in effects: ap.error('--cloud-mask, --cloud-far and --cloud-near need the clouds effect')
    for p in filter(None,clouds):
        if not Path(p).is_file(): ap.error(f'no such file: {p}')
    setup=(args.source,effects,args.horizon,args.water_mask,args.rain_mask,args.petal_mask,args.firefly_mask,*clouds)
    length=CLOUD_N if 'clouds' in effects else N
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    if args.preview:
        frame=renderer(*setup)
        Path('work').mkdir(exist_ok=True)
        shots=[]
        for i in range(0,length,length//4):
            im=frame(i); im.save(f'work/preview-{i:03}.jpg',quality=90);shots.append(im.resize((960,540)))
        sheet=Image.new('RGB',(1920,1080))
        for k,im in enumerate(shots):sheet.paste(im,((k%2)*960,(k//2)*540))
        sheet.save('work/contact-sheet.jpg',quality=92)
        if args.water_mask:  # red = area allowed to ripple, for checking the mask against the image
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=ImageOps.fit(Image.open(args.water_mask).convert('L'),(1920,1080))
            Image.composite(Image.blend(src,Image.new('RGB',src.size,(255,0,0)),.5),src,m).save('work/water-mask-overlay.jpg',quality=90)
        if args.rain_mask:  # blue = area where rain may show
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=ImageOps.fit(Image.open(args.rain_mask).convert('L'),(1920,1080))
            Image.composite(Image.blend(src,Image.new('RGB',src.size,(0,90,255)),.5),src,m).save('work/rain-mask-overlay.jpg',quality=90)
        if args.petal_mask:  # pink = blossom canopy where petals start
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=ImageOps.fit(Image.open(args.petal_mask).convert('L'),(1920,1080))
            Image.composite(Image.blend(src,Image.new('RGB',src.size,(255,80,170)),.5),src,m).save('work/petal-mask-overlay.jpg',quality=90)
        if args.firefly_mask:  # lime = grass/bushes where fireflies fly
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=ImageOps.fit(Image.open(args.firefly_mask).convert('L'),(1920,1080))
            Image.composite(Image.blend(src,Image.new('RGB',src.size,(180,255,0)),.5),src,m).save('work/firefly-mask-overlay.jpg',quality=90)
        if args.cloud_mask:  # cyan = where clouds show, after leaves and poles are taken out
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=Image.fromarray(np.uint8(sky_matte(src,Image.open(args.cloud_mask),src.size)*255))
            Image.composite(Image.blend(src,Image.new('RGB',src.size,(0,230,255)),.5),src,m).save('work/cloud-mask-overlay.jpg',quality=90)
        a=np.asarray(frame(0),dtype=np.int16);b=np.asarray(frame(length),dtype=np.int16)
        assert np.array_equal(a,b),'Loop period mismatch'
        metrics={}
        for i,j in [(length-1,0),(0,1),*((i-1,i) for i in range(length//4,length,length//4))]:
            delta=np.abs(np.asarray(frame(i),dtype=np.int16)-np.asarray(frame(j),dtype=np.int16))
            metrics[f'{i}-{j}']={'mean_absolute_difference':float(delta.mean()),'p99':float(np.percentile(delta,99))}
        Path('work/loop-validation.json').write_text(json.dumps({'period_exact':True,'effects':sorted(effects),'horizon':args.horizon,'water_mask':args.water_mask,'rain_mask':args.rain_mask,'petal_mask':args.petal_mask,'firefly_mask':args.firefly_mask,'cloud_mask':args.cloud_mask,'frames':length,'render_args':render_args(vars(args)),'transitions':metrics},indent=2))
        print(json.dumps(metrics),flush=True); return
    cmd=['ffmpeg','-hide_banner','-loglevel','warning','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-r',str(FPS),'-frames:v',str(length),'-movflags','+faststart','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',str(out)]
    process=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    start=time.monotonic()
    try:
        def write(i,data):
            process.stdin.write(data)
            if i%30==0:print(f'{i}/{length} frames; {time.monotonic()-start:.1f}s',flush=True)
        if length==N:
            frame=renderer(*setup)
            for i in range(N): write(i,frame(i).tobytes())
        else:   # nine times the frames: share them out, a batch at a time so finished frames never pile up in memory
            jobs=max(1,min(6,(os.cpu_count() or 2)-2))
            # An executor, not Pool: it raises when a worker dies, where Pool would wait forever.
            with ProcessPoolExecutor(jobs,multiprocessing.get_context('spawn'),start_worker,setup) as pool:
                for first in range(0,length,jobs*4):
                    batch=range(first,min(length,first+jobs*4))
                    for i,data in zip(batch,pool.map(worker_bytes,batch)): write(i,data)
        process.stdin.close()
        if process.wait():raise RuntimeError('Encoding failed')
    except BaseException:
        process.kill();raise
    print(f'Done: {out}; {out.stat().st_size} bytes; {time.monotonic()-start:.1f}s',flush=True)
if __name__=='__main__':main()
