"""Tethered JPEG review and explicitly confirmed single Canon capture."""
from pathlib import Path
from io import BytesIO
import mmap
import os
import subprocess
import time
import json

# DryOS admission requires >16 KiB. On 3201 and 3202 the first sample
# after release was 672 and 760 bytes lower than just before the shot.
SHOT_RESERVE=16*1024+1024

def low_headroom(s):
    return s.get('build') in ('S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') and s.get('small',0)<SHOT_RESERVE

def require_idle(s):
    if s.get('build') not in ('S30.2','S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') or not s.get('token') or s.get('lab') not in (1,2,3) or s.get('write')!=1:
        raise RuntimeError('请先开启 Upload 和 Panel。')
    if (s.get('busy',1) or s.get('state') not in (0,3) or s.get('received') or
            s.get('queued') or s.get('menu') or s.get('playback') or s.get('lab_result')==1):
        raise RuntimeError('请退出菜单，等待显影及传输完成再查看。')
    number=s.get('file')
    if type(number) is not int or not 1<=number<=9999:
        raise RuntimeError('机身没有可用的文件编号。')
    return number

def _sdk_phase(page):
    """Report the last marker, never infer that a frame was (or wasn't) saved."""
    if page is None:
        return ''
    phases=('','初始化','枚举相机','打开会话','读取机型','读取拍摄属性','调用快门接口',
            '等待机身响应','关闭会话','释放对象','终止 SDK','SDK 已退出')
    requests=('尚未进入快门调用','快门调用结果未知','快门接口返回成功','快门接口返回错误')
    phase,request,lo,hi=page[:4]
    if (lo,hi)!=(0x35,0x35) or not 0<phase<len(phases) or request>=len(requests):
        return ''
    return f'最后记录为{phases[phase]}，{requests[request]}。'

def sdk(args,approval=None):
    shell=Path(os.environ['WINDIR'])/'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    runner=Path(__file__).with_name('canon-info.ps1')
    # pwsh 7 can leave an incompatible module path in a child Windows PowerShell 5.1 process.
    env={k:v for k,v in os.environ.items() if k.upper()!='PSMODULEPATH'}
    env['PSModulePath']=str(shell.parent/'Modules')
    # Windows can return an empty stderr on timeout. Keep one anonymous
    # mapping alive across child teardown. Never use it to authorize a shot.
    env.pop('STUDIO_700D_PHASE',None)
    page=None
    if approval is not None and args==['-SingleCapture'] and os.name=='nt':
        key=os.urandom(16).hex()
        try:
            page=mmap.mmap(-1,4,tagname='Local\\Studio700D_'+key)
            env['STUDIO_700D_PHASE']=key
        except OSError:
            pass
    # stdout is an anonymous pipe. Neither the original nor the view is cached on disk.
    try:
        result=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-File',str(runner),*args],
                stdin=subprocess.DEVNULL if approval is None else None,input=approval,
                capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=35,check=False,env=env)
        if page is not None:
            result.sdk_phase=_sdk_phase(page)
        return result
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('佳能接口超时，未自动重发。'+_sdk_phase(page)+'请核对机身状态与照片编号。') from exc
    finally:
        if page is not None:page.close()

def read_jpeg(number):
    if type(number) is not int or not 1<=number<=9999:
        raise ValueError('无效照片编号')
    result=sdk(['-ReadCamera','-Frame',str(number),'-Preview'])
    if result.returncode:
        raise RuntimeError(f'无法从 100CANON 读取 IMG_{number:04d}.JPG。请检查相机、照片和佳能组件。')
    return result.stdout

# The Canon API does not consume the ML grant. Keep one durable receipt per
# attempt on this computer, even on an ambiguous response or a power cut.
receipts=Path(__file__).resolve().parents[1]/'private/studio-link/capture'
def next_receipt(s,now):
    uptime=s.get('uptime_ms')
    if type(uptime) is not int or not 1<=uptime<2147483647:
        raise RuntimeError('缺少本次启动时间，不能试拍。')
    prior=sorted(receipts.glob('attempt-*.json'))
    if prior:
        last=json.loads(prior[-1].read_text('utf8'))
        if now-uptime/1000 <= last['requested']+10:
            raise RuntimeError('这次开机已使用佳能试拍，请重新开机并在机身授权。')
    return receipts/f'attempt-{len(prior)+1:08d}.json'

def host_used(s):
    if s.get('build')!='S30.2' or 'uptime_ms' not in s:
        return False
    try:
        next_receipt(s,time.time())
        return False
    except (RuntimeError,ValueError,OSError,KeyError,TypeError):
        return True

