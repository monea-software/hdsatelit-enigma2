# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic engineering signals with one muxed media clock, generated offline."""
import argparse
import array
import concurrent.futures
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
import model

KINDS = ('lipsync-pcm', 'lipsync-bitstream', 'motion', 'pluge', 'clipping', 'smpte', 'hdr') + tuple(
    'rgb-'+key for key,title,help in model.PATTERNS if key!='pixels')


def pq(nits):
    p = (max(0, nits)/10000)**(2610/16384)
    return ((3424/4096+(2413/128)*p)/(1+(2392/128)*p))**(2523/32)


def beep(path, seconds):
    samples = array.array('h')
    for n in range(48000*seconds):
        value = round(10000*math.sin(2*math.pi*1000*n/48000)) if n%48000 < 480 else 0
        samples.extend((value, value))
    if sys.byteorder != 'little':samples.byteswap()
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(2);stream.setsampwidth(2);stream.setframerate(48000);stream.writeframes(samples.tobytes())


def frames(kind, width, height, fps, seconds):
    size = width*height
    if kind == 'hdr':
        values = [round(64+876*pq(n)) for n in (50,100,200,400,600,1000,2000,4000)]
        row = array.array('H', [values[min(7, x*8//width)] for x in range(width)])
        chroma = array.array('H', [512])*(size//2)
        if sys.byteorder != 'little':row.byteswap();chroma.byteswap()
        frame = row.tobytes()*height+chroma.tobytes()
        for n in range(fps*seconds):yield frame
        return
    data = bytearray([16])*size+bytearray([128])*(size//2)
    if kind in ('pluge', 'clipping'):
        for y in range(height):
            values = (8,12,16,20,24) if kind == 'pluge' or y >= height//2 else (227,231,235,239,243)
            data[y*width:(y+1)*width] = bytes(values[min(4,x*5//width)] for x in range(width))
    old = None
    for n in range(fps*seconds):
        if kind.startswith('lipsync'):
            white = n%fps == 0
            if white != old:
                data[:size] = bytes([235 if white else 16])*size
                old = white
        elif kind == 'motion':
            bar = max(2,width//40);left = (n*width//(fps*2))%width
            if old is not None:
                for y in range(height//5,4*height//5):
                    begin=y*width+old;data[begin:begin+min(bar,width-old)]=bytes([16])*min(bar,width-old)
            for y in range(height//5,4*height//5):
                begin=y*width+left;data[begin:begin+min(bar,width-left)]=bytes([235])*min(bar,width-left)
            old=left
        yield data


def generate(folder, kind, width, height, fps, seconds=4, ffmpeg='ffmpeg'):
    assert kind in KINDS and width%2 == height%2 == 0
    assert (width,height) in ((720,480),(720,576),(1280,720),(1920,1080),(3840,2160))
    assert fps in (24,25,30,50,60) and 1 <= seconds <= 30
    folder.mkdir(parents=True,exist_ok=True)
    extension = '.mkv' if kind == 'lipsync-pcm' else '.mp4'
    path = folder/('%s_%dx%d_%d%s' % (kind,width,height,fps,extension))
    with tempfile.TemporaryDirectory(prefix='hds-signal-') as temporary:
        root=Path(temporary);audio=root/'beep.wav';log=root/'encode.log'
        command=[ffmpeg,'-hide_banner','-loglevel','error','-y','-threads','2']
        image=kind.startswith('rgb-')
        raw=kind!='smpte' and not image
        if image:
            png=root/'pattern.png';png.write_bytes(model.png(kind[4:],width,height))
            command+=['-loop','1','-framerate',str(fps),'-i',str(png),
                      '-vf','scale=in_range=pc:out_range=tv:out_color_matrix=bt709']
        elif kind == 'smpte':
            command+=['-f','lavfi','-i','smptebars=size=%dx%d:rate=%d:duration=%d' % (width,height,fps,seconds)]
        else:
            command+=['-f','rawvideo','-pixel_format','yuv420p10le' if kind=='hdr' else 'yuv420p',
                      '-video_size','%dx%d'%(width,height),'-framerate',str(fps),'-i','pipe:0']
        if kind.startswith('lipsync'):
            beep(audio,seconds);command+=['-i',str(audio)]
        command+=['-t',str(seconds),'-threads','2']
        if kind=='hdr':
            command+=['-c:v','libx265','-preset','ultrafast','-x265-params',
                'pools=1:frame-threads=1:qp=1:repeat-headers=1:hdr10=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:master-display=G(8500,39850)B(6550,2300)R(35400,14600)WP(15635,16450)L(40000000,50):max-cll=4000,400',
                '-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc','-tag:v','hvc1']
        elif width>=3840:
            command+=['-c:v','libx265','-preset','ultrafast','-x265-params','pools=1:frame-threads=1:qp=1',
                      '-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-tag:v','hvc1']
        else:
            # QP 1 stays within normal High profile, unlike x264 lossless High 4:4:4 Predictive.
            command+=['-c:v','libx264','-preset','ultrafast','-qp','1','-pix_fmt','yuv420p',
                      '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709']
        command+=['-color_range','tv']
        if kind=='lipsync-pcm':command+=['-c:a','flac']  # Bit-exact decoded PCM, small on receivers with limited flash.
        elif kind=='lipsync-bitstream':command+=['-c:a','ac3','-b:a','384k']
        if extension=='.mp4':command+=['-movflags','+faststart']
        command+=[str(path)]
        with log.open('wb') as output:
            process=subprocess.Popen(command,stdin=subprocess.PIPE if raw else subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL,stderr=output)
            try:
                if raw:
                    for frame in frames(kind,width,height,fps,seconds):process.stdin.write(frame)
                    process.stdin.close()
                code=process.wait(timeout=180)
            except Exception:
                process.kill();process.wait();raise
        if code:raise RuntimeError(log.read_text(errors='replace')[-2000:])
    return dict(kind=kind,width=width,height=height,fps=fps,file=path.name,seconds=seconds)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--sizes',default='720x480,720x576,1280x720,1920x1080,3840x2160')
    parser.add_argument('--rates',default='24,25,30,50,60')
    parser.add_argument('--kinds',default=','.join(KINDS))
    parser.add_argument('--seconds',type=int,default=4)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args();records=[];tasks=[]
    for size in args.sizes.split(','):
        width,height=map(int,size.split('x'))
        for fps in map(int,args.rates.split(',')):
            for kind in args.kinds.split(','):
                if kind=='hdr' and width<1920:continue
                tasks.append((kind,width,height,fps))
    def job(task):return generate(args.folder,*task,args.seconds,args.ffmpeg)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(8,args.workers))) as pool:
        for item in pool.map(job,tasks):
            records.append(item);print(json.dumps(item),flush=True)
    (args.folder/'manifest.json').write_text(json.dumps(records,indent=2)+'\n')

if __name__=='__main__':main()
