"""Inspect the published Windows EXE only inside an isolated hosted VM."""
import hashlib,json,os,platform,subprocess,sys,time,traceback,urllib.request
from pathlib import Path
assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true"
ROOT=Path.cwd(); CACHE=ROOT/"guide-cache"; OUT=ROOT/"guide-evidence"
CACHE.mkdir(exist_ok=True); OUT.mkdir(exist_ok=False)
EXE=CACHE/"soundgeo-0.4.0-alpha.9-windows-x64.exe"
SHA="0d04950875c114f01e2c4eae111437d9dd1ee54e47aff15b2434bcf971f6239c"
PROFILE=CACHE/"Isolated Profile";PROFILE.mkdir(exist_ok=True)
os.environ["LOCALAPPDATA"]=str(PROFILE)
os.environ["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
proof={"release":"v0.4.0-alpha.9","exe_sha256":SHA,"guide_commit":"50363c0ece0886ae1f3fe6e186b3bbca67db7436","platform":platform.platform(),"stage":"url_and_visual_review","reference_location_supplied":False}
def save():
 (OUT/"run.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
def digest(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
try:
 if not EXE.exists():
  with urllib.request.urlopen("https://github.com/Donovoi/soundgeo/releases/download/v0.4.0-alpha.9/"+EXE.name,timeout=120) as response,EXE.open("xb") as f:
   while part:=response.read(1024*1024):f.write(part)
 assert digest(EXE)==SHA
 result=subprocess.run([str(EXE),"--version"],capture_output=True,text=True,timeout=180)
 (OUT/"version.txt").write_text(result.stdout+result.stderr,encoding="utf-8");result.check_returncode()
 with (OUT/"desktop.log").open("xb") as log:
  gui=subprocess.Popen([str(EXE)],stdout=log,stderr=subprocess.STDOUT)
  try:
   ui_script=OUT/"ui-driver.ps1"
   ui_script.write_text((ROOT/"scripts/getting_started_ui.ps1").read_text(encoding="utf-8"),encoding="utf-8-sig")
   ps=str(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe")
   subprocess.run([ps,"-NoProfile","-File",str(ui_script),str(OUT),"initial"],check=True,timeout=3300)
  finally:
   subprocess.run(["taskkill","/PID",str(gui.pid),"/T","/F"],capture_output=True);gui.wait(timeout=30)
 proof["status"]="url_and_visual_review_captured";save()
except BaseException as error:
 proof["status"]="failed";proof["error"]=str(error);save()
 (OUT/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
 raise
