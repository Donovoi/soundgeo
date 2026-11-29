"""Compare released and candidate flight conversion in an isolated Windows VM."""
import csv, hashlib, http.server, itertools, json, os, shutil, subprocess, sys, threading, time, traceback, urllib.request
from pathlib import Path
assert sys.platform=='win32' and os.environ.get('GITHUB_ACTIONS')=='true'
ROOT=Path.cwd().resolve()
OUT=ROOT/'conversion-evidence';OUT.mkdir()
SOURCE=ROOT/'combined-cache/flight-candidate-v2/webtrak-lax4-2026-11-22'
assert SOURCE.resolve().is_relative_to(ROOT)
NEW=ROOT/'candidate-release/soundgeo-0.4.0-alpha.8-windows-x64.exe'
OLD=ROOT/'published-alpha7.exe'
HASHES={'alpha7':'3772efdb01ce2e61b7006cfa23c04cc0b351fde8a6b26ef6e5eac161c1cf9684','alpha8':'55a3f37ec5f2e8306d82eb80400b7c6c643f0ffd4c12fd6240eeb7f702e33fa8'}
PROOF={'scope':'Same cached raw WebTrak chunks through two exact Windows EXEs. This is a conversion diagnostic, with no location inference. Original released-run raw chunks were not retained.','runs':[],'versions':{},'original_csv_sha256':'d9441f0ea80bf60c6b25e4667ee789d10a1ed2d8e93c3b9604d4af0e6cae56a8'}
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save():
    (OUT/'audit.json').write_text(json.dumps(PROOF,indent=2)+'\n',encoding='utf-8')
def run(name,exe,args,env,expected=0):
    start=time.monotonic();print('Starting '+name,flush=True)
    with (OUT/(name+'.log')).open('x',encoding='utf-8') as log:
        p=subprocess.Popen([str(exe),*map(str,args)],env=env,stdout=log,stderr=subprocess.STDOUT)
        try:code=p.wait(timeout=600)
        except BaseException:
            subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True);raise
    PROOF['runs'].append({'stage':name,'exit_code':code,'elapsed_s':time.monotonic()-start});save()
    assert code==expected,(name,code)
HITS=[]
class RejectingProxy(http.server.BaseHTTPRequestHandler):
    def reject(self):
        HITS.append({'method':self.command,'path':self.path})
        self.send_response(502);self.end_headers()
    do_GET=reject
    do_CONNECT=reject
    def log_message(self,*args):pass
