"""WSL. Check 4:2:2 planes at native resolution, no resampling or conversion to RGB."""
from pathlib import Path
import argparse,subprocess,hashlib,json,tempfile
root=Path(__file__).resolve().parents[3]
base=root/'private/organization'
def describe(a,b):
    assert len(a)==len(b)==38400
    def channel(x,y,signed=False):
        v=lambda c: c-256 if signed and c>=128 else c
        d=[abs(v(i)-v(j)) for i,j in zip(x,y)]
        return dict(n=len(d),exact=d.count(0),mae=sum(d)/len(d),maximum=max(d))
    return dict(Y=channel(a[1::2],b[1::2]),Cb=channel(a[::4],b[::4],True),
                Cr=channel(a[2::4],b[2::4],True),sha256=hashlib.sha256(a).hexdigest())
def check(folder):
    src=(root/'research/s37/decode/ref.c').read_text()
    src=src.replace('5184','160').replace('3456','120').replace('648u','20u').replace('432u','15u')
    ijg=base/'s37-tests/decode/jpeg-10'
    jpeg=bytes(int(i) for i in (root/'firmware/s38/chart.h').read_text().split('{')[1].split('}')[0].split(',') if i.strip())
    assert hashlib.sha256(jpeg).hexdigest()=='5dcd0539c513f1e5c194d9363b2843909b94f2166c40e186b5d8d3ed5278d956'
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'check.c'
        f.write_text(src)
        helper=f.with_suffix('')
        subprocess.run(['gcc','-Wall','-Werror','-O2','-I',ijg,f,ijg/'.libs/libjpeg.a','-lm','-o',helper],check=True)
        def read(b):
            planes=subprocess.run([helper,'8'],input=b,capture_output=True,check=True,timeout=5).stdout
            assert len(planes)==38400
            y,u,v=planes[:19200],planes[19200:28800],planes[28800:]
            return bytes(c for i in range(9600) for c in (u[i]^128,y[i*2],v[i]^128,y[i*2+1]))
        ref=read(jpeg)
        assert hashlib.sha256(ref).hexdigest()=='15367788fd84d7c279f099137678d91f1e58d84aab7427334fe2b0f2f69c8b7f'
        grade=lambda b: bytes((v+(-5,8,5,8)[i%4])%256 for i,v in enumerate(b))
        assert hashlib.sha256(grade(ref)).hexdigest()=='aeed1b1ebeaef0337205838922dd3018d5a363ca784a4ad74f2d83538cc75b49'
        if not folder:
            print('PASS source planes and grading reference')
            return
        report=json.loads((folder/'report.json').read_text())
        actual=(folder/'decoded.uyvy').read_bytes()
        result=dict(source=describe(actual,ref))
        if (folder/'output.jpg').is_file():
            out=(folder/'output.jpg').read_bytes()
            assert len(out)==report['length'] and out[:2]==b'\xff\xd8' and out[-2:]==b'\xff\xd9'
            final=read(out)
            result.update(encoded=describe(final,grade(actual)),pipeline=describe(final,grade(ref)),negative=describe(final,actual),
                          bytes=len(out),sha256=hashlib.sha256(out).hexdigest())
        print(json.dumps(result))
        (folder/'compare.json').write_text(json.dumps(result,indent=2))
        assert report['phase']==6 and report['fail']==0 and report['callbacks']==2
        for name in ['source','encoded','pipeline']:
            for plane in ['Y','Cb','Cr']:
                assert result[name][plane]['maximum']<=2
        assert all(result['negative'][c]['mae']>=3 for c in ['Y','Cb','Cr'])
        print('PASS 38400 decoded, 38400 post-grade, 38400 end-to-end, ungraded negative control')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path,nargs='?')
    check(parser.parse_args().folder)
