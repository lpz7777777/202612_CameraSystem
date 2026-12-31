"""Studio Link · offline by default. Tk stays on the UI thread, USB on one worker."""
from __future__ import annotations
import json
import os
from pathlib import Path
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, font

from link_client import control,remembered

BASE=Path(__file__).resolve().parent.parent
BG,CARD,EDGE,RAISED='#101114','#1a1c20','#31353b','#272b30'
FG,DIM,MUTED='#f5f4ef','#b9bec5','#939ba6'
GOLD,GOOD,BAD='#ffc55a','#82d9b5','#ff9183'
STAGES=(('dec','解码','#e2a04f'),('lut','调色','#68bca8'),('enc','编码','#7ca8ef'),('cr_active_ms','CR2','#b69cde'))
ACTIONS={'offline':'本地记录','status':'读取状态','logs':'下载日志','backup':'备份版本',
         'compare':'比较差异','program':'更新程序','film':'更新胶卷','restore':'恢复备份'}
FEEDS={'archive':'本地下载记录','sample':'离线样本','logs':'本次 USB 下载'}
REAUTHORIZE='已停止轮询。请先拔线，在「调试 → USB 联机」选择 Read，再接线并点击「连接相机」。'
WRITES=('program','film','restore')
STATES={0:'待机',1:'等待处理',2:'显影中',3:'已完成',8:'已取消',9:'需拍摄 JPEG'}
FILMS={0:'原始'}
try:
    data=json.loads((BASE/'firmware/s11/color/pack/ORIGINAL/FILM.JSN').read_text(encoding='utf-8-sig'))
    FILMS.update({int(f['id']):str(f['name']) for f in data['films']})
except (OSError,ValueError,TypeError,KeyError):
    pass

def as_int(v,default=0):
    try:return int(v)
    except (TypeError,ValueError,OverflowError):return default

def history_row(row):
    # rawms includes time on hold. Use the four measured phases in the active
    # work bar and details, keeping rawms unchanged for diagnostics.
    parts=row.get('crpart')
    keys=('prepare_ms','copy_ms','verify_ms','commit_ms')
    cr=row.get('rawms')
    if isinstance(parts,dict) and all(type(parts.get(k)) is int and parts[k]>=0 for k in keys):
        cr=sum(parts[k] for k in keys)
    result=dict(row,cr_active_ms=cr)
    result['rest']=as_int(row.get('active_ms'))-sum(as_int(result.get(k)) for k,_,_ in STAGES)
    return result

def secs(ms):
    return f'{as_int(ms)/1000:.2f}' if ms is not None else '—'

def development_details(row):
    """The per-file counters start with S30. Never infer them from elapsed time."""
    jpeg,cr = row.get('jp30'),row.get('cr30')
    if not jpeg or not cr:return ''
    def flags(mask,names):
        return '、'.join(x for i,x in enumerate(names) if mask&(1<<i)) or '无'
    layout = ('未分配','连续双页','独立双页','临时页')[jpeg['layout']]
    stop = flags(cr['stop_mask'],('已满八页','余量不足','连续空间不足','申请失败','让出前台','借用画布尾部','合并相邻分块'))
    trim = flags(cr['trim_mask'],('交互退让','卡速限制','尝试恢复'))
    fallback = flags(jpeg['fallback_mask'],('单页空间不足','连续分配失败','双页空间不足','输入页失败','输出页未取得'))
    return (
        f"{as_name(row)}   ·   {film(row)}   ·   {row['code']}\n"
        f"JPEG  {row.get('block',0)//1024} KiB   {layout}\n"
        f"读取 {jpeg['reads']} 次，写入 {jpeg['writes']} 次，复核 {jpeg['checks']} 次\n"
        f"分配时剩余 {jpeg['free_kib']} KiB，最大连续区 {jpeg['region_kib']} KiB\n"
        f"回退原因  {fallback}\n"
        f"放弃 {jpeg['discarded_rows']} 行，已花费 {jpeg['redo_ms']/1000:.3f} 秒\n\n"
        f"CR2  {row.get('chunk',0)//1024} KiB   {row['batch']} 页 → {cr['last_pages']} 页\n"
        f"生成 {cr['build_runs']} 批，复核 {cr['verify_runs']} 批\n"
        f"扩页记录  {stop}\n收缩记录  {trim}\n"
        f"释放 JPEG 缓存 {cr['reclaimed_kib']} KiB\n"
        f"工作 {secs(row['cr_active_ms'])} 秒，含等待 {secs(row.get('rawms'))} 秒"
    )

