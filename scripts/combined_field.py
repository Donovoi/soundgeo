"""Released EXE benchmark. Execute only in an isolated GitHub Windows VM."""
import base64, ctypes, hashlib, json, os, platform, subprocess, sys, time, traceback, urllib.request
from pathlib import Path
assert sys.platform == 'win32' and os.environ.get('GITHUB_ACTIONS') == 'true'
ROOT = Path.cwd()
CACHE = ROOT/'combined-cache'
OUT = ROOT/'combined-evidence'
CACHE.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=False)
EXE = ROOT/'candidate-release/soundgeo-0.4.0-alpha.8-windows-x64.exe'
EXPECTED = '55a3f37ec5f2e8306d82eb80400b7c6c643f0ffd4c12fd6240eeb7f702e33fa8'
MEDIA = CACHE/'recording.mkv'
MEDIA_SHA = '0e645eb9b90f7210a6ae9a84c3a1bfa4bacbde80fec916f15fe1a1841589e5ed'
PROFILE = CACHE/'Isolated Profile'
PROFILE.mkdir(exist_ok=True)
os.environ['LOCALAPPDATA'] = str(PROFILE)
os.environ['PATH'] = str(Path(os.environ['SystemRoot'])/'System32')
PROOF = {'release':'v0.4.0-alpha.8 CI candidate, not yet published','source_commit':'9340fd6aec856789c16bcd4b2d64b3b838a15fb6',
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
    next_heartbeat=start
    print('Starting '+name,flush=True)
    logfile=OUT/(name+'.log')
    with logfile.open('x',encoding='utf-8') as log:
        process=subprocess.Popen([str(x) for x in args],stdout=log,stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                now=time.monotonic()
                elapsed=now-start
                if elapsed>timeout:raise TimeoutError(name+' exceeded its recorded limit')
                if now>=next_heartbeat:
                    print(json.dumps({'stage':name,'elapsed_s':round(elapsed),'log_bytes':logfile.stat().st_size}),flush=True)
                    next_heartbeat=now+30
                time.sleep(0.25)
            code=process.returncode
        except BaseException:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True)
            raise
    PROOF['runs'].append({'stage':name,'exit_code':code,'elapsed_s':time.monotonic()-start})
    save()
    if code not in allowed:raise RuntimeError(name+' failed; preserved log: '+logfile.read_text(encoding='utf-8',errors='replace')[-4000:])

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
    assert EXE.exists(), 'Qualified candidate artifact missing'
    assert sha(EXE)==EXPECTED
    run('version',[EXE,'--version'])
    receipt=json.loads((ROOT/'candidate-release/validation-windows-x64.json').read_text(encoding='utf-8'))
    assert receipt['archive_sha256']==EXPECTED and receipt['source_commit']==PROOF['source_commit']
    assert receipt['source_tree']=='7d62232e83f260dd113b961b4e18dff1fee3f1b8' and receipt['passed']
    PROOF['qualification_receipt']=receipt
    import shutil
    PROOF['disk_before_scene']=shutil.disk_usage(ROOT)._asdict()
    PROOF['candidate_ci_run']=46255576979
    PROOF['candidate_artifact_id']=15308983670
    assert MEDIA.exists(), 'Exact frozen media cache required'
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
    PROOF['disk_after_scene']=shutil.disk_usage(ROOT)._asdict()
    PROOF['scene_status']=report['status']
    PROOF['mapped_areas_available']=bool(report['places'])
    PROOF['place_lookup_incomplete']=bool(report['interpretation']['hypotheses']) and not report['places'] and report.get('gazetteer_sha256') is None
    PROOF['status']=('awaiting_visual_review_before_aircraft_search' if PROOF['mapped_areas_available'] else
                     'visual_clues_retained_but_place_lookup_incomplete' if PROOF['place_lookup_incomplete'] else
                     'visual_stage_complete_without_mapped_area')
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
