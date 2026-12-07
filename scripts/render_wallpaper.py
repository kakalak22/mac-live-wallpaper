"""Deterministic 20-second loop over a still image; source geometry remains fixed.

Effects (--effects, comma list): rain, snow, water, stars. Fog and neon shimmer are always on.
Every moving part repeats with a period that divides N, so frame N == frame 0 (checked by --preview).
"""
import argparse, json, math, subprocess, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageChops, ImageFilter

W, H, FPS, N = 3840, 2160, 30, 600
FW, FH = 960, 540
EFFECTS = {'rain', 'snow', 'water', 'stars'}

def prepare(source, horizon):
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
    # Water: per-pixel source coordinates below the horizon, ripples stronger and longer toward the viewer.
    yh=int(horizon*H); rows=H-yh
    wy,wx=np.mgrid[0:rows,0:W].astype(np.float32)
    depth=(wy+1)/rows
    water=(yh, 1+7*depth**1.5, 2*np.pi*wy/(12+45*depth)+.8*np.sin(2*np.pi*wx/900), wy, wx)
    return base,neon,fogmask,modes,drops,flakes,stars,meteor,water

def renderer(source, effects, horizon):
    base,neon,fogmask,modes,drops,flakes,stars,meteor,water=prepare(source, horizon)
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
            yh,amp,phase,wy,wx=water
            a=np.asarray(out)
            sx=np.clip(wx+amp*np.sin(phase-6*theta),0,W-1).astype(np.int32)
            sy=np.clip(wy+.25*amp*np.sin(phase*.7+4*theta),0,H-yh-1).astype(np.int32)+yh
            a=a.copy(); a[yh:]=a[sy,sx]
            out=Image.fromarray(a)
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
    args=ap.parse_args()
    effects=set(filter(None,args.effects.split(',')))
    if not effects<=EFFECTS: ap.error(f'unknown effects: {sorted(effects-EFFECTS)}')
    if not .05<=args.horizon<=.95: ap.error('--horizon must be between 0.05 and 0.95')
    frame=renderer(args.source,effects,args.horizon)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    if args.preview:
        Path('work').mkdir(exist_ok=True)
        shots=[]
        for i in (0,150,300,450):
            im=frame(i); im.save(f'work/preview-{i:03}.jpg',quality=90);shots.append(im.resize((960,540)))
        sheet=Image.new('RGB',(1920,1080))
        for k,im in enumerate(shots):sheet.paste(im,((k%2)*960,(k//2)*540))
        sheet.save('work/contact-sheet.jpg',quality=92)
        a=np.asarray(frame(0),dtype=np.int16);b=np.asarray(frame(600),dtype=np.int16)
        assert np.array_equal(a,b),'Loop period mismatch'
        metrics={}
        for i,j in [(599,0),(0,1),(149,150),(299,300),(449,450)]:
            delta=np.abs(np.asarray(frame(i),dtype=np.int16)-np.asarray(frame(j),dtype=np.int16))
            metrics[f'{i}-{j}']={'mean_absolute_difference':float(delta.mean()),'p99':float(np.percentile(delta,99))}
        Path('work/loop-validation.json').write_text(json.dumps({'period_exact':True,'effects':sorted(effects),'horizon':args.horizon,'transitions':metrics},indent=2))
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