def clock(n):
    n=max(0,as_int(n))
    return f'{n//60:02d}:{n%60:02d}'

def as_name(row):
    return str(row.get('photo') or '—').replace('\\','/').split('/')[-1]

def film(row):
    i=as_int(row.get('film'),-1)
    return FILMS.get(i,'未读取' if i<0 else f'胶卷 {i:02d}')

def remaining(s,last_update):
    if remembered(s):return float('inf')
    return max(0,as_int(s.get('ttl'))-max(0,int(time.monotonic()-last_update)))

def active(s):
    state=as_int(s.get('state'))
    if s.get('paused') and state in (1,2):
        return {1:'等待内存',2:'等待重开',3:'等待提交'}.get(s.get('wait'),'已暂停')
    if state==2 and s.get('cr2'):return '写入 CR2'
    return STATES.get(state,'异常')+('  E%02d'%as_int(s.get('error')) if s.get('error') else '')

def desktop_control(action,**kwargs):
    if action=='offline':
        from local_logs import latest
        return latest()
    return control(action,**kwargs)

def run_worker(fn,events,action,backend,source):
    """Never touch Tk from this thread. Coalesce progress during large transfers."""
    last=0.
    def progress(done,total,label):
        nonlocal last
        current=time.monotonic()
        if current-last>=.075 or done==total:
            events.put(('progress',(as_int(done),as_int(total),str(label))))
            last=current
    try:
        result=fn(action,backend=backend,source=source,progress=progress)
        if not isinstance(result,dict):raise ValueError('通信结果格式不正确')
        if action=='status' and not isinstance(result.get('status'),dict):
            raise ValueError('未收到相机状态')
        events.put(('done',result))
    except Exception as exc:
        events.put(('error',str(exc) or type(exc).__name__))

