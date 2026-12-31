#Requires -Version 5.1
# Local Canon SDK. Inspection and preview never send commands. No property writes.
# The default only checks the installed runtime and compiles declarations.
param([switch]$ReadCamera, [ValidateRange(1,9999)][int]$Frame,
      [ValidateRange(100,999)][int]$Folder=100, [string]$OutputDirectory, [switch]$Preview,
      [switch]$SingleCapture)
$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4) {throw 'Run with SysWOW64\WindowsPowerShell\v1.0\powershell.exe'}
$dll = 'C:\Program Files (x86)\Canon\EOS Lens Registration Tool\EDSDK.dll'
$sig = Get-AuthenticodeSignature -LiteralPath $dll
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '^CN=Canon Inc\.,') {
    throw 'A verified local Canon runtime is required.'
}
Add-Type -TypeDefinition @'
using System;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Text;
public static class CanonLab {
    public static byte[] PreviewBytes;
    const string Lib=@"C:\Program Files (x86)\Canon\EOS Lens Registration Tool\EDSDK.dll";
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr LoadLibraryEx(string name,IntPtr file,uint flags);
    [DllImport(Lib)] static extern uint EdsInitializeSDK();
    [DllImport(Lib)] static extern uint EdsTerminateSDK();
    [DllImport(Lib)] static extern uint EdsGetCameraList(out IntPtr list);
    [DllImport(Lib)] static extern uint EdsGetChildCount(IntPtr list,out uint count);
    [DllImport(Lib)] static extern uint EdsGetChildAtIndex(IntPtr list,int index,out IntPtr camera);
    [DllImport(Lib)] static extern uint EdsOpenSession(IntPtr camera);
    [DllImport(Lib)] static extern uint EdsCloseSession(IntPtr camera);
    [DllImport(Lib)] static extern uint EdsGetPropertyData(IntPtr camera,uint prop,int param,uint size,[Out] byte[] value);
    [DllImport(Lib)] static extern uint EdsRelease(IntPtr obj);
    [DllImport(Lib)] static extern uint EdsGetDirectoryItemInfo(IntPtr item,[Out] byte[] info);
    [DllImport(Lib)] static extern uint EdsCreateMemoryStream(ulong size,out IntPtr stream);
    [DllImport(Lib)] static extern uint EdsDownload(IntPtr item,ulong size,IntPtr stream);
    [DllImport(Lib)] static extern uint EdsDownloadComplete(IntPtr item);
    [DllImport(Lib)] static extern uint EdsDownloadCancel(IntPtr item);
    [DllImport(Lib)] static extern uint EdsGetPointer(IntPtr stream,out IntPtr ptr);
    [DllImport(Lib)] static extern uint EdsGetLength(IntPtr stream,out ulong length);
    [DllImport(Lib)] static extern uint EdsSendCommand(IntPtr camera,uint command,int param);
    static void Check(uint result,string what) {
        if(result!=0) throw new InvalidOperationException(what+" error 0x"+result.ToString("X8"));
    }
    static string Number(IntPtr camera,uint prop) {
        byte[] v=new byte[4];
        uint r=EdsGetPropertyData(camera,prop,0,4,v);
        return r==0 ? BitConverter.ToUInt32(v,0).ToString() : "unavailable";
    }
    static void CopyImage(IntPtr item,string name,ulong size,string dest) {
        if(size<1024 || size>67108864) throw new InvalidOperationException("Invalid file size");
        IntPtr stream;
        Check(EdsCreateMemoryStream(0,out stream),"Stream");
        try {
            uint rc=EdsDownload(item,size,stream);
            if(rc!=0) { EdsDownloadCancel(item); Check(rc,"Read image"); }
            Check(EdsDownloadComplete(item),"Confirm image transfer");
            IntPtr raw;
            ulong length;
            Check(EdsGetLength(stream,out length),"Image length");
            Check(EdsGetPointer(stream,out raw),"Image bytes");
            if(length!=size || raw==IntPtr.Zero) throw new InvalidOperationException("Short read");
            byte[] data=new byte[(int)size];
            Marshal.Copy(raw,data,0,data.Length);
            if(dest=="|") {
                if(PreviewBytes!=null) throw new InvalidOperationException("Ambiguous JPEG");
                PreviewBytes=data;
                return;
            }
            using(var f=new System.IO.FileStream(System.IO.Path.Combine(dest,name),
                  System.IO.FileMode.CreateNew,System.IO.FileAccess.Write)) {
                f.Write(data,0,data.Length);
                f.Flush(true);
            }
        } finally { EdsRelease(stream); }
    }
    static void List(IntPtr parent,int depth,string dir,string id,string dest,StringBuilder log) {
        uint count;
        Check(EdsGetChildCount(parent,out count),"List");
        if(count>10000 || (depth==0 && count!=1)) throw new InvalidOperationException("Unexpected directory");
        for(int i=(int)count-1;i>=0;i--) {
            IntPtr item;
            Check(EdsGetChildAtIndex(parent,i,out item),"Child");
            try {
                if(depth==0) { List(item,1,dir,id,dest,log); continue; }
                byte[] info=new byte[512];
                Check(EdsGetDirectoryItemInfo(item,info),"Photo info");
                string name=Encoding.ASCII.GetString(info,20,256).Split('\0')[0].ToUpperInvariant();
                if(BitConverter.ToInt32(info,8)!=0) {
                    if((depth==1 && name=="DCIM") || (depth==2 && name==dir))
                        List(item,depth+1,dir,id,dest,log);
                } else if(depth==3 && (name==id+".JPG" || (dest!="|" && name==id+".CR2"))) {
                    ulong size=BitConverter.ToUInt64(info,0);
                    log.AppendFormat(" | {0} {1}",name,size);
                    if(!String.IsNullOrEmpty(dest)) CopyImage(item,name,size,dest);
                }
            } finally { EdsRelease(item); }
        }
    }
    // A single, process-local diagnostic word in a parent-owned page. No
    // approval, filenames, properties, images or camera commands travel here.
    static MemoryMappedViewAccessor Trace() {
        string key=Environment.GetEnvironmentVariable("STUDIO_700D_PHASE");
        Guid id;
        if(!Guid.TryParseExact(key,"N",out id)) return null;
        try {
            using(var page=MemoryMappedFile.OpenExisting(@"Local\Studio700D_"+id.ToString("N"),MemoryMappedFileRights.ReadWrite))
                return page.CreateViewAccessor(0,4,MemoryMappedFileAccess.ReadWrite);
        } catch(Exception) { return null; }
    }
    static void Mark(MemoryMappedViewAccessor trace,int phase,int request) {
        if(trace==null) return;
        try { trace.Write(0,0x35350000 | (request<<8) | phase); }
        catch(Exception) {} // Diagnostics must not affect SDK cleanup.
    }
    public static string Inspect(int folder,int frame,string dest,long deadline) {
        using(var trace=deadline>0 ? Trace() : null)
            return InspectCore(folder,frame,dest,deadline,trace);
    }
    static string InspectCore(int folder,int frame,string dest,long deadline,MemoryMappedViewAccessor trace) {
        int request=0;
        Mark(trace,1,request);
        if(LoadLibraryEx(Lib,IntPtr.Zero,0x900)==IntPtr.Zero)
            throw new InvalidOperationException("Cannot load installed SDK");
        IntPtr list=IntPtr.Zero,camera=IntPtr.Zero;
        bool opened=false;
        Check(EdsInitializeSDK(),"Initialize");
        try {
            Mark(trace,2,request);
            Check(EdsGetCameraList(out list),"CameraList");
            uint count;
            Check(EdsGetChildCount(list,out count),"Count");
            if(count!=1) throw new InvalidOperationException("Expected a single camera");
            Check(EdsGetChildAtIndex(list,0,out camera),"Camera");
            Mark(trace,3,request);
            Check(EdsOpenSession(camera),"Open");
            opened=true;
            Mark(trace,4,request);
            byte[] name=new byte[256];
            Check(EdsGetPropertyData(camera,2,0,256,name),"Model");
            string model=Encoding.ASCII.GetString(name).TrimEnd('\0');
            if(model!="Canon EOS 700D") throw new InvalidOperationException("Unexpected camera");
            if(deadline>0) {
                uint ae,left;
                Mark(trace,5,request);
                if(frame!=0 || !String.IsNullOrEmpty(dest) || Number(camera,11)!="1" ||
                   !UInt32.TryParse(Number(camera,0x400),out ae) || ae>3 || Number(camera,0x401)!="0" ||
                   !UInt32.TryParse(Number(camera,0x40a),out left) || left<2 || left>999999 ||
                   deadline<DateTime.UtcNow.Ticks || deadline>DateTime.UtcNow.AddSeconds(8).Ticks)
                    throw new InvalidOperationException("Capture conditions or deadline changed");
                request=1;
                Mark(trace,6,request);
                uint rc=EdsSendCommand(camera,0,0);
                request=rc==0 ? 2 : 3;
                Mark(trace,7,request);
                System.Threading.Thread.Sleep(2800);
                Check(rc,"One Canon exposure request");
                return "CANON_CAPTURE_DISPATCHED";
            }
            StringBuilder log=new StringBuilder();
            if(frame>0) {
                List(camera,0,folder.ToString()+"CANON","IMG_"+frame.ToString("D4"),dest,log);
                if(log.Length==0) throw new InvalidOperationException("No matching image in camera directory");
            }
            return model+" | SaveTo="+Number(camera,11)+" | AE="+Number(camera,0x400)+
                " | Drive="+Number(camera,0x401)+" | AvailableShots="+Number(camera,0x40a)+log.ToString();
        } finally {
            if(opened) {
                Mark(trace,8,request);
                EdsCloseSession(camera);
            }
            Mark(trace,9,request);
            if(camera!=IntPtr.Zero) EdsRelease(camera);
            if(list!=IntPtr.Zero) EdsRelease(list);
            Mark(trace,10,request);
            EdsTerminateSDK();
            Mark(trace,11,request);
        }
    }
}
'@
if ($SingleCapture) {
    if ($ReadCamera -or $Preview -or $OutputDirectory -or $Frame -or -not [Console]::IsInputRedirected) {
        throw 'Invalid capture session'
    }
    $approval=[Console]::ReadLine()
    if ($approval -notmatch '^STUDIO_ONE_700D ([0-9]{18})$') {throw 'Missing desktop confirmation'}
    $until=[long]$Matches[1]
    if ($until -le [DateTime]::UtcNow.Ticks) {throw 'Expired desktop confirmation'}
    [CanonLab]::Inspect(0,0,'',$until)
    exit 0
}
if ($Preview) {
    if (-not $ReadCamera -or -not $Frame -or $OutputDirectory -or -not [Console]::IsOutputRedirected) {
        throw 'Preview expects a frame and a private output pipe'
    }
    [void][CanonLab]::Inspect($Folder,$Frame,'|',0)
    $bytes=[CanonLab]::PreviewBytes
    if (-not $bytes) {throw 'JPEG unavailable'}
    [Console]::OpenStandardOutput().Write($bytes,0,$bytes.Length)
    exit 0
}
if ($OutputDirectory) {
    if (-not $ReadCamera -or -not $Frame) {throw 'Specify -ReadCamera and -Frame'}
    $dir = Get-Item -LiteralPath $OutputDirectory
    if (-not $dir.PSIsContainer -or $dir.PSDrive.Name -ne 'D' -or $dir.LinkType) {throw 'Select a local project folder on drive D'}
    $OutputDirectory=$dir.FullName
}
if ($ReadCamera) { [CanonLab]::Inspect($Folder,$Frame,$OutputDirectory,0) }
else { 'Verified Canon runtime. No camera opened.' }
