#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run offline, against immutable local 700D captures, without exporting image bytes."""
import argparse
import concurrent.futures
import json
import sys
import tempfile
from pathlib import Path
from bridge import HERE, Host, archive, build, rgb_capture
from stripes import W,H,SIZES,SOI,parse,merge,need,interval,digest

def run(arg):
    tmp,frame=arg
    host=Host(tmp)
    version,source,reference,stock=archive(frame)
    orig=parse(source)
    template=parse(reference)
    need(orig.h==template.h==H and not orig.dri and not template.dri,'expected full-size no-DRI field file')
    rgb=rgb_capture(tmp,version,source,reference,stock)
    def with_meta(b):
        need(b.startswith(SOI),'bad encoded marker')
        return SOI+template.meta+b[2:]
    # Independent full RGB scan, IJG defaults adjusted to the shipped release.
    need(with_meta(host.encode(rgb,H,False))==reference,'full RGB reference')
    details=[]
    for rows in SIZES:
        band_bytes=[]
        def stream():
            stride=rows*W*3
            for j in range(0,len(rgb),stride):
                packed=host.pack(rgb[j:j+stride])
                jpeg=host.encode(packed,rows)
                band_bytes.append(len(jpeg))
                yield j//stride,jpeg
        # Join in memory here to enable a complete byte and pixel comparison.
        result=b''.join(merge(template,rows,stream()))
        joined=parse(result)
        need(joined.meta==template.meta and joined.dri==interval(rows) and
             joined.rst==H//rows-1 and len(band_bytes)==H//rows,'joined parameters')
        independent=host.encode(rgb,H,False,interval(rows))
        need(with_meta(independent)==result,'reference encode with restart interval')
        changed=host.compare(reference,result)
        simple=host.compare(reference,result,False)
        need(changed==simple==0,'pixel mismatch')
        details.append(dict(rows=rows,band_count=len(band_bytes),input_bytes=rows*W*2,
                    biggest_band_jpeg=max(band_bytes),interval_mcus=joined.dri,
                    rst_markers=joined.rst,bytes=len(result),change=len(result)-len(reference),
                    jpeg_sha256=digest(result),exact_full_dri=True,exact_app1=True,
                    changed_pixels_fancy=changed,changed_pixels_simple=simple))
    # Negative control: change just the chroma rounding to always round .5 up.
    # Everything else (metadata, sampling, FDCT, tables, scan order) stays fixed.
    altered=with_meta(host.encode(host.pack(rgb,round_up=True),H))
    changed=host.compare(reference,altered)
    need(changed>0,'rounding control unexpectedly identical')
    print('PASS',frame,'full ARM and host JPEG matched, independent bands and two decodes x4,',
          'rounding control',changed,'different RGB pixels',file=sys.stderr,flush=True)
    return dict(frame=frame,release=version,source=orig.info(),studio=template.info(),
        studio_bytes=len(reference),arm_output_exact=True,full_rgb_exact=True,
        rounding_changed_pixels=changed,checks=details)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frames',nargs='*',type=int,default=[*range(3172,3178),*range(3166,3172)])
    parser.add_argument('--jobs',type=int,choices=(1,2,3,4),default=2)
    args=parser.parse_args()
    if not __debug__: raise RuntimeError('Enable Python assertions for ARM fixtures')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='probe-') as folder:
        tmp=Path(folder)
        build(tmp)
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.jobs) as pool:
            results=list(pool.map(run,[(tmp,n) for n in args.frames]))
    print(json.dumps(sorted(results,key=lambda x:x['frame']),indent=2))

if __name__=='__main__': main()
