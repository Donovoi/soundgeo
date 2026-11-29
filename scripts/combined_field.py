import hashlib,json,os,shutil,sys
from pathlib import Path
assert sys.platform=='win32' and os.environ.get('GITHUB_ACTIONS')=='true'
root=Path.cwd().resolve();source=root/'combined-cache/flight-candidate-v2';out=root/'flight-export'
assert source.is_dir() and not out.exists()
day=source/'webtrak-lax4-2026-11-22'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
manifest=json.loads((day/'provider-manifest.json').read_text())
assert manifest['complete'] and manifest['rows']==956967 and manifest['chunks']==2880
assert sha(day/'flights.csv')==manifest['csv_sha256']=='19b965dc935ebc8651c2e409d1c460271488b01b9248c84952d6bcc13e13107c'
out.mkdir()
hashes={}
for handle in range(59843520,59846400):
 xml=day/(str(handle)+'.xml');meta=day/(str(handle)+'.meta.json')
 assert not xml.is_symlink() and not meta.is_symlink()
 saved=json.loads(meta.read_text());actual=sha(xml)
 assert actual==saved['sha256']
 hashes[xml.name]=actual;hashes[meta.name]=sha(meta)
shutil.copytree(source,out/'flight-cache')
(out/'input-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
proof={'source':'Retained candidate combined-run cache, not a fresh public download','original_workflow_run':46261814979,'cache_key':'alpha8-combined-20261122-flight-v2','manifest':manifest,'raw_chunks_verified':2880,'input_hash_file_sha256':sha(out/'input-hashes.json'),'files':sum(p.is_file() for p in source.rglob('*')),'bytes':sum(p.stat().st_size for p in source.rglob('*') if p.is_file())}
(out/'export.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,indent=2))
