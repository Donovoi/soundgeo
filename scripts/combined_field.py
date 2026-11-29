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
    import math
    assert sha(EXE)==EXPECTED and sha(MEDIA)==MEDIA_SHA
    run('version',[EXE,'--version'])
    review=json.loads((ROOT/'scripts/combined_review.json').read_text(encoding='utf-8'))
    assert review['reviewed'] and review['scope']=='manual_recovery_after_visual_report_failure'
    place=review['place']
    radius=50.
    angle=radius/6371.
    dlat=math.degrees(angle)
    dlon=math.degrees(math.asin(math.sin(angle)/math.cos(math.radians(place['latitude']))))
    bounds={'south':place['latitude']-dlat,'north':place['latitude']+dlat,'west':place['longitude']-dlon,'east':place['longitude']+dlon}
    flight=CACHE/'flight-manual-recovery-v1'
    assert not flight.exists()
    PROOF.update({'visual_review':review,'flight_cache_empty_before':True,'workflow':'Manual recovery after released visual report failed. Reviewed raw hypothesis and original model frames; broad manual bounds supplied, no valid visual report or visual_prior fabricated.'})
    job={'media':str(MEDIA),'bounds':bounds,'analysis_method':'passage_timing','ground_m':0,'ground_datum':'egm96','offline':False,'archive':{'date_from':'2026-11-22','date_to':None,'cache':str(flight),'provider':'webtrak_lax'},'search_threads':2}
    (OUT/'initial-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
    save()
    run('default-grid-analysis',[EXE,'analyze','--config',OUT/'initial-job.json','--output',OUT/'default-grid-report.json','--require-unambiguous'],timeout=5400,allowed=(0,1,3,4))
    PROOF['flight_cache_after_initial']=[{'name':str(p.relative_to(flight)),'bytes':p.stat().st_size} for p in flight.rglob('*') if p.is_file()]
    for i,manifest in enumerate(flight.rglob('provider-manifest.json')):
        (OUT/('provider-'+str(i)+'-manifest.json')).write_bytes(manifest.read_bytes())
    save()
    result_path=OUT/'default-grid-report.json'
    if not result_path.exists():
        log=(OUT/'default-grid-analysis.log').read_text(encoding='utf-8',errors='replace')
        assert 'Timing grid exceeds its point budget' in log, 'Unexpected baseline failure; do not silently adjust inputs'
        PROOF['default_grid_failure_confirmed']=True
        job['timing_options']={'grid_m':500.}
        (OUT/'supported-grid-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
        run('supported-grid-analysis',[EXE,'analyze','--config',OUT/'supported-grid-job.json','--output',OUT/'report.json','--require-unambiguous'],timeout=5400,allowed=(0,3,4))
        result_path=OUT/'report.json'
    else:
        (OUT/'report.json').write_bytes(result_path.read_bytes())
    report=json.loads(result_path.read_text(encoding='utf-8'))
    assert report['job'].get('start_utc') is None and report['job']['bounds']==bounds
    PROOF.update({'native_status':report['status'],'report_sha256':sha(result_path),'status':'manual_recovery_primary_complete'})
    save()
    run('audio-check',[EXE,'check-audio','--input',MEDIA,'--output',OUT/'audio-check.json','--require-searchable'],timeout=600,allowed=(0,3))
    audio=json.loads((OUT/'audio-check.json').read_text(encoding='utf-8'))
    if audio['doppler']['enough_observations_to_search']:
        job['analysis_method']='doppler'
        (OUT/'doppler-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
        run('doppler-analysis',[EXE,'--offline','analyze','--config',OUT/'doppler-job.json','--output',OUT/'doppler-report.json','--require-unambiguous'],timeout=5400,allowed=(0,3,4))
        PROOF['doppler_status']=json.loads((OUT/'doppler-report.json').read_text(encoding='utf-8'))['status']
    PROOF['status']='manual_recovery_complete'
    save()
    with (OUT/'desktop-result.log').open('x',encoding='utf-8') as log:
        gui=subprocess.Popen([str(EXE),'view',str(OUT/'report.json')],stdout=log,stderr=subprocess.STDOUT)
        try:
            time.sleep(30)
            assert gui.poll() is None
            subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-File',str(ROOT/'scripts/combined_capture.ps1'),str(OUT)],check=True,timeout=60)
        finally:
            subprocess.run(['taskkill','/PID',str(gui.pid),'/T','/F'],capture_output=True)
            gui.wait(timeout=30)
    assert sha(EXE)==EXPECTED and sha(MEDIA)==MEDIA_SHA
    save()
try:main()
except BaseException as error:
    PROOF['status']='failed';PROOF['error']=str(error);save()
    (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    raise
