"""Deterministic 20-second atmospheric loop; source geometry remains fixed."""
import argparse, json, math, subprocess, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageChops, ImageFilter

W, H, FPS, N = 3840, 2160, 30, 600
FW, FH = 960, 540

def prepare(source):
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
    return base,neon,fogmask,modes,drops

def renderer(source):
    base,neon,fogmask,modes,drops=prepare(source)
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
        out=ImageChops.screen(ImageChops.add(base,lit),fogimg)
        rain=Image.new('RGB',(W,H))
        draw=ImageDraw.Draw(rain)
        margin=90
        for x0,p,life,length,width,b in drops:
            progress=(p+index/life)%1
            y=progress*(H+2*margin)-margin
            x=x0-.11*y
            edge=min(1,max(0,(y+margin)/70),max(0,(H+margin-y)/70))
            brightness=int(b*edge)
            draw.line((x,y,x-3*length/20,y+length),fill=(int(brightness*.67),int(brightness*.85),brightness),width=width)
        return ImageChops.screen(out,rain)
    return frame

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('source');ap.add_argument('output'); ap.add_argument('--preview',action='store_true');args=ap.parse_args()
    frame=renderer(args.source)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    if args.preview:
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
        Path('work/loop-validation.json').write_text(json.dumps({'period_exact':True,'transitions':metrics},indent=2))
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