def can_capture(s):
    try:
        if not (s.get('authorized') and (s.get('lab')==2 or (s.get('lab')==3 and s.get('build') in ('S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') and s.get('persistent')==1)) and s.get('screen')==0
                and s.get('locked')==95 and s.get('battery',0)>=2 and s.get('error')==0
                and s.get('io')==0 and s.get('dialog')==0 and s.get('gui')==0):
            return False
        require_idle(dict(s,token=1))
        if s['build']=='S30.2':next_receipt(s,time.time())
        elif low_headroom(s) or s.get('paused',1):return False
        return True
    except (RuntimeError,ValueError,OSError,KeyError,TypeError):
        return False

def capture_once(s,confirmed,permit=None):
    """Only after a distinct desktop confirmation, with the WPD connection closed."""
    if confirmed is not True or not s.get('token') or not can_capture(dict(s,authorized=True)):
        raise RuntimeError('单拍授权或机身状态已改变。未发送快门。')
    now=time.time()
    if s.get('build') in ('S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39'):
        if not permit or permit[:3]!=(s['token'],s['lab_seq']+1,s['file']) or not 0<=time.monotonic()-permit[3]<3:
            raise RuntimeError('机身未确认新一次试拍许可，已停止。')
        target=receipts/f'grant-{int(permit[3]*1000000000)}-{permit[1]}.json'
    else:
        target=next_receipt(s,now)
    receipts.mkdir(exist_ok=True,parents=True)
    with target.open('x',encoding='utf8') as f:
        json.dump(dict(requested=now,before=s['file'],uptime_ms=s['uptime_ms']),f)
        f.flush()
        os.fsync(f.fileno())
    deadline=int((now+8)*10000000)+621355968000000000
    result=sdk(['-SingleCapture'],f'STUDIO_ONE_700D {deadline}\n'.encode('ascii'))
    if result.returncode or result.stdout.strip()!=b'CANON_CAPTURE_DISPATCHED':
        raise RuntimeError('佳能未确认单拍，已停止。'+getattr(result,'sdk_phase','')+'请先核对文件，不会重复发送。')

class Photo:
    WIDTH,HEIGHT=720,480
    def __init__(self,b):
        try:
            from PIL import Image,ImageOps
        except ImportError as exc:
            raise RuntimeError('查看 JPEG 需要 Pillow。') from exc
        if not (1024<=len(b)<=67108864 and b.startswith(b'\xff\xd8') and b.endswith(b'\xff\xd9')):
            raise RuntimeError('收到的 JPEG 不完整。')
        with Image.open(BytesIO(b),formats=['JPEG']) as im:
            if max(im.size)>5184 or im.width*im.height>5184*3456:
                raise RuntimeError('照片尺寸超出 700D 的范围。')
            im.load()
            self.full=ImageOps.exif_transpose(im).convert('RGB')
        self.width,self.height=self.full.size
        self.cx,self.cy=self.width/2,self.height/2
        self.minimum=min(1.,self.WIDTH/self.width,self.HEIGHT/self.height)
        self.scale=self.minimum
        self.anchor=None
        self.fit=ImageOps.pad(self.full,(self.WIDTH,self.HEIGHT),method=Image.Resampling.LANCZOS,color='#0b0d10')

    def zoom(self,x,y,step):
        new=max(self.minimum,min(1.,self.scale*1.6**step))
        self.cx+=(x-self.WIDTH/2)*(1/self.scale-1/new)
        self.cy+=(y-self.HEIGHT/2)*(1/self.scale-1/new)
        self.scale=new
        self.anchor=None

    def drag(self,x,y):
        if self.anchor:
            self.cx+=(self.anchor[0]-x)/self.scale
            self.cy+=(self.anchor[1]-y)/self.scale
        self.anchor=(x,y)

    def view(self):
        from PIL import Image
        if self.scale<=self.minimum+1e-6:
            self.cx,self.cy=self.width/2,self.height/2
            return self.fit
        w,h=self.WIDTH,self.HEIGHT
        hx,hy=w/(2*self.scale),h/(2*self.scale)
        def clamp(c,half,n):
            return n/2 if 2*half>=n else max(half,min(n-half,c))
        self.cx=clamp(self.cx,hx,self.width)
        self.cy=clamp(self.cy,hy,self.height)
        if self.scale==1.0:
            return self.full.crop((round(self.cx-hx),round(self.cy-hy),round(self.cx-hx)+w,round(self.cy-hy)+h))
        return self.full.transform((w,h),Image.Transform.EXTENT,
            (self.cx-hx,self.cy-hy,self.cx+hx,self.cy+hy),resample=Image.Resampling.BILINEAR,
            fillcolor='#0b0d10')

    def png(self):
        out=BytesIO()
        self.view().save(out,format='PNG',compress_level=1)
        return out.getvalue()