def main():
    receipt=json.loads((ROOT/'candidate-release/validation-windows-x64.json').read_text())
    assert receipt['passed'] and receipt['archive_sha256']==HASHES['alpha8'] and sha(NEW)==HASHES['alpha8']
    with urllib.request.urlopen('https://github.com/Donovoi/soundgeo/releases/download/v0.4.0-alpha.7/soundgeo-0.4.0-alpha.7-windows-x64.exe',timeout=120) as response,OLD.open('xb') as f:
        shutil.copyfileobj(response,f)
    assert sha(OLD)==HASHES['alpha7']
    manifest=json.loads((SOURCE/'provider-manifest.json').read_text())
    assert manifest['complete'] and manifest['chunks']==2880 and manifest['rows']==956967
    assert sha(SOURCE/'flights.csv')==manifest['csv_sha256']=='19b965dc935ebc8651c2e409d1c460271488b01b9248c84952d6bcc13e13107c'
    PROOF['source_manifest']=manifest
    inputs=[]
    for handle in range(59843520,59846400):
        xml=SOURCE/(str(handle)+'.xml');meta=SOURCE/(str(handle)+'.meta.json')
        assert not xml.is_symlink() and not meta.is_symlink()
        actual=sha(xml);saved=json.loads(meta.read_text())
        assert saved['sha256']==actual and saved['url']=='https://webtrak-us02.emsbk.com/WebTrak/lax4/data/'+str(handle)+'.mobile'
        inputs.extend([(xml,actual),(meta,sha(meta))])
    for name in ['aircraft-types.json','aircraft-types.source.txt']:
        path=SOURCE/name
        if path.exists():inputs.append((path,sha(path)))
    PROOF['input_hashes']={p.name:h for p,h in inputs}
    PROOF['input_hash_manifest_sha256']=hashlib.sha256(json.dumps(PROOF['input_hashes'],sort_keys=True).encode()).hexdigest()
    proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),RejectingProxy)
    thread=threading.Thread(target=proxy.serve_forever,daemon=True);thread.start()
    env=dict(os.environ,LOCALAPPDATA=str(ROOT/'Conversion Isolated Profile'),PATH=str(Path(os.environ['SystemRoot'])/'System32'))
    proxy_url='http://127.0.0.1:'+str(proxy.server_port)
    for key in ['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy']:env[key]=proxy_url
    for key in ['NO_PROXY','no_proxy']:env[key]=''
    outputs={}
    try:
        for label,exe in [('alpha7',OLD),('alpha8',NEW)]:
            assert sha(exe)==HASHES[label]
            run(label+'-version',exe,['--version'],env)
            before=len(HITS)
            # Positive control proves this EXE routes missing flight requests to the rejecting local proxy.
            run(label+'-proxy-control',exe,['download','--date','2026-11-22','--provider','webtrak-lax','--output',ROOT/(label+'-empty-control')],env,expected=1)
            assert len(HITS)>before
            control_hits=HITS[before:]
            cache=ROOT/(label+'-conversion-cache');destination=cache/SOURCE.name
            assert destination.resolve().is_relative_to(ROOT) and not destination.exists()
            destination.mkdir(parents=True)
            for source,digest in inputs:
                target=destination/source.name
                shutil.copyfile(source,target);assert sha(target)==digest
            before=len(HITS)
            run(label+'-cached-conversion',exe,['download','--date','2026-11-22','--provider','webtrak-lax','--output',cache],env)
            assert len(HITS)==before,'Cached conversion attempted an external request'
            output=destination/'flights.csv';rebuilt=json.loads((destination/'provider-manifest.json').read_text())
            assert rebuilt['rows']==956967 and sha(output)==rebuilt['csv_sha256']
            outputs[label]=output
            PROOF['versions'][label]={'exe_sha256':HASHES[label],'csv_sha256':rebuilt['csv_sha256'],'csv_bytes':output.stat().st_size,'rows':rebuilt['rows'],'proxy_positive_control_requests':len(control_hits),'conversion_proxy_requests':len(HITS)-before,'matches_original_released_csv':rebuilt['csv_sha256']==PROOF['original_csv_sha256'],'matches_current_candidate_csv':rebuilt['csv_sha256']==manifest['csv_sha256']}
            save()
        differences=0;columns={};examples=[];maximum={}
        with outputs['alpha7'].open(newline='',encoding='utf-8') as a,outputs['alpha8'].open(newline='',encoding='utf-8') as b:
            for index,(left,right) in enumerate(itertools.zip_longest(csv.DictReader(a),csv.DictReader(b)),1):
                if left==right:continue
                differences+=1
                assert left is not None and right is not None
                changed={key:[left.get(key),right.get(key)] for key in left if left.get(key)!=right.get(key)}
                for key,(v1,v2) in changed.items():
                    columns[key]=columns.get(key,0)+1
                    if key in ['lat','lon','altitude_m','altitude_msl_m']:
                        maximum[key]=max(maximum.get(key,0),abs(float(v1)-float(v2)))
                if len(examples)<10:examples.append({'row':index,'changed':changed})
        PROOF.update({'differing_rows_between_versions':differences,'differing_columns':columns,'maximum_numeric_difference':maximum,'first_differences':examples,'cached_input_hashes_unchanged':all(sha(p)==h for p,h in inputs),'status':'diagnostic_complete'})
        assert PROOF['cached_input_hashes_unchanged']
        # Keep the small evidence package separate from the full raw source cache.
        (OUT/'input-hashes.json').write_text(json.dumps(PROOF.pop('input_hashes'),indent=2),encoding='utf-8')
        save();print(json.dumps(PROOF,indent=2),flush=True)
    finally:
        proxy.shutdown();proxy.server_close();thread.join(timeout=10)
try:main()
except BaseException as error:
    PROOF['status']='diagnostic_failed';PROOF['error']=str(error);save()
    (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
