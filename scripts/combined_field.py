"""Released EXE benchmark. Execute only in an isolated GitHub Windows VM."""
import base64, ctypes, hashlib, json, os, platform, subprocess, sys, time, traceback, urllib.request
from pathlib import Path
assert sys.platform == 'win32' and os.environ.get('GITHUB_ACTIONS') == 'true'
ROOT = Path.cwd()
CACHE = ROOT/'combined-cache'
OUT = ROOT/'combined-evidence'
CACHE.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=False)
EXE = CACHE/'soundgeo-0.4.0-alpha.7-windows-x64.exe'
EXPECTED = '3772efdb01ce2e61b7006cfa23c04cc0b351fde8a6b26ef6e5eac161c1cf9684'
MEDIA = CACHE/'recording.mkv'
MEDIA_SHA = '0e645eb9b90f7210a6ae9a84c3a1bfa4bacbde80fec916f15fe1a1841589e5ed'
PROFILE = CACHE/'Isolated Profile'
PROFILE.mkdir(exist_ok=True)
os.environ['LOCALAPPDATA'] = str(PROFILE)
os.environ['PATH'] = str(Path(os.environ['SystemRoot'])/'System32')
PROOF = {'release':'v0.4.0-alpha.7','source_commit':'ea2c524ba85de85a7ed709a500a1850c4ea4997a',
         'exe_sha256':EXPECTED,'media_sha256':MEDIA_SHA,'execution':'GitHub Windows VM',
         'platform':platform.platform(),'camera_coordinates_supplied':False,'recording_clock_supplied':False,
         'possible_date':'2026-11-22','frames':3,'runs':[]}

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def save():
    (OUT/'run.json').write_text(json.dumps(PROOF,indent=2)+'\n',encoding='utf-8')

def download(url,path):
    request=urllib.request.Request(url,headers={'User-Agent':'SoundGeo-public-release-benchmark'})
    with urllib.request.urlopen(request,timeout=120) as response,path.open('xb') as f:
        while chunk:=response.read(1024*1024):f.write(chunk)

def run(name,args,timeout=300,allowed=(0,)):
    start=time.monotonic()
    print('Starting '+name,flush=True)
    with (OUT/(name+'.log')).open('x',encoding='utf-8') as log:
        process=subprocess.Popen([str(x) for x in args],stdout=log,stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                elapsed=time.monotonic()-start
                if elapsed>timeout:raise TimeoutError(name+' exceeded its recorded limit')
                print(json.dumps({'stage':name,'elapsed_s':round(elapsed),'log_bytes':log.tell()}),flush=True)
                time.sleep(30)
            code=process.returncode
        except BaseException:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True)
            raise
    PROOF['runs'].append({'stage':name,'exit_code':code,'elapsed_s':time.monotonic()-start})
    save()
    if code not in allowed:raise RuntimeError(name+' failed; preserved log: '+(OUT/(name+'.log')).read_text(encoding='utf-8',errors='replace')[-4000:])

def view_scene(path):
    # Use the real released desktop's report viewer. No inference rerun or altered report.
    with (OUT/'desktop-scene.log').open('x',encoding='utf-8') as log:
        gui=subprocess.Popen([str(EXE),'view-scene',str(path)],stdout=log,stderr=subprocess.STDOUT)
        try:
            time.sleep(30)
            assert gui.poll() is None
            ps=ROOT/'scripts/combined_capture.ps1'
            subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-File',str(ps),str(OUT)],check=True,timeout=60)
        finally:
            subprocess.run(['taskkill','/PID',str(gui.pid),'/T','/F'],capture_output=True)
            gui.wait(timeout=30)


def main():
    import msvcrt, threading
    assert EXE.exists() and sha(EXE)==EXPECTED
    assert MEDIA.exists() and sha(MEDIA)==MEDIA_SHA
    temporary=ROOT/'diagnostic-temp'
    temporary.mkdir(exist_ok=False)
    os.environ['TEMP']=str(temporary)
    os.environ['TMP']=str(temporary)
    held={}
    stopped=threading.Event()
    create=ctypes.windll.kernel32.CreateFileW
    create.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]
    create.restype=ctypes.c_void_p
    def retain():
        while not stopped.wait(.05):
            for p in temporary.rglob('*'):
                if p in held or len(held)>=64 or not p.is_file():continue
                if p.name not in ('stdout.txt','stderr.txt','frame-1.png','frame-2.png','frame-3.png'):continue
                # Deny deletion while allowing reads/writes. Preserve unmodified
                # helper output for diagnosis after the app validates it.
                handle=create(str(p),0x80000000,3,None,3,0x80,None)
                if handle not in (None,ctypes.c_void_p(-1).value):
                    held[p]=os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY),'rb')
    thread=threading.Thread(target=retain,daemon=True)
    thread.start()
    try:
        run('scene-clues',[EXE,'scene-clues','--input',MEDIA,'--frames','3','--threads','2','--cache',CACHE/'vision-models','--country','ALL','--output',OUT/'scene.json'],timeout=4200,allowed=(0,1))
    finally:
        stopped.set();thread.join(timeout=10)
        captures=[]
        for i,(p,stream) in enumerate(held.items()):
            try:
                stream.seek(0);data=stream.read(10*1024*1024)
                destination=OUT/('captured-'+str(i)+'-'+p.name)
                destination.write_bytes(data)
                captures.append({'temporary_relative_path':str(p.relative_to(temporary)),'file':destination.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
            finally:stream.close()
        PROOF['diagnostic_captures']=captures
        PROOF['diagnostic_scope']='Same public EXE, media, frames, sampler and models. Read handles kept temporary helper logs and frames from deletion; generated content and validation were not altered.'
        PROOF['scene_report_exists']=(OUT/'scene.json').exists()
        PROOF['status']='diagnostic_complete'
        save()
    assert any(x['file'].endswith('stdout.txt') and x['bytes']>0 for x in captures)
try:main()
except BaseException as error:
    PROOF['status']='failed';PROOF['error']=str(error);save()
    (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    raise
