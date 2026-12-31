#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Negative controls comparing paired, external JPEG and cross-frame references."""
from phase import Path,argparse,json,validate,preview,samples,unpack,raw,score,crop


def compare_pairs(folders):
    observations={}
    truth={}
    external={}
    for folder in folders:
        obj=json.loads((folder/'w18.json').read_text('utf-8-sig'))
        report=json.loads((folder/'blocks.json').read_text('utf-8-sig'))
        f=obj['file']
        validate(f==report['file'] and f not in observations,'invalid or duplicate frame number')
        validate(report['mask']>>16==255 and report['fail']>>16==0,'incomplete decode capture')
        observations[f]=unpack(samples(obj),'UYVY','signed','full')
        for suffix,key,store in [('CR2','raw',truth),('JPG','jpg',external)]:
            source=(folder/('source.'+suffix)).read_bytes()
            validate(len(source)==report[key],'incomplete reference')
            jpeg,_=preview(source)
            store[f]=crop(raw(jpeg,8))
    return {str(f):dict(previews={str(g):score(x,p) for g,p in truth.items()},
                        same_frame_external_jpg=score(x,external[f])) for f,x in observations.items()}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs=2,type=Path)
    args=parser.parse_args()
    print(json.dumps(compare_pairs(args.folders),indent=2))
