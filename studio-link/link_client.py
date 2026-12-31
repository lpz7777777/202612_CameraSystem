"""Studio Link 1. Only firmware-controlled IDs, no commands to install or reboot."""
from pathlib import Path
from datetime import datetime
import hashlib, json, os, re, struct, sys
from transport import WpdDevice, WpdError, enumerate_devices, MAX_BLOCK

ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'private/studio-link'
RELEASE=ROOT/'build/700D.115-s29b'
def device_release(s):
    if s.get('build')=='S39':return ROOT/'build/700D.115-s39'
    if s.get('build')=='S38.1':return ROOT/'build/700D.115-s38a'
    if s.get('build')=='S38':return ROOT/'build/700D.115-s38'
    if s.get('build')=='S37.1':return ROOT/'build/700D.115-s37a'
    if s.get('build')=='S37':return ROOT/'build/700D.115-s37'
    if s.get('build')=='S36.1':return ROOT/'build/700D.115-s36a'
    if s.get('build')=='S36':return ROOT/'build/700D.115-s36'
    if s.get('build')=='S35.1':return ROOT/'build/700D.115-s35a'
    if s.get('build')=='S35':return ROOT/'build/700D.115-s35'
    if s.get('build')=='S34':return ROOT/'build/700D.115-s34'
    if s.get('build')=='S33':return ROOT/'build/700D.115-s33'
    if s.get('build')=='S32':return ROOT/'build/700D.115-s32'
    if s.get('build')=='S31':return ROOT/'build/700D.115-s31'
    if s.get('build')=='S30.2':return ROOT/'build/700D.115-s30b'
    if s.get('build')=='S30.1':return ROOT/'build/700D.115-s30a'
    if s.get('build')=='S30':return ROOT/'build/700D.115-s30'
    guard(s.get('build')=='S29.2','未匹配到机身版本，请手动选择已校验的发布包。')
    return RELEASE

def remembered(s):
    return s.get('persistent')==1 and bool(s.get('token'))
FIRM=ROOT/'firmware/link'
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(FIRM))
from s28_log import parse
from bank import validate
MAP={int(k):v for k,v in json.loads((FIRM/'files.json').read_text()).items()}
FILMS=set(range(1007,1018))
MAX=4*1024*1024
IO_REASONS={
    1:'卡状态或路径不匹配',2:'相机正在忙碌',3:'已完成安装，待重启',
    4:'显影队列有待核对的照片，请保留队列和原片',5:'电量不足',
    6:'无法打开暂存目录',7:'旧包大小或机身状态异常',8:'旧包仍占用暂存路径',
}
def guard(ok,why):
    if not ok:raise RuntimeError(why)
def sha(data):return hashlib.sha256(data).digest()
def public_result(result):
    """Return a printable result without the live grant used by Session."""
    if 'status' not in result:return result
    status=dict(result['status'])
    status['authorized']=bool(status.pop('token',0))
    return dict(result,status=status)
def persist(root,key,data):
    f=root/key
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('xb') as fp:
        fp.write(data);fp.flush();os.fsync(fp.fileno())
    guard(sha(f.read_bytes())==sha(data),f'电脑文件回读不一致 {key}')
def folder(kind):
    d=HOME/kind/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    d.mkdir(parents=True)
    return d
def parse_rows(data):
    rows=[]
    for line in data.splitlines(keepends=True):
        guard(len(line)<=1664 and line.endswith(b'\n'),'显影日志末行未写完，稍后重试。')
        r=parse(line.decode('ascii'))
        r['photo']=r['photo'].rsplit('/',1)[-1]
        rows.append(r)
    return rows
def logs():
    for i in range(8):
        yield i+1,'ML/FILM/S28'+('ABCDEFG'[i-1] if i else '')+'.LOG'
    for i in range(100):yield 100+i,f'CRASH{i:02d}.LOG'
    for i in range(100):yield 200+i,f'ML/LOGS/JP{i:06d}.BIN'

