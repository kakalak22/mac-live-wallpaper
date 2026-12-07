"""Deterministic 20-second loop over a still image; source geometry remains fixed.

Effects (--effects, comma list): rain, snow, water, stars, surf. Fog and neon shimmer are always on.
Water ripples everything below --horizon unless --water-mask (white = water) limits it to the real water surface.
Surf runs waves and foam up the beach along the shoreline found at the water mask's lower edge (needs --water-mask).
Every moving part repeats with a period that divides N, so frame N == frame 0 (checked by --preview).
"""
import argparse, json, math, subprocess, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageChops, ImageFilter

W, H, FPS, N = 3840, 2160, 30, 600
FW, FH = 960, 540
EFFECTS = {'rain', 'snow', 'water', 'stars', 'surf'}
SURF_WAVES = 4  # per loop: one every 5 s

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

def shoreline(mask, size):
    """Beach waterline per column from the water mask's lower edge: (shore y, valid columns).
    A RANSAC quadratic keeps the curve most columns agree on, so columns where water ends on a pier or rock drop out."""
    w,h=size
    m=np.asarray(mask.convert('L').resize(size,Image.Resampling.BILINEAR))>127
    last=h-1-np.argmax(m[::-1],axis=0)                     # last water row per column
    have=np.nonzero(m.any(axis=0)&(last<h-max(8,.01*h)))[0]  # water that ends on land, not at the image edge
    if len(have)<3: raise ValueError('no shoreline found in water mask: no water ends on land above the bottom edge')
    ys=last[have].astype(np.float64); rng=np.random.default_rng(3); tol=.008*h; best=None
    for _ in range(400):
        pick=rng.choice(len(have),3,replace=False)
        inl=np.abs(np.polyval(np.polyfit(have[pick],ys[pick],2),have)-ys)<tol
        if best is None or inl.sum()>best.sum(): best=inl
    shore=np.polyval(np.polyfit(have[best],ys[best],2),np.arange(w))
    ok=np.zeros(w); ok[have]=np.abs(ys-shore[have])<tol
    win=max(3,w//47)
    valid=np.convolve(ok,np.ones(win)/win,mode='same')>.6   # contiguous beach stretches only
    valid&=np.convolve(ok,np.ones(5)/5,mode='same')>.5      # ...but a narrow pier still drops out
    if valid.sum()<.1*w:
        raise ValueError(f'no shoreline found in water mask: only {int(valid.sum())} of {w} columns form a beach line')
    return shore,valid

def surf_field(mask, horizon, size=(W,H)):
    """Precomputed band around the shoreline; sizes are fractions of the image height."""
    w,h=size
    shore,valid=shoreline(mask,size)
    top=int(max(horizon*h,shore[valid].min()-.09*h)); bot=int(min(h,shore[valid].max()+.07*h))
    rng=np.random.default_rng(7)
    def noise(rows,blur):
        n=np.asarray(Image.fromarray(np.uint8(rng.uniform(0,255,(rows,w)))).filter(ImageFilter.GaussianBlur(blur)),np.float32)
        return (n-n.min())/(n.max()-n.min()+1e-6)
    d=np.arange(top,bot,dtype=np.float32)[:,None]-shore[None,:].astype(np.float32)   # >0 onto the sand
    scale=(shore/h).astype(np.float32)[None,:]                                         # bigger nearer the viewer
    reach=.035*h*scale*(.6+.4*noise(1,w/32)[0])[None,:]
    tex=np.stack([noise(bot-top,1.6*h/1080)*.6+noise(bot-top,5*h/1080)*.4 for _ in range(SURF_WAVES)])
    offset=(.12*np.arange(w,dtype=np.float32)/w)[None,:]                              # lands later along the beach
    return top,bot,h,d,scale,reach,tex,offset,valid.astype(np.float32)[None,:]

def apply_surf(a, index, field):
    top,bot,h,d,scale,reach,tex,offset,validf=field
    index%=N
    cyc=index*SURF_WAVES/N+offset
    t=cyc%1.0                                               # phase within the current wave
    k=np.floor(cyc).astype(np.int64)%SURF_WAVES             # which wave (own foam pattern)
    region=a[top:bot].astype(np.float32)
    # Run-up: fast surge (0..0.3), slow backwash (0.3..1).
    up=np.where(t<.3,np.sin(t/.3*math.pi/2),np.cos((t-.3)/.7*math.pi/2)**2)
    front=reach*up-.004*h
    # Wet sand: darkest where the wave just left, drying out over the cycle.
    wet=np.clip((reach*np.where(t<.3,up,1.)-d)/(.01*h),0,1)*(d>front)*(d>0)*(1-t)**1.5
    region*=(1-.28*wet*validf)[:,:,None]
    sheet=(np.clip((front-d)/(.006*h),0,1)*(d>-.004*h)*validf)[:,:,None]
    region=region*(1-.25*sheet)+np.array([90,120,150],np.float32)*.25*sheet
    ft=tex[k,np.arange(bot-top)[:,None],np.arange(d.shape[1])[None,:]]
    edge=np.exp(-((d-front)/(.006*h*(.5+scale)))**2)
    trail=np.clip((front-d)/(.02*h),0,1)*np.exp(-np.clip(front-d,0,None)/(.025*h))
    life=np.where(t<.3,1.,1-(t-.3)/.7*.8)
    foam=np.clip((ft-.45)*4,0,1)*np.clip(edge*1.2+trail*.7,0,1)*life*validf
    # Breaking line offshore: travels in toward the shore just before the surge (reaches it at t == 0).
    lt=(t+.25)%1
    line=np.exp(-((d+.07*h*scale*(1-lt/.25))/(.004*h))**2)*(lt<.25)*np.clip((ft-.35)*3,0,1)*validf
    foam=np.clip(foam+.8*line,0,1)[:,:,None]
    region=region*(1-.85*foam)+235*.85*foam
    out=a.copy(); out[top:bot]=np.rint(np.clip(region,0,255)).astype(np.uint8)
    return out

def renderer(source, effects, horizon, water_mask=None):
    base,neon,fogmask,modes,drops,flakes,stars,meteor,water=prepare(source, horizon, water_mask)
    surf=surf_field(ImageOps.fit(Image.open(water_mask).convert('L'),(W,H),method=Image.Resampling.LANCZOS),horizon) if 'surf' in effects else None
    def frame(index):
        index=index%N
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
        out=ImageChops.add(base,lit)
        if 'water' in effects:
            out=Image.fromarray(apply_water(np.asarray(out),theta,water))
        if surf is not None:
            out=Image.fromarray(apply_surf(np.asarray(out),index,surf))
        out=ImageChops.screen(out,fogimg)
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
            for x0,p,life,length,width,b in drops:
                progress=(p+index/life)%1
                y=progress*(H+2*margin)-margin
                x=x0-.11*y
                edge=min(1,max(0,(y+margin)/70),max(0,(H+margin-y)/70))
                brightness=int(b*edge)
                draw.line((x,y,x-3*length/20,y+length),fill=(int(brightness*.67),int(brightness*.85),brightness),width=width)
        if 'snow' in effects:
            margin=20
            for x0,p,life,r,b,sway,ph in flakes:
                progress=(p+index/life)%1
                y=progress*(H+2*margin)-margin
                x=x0+sway*math.sin(4*math.pi*progress+ph)
                v=int(b)
                draw.ellipse((x-r,y-r,x+r,y+r),fill=(v,v,v))
        return ImageChops.screen(out,overlay)
    return frame

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('source');ap.add_argument('output'); ap.add_argument('--preview',action='store_true')
    ap.add_argument('--effects',default='rain',help='comma list of: '+','.join(sorted(EFFECTS)))
    ap.add_argument('--horizon',type=float,default=.6,help='fraction of image height where sky meets ground/water (0..1)')
    ap.add_argument('--water-mask',help='PNG same framing as source; white = water surface that may ripple, black = everything else')
    args=ap.parse_args()
    effects=set(filter(None,args.effects.split(',')))
    if not effects<=EFFECTS: ap.error(f'unknown effects: {sorted(effects-EFFECTS)}')
    if not .05<=args.horizon<=.95: ap.error('--horizon must be between 0.05 and 0.95')
    if args.water_mask and not effects&{'water','surf'}: ap.error('--water-mask needs the water or surf effect')
    if 'surf' in effects and not args.water_mask: ap.error('surf needs --water-mask')
    if args.water_mask and not Path(args.water_mask).is_file(): ap.error(f'no such file: {args.water_mask}')
    frame=renderer(args.source,effects,args.horizon,args.water_mask)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    if args.preview:
        Path('work').mkdir(exist_ok=True)
        shots=[]
        for i in (0,150,300,450):
            im=frame(i); im.save(f'work/preview-{i:03}.jpg',quality=90);shots.append(im.resize((960,540)))
        sheet=Image.new('RGB',(1920,1080))
        for k,im in enumerate(shots):sheet.paste(im,((k%2)*960,(k//2)*540))
        sheet.save('work/contact-sheet.jpg',quality=92)
        validation_extra={}
        if args.water_mask:  # red = area allowed to ripple, for checking the mask against the image
            src=ImageOps.fit(Image.open(args.source).convert('RGB'),(1920,1080))
            m=ImageOps.fit(Image.open(args.water_mask).convert('L'),(1920,1080))
            overlay=Image.composite(Image.blend(src,Image.new('RGB',src.size,(255,0,0)),.5),src,m)
            if 'surf' in effects:  # yellow = detected shoreline; it must sit on the water/sand edge
                shore,valid=shoreline(m,(1920,1080)); draw=ImageDraw.Draw(overlay)
                for x in np.nonzero(valid)[0]: draw.line((x,shore[x]-1,x,shore[x]+1),fill=(255,220,0))
                validation_extra['surf_shoreline_columns']=int(valid.sum())
            overlay.save('work/water-mask-overlay.jpg',quality=90)
        a=np.asarray(frame(0),dtype=np.int16);b=np.asarray(frame(600),dtype=np.int16)
        assert np.array_equal(a,b),'Loop period mismatch'
        metrics={}
        for i,j in [(599,0),(0,1),(149,150),(299,300),(449,450)]:
            delta=np.abs(np.asarray(frame(i),dtype=np.int16)-np.asarray(frame(j),dtype=np.int16))
            metrics[f'{i}-{j}']={'mean_absolute_difference':float(delta.mean()),'p99':float(np.percentile(delta,99))}
        Path('work/loop-validation.json').write_text(json.dumps({'period_exact':True,'effects':sorted(effects),'horizon':args.horizon,'water_mask':args.water_mask,**validation_extra,'transitions':metrics},indent=2))
        print(json.dumps(metrics),flush=True); return
    cmd=['ffmpeg','-hide_banner','-loglevel','warning','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-r',str(FPS),'-frames:v',str(N),'-movflags','+faststart','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',str(out)]
    process=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    start=time.monotonic()
    try:
        for i in range(N):
            process.stdin.write(frame(i).tobytes())
            if i%30==0:print(f'{i}/{N} frames; {time.monotonic()-start:.1f}s',flush=True)
        process.stdin.close()
        if process.wait():raise RuntimeError('Encoding failed')
    except BaseException:
        process.kill();raise
    print(f'Done: {out}; {out.stat().st_size} bytes; {time.monotonic()-start:.1f}s',flush=True)
if __name__=='__main__':main()
