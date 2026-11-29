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
    if not EXE.exists():download('https://github.com/Donovoi/soundgeo/releases/download/v0.4.0-alpha.7/'+EXE.name,EXE)
    assert sha(EXE)==EXPECTED
    run('version',[EXE,'--version'])
    extracted=ROOT/'Extracted Public Release'
    run('extract',[EXE,'--portable-extract',extracted])
    product,=extracted.iterdir()
    build=json.loads((product/'BUILD.json').read_text(encoding='utf-8'))
    assert build['source_commit']==PROOF['source_commit']
    PROOF['bundled_build']=build
    if not MEDIA.exists():
        transfer=json.loads((ROOT/'scripts/combined_transfer.json').read_text())
        download(transfer['url'],MEDIA)
    assert sha(MEDIA)==MEDIA_SHA and MEDIA.stat().st_size==139913535
    PROOF['media_bytes']=MEDIA.stat().st_size
    # Only a generically named video is passed to the app; source metadata is held by evaluator.
    run('audio-check',[EXE,'check-audio','--input',MEDIA,'--output',OUT/'audio-check.json','--require-searchable'],timeout=600,allowed=(0,3))
    run('scene-clues',[EXE,'scene-clues','--input',MEDIA,'--frames','3','--threads','2','--cache',CACHE/'vision-models','--country','ALL','--output',OUT/'scene.json'],timeout=4200)
    report=json.loads((OUT/'scene.json').read_text(encoding='utf-8'))
    assert report['media_sha256']==MEDIA_SHA
    for frame in report['frames']:
        data=base64.b64decode(frame['png_base64'])
        assert hashlib.sha256(data).hexdigest()==frame['sha256']
        (OUT/('frame-'+str(frame['number'])+'.png')).write_bytes(data)
    PROOF['scene_status']=report['status']
    PROOF['status']='awaiting_visual_review_before_aircraft_search'
    PROOF['flight_cache_empty']=not (PROFILE/'SoundGeo/flight-data').exists()
    save()
    view_scene(OUT/'scene.json')
    assert sha(EXE)==EXPECTED and sha(MEDIA)==MEDIA_SHA
    save()

try:main()
except BaseException as error:
    PROOF['status']='failed';PROOF['error']=str(error);save()
    (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    raise
