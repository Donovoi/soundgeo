"""Exercise the published Windows EXE only inside an isolated hosted VM."""
import hashlib,json,os,platform,subprocess,sys,time,traceback,urllib.request
from pathlib import Path
assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true"
ROOT=Path.cwd(); CACHE=ROOT/"guide-cache"; OUT=ROOT/"guide-evidence"
CACHE.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
EXE=CACHE/"soundgeo-0.4.0-alpha.9-windows-x64.exe"
SHA="0d04950875c114f01e2c4eae111437d9dd1ee54e47aff15b2434bcf971f6239c"
PROFILE=CACHE/"Isolated Profile";PROFILE.mkdir(exist_ok=True)
os.environ["LOCALAPPDATA"]=str(PROFILE)
os.environ["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
stage=sys.argv[1]
proof={"release":"v0.4.0-alpha.9","exe_sha256":SHA,"guide_commit":"50363c0ece0886ae1f3fe6e186b3bbca67db7436","platform":platform.platform(),"stage":stage,"reference_location_supplied":False,"recording_clock_supplied":False}
def digest(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def save():
 (OUT/(stage+"-run.json")).write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
try:
 if stage=="prepare":
  if not EXE.exists():
   with urllib.request.urlopen("https://github.com/Donovoi/soundgeo/releases/download/v0.4.0-alpha.9/"+EXE.name,timeout=120) as response,EXE.open("xb") as f:
    while part:=response.read(1024*1024):f.write(part)
  assert digest(EXE)==SHA
  media=CACHE/"recording.mkv"
  if not media.exists():
   with urllib.request.urlopen("https://provision-proposed-join-ask.trycloudflare.com/n7sKTi6pk6qGE9AjvaoUfuqf1Hgfu1llajCn1ySk2EQ/recording.mkv",timeout=120) as response,media.open("xb") as f:
    while part:=response.read(1024*1024):f.write(part)
  assert digest(media)=="934ec53980a036074906d4dc32b4ab3427294634604045376dc7525038322da0"
  proof["file_fallback_reason"]="YouTube rejected anonymous discovery from the Windows cloud VM; same public recording downloaded in native WSL, then metadata stripped without audio re-encoding."
  result=subprocess.run([str(EXE),"--version"],capture_output=True,text=True,timeout=180)
  (OUT/"version.txt").write_text(result.stdout+result.stderr,encoding="utf-8");result.check_returncode()
  with (OUT/"desktop.log").open("xb") as log:
   gui=subprocess.Popen([str(EXE)],stdout=log,stderr=subprocess.STDOUT)
  (OUT/"gui-pid.txt").write_text(str(gui.pid))
 elif stage=="stop":
  if (OUT/"gui-pid.txt").exists():
   subprocess.run(["taskkill","/PID",(OUT/"gui-pid.txt").read_text(),"/T","/F"],capture_output=True)
 else:
  if stage=="review":
   scene=json.loads((OUT/"geographic-clues.json").read_text(encoding="utf-8-sig"))
   deadline=time.monotonic()+1800
   url="https://raw.githubusercontent.com/Donovoi/soundgeo/codex/alpha9-getting-started-field/validation/controls/alpha9-guide-review.json"
   while True:
    try:
     with urllib.request.urlopen(url+"?t="+str(int(time.time())),timeout=20) as response: decision=json.load(response)
     if decision["scene_sha256"]==digest(OUT/"geographic-clues.json") and decision["media_sha256"]==scene["media_sha256"]:
      break
    except (OSError,ValueError,KeyError):pass
    assert time.monotonic()<deadline,"Visual review was not received before the test deadline"
    time.sleep(15)
   assert decision["approved"] is True and decision["radius_km"]==50
   os.environ["SG_REVIEW_LABEL"]=decision["place_label"]
   (OUT/"review-decision.json").write_text(json.dumps(decision,indent=2))
  ui_script=OUT/"ui-driver.ps1"
  ui_script.write_text((ROOT/"scripts/getting_started_ui.ps1").read_text(encoding="utf-8"),encoding="utf-8-sig")
  ps=str(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe")
  subprocess.run([ps,"-NoProfile","-STA","-File",str(ui_script),str(OUT),stage],check=True,timeout=18000 if stage=="analyze" else 3700)
  if stage=="import":
   media=Path((OUT/"media-path.txt").read_text(encoding="utf-8-sig").strip())
   proof["media_sha256"]=digest(media);proof["media_bytes"]=media.stat().st_size
   result=subprocess.run([str(EXE),"check-audio","--input",str(media),"--output",str(OUT/"audio-check.json")],capture_output=True,text=True,timeout=300)
   (OUT/"audio-check.log").write_text(result.stdout+result.stderr,encoding="utf-8");result.check_returncode()
 proof["status"]="complete";save()
except BaseException as error:
 proof["status"]="failed";proof["error"]=str(error);save()
 (OUT/(stage+"-failure.txt")).write_text(traceback.format_exc(),encoding="utf-8")
 raise