class Session:
    def __init__(self,dev,progress=None):
        self.dev=dev
        self.emit=progress or (lambda *a:None)
        self.token=0
    def call(self,cmd,item=0,off=0,n=0,body=b''):
        phase='write' if cmd==4 else 'none' if cmd in (5,7) else 'read'
        rc,_,data=self.dev.exchange([cmd,item,off,n,0 if cmd==1 else self.token],phase=phase,data=body)
        if rc==0x2002 and cmd in (4,5):
            problem='清理旧暂存包' if cmd==5 else '写入暂存包'
            # Fetch a diagnostic only. Never repeat a failed upload or cleanup.
            why='请检查供电、待核对任务与卡状态'
            try:
                report=self.status()
                code=report.get('io')
                if report.get('build') in ('S30.2','S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') and type(code) is int and code in IO_REASONS:
                    why=f'{IO_REASONS[code]}（io={code}）'
            except (RuntimeError,OSError,ValueError,KeyError,TypeError):
                pass
            raise RuntimeError(f'机身未确认{problem}（0x2002）。{why}。未重发，请先核验文件。')
        guard(rc==0x2001,{0x200f:'授权关闭或过期。传输结束后拔线，在调试 → USB 联机选 Read，再接线。',0x2019:'相机忙，请退出回放、取景并等显影结束。',
            0x2005:'相机没有响应 Studio Link 操作，请检查启动版本或改用另一种接口。',
            0x201d:'文件或区间无效，已停止。'}.get(rc,f'相机响应 0x{rc:04X}，命令 {cmd}，未自动重试。'))
        if cmd in (1,2):
            guard(0<len(data)<=768,'状态长度异常')
            obj=json.loads(data.decode('ascii'))
            guard(isinstance(obj,dict),'协议格式异常')
            return obj
        if cmd in (3,6):guard(len(data)==n,'USB 读入不完整，未保存为成品。')
        return data
    def status(self):
        s=self.call(1)
        guard(s.get('magic')=='SLK1' and isinstance(s.get('build'),str) and type(s.get('token'))==int,'设备未运行兼容版 Studio Link。')
        if self.token:guard(self.token==s['token'],'机身授权已改变，请重新连接。')
        self.token=s['token']
        return s
    def info(self,item):
        info=self.call(2,item)
        guard(info.get('exists') in (0,1) and type(info.get('size'))==int and 0<=info['size']<=MAX,'文件信息无效')
        return info['size'] if info['exists'] else None
    def read(self,item,size,label):
        chunks=[]
        for off in range(0,size,MAX_BLOCK):
            chunks.append(self.call(3,item,off,min(MAX_BLOCK,size-off)))
            self.emit(min(off+MAX_BLOCK,size),size,label)
        guard(self.info(item)==size,'读取时文件长度发生变化，请重试。')
        return b''.join(chunks)
    def collect(self,kind):
        diagnostic=kind=='logs'
        target=folder('logs' if diagnostic else 'backups')
        data={};index={};rows=[]
        for i,name in (logs() if diagnostic else MAP.items()):
            n=self.info(i)
            if n is None:
                if diagnostic:continue
                raise RuntimeError('相机缺少配套文件 '+name)
            b=self.read(i,n,'下载 '+name)
            persist(target,name,b)
            index[name]=sha(b).hex()
            if diagnostic and i<=8:rows+=parse_rows(b)
            if not diagnostic:data[i]=b
        record={'format':'SLK1','kind':kind,'sha256':index,'model':700115}
        persist(target,'manifest.json',json.dumps(record,indent=2).encode())
        return target,data,rows,len(index)
    def upload(self,body,*,require_empty=False):
        check_bundle(body)
        s=self.status()
        guard(s.get('write') and not s.get('busy') and s.get('battery',0)>=2,'需开启上传、退出拍摄和回放、保持足够电量。')
        guard(remembered(s) or s.get('ttl',0)>=45,'授权剩余不足 45 秒，请重新授权后开始。')
        previous=self.info(1019)
        if previous is not None or s.get('received'):
            guard(not require_empty,'暂存区状态已变，原样保留，未开始上传。')
            self.call(5) # only the previous private upload slot
            guard(self.info(1019) is None and self.status().get('received')==0,
                  '旧暂存包仍在，未开始上传。')
        for off in range(0,len(body),MAX_BLOCK):
            chunk=body[off:off+MAX_BLOCK]
            self.call(4,len(body),off,len(chunk),chunk)
            self.emit(off+len(chunk),len(body),'分块上传到暂存区')
        guard(self.status().get('received')==len(body) and self.info(1019)==len(body),'接收字节数不一致，禁止安装。')
        raw=self.read(1019,len(body),'核对暂存文件')
        guard(raw==body and sha(raw[:-32])==raw[-32:],'回读校验失败，请勿在相机上确认。')
        return body[-32:-26].hex()

