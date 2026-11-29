"""Released EXE benchmark. Execute only in an isolated GitHub Windows VM."""
import base64, ctypes, hashlib, json, os, platform, subprocess, sys, time, traceback, urllib.request
from pathlib import Path
assert sys.platform == 'win32' and os.environ.get('GITHUB_ACTIONS') == 'true'
ROOT = Path.cwd()
CACHE = ROOT/'combined-cache'
OUT = ROOT/'combined-evidence'
CACHE.mkdir(exist_ok=True)
MODE=sys.argv[1] if len(sys.argv)>1 else 'primary'
assert MODE in ('primary','replay')
OUT.mkdir(exist_ok=MODE=='replay')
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
    import datetime, math
    assert EXE.exists() and sha(EXE)==EXPECTED
    receipt=json.loads((ROOT/'candidate-release/validation-windows-x64.json').read_text())
    assert receipt['archive_sha256']==EXPECTED and receipt['source_commit']==PROOF['source_commit']
    assert receipt['source_tree']=='7d62232e83f260dd113b961b4e18dff1fee3f1b8' and receipt['passed']
    PROOF['qualification_receipt']=receipt
    PROOF['candidate_ci_run']=46255576979
    assert MEDIA.exists() and sha(MEDIA)==MEDIA_SHA
    scene_path=ROOT/'prior-evidence/scene.json'
    review=json.loads((ROOT/'scripts/combined_review.json').read_text(encoding='utf-8'))
    assert review['reviewed'] is True and review['scene_sha256']==sha(scene_path)
    scene=json.loads(scene_path.read_text(encoding='utf-8'))
    assert scene['media_sha256']==MEDIA_SHA
    place=scene['places'][review['selected_place_index']]
    hypothesis=scene['interpretation']['hypotheses'][place['hypothesis']]
    assert place['geoname_id']==review['geoname_id']
    assert hypothesis['scale'] in ('locality','landmark') and place['feature_class']!='A'
    assert any(c['id'] in hypothesis['clue_ids'] and c.get('distinctive') is True for c in scene['interpretation']['clues'])
    radius=50.
    angle=radius/6371.
    dlat=math.degrees(angle)
    dlon=math.degrees(math.asin(math.sin(angle)/math.cos(math.radians(place['latitude']))))
    bounds={'south':place['latitude']-dlat,'north':place['latitude']+dlat,'west':place['longitude']-dlon,'east':place['longitude']+dlon}
    prior={'media_sha256':MEDIA_SHA,'model_id':scene['models'][0]['id'],'prompt_sha256':scene['prompt_sha256'],
           'place_name':place['name'],'geoname_id':place['geoname_id'],'radius_km':radius,
           'evidence_sha256':sha(scene_path),'bounds':bounds,'reviewed_utc':review['reviewed_utc']}
    flight=CACHE/'flight-candidate-v2'
    assert not flight.exists(), 'Initial automatic flight download test must start empty'
    PROOF.update({'visual_review':review,'visual_prior':prior,'flight_cache_empty_before':True,
                  'evidence_hash_encoding':'SHA256 of the exact exported scene report bytes',
                  'workflow':'Qualified candidate EXE command-line scene report reviewed before separate candidate EXE analyze command. Desktop report viewers inspected; no claim of a single GUI click completing both stages.'})
    job={'media':str(MEDIA),'bounds':bounds,'visual_prior':prior,'analysis_method':'passage_timing',
         'ground_m':0,'ground_datum':'egm96','offline':False,
         'archive':{'date_from':'2026-11-22','date_to':None,'cache':str(flight),'provider':review['flight_provider']},'search_threads':2}
    (OUT/'initial-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
    save()
    run('default-grid-analysis',[EXE,'analyze','--config',OUT/'initial-job.json','--output',OUT/'default-grid-report.json','--require-unambiguous'],timeout=120,allowed=(1,))
    assert not flight.exists(), 'Invalid grid must be rejected before creating flight cache'
    assert not (OUT/'default-grid-report.json').exists(), 'Invalid configuration must not create an analysis report'
    assert PROOF['runs'][-1]['elapsed_s']<30
    PROOF['default_grid_rejected_before_download']=True
    PROOF['flight_cache_after_initial']=[{'name':str(p.relative_to(flight)),'bytes':p.stat().st_size} for p in flight.rglob('*') if p.is_file()]
    for manifest in flight.rglob('provider-manifest.json'):
        (OUT/(manifest.parent.name+'-manifest.json')).write_bytes(manifest.read_bytes())
    save()
    result_path=OUT/'default-grid-report.json'
    if not result_path.exists():
        log=(OUT/'default-grid-analysis.log').read_text(encoding='utf-8',errors='replace')
        assert all(text in log for text in ('grid points','point limit','Advanced audio & search')), 'Unexpected preflight failure; do not silently adjust inputs'
        PROOF['default_grid_failure_confirmed']=True
        job['timing_options']={'grid_m':500.}
        (OUT/'supported-grid-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
        run('supported-grid-analysis',[EXE,'analyze','--config',OUT/'supported-grid-job.json','--output',OUT/'report.json','--require-unambiguous'],timeout=5400,allowed=(0,3,4))
        result_path=OUT/'report.json'
    else:
        (OUT/'report.json').write_bytes(result_path.read_bytes())
    report=json.loads(result_path.read_text(encoding='utf-8'))
    assert report['job']['visual_prior']==prior and report['job'].get('start_utc') is None
    assert report['job']['bounds']==bounds
    PROOF['flight_cache_after_supported_search']={'files':sum(1 for p in flight.rglob('*') if p.is_file()),'bytes':sum(p.stat().st_size for p in flight.rglob('*') if p.is_file())}
    for manifest in flight.rglob('provider-manifest.json'):
        (OUT/(manifest.parent.name+'-manifest.json')).write_bytes(manifest.read_bytes())
    flight_log=(OUT/'supported-grid-analysis.log').read_text(encoding='utf-8',errors='replace')
    PROOF['flight_download_progress_sample']=[line for line in flight_log.splitlines() if 'replay:' in line or 'full day saved' in line][::8]
    PROOF['native_status']=report['status']
    PROOF['report_sha256']=sha(result_path)
    PROOF['status']='primary_analysis_complete'
    save()
def replay():
    global PROOF
    PROOF=json.loads((OUT/'run.json').read_text(encoding='utf-8'))
    assert EXE.exists() and sha(EXE)==EXPECTED and sha(MEDIA)==MEDIA_SHA
    assert PROOF['status']=='primary_analysis_complete'
    assert PROOF['exe_sha256']==EXPECTED and PROOF['media_sha256']==MEDIA_SHA
    result_path=OUT/'report.json'
    assert sha(result_path)==PROOF['report_sha256']
    report=json.loads(result_path.read_text(encoding='utf-8'))
    job=json.loads((OUT/'supported-grid-job.json').read_text(encoding='utf-8'))
    assert report['job']['bounds']==job['bounds'] and report['job']['visual_prior']==job['visual_prior']
    # Replay the identical accepted configuration without network access.
    (OUT/'replay-job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
    run('cached-offline-analysis',[EXE,'--offline','analyze','--config',OUT/'replay-job.json','--output',OUT/'cached-report.json','--require-unambiguous'],timeout=3600,allowed=(0,3,4))
    cached=json.loads((OUT/'cached-report.json').read_text(encoding='utf-8'))
    PROOF['offline_timing_and_candidates_equal']=cached.get('timing')==report.get('timing') and cached.get('candidates')==report.get('candidates')
    assert PROOF['offline_timing_and_candidates_equal']
    PROOF['doppler_followup']='Run separately after primary report review, using saved validated flight cache and same settings.'
    assert sha(EXE)==EXPECTED and sha(MEDIA)==MEDIA_SHA
    PROOF['status']='combined_primary_and_offline_replay_complete'
    save()
    # The same executable opens the actual aircraft result in its desktop viewer.
    with (OUT/'desktop-result.log').open('x',encoding='utf-8') as log:
        gui=subprocess.Popen([str(EXE),'view',str(OUT/'report.json')],stdout=log,stderr=subprocess.STDOUT)
        try:
            time.sleep(30)
            assert gui.poll() is None
            subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-File',str(ROOT/'scripts/combined_capture.ps1'),str(OUT)],check=True,timeout=60)
        finally:
            subprocess.run(['taskkill','/PID',str(gui.pid),'/T','/F'],capture_output=True)
            gui.wait(timeout=30)
    save()

try:
    main() if MODE=='primary' else replay()
except BaseException as error:
    PROOF['status']='failed';PROOF['error']=str(error);save()
    (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
    raise
