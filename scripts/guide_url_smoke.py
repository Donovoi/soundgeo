import hashlib,json,os,subprocess,sys
from pathlib import Path
assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true"
root=Path.cwd();out=root/"guide-evidence";out.mkdir(exist_ok=True)
candidate=json.loads((root/"guide-cache/candidate.json").read_text())
exe=Path(candidate["path"])
with exe.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==candidate["sha256"]
profile=root/"guide-cache/url-smoke-profile";profile.mkdir()
env=dict(os.environ,LOCALAPPDATA=str(profile),PATH=str(Path(os.environ["SystemRoot"])/"System32"),OMP_NUM_THREADS="2",OMP_THREAD_LIMIT="2",RAYON_NUM_THREADS="2")
script=out/"url-driver.ps1";script.write_text((root/"scripts/guide_url_smoke.ps1").read_text(encoding="utf-8"),encoding="utf-8-sig")
with (out/"desktop.log").open("xb") as log:
 app=subprocess.Popen([str(exe)],env=env,stdout=log,stderr=subprocess.STDOUT)
 try:
  ps=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
  result=subprocess.run([str(ps),"-NoProfile","-STA","-File",str(script),str(out),"url"],env=env,timeout=450)
  (out/"url-smoke.json").write_text(json.dumps({"candidate":candidate,"exit_code":result.returncode,"isolated_from_location_field_test":True},indent=2))
  result.check_returncode()
 finally:subprocess.run(["taskkill","/PID",str(app.pid),"/T","/F"],capture_output=True)
