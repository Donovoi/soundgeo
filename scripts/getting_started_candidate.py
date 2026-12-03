"""Fetch an independently qualified candidate; manage only this test's caches."""
import hashlib,io,json,os,shutil,sys,time,urllib.request,urllib.error,zipfile
from pathlib import Path
assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true"
ROOT=Path.cwd();CACHE=ROOT/"guide-cache";OUT=ROOT/"guide-evidence";OUT.mkdir(exist_ok=True)
REPO="Donovoi/soundgeo";RUN=47041965382;HEAD="73e7a113ff4b716844433aed382aff7da5e4f637";TREE="7956c6472c77c09d4ac5c98a064c0ca74758162c"
def digest(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def api(path,method="GET"):
 req=urllib.request.Request("https://api.github.com/repos/"+REPO+"/"+path,method=method,headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})
 with urllib.request.urlopen(req,timeout=60) as r:
  b=r.read();return json.loads(b) if b else None
if sys.argv[1]=="seed":
 seed=ROOT/"guide-seed";seed.mkdir(exist_ok=True)
 for name in ["soundgeo-0.4.0-alpha.9-windows-x64.exe","recording.mkv"]:
  source=CACHE/name
  if not source.exists() and (seed/name).exists():
   CACHE.mkdir(exist_ok=True);shutil.copy2(seed/name,source)
  assert source.is_file(),"Required frozen seed missing: "+name
  shutil.copy2(source,seed/name)
 assert digest(seed/"recording.mkv")=="934ec53980a036074906d4dc32b4ab3427294634604045376dc7525038322da0"
 assert digest(seed/"soundgeo-0.4.0-alpha.9-windows-x64.exe")=="0d04950875c114f01e2c4eae111437d9dd1ee54e47aff15b2434bcf971f6239c"
 removed=[]
 for page in range(1,6):
  rows=api("actions/caches?ref=refs%2Fheads%2Fcodex%2Falpha9-getting-started-field&per_page=100&page="+str(page))["actions_caches"]
  if not rows:break
  for row in rows:
   if row["ref"]=="refs/heads/codex/alpha9-getting-started-field" and row["key"].startswith("alpha9-getting-started-cache-"):
    api("actions/caches/"+str(row["id"]),"DELETE");removed.append({k:row[k] for k in ["id","key","size_in_bytes"]})
 (OUT/"temporary-cache-cleanup.json").write_text(json.dumps(removed,indent=2))
 print("Preserved the frozen EXE and recording; removed duplicated temporary field-test caches.",flush=True)
elif sys.argv[1]=="cancel-obsolete":
 try:
  old=api("actions/runs/47040626736")
  if old["status"]!="completed":api("actions/runs/47040626736/cancel","POST")
  print("Superseded qualification stopped; the native verification-action failure is retained in evidence.",flush=True)
 except urllib.error.HTTPError as e:
  if e.code!=409:raise
else:
 end=time.monotonic()+3*3600
 while True:
  run=api("actions/runs/"+str(RUN));assert run["head_sha"]==HEAD
  jobs=api("actions/runs/"+str(RUN)+"/jobs")["jobs"]
  windows=next(j for j in jobs if j["name"]=="check (windows-latest)")
  required=[j for j in jobs if j["name"] in {"check (windows-latest)","check (ubuntu-24.04)"}]
  assert len(required)==2,"Both platform qualification jobs are required"
  failed=[j for j in required if j["status"]=="completed" and j["conclusion"]!="success"]
  assert not failed,"Candidate qualification failed: "+str([(j["name"],j["conclusion"]) for j in failed])
  artifacts=api("actions/runs/"+str(RUN)+"/artifacts")["artifacts"]
  artifact=next((a for a in artifacts if a["name"]=="release-Windows"),None)
  if all(j["status"]=="completed" and j["conclusion"]=="success" for j in required) and artifact:break
  assert time.monotonic()<end,"Candidate qualification exceeded the test wait"
  active=[s["name"] for s in windows.get("steps",[]) if s["status"]=="in_progress"]
  print("Waiting for qualified Windows candidate: "+str(active),flush=True);time.sleep(45)
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs):return None
 req=urllib.request.Request(artifact["archive_download_url"],headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json"})
 try:urllib.request.build_opener(NoRedirect).open(req,timeout=60);raise AssertionError("Expected artifact redirect")
 except urllib.error.HTTPError as e:
  assert e.code in [301,302,303,307,308];url=e.headers["Location"]
 assert url.startswith("https://")
 archive=CACHE/"qualified-candidate.zip"
 with urllib.request.urlopen(url,timeout=120) as r,archive.open("xb") as f:shutil.copyfileobj(r,f)
 assert "sha256:"+digest(archive)==artifact["digest"]
 target=CACHE/"candidate-73e7a11";target.mkdir()
 with zipfile.ZipFile(archive) as z:
  for name in z.namelist():
   if name.endswith(".exe") or (Path(name).name.startswith("validation-") and name.endswith(".json")):
    dest=target/Path(name).name
    assert not dest.exists()
    with z.open(name) as a,dest.open("xb") as b:shutil.copyfileobj(a,b)
 receipt=json.loads((target/"validation-windows-x64.json").read_text()) if (target/"validation-windows-x64.json").exists() else json.loads(next(target.glob("validation-*.json")).read_text())
 assert api("git/commits/"+receipt["source_commit"])["tree"]["sha"]==TREE
 exe=target/receipt["archive"];assert exe.is_file() and exe.suffix==".exe"
 assert digest(exe)==receipt["archive_sha256"] and receipt["file_hashes_verified"] is True
 candidate={"version":receipt["version"],"path":str(exe),"sha256":digest(exe),"source_commit":receipt["source_commit"],"source_tree":TREE,"pr_head":HEAD,"ci_run":RUN,"artifact_id":artifact["id"],"package_checks":receipt["checks"]}
 (CACHE/"candidate.json").write_text(json.dumps(candidate,indent=2))
 (OUT/"candidate-provenance.json").write_text(json.dumps(candidate,indent=2))
 print("Qualified candidate ready: "+candidate["sha256"],flush=True)