def local_release(source,restore=False):
    p=Path(source).resolve() if source else RELEASE
    if restore:
        guard(source,'需要选择电脑上的完整备份目录。')
        m=json.loads((p/'manifest.json').read_text(encoding='utf8'))
        guard(m.get('format')=='SLK1' and m.get('kind')=='backup' and m.get('model')==700115,'备份机型或类型错误。')
        digests=m['sha256']
    else:
        seal=FIRM/'release.sha256' if p==RELEASE else p/'payload.sha256'
        if p!=RELEASE and not seal.is_file():seal=Path(str(p)+'.sha256')
        guard(seal.is_file(),'请选择配有校验清单的 Studio Link 构建目录。')
        digests={l[66:]:l[:64] for l in seal.read_text().splitlines() if len(l)>66}
    data={}
    for i,k in MAP.items():
        f=p/k
        guard(f.is_file() and f.resolve().is_relative_to(p) and 0<f.stat().st_size<=1200000,f'缺少配套文件或大小异常 {k}')
        b=f.read_bytes()
        guard(sha(b).hex()==digests.get(k),'本机构建校验不一致 '+k)
        if 1008<=i<=1017:validate(b,i-1007)
        data[i]=b
    guard(b'sl_register' in data[1001] or b'Studio USB' in data[1000] or b'Studio S29.2' in data[1018],
          '该版本无法确认保留了 USB 支持。')
    return data

def bundle(old,new,changed):
    ids=set(changed)
    guard(ids and ids.issubset(MAP),'没有可更新项目')
    if ids & ({1000,1001,1003}|set(range(1008,1018))):ids.update((1000,1001))
    records=[];files=[]
    for i in sorted(ids,reverse=True):
        before,after=old[i],new[i]
        guard(0<len(after)<=1200000 and 0<len(before)<=MAX,'更新文件长度异常')
        records.append(struct.pack('<III32s32s',i,len(after),len(before),sha(after),sha(before)))
        files.append(after)
    table=b''.join(records+files)
    total=16+len(table)+32
    guard(total<=MAX,'差异包超过 4 MiB，未上传。请缩小该次构建的变更范围。')
    blob=struct.pack('<4sIII',b'SLU1',700115,total,len(ids))+table
    return blob+sha(blob)

def check_bundle(body):
    """Mirror the 700D manifest constraints before touching a staging slot."""
    guard(isinstance(body,bytes) and 124<=len(body)<=MAX,'差异包长度异常。')
    tag,model,total,count=struct.unpack_from('<4sIII',body)
    guard(tag==b'SLU1' and model==700115 and total==len(body) and
          1<=count<=len(MAP) and 48+76*count<total,'差异包包头错误。')
    guard(sha(body[:-32])==body[-32:],'差异包摘要错误。')
    pos=16+76*count
    ids=[]
    for j in range(count):
        i,n,old_size,digest,_=struct.unpack_from('<III32s32s',body,16+76*j)
        guard(i in MAP and (not ids or i<ids[-1]),'文件编号或顺序异常。')
        guard(0<old_size<=MAX and 0<n<=1200000 and pos+n<=total-32 and
              sha(body[pos:pos+n])==digest,'差异包文件长度或摘要错误。')
        if i==1000:guard(n>=128*1024,'启动文件过短。')
        if i==1001:guard(n>=4096,'符号表过短。')
        if 1008<=i<=1017:validate(body[pos:pos+n],i-1007)
        ids.append(i)
        pos+=n
    guard(pos==total-32 and (1000 in ids)==(1001 in ids),'文件未配对或有多余数据。')
    guard(1000 in ids or not set(ids)&({1003}|set(range(1008,1018))),'缺少配套核心。')
    return ids