class Desktop:
    """Single-flight controller. No device calls until the operator connects."""
    def __init__(self,root,controller=desktop_control,scale=None):
        self.root,self.fn=root,controller
        self.events=queue.Queue()
        self.backend='wpd'
        self.poll=self.closing=self.modal=False
        self.action=None
        self.followup=None
        self.next_poll=0.
        self.last_update=0.
        self.started=0.
        self.display_ttl=0
        self.reauthorize=False
        self.status={}
        self.rows=[]
        self.feed='archive'
        self.index=None
        self.offset=0
        self.source=None
        self.progress=None
        self.note='正在校验本地下载记录'
        self.detail=''
        self.code=''
        self.path=None
        self.alert=False
        self.controls={}
        self.hover=self.focus=None
        self.list_box=(0,0,0,0)
        self.capacity=1
        self.fonts={}
        root.title('Studio Link  ·  EOS 700D')
        root.configure(bg=BG)
        self.s=scale or min(1.75,max(1,root.winfo_fpixels('1i')/96),
                            max(.7,(root.winfo_screenheight()-90)/610),
                            max(.7,(root.winfo_screenwidth()-28)/900))
        self.size=(min(1080,int((root.winfo_screenwidth()-40)/self.s)),
                   min(718,int((root.winfo_screenheight()-100)/self.s)))
        w,h=(round(max(a,b)*self.s) for a,b in zip(self.size,(900,600)))
        root.geometry(f'{w}x{h}')
        root.minsize(round(900*self.s),round(600*self.s))
        root.protocol('WM_DELETE_WINDOW',self.close)
        c=self.c=tk.Canvas(root,bg=BG,highlightthickness=0,takefocus=True)
        c.pack(fill='both',expand=True)
        self.dirty=True
        c.bind('<Configure>',lambda _:self.draw())
        c.bind('<Motion>',self.on_motion)
        c.bind('<Leave>',lambda _:self.highlight(None))
        c.bind('<Button-1>',self.on_click)
        c.bind('<MouseWheel>',self.scroll)
        root.bind('<Key>',self.key)
        self.start('offline')
        root.after(60,self.tick)

    def commit_note(self,msg,*,alert=False,path=None):
        self.note=str(msg)
        self.detail=self.note+('\n\n'+str(path) if path else '')
        self.path=path
        self.alert=alert

    def ready(self,write=False):
        s=self.status
        ttl=remaining(s,self.last_update)
        return bool(self.poll and s.get('token') and ttl>0 and s.get('busy')==0 and
                    (not write or (s.get('write') and as_int(s.get('battery'))>=2
                                    and ttl>=45)))

    def start(self,action,source=None):
        if self.action or self.closing or self.modal:return
        if action not in ('offline','status') and not self.ready(action in WRITES):return
        self.action=action
        self.started=time.monotonic()
        self.progress=None
        self.dirty=True
        threading.Thread(target=run_worker,args=(self.fn,self.events,action,self.backend,source),
                         daemon=True,name='StudioLink').start()

    def disconnect(self,note='已停止轮询。可在机身关闭「USB 联机」。'):
        if remembered(self.status):note='已停止轮询。长期授权仍有效，在机身「USB 联机」按 SET 可关闭。'
        self.followup=None
        self.poll=False
        self.status={}
        self.index=self.offset if self.rows else None
        self.commit_note(note)
        self.dirty=True

    def end_lease(self,had_access=False):
        # Call only when the USB worker has returned and closed its session.
        reason='授权已到期或关闭。' if had_access or self.status.get('token') else '机身未授权。'
        prior=self.detail if self.path else ''
        self.disconnect()
        self.reauthorize=True
        self.commit_note(reason+REAUTHORIZE,alert=True)
        if prior:self.detail+='\n\n'+prior

    def connect(self):
        if self.poll:
            if self.action not in (None,'status'):return
            self.disconnect('本次读取结束后停止轮询' if self.action else '已停止轮询。可在机身关闭「USB 联机」。')
        elif not self.action:
            self.reauthorize=False
            self.poll=True
            self.status={}
            self.index=None
            self.code=''
            self.commit_note('正在连接 EOS 700D')
            self.start('status')

    def switch(self,b):
        if not self.poll and not self.action:
            self.backend=b
            self.dirty=True

    def finished(self,error,result):
        action=self.action
        self.action=None
        self.progress=None
        self.dirty=True
        self.next_poll=time.monotonic()+2
        if action=='status' and not self.poll:
            self.commit_note('已停止轮询。可在机身关闭「USB 联机」。')
            return
        if error:
            if action!='offline':self.disconnect()
            self.commit_note(f'{ACTIONS[action]}失败 · {result}',alert=True)
            return
        initial=not self.status
        if (action=='status' or result.get('status')) and self.poll:
            self.status=result['status']
            # Bulk transfers return the state sampled before file I/O.
            self.last_update=time.monotonic() if action=='status' else self.started
        if action=='status':
            if not self.status.get('token') or not remaining(self.status,self.last_update):
                self.end_lease(had_access=not initial)
                return
            if initial:self.commit_note('已识别 EOS 700D，每 2 秒读取一次状态。断开可停止轮询。')
            follow,self.followup=self.followup,None
            if follow:
                self.draw()
                if follow in self.controls:self.controls[follow][-1]()
            return
        if action in ('logs','offline'):
            self.rows=[history_row(r) for r in reversed(result.get('rows',[])) if isinstance(r,dict)]
            self.feed='logs' if action=='logs' else result.get('feed','sample')
            self.offset=0
            self.index=0 if self.rows else None
        msg=result.get('message') or ACTIONS[action]+'完成'
        self.commit_note(msg,path=result.get('path'))
        if action in WRITES and result.get('code'):
            self.code=str(result['code']).strip().lower()
            if not re.fullmatch('[0-9a-f]{12}',self.code):
                self.code=''
                self.disconnect()
                self.commit_note('未收到有效的 12 位校验码，请勿在相机上安装。',alert=True)
                return
            self.poll=False
            self.status={}
            if self.rows and self.index is None:self.index=self.offset
            
            self.detail='已自动断开连接。请拔线，进入「调试 → USB 更新」，按 SET 核对 12 位码。相同才在 30 秒内再按 SET。等待 Restart 出现后关机重启。\n\n'+self.detail
            if result.get('changes'):
                self.detail+='\n\n更新差异\n'+'\n'.join(result['changes'])
        if action in ('compare',*WRITES) and not self.closing:
            self.draw()
            self.details()

    def tick(self):
        for _ in range(80):
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=='progress':
                self.progress=value
                self.dirty=True
            else:self.finished(kind=='error',value)
        if self.closing and not self.action:
            self.root.destroy()
            return
        if self.poll and self.status:
            ttl=remaining(self.status,self.last_update)
            if self.display_ttl!=ttl:
                self.display_ttl=ttl
                self.dirty=True
            if not ttl and not self.action:
                self.end_lease()
        if self.poll and not self.modal and not self.action and time.monotonic()>=self.next_poll:
            self.start('status')
        if self.dirty:self.draw()
        self.root.after(80,self.tick)

    def close(self):
        if self.modal:return
        if self.action not in (None,'status','offline'):
            self.progress=(0,0,'请等传输结束后关闭窗口。')
            self.dirty=True
            self.root.bell()
            return
        self.closing=True
        self.poll=False
        if not self.action:self.root.destroy()

    def choose(self,restore=False):
        self.modal=True
        try:
            return filedialog.askdirectory(parent=self.root,mustexist=True,
                 title='选择 Studio Link 备份目录' if restore else '选择包含 autoexec.bin 和 ML 的发布目录')
        finally:self.modal=False

    def choose_source(self):
        if self.action:return
        value=self.choose()
        if value:
            self.source=Path(value)
            self.commit_note('已选择本地程序目录',path=self.source)
            self.dirty=True

    def maintenance(self,action):
        if self.action or not self.ready(True):return
        source=self.source
        if action=='restore':
            value=self.choose(True)
            if not value:return
            source=Path(value)
        label=ACTIONS[action]
        self.modal=True
        try:
            answer=messagebox.askokcancel('确认'+label,
                 f'{label}  ·  EOS 700D  /  {self.backend.upper()}\n\n'
                 f'来源  {source or "当前默认发布包"}\n\n'
                 '先备份机内程序，再替换卡上的 USB 更新暂存包。请保持供电和连接。'
                 '传输后还需在相机上核对并安装。',parent=self.root,default='cancel',icon='warning')
        finally:self.modal=False
        if answer:
            if not self.ready(True):
                self.commit_note('机身授权时间不足，未上传，请重新授权。',alert=True)
                self.dirty=True
                return
            self.code=''
            self.start(action,source)

    def details(self):
        if not self.detail or self.modal:return
        diagnostics = development_details(self.rows[self.index]) if self.index is not None and self.index<len(self.rows) else ''
        d=tk.Toplevel(self.root)
        d.title('Studio Link · 操作详情')
        d.configure(bg=CARD)
        d.transient(self.root)
        d.geometry(f'{int(540*self.s)}x{int((490 if diagnostics else 338)*self.s)}')
        if self.code:
            tk.Label(d,text='校验码   '+self.code,bg=CARD,fg=GOLD,
                     font=self.font(23,1,True),pady=12).pack(fill='x')
        area=tk.Text(d,wrap='word',font=self.font(14),bg=CARD,fg=FG,bd=0,padx=18,pady=16,highlightthickness=0)
        area.insert('1.0',(diagnostics+'\n\n' if diagnostics and not self.code else '')+self.detail)
        area.configure(state='disabled')
        tk.Button(d,text='关闭',font=self.font(14),bg=GOLD,fg=BG,bd=0,padx=20,pady=6,
                  command=d.destroy).pack(side='bottom',anchor='e',padx=16,pady=12)
        scroll=tk.Scrollbar(d,command=area.yview)
        area.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        area.pack(expand=True,fill='both')
        d.bind('<Escape>',lambda _:d.destroy())
        d.grab_set()


    def font(self,size,bold=False,mono=False):
        k=(size,bool(bold),bool(mono))
        if k not in self.fonts:
            self.fonts[k]=font.Font(root=self.root,family='Consolas' if mono else 'Microsoft YaHei UI',
                            size=-round(size*self.s),weight='bold' if bold else 'normal')
        return self.fonts[k]

    def box(self,x,y,w,h,fill,r=8,stroke=None):
        if w<=0 or h<=0:return
        r=min(r,w/2,h/2)
        if not r:
            self.c.create_rectangle(x,y,x+w,y+h,outline=stroke or '',fill=fill)
            return
        self.c.create_polygon(x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,x+w-r,y+h,
            x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y,fill=fill,outline=stroke or '',smooth=True,splinesteps=16)

    def text(self,x,y,value,size=14,color=FG,bold=False,anchor='w',width=None,mono=False):
        f=self.font(size,bold,mono)
        s=str(value).replace('\n',' ')
        if width and f.measure(s)>width*self.s:
            lo,hi=0,len(s)
            while hi>lo:
                i=(lo+hi+1)//2
                if f.measure(s[:i]+'…')<=width*self.s:lo=i
                else:hi=i-1
            s=s[:lo]+'…'
        self.c.create_text(x,y,text=s,font=f,fill=color,anchor=anchor)

    def region(self,key,x,y,w,h,fn):
        self.controls[key]=(x,y,w,h,fn)
        if self.focus==key:
            self.box(x-2,y-2,w+4,h+4,'',8,GOLD)

    def button(self,key,x,y,w,h,title,fn,enabled=True,accent=False,flat=False):
        hot=key==self.hover and enabled
        if enabled:self.region(key,x,y,w,h,fn)
        fill='#ffda8a' if hot and accent else GOLD if enabled and accent else '#373d46' if hot else '' if flat else RAISED if enabled else '#22252a'
        color=BG if accent and enabled else GOLD if enabled and flat else FG if enabled else '#858b94'
        if fill:self.box(x,y,w,h,fill,6)
        self.text(x+w/2,y+h/2,title,13,color,True,'center',w-5)

    def hit(self,event):
        ex,ey=event.x/self.s,event.y/self.s
        for k,(x,y,w,h,_) in self.controls.items():
            if x<=ex<x+w and y<=ey<y+h:return k

    def highlight(self,k):
        if k!=self.hover:
            self.hover=k
            self.c.configure(cursor='hand2' if k else '')
            self.dirty=True

    def on_motion(self,e):self.highlight(self.hit(e))
    def on_click(self,e):
        self.c.focus_set()
        self.focus=None
        self.dirty=True
        key=self.hit(e)
        if key is not None:self.activate(key)

    def activate(self,key):
        if self.action=='status' and key in ('logs','backup','compare','offline','reset','source',*WRITES):
            self.followup=key
            return
        self.controls[key][-1]()

    def scroll(self,e):
        if self.list_box[0]<=e.x/self.s<self.list_box[2] and self.list_box[1]<=e.y/self.s<self.list_box[3]:
            self.offset=max(0,min(len(self.rows)-self.capacity,self.offset+(-1 if e.delta>0 else 1)))
            self.dirty=True

    def select(self,index):
        self.index=index
        if index is not None:
            if index<self.offset:self.offset=index
            if index>=self.offset+self.capacity:self.offset=index-self.capacity+1
        self.dirty=True

    def key(self,e):
        if e.widget.winfo_toplevel()!=self.root:return
        if e.keysym in ('Tab','ISO_Left_Tab'):
            keys=list(self.controls)
            if keys:
                step=-1 if e.state&1 else 1
                pos=keys.index(self.focus) if self.focus in keys else (-1 if step>0 else 0)
                self.focus=keys[(pos+step)%len(keys)]
                self.dirty=True
            return 'break'
        if e.keysym in ('Return','space') and self.focus in self.controls:
            self.activate(self.focus)
        if e.keysym in ('Up','Down') and self.rows:
            pos=self.index if self.index is not None else self.offset-1
            self.select(max(0,min(len(self.rows)-1,pos+(1 if e.keysym=='Down' else -1))))
        if e.keysym=='Escape' and self.poll:self.select(None)

    def stripe(self,x,y,w,h,r,maximum):
        self.box(x,y,w,h,EDGE,2)
        at=x
        for key,_,color in STAGES:
            dx=min(x+w-at,max(0,as_int(r.get(key))*w/max(1,maximum)))
            if dx>1:self.box(at,y,dx-1,h,color,1)
            at+=dx
        rest=min(x+w-at,as_int(r.get('active_ms'))*w/max(1,maximum)-(at-x))
        if rest>0:self.box(at,y,rest,h,'#626a72',1)

    def header(self,w,pad):
        x=pad
        for i,col in enumerate(('#df5a37','#f08b33',GOLD)):
            self.c.create_polygon(x,23,x+11,23,x+17,44,x+6,44,fill=col)
            x+=12
        self.text(pad+55,32,'STUDIO LINK',19,FG,True)
        self.text(pad+195,34,'EOS 700D',15,DIM,False,mono=True)
        x=w-pad
        available=self.action in (None,'status')
        stopping=self.poll and available
        self.button('connect',x-115,15,115,36,'停止轮询' if stopping else '传输中' if self.poll else '连接相机',
               self.connect,available and not (self.action=='status' and not self.poll),accent=not self.poll)
        self.box(x-252,15,124,36,CARD,7,EDGE)
        for i,name in enumerate(('wpd','wia')):
            u=x-249+i*59
            if not self.poll and not self.action:self.region(name,u,18,59,30,lambda n=name:self.switch(n))
            cur=self.backend==name
            if cur or self.hover==name:self.box(u,18,59,30,RAISED,5)
            self.text(u+29,33,name.upper(),14,GOLD if cur else DIM,True,'center',mono=True)
        valid=self.poll and bool(self.status)
        label='正在连接' if self.poll and not valid else 'USB 已连接' if valid else '未连接'
        self.text(x-277,33,label,13,DIM,anchor='e')
        at=x-294-self.font(13).measure(label)/self.s
        self.box(at,29,8,8,GOOD if valid else GOLD if self.poll else MUTED,4)

    def hero(self,x,y,w,h):
        self.box(x,y,w,h,CARD,14,EDGE)
        x+=20;w-=40
        s=self.status
        live=self.index is None and self.poll
        r=self.rows[self.index] if self.index is not None and self.index<len(self.rows) else {}
        if live:
            r=dict(dec=s.get('dec_ms'),lut=s.get('lut_ms'),enc=s.get('enc_ms'))
            unlocked=bool(s.get('token') and remaining(s,self.last_update))
            title=film(s) if unlocked else '等待机身授权' if s else '读取相机状态'
            info='实时状态' if unlocked else 'USB'
        else:
            title=film(r) if r else '尚未读取记录'
            info=as_name(r) if r else '本机'
        # The tiny film-edge perforations differentiate a captured job from live telemetry.
        self.box(x,y+20,5,22,GOLD,2)
        self.text(x+15,y+30,title,20,FG,True,width=w-168)
        self.text(x+w,y+30,info,14,GOLD,True,'e',145,mono=not live and bool(r))
        if not live and r and h>=244:
            elapsed=as_int(r.get('active_ms'))+as_int(r.get('wait'))+as_int(r.get('queue'))
            label='入队至完成' if r.get('code')=='E00' else '入队至记录'
            self.text(x+w,y+53,label+'  '+secs(elapsed)+' s',12,DIM,anchor='e')
        if live:
            if not unlocked:
                self.text(x,y+h*.47,'正在等待机身响应，请保持连接。',14,DIM,width=w)
                self.text(x,y+h*.65,'接线时 PLAY 可能无响应。请等传输结束后再拔线回放。',13,MUTED,width=w)
                return
            stage=as_int(s.get('cr2')) or as_int(s.get('progress'))
            fields=[(active(s),str(stage)+'%'),('排队',str(as_int(s.get('queued')))+' 张'),
                    ('回放让出 / 恢复 / 拒绝',' / '.join(str(as_int(s.get(k))) for k in ('play','resumes','refused')))]
        else:
            fields=[('显影工作 · 秒',secs(r.get('active_ms'))),('排队 · 秒',secs(r.get('queue'))),('暂停 · 秒',secs(r.get('wait')))]
        for i,((label,value),a) in enumerate(zip(fields,[0,.36,.66])):
            xx=x+a*w
            self.text(xx,y+h*.32,label,13,DIM,width=w*.33)
            self.text(xx,y+h*.49,value,34 if i==0 else 25,FG if not i else '#dee2e6',True,width=w*.32,mono='张' not in value)
        bar=y+h*.64
        if live:
            self.box(x,bar,w,8,EDGE,4)
            self.box(x,bar,w*min(100,max(0,stage))/100,8,GOLD,4)
        else:self.stripe(x,bar,w,8,r,as_int(r.get('active_ms')))
        stages=STAGES
        if not live and r and r['rest']>=0:
            stages=(*STAGES,('rest','其他','#9399a2'))
        for i,(k,label,col) in enumerate(stages):
            xx=x+w*i/len(stages)
            if live and i==3:label='CR2 进度'
            self.box(xx,bar+24,8,8,col,2)
            self.text(xx+16,bar+28,label,13,DIM)
            value=(str(as_int(s.get('cr2')))+'%') if live and i==3 else secs(r.get(k))+(' s' if r.get(k) is not None else '')
            self.text(xx,bar+52,value,18,FG,True,mono=True)

    def history(self,x,y,w,h):
        self.box(x,y,w,h,CARD,14,EDGE)
        self.list_box=(x,y,x+w,y+h)
        x+=20;w-=40
        self.text(x,y+26,'显影记录',16,FG,True)
        label=FEEDS[self.feed]+f'  ·  {len(self.rows)} 条'
        self.text(x+83,y+27,label,12,DIM,width=w-270)
        if self.poll and self.index is not None:
            self.button('live',x+w-88,y+12,88,28,'返回实时',lambda:self.select(None),True,True)
        else:self.button('offline',x+w-98,y+12,98,28,'重读本地记录',
                         lambda:self.start('offline'),self.action in (None,'status'),flat=True)
        pos=[x,x+131,x+w-154,x+w-64,x+w]
        for i,label in enumerate(('文件','阶段用时','工作 / 秒','暂停 / 秒','结果')):
            self.text(pos[i],y+60,label,12,MUTED,anchor='w' if i<2 else 'e')
        end=y+h-13
        self.capacity=max(1,int((h-88)/29))
        self.offset=max(0,min(self.offset,len(self.rows)-self.capacity))
        rh=min(44,(h-88)/max(1,min(len(self.rows),self.capacity)))
        top=y+75
        if not self.rows:
            self.text(x+w/2,(top+end)/2,'下载机身日志，或重读本地记录。',14,DIM,anchor='center')
            return
        visible=self.rows[self.offset:self.offset+self.capacity]
        maximum=max(as_int(r.get('active_ms')) for r in visible)
        for offset,row in enumerate(visible):
            idx=offset+self.offset
            yy=top+offset*rh
            key='row'+str(idx)
            self.region(key,x-10,yy,w+20,rh,lambda j=idx:self.select(j))
            chosen=self.index==idx
            if chosen or self.hover==key:self.box(x-10,yy,w+20,rh-1,'#353127' if chosen else RAISED,6)
            yy+=rh/2
            self.text(x,yy,as_name(row),14,GOLD if chosen else FG,chosen,width=124,mono=True)
            self.stripe(pos[1],yy-4,max(32,w-368),8,row,maximum)
            for i,k in enumerate(('active_ms','wait')):
                self.text(pos[i+2],yy,secs(row.get(k)),14,FG if not i else DIM,False,'e',75,True)
            code=row.get('code','—')
            self.text(pos[4],yy,code,14,GOOD if code=='E00' else BAD,True,'e',54,True)
        if len(self.rows)>self.capacity:
            area=end-top
            self.box(x+w+12,top+area*self.offset/len(self.rows),3,area*self.capacity/len(self.rows),MUTED,1)


    def sidebar(self,x,y,w,h):
        self.box(x,y,w,h,CARD,14,EDGE)
        x+=17;w-=34
        s=self.status
        ttl=remaining(s,self.last_update)
        unlocked=bool(s.get('token') and ttl)
        title=('已授权上传' if s.get('write') else '仅读取') if unlocked else (
            '需重新授权' if self.reauthorize or s else '未连接')
        self.text(x,y+27,'机身',16,FG,True)
        self.text(x+w,y+27,title,13,GOLD if unlocked else DIM,True,'e')
        if unlocked:
            power=as_int(s.get('battery'))
            self.text(x,y+58,s.get('build','—'),14,DIM,True,width=w*.55,mono=True)
            self.text(x+w,y+58,'电量'+('正常' if power>=2 else '偏低' if power==1 else '低'),13,GOOD if power>=2 else BAD,False,'e')
            self.text(x,y+82,'长期授权 · 所有 USB 主机' if remembered(s) else '授权剩余  '+clock(ttl),12,GOLD if remembered(s) else MUTED)
            self.text(x+w,y+82,'正忙' if s.get('busy') else '可传输',12,DIM,anchor='e')
        elif self.reauthorize:
            self.text(x,y+56,'已停止轮询，请先拔掉数据线。',13,DIM,width=w)
            self.text(x,y+80,'机身「调试 → USB 联机」选 Read 再接线。',12,MUTED,width=w)
        elif self.poll:
            self.text(x,y+56,'请等待当前通信结束。',13,DIM,width=w)
        else:
            self.text(x,y+56,'先在机身开启「调试 → USB 联机」',13,DIM,width=w)
            self.text(x,y+80,'选择 Read，再插入数据线。',12,MUTED,width=w)
        self.box(x,y+102,w,1,EDGE,0)
        # Reserve space for the two-line permission hint at short desktop heights.
        gap=max(7,min(14,(h-389)/10))
        bh=max(30,min(43,(h-251-gap*7)/5))
        at=y+116
        ok=self.action in (None,'status')
        can=self.ready() and ok
        put=self.ready(True) and ok
        self.button('logs',x,at,w,bh,'下载日志',lambda:self.start('logs'),can,True)
        at+=bh+gap
        self.button('backup',x,at,(w-gap)/2,bh,'备份版本',lambda:self.start('backup'),can)
        self.button('compare',x+(w+gap)/2,at,(w-gap)/2,bh,'比较差异',lambda:self.start('compare',self.source),can)
        at+=bh+gap+5
        self.box(x,at,w,1,EDGE,0)
        self.text(x,at+25,'程序维护',15,FG,True)
        if self.source:
            self.button('reset',x+w-77,at+11,77,27,'恢复默认',self.reset_source,ok,flat=True)
        at+=47
        self.text(x,at,Path(self.source).name if self.source else '默认发布包',13,DIM,width=w-65)
        self.button('source',x+w-58,at-14,58,28,'选择…',self.choose_source,ok,flat=True)
        at+=24
        for key in WRITES:
            self.button(key,x,at,w,bh,ACTIONS[key]+'…',lambda k=key:self.maintenance(k),put)
            at+=bh+gap
        if self.reauthorize:
            hint='联机时 PLAY 可能无响应。'
        elif unlocked and as_int(s.get('battery'))<2:
            hint='电量不足，暂停上传。'
        elif s.get('write') and ttl<45:
            hint='授权不足 45 秒，请重新授权。'
        elif s.get('busy'):
            hint='相机正忙，只能读取状态。'
        elif not s.get('write'):
            hint='上传需要机身授权和充足电量。'
        else:
            hint='请先备份，保持相机供电稳定。'
        if unlocked and y+h-44-at>31:
            self.text(x,at+11,'运行 '+clock(as_int(s.get('uptime_ms'))//1000),12,DIM)
            self.text(x+w,at+11,'接收 '+str(as_int(s.get('received'))//1024)+' KiB',12,DIM,anchor='e')
        elif not unlocked and y+h-44-at>31:
            self.text(x,at+11,'若无法连接，请先退出 EOS Utility。',12,DIM,width=w)
        self.text(x,max(at+4,y+h-44),hint,12,MUTED,width=w)
        caution='传输结束后，停止轮询并拔线再按 PLAY。' if unlocked and not s.get('write') else '上传后需回机身核对校验码。'
        self.text(x,max(at+23,y+h-23),caution,12,MUTED,width=w)

    def reset_source(self):
        self.source=None
        self.commit_note('已恢复默认发布包')
        self.dirty=True

    def footer(self,w,h,pad):
        y=h-27
        busy=self.action not in (None,'status')
        if busy:
            done,total,label=self.progress or (0,0,ACTIONS[self.action])
            ratio=max(0,min(1,done/total)) if total else 0
            self.text(pad,y,label,13,DIM,width=w-2*pad-240)
            self.box(w-pad-215,y-3,153,6,EDGE,3)
            self.box(w-pad-215,y-3,153*ratio,6,GOLD,3)
            self.text(w-pad,y,f'{ratio:.0%}' if total else '…',14,GOLD,True,'e',mono=True)
            return
        x=pad
        if self.code:
            self.text(x,y,'校验码',13,DIM)
            self.text(x+49,y,self.code,17,GOLD,True,mono=True)
            x+=183
        self.text(x,y,self.note,13,BAD if self.alert else DIM,width=w-x-pad-95)
        if self.detail:
            job = not self.code and self.index is not None and self.index<len(self.rows) and 'jp30' in self.rows[self.index]
            self.button('details',w-pad-82,y-14,82,28,'显影详情' if job else '查看详情',self.details,flat=True)

    def draw(self):
        w=self.c.winfo_width()/self.s
        h=self.c.winfo_height()/self.s
        if w<300 or h<250:return
        self.dirty=False
        self.c.delete('all')
        self.controls.clear()
        pad=24 if w>1000 else 18
        rail=min(336,max(274,w*.292))
        top=68
        height=h-top-52
        left=w-2*pad-rail-16
        upper=max(211,min(270,height*.46))
        self.header(w,pad)
        self.hero(pad,top,left,upper)
        self.history(pad,top+upper+14,left,height-upper-14)
        self.sidebar(w-pad-rail,top,rail,height)
        self.footer(w,h,pad)
        self.c.scale('all',0,0,self.s,self.s)

def main():
    if os.name=='nt':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError,OSError):pass
    root=tk.Tk()
    Desktop(root)
    root.mainloop()

if __name__=='__main__':main()