def connected(session,action,source=None):
    s=session.status()
    result={'status':s,'message':'USB 已连接' if s['token'] else '已识别，机身尚未授权。'}
    if action=='status':return result
    guard(s['token'],'未授权。结束连接后拔线，在调试 → USB 联机选 Read，再接线。')
    guard(not s.get('busy',1),'相机忙，请退出回放、取景并等待显影结束。')
    if action=='logs':
        p,_,rows,n=session.collect('logs')
        result.update(rows=rows,path=str(p),message=f'已读取 {n} 份记录，解析了 {len(rows)} 张显影任务。')
        return result
    guard(action in ('backup','compare','program','restore','film'),'未知操作')
    writing=action not in ('backup','compare')
    if writing:
        guard(s['write'] and s['battery']>=2,'请先在机身授权 Upload，电量至少为正常档。')
    if action!='backup':
        if source is None and action!='restore':source=device_release(s)
        new=local_release(source,action=='restore')
    p,old,_,n=session.collect('backup')
    result.update(path=str(p),message=f'已备份 {n} 个可维护文件，含启动文件、符号表、模块和胶片。')
    if action=='backup':return result
    ids={i for i in MAP if new[i]!=old[i]}
    result['changes']=[MAP[i] for i in sorted(ids)]
    if not ids:
        result['message']='所选版本与机内可维护文件完全一致，已备份，无需上传。'
        return result
    if action=='compare':
        result['message']=f'{len(ids)} 项差异，已备份。'+'、'.join(result['changes'])
        return result
    if action=='film':
        guard(ids&FILMS,'所选版本没有胶片变化，未上传。')
        guard(not ids-(FILMS|{1000,1001,1018}),'胶片以外还有其他功能变化，请核对完整程序差异。')
    if ids&set(range(1008,1018)):guard(1000 in ids,'新配方须用匹配的启动核心重建，不支持裸换 LUT。')
    body=bundle(old,new,ids)
    code=session.upload(body)
    tip=('若中途重启，回到机身「USB 更新」按一次 SET 重新校验。'
         if s.get('build') in ('S30.2','S31','S32','S33','S34','S35','S35.1','S36','S36.1','S37','S37.1','S38','S38.1','S39') else '核码前请勿关机，重启会丢失此次传输状态。')
    result.update(code=code,message=f'已备份并回读核验 {len(body):,} 字节。仅暂存，核对机身码 {code} 后才可安装。'+tip)
    return result
def control(action,backend='wpd',source=None,progress=None):
    try:
        if action=='offline':
            d=ROOT/'private/organization/s29a-field/card/ML/FILM'
            example=not (d/'S28.LOG').is_file()
            if example:
                d=ROOT/'studio-link/fixtures'
            rows=[r for r in parse_rows((d/'S28.LOG').read_bytes()) if 'play' in r]
            label='离线演示 · 合成数据' if example else '本机实拍记录 · S29.1 · 3178–3182'
            return dict(rows=rows,message=label,path=str(d),synthetic=example)
        guard(backend in ('wpd','wia'),'未选择系统驱动')
        cams=enumerate_devices(timeout=8,backend=backend)
        guard(len(cams)==1,'未找到 700D。检查数据线、开机状态、EOS Utility 占用，或换另一接口。' if not cams else '检测到多台 700D，请仅连接一台。')
        with WpdDevice(cams[0]['id'],timeout=15) as dev:
            return connected(Session(dev,progress),action,source)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise RuntimeError(f'操作停止，未自动重试。{exc}') from exc

if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['offline','status','logs','backup','compare','program','film','restore'])
    cli.add_argument('--backend',choices=['wpd','wia'],default='wpd')
    cli.add_argument('--source')
    cli.add_argument('--stage',action='store_true',help='Allow replacing the private upload cache only')
    args=cli.parse_args()
    if args.action in ('program','film','restore') and not args.stage:cli.error('暂存更新需要 --stage')
    try:print(json.dumps(public_result(control(args.action,args.backend,args.source)),ensure_ascii=False,indent=2))
    except RuntimeError as e:sys.exit(str(e))
