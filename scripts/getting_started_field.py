"""Exercise the published Windows EXE only inside an isolated hosted VM."""
import hashlib,json,os,platform,subprocess,sys,time,traceback,urllib.request,threading,shutil
from pathlib import Path
assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true"
ROOT=Path.cwd(); CACHE=ROOT/"guide-cache"; OUT=ROOT/"guide-evidence"
CACHE.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
EXE=CACHE/"soundgeo-0.4.0-alpha.9-windows-x64.exe"
SHA="0d04950875c114f01e2c4eae111437d9dd1ee54e47aff15b2434bcf971f6239c"
candidate=json.loads((CACHE/"candidate.json").read_text()) if (CACHE/"candidate.json").exists() else None
if candidate:
 EXE=Path(candidate["path"]);SHA=candidate["sha256"]
PROFILE=CACHE/"Isolated Profile";PROFILE.mkdir(exist_ok=True)
os.environ["LOCALAPPDATA"]=str(PROFILE)
os.environ["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
TMP=CACHE/"owned-temp";TMP.mkdir(exist_ok=True)
os.environ["TEMP"]=str(TMP);os.environ["TMP"]=str(TMP)
stage=sys.argv[1]
proof={"release":"v0.4.0-alpha.9","exe_sha256":SHA,"guide_commit":"50363c0ece0886ae1f3fe6e186b3bbca67db7436","platform":platform.platform(),"stage":stage,"reference_location_supplied":False,"recording_clock_supplied":False}
if candidate:proof.update(kind="fixed_candidate",base_release="v0.4.0-alpha.9",release="unpublished v"+candidate["version"],candidate=candidate)
def digest(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def save():
 (OUT/(stage+"-run.json")).write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
try:
 if stage=="prepare":
  if candidate:assert EXE.is_file()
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
 elif stage=="probe":
  helper=next(PROFILE.rglob("llama-mtmd-cli.exe"))
  model=next(PROFILE.rglob("Qwen3.5-9B-Q4_K_M.gguf"))
  projector=next(PROFILE.rglob("mmproj-F16.gguf"))
  schema={"type":"object","additionalProperties":False,"required":["schema_ok"],"properties":{"schema_ok":{"type":"string","enum":["yes"]}}}
  prompt='Return only this JSON object: {"unexpected_key":"unexpected_value"}.'
  cmd=[str(helper),"-m",str(model),"--mmproj",str(projector),"-ngl","0","--no-mmproj-offload","--jinja","--chat-template",(ROOT/"src/scene/chat.jinja").read_text(), "--no-warmup","--seed","42","--temp","0","-c","1024","-n","128","-t","2","-tb","2","--json-schema",json.dumps(schema),"-p",prompt]
  result=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=300)
  (OUT/"schema-probe.stdout.txt").write_text(result.stdout,encoding="utf-8")
  (OUT/"schema-probe.stderr.txt").write_text(result.stderr,encoding="utf-8")
  proof["helper_sha256"]=digest(helper);proof["exit_code"]=result.returncode;proof["schema"]=schema;proof["prompt"]=prompt
  try:proof["schema_enforced"]=json.loads(result.stdout)=={"schema_ok":"yes"}
  except ValueError:proof["schema_enforced"]=False
  print(json.dumps(proof),flush=True)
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
  stopped=threading.Event()
  def watch():
   destination=OUT/"raw-visual-helper";destination.mkdir(exist_ok=True)
   while not stopped.wait(.05):
    for p in TMP.rglob("*.txt"):
     if p.name not in ("stdout.txt","stderr.txt"):continue
     try:
      if p.stat().st_size<=4*1024*1024:
       shutil.copyfile(p,destination/("-".join(p.relative_to(TMP).parts)))
     except OSError:pass
  monitor=None
  if stage=="visual":
   monitor=threading.Thread(target=watch,daemon=True);monitor.start()
  subprocess.run([ps,"-NoProfile","-STA","-File",str(ui_script),str(OUT),stage],check=True,timeout=18000 if stage=="analyze" else 3700)
  stopped.set()
  if monitor:monitor.join(timeout=3)
  if stage=="import":
   media=Path((OUT/"media-path.txt").read_text(encoding="utf-8-sig").strip())
   proof["media_sha256"]=digest(media);proof["media_bytes"]=media.stat().st_size
   result=subprocess.run([str(EXE),"check-audio","--input",str(media),"--output",str(OUT/"audio-check.json")],capture_output=True,text=True,timeout=300)
   (OUT/"audio-check.log").write_text(result.stdout+result.stderr,encoding="utf-8");result.check_returncode()
 proof["status"]="complete";save()
except BaseException as error:
 diagnostics=PROFILE/"SoundGeo/video-data/vision/diagnostics"
 if diagnostics.is_dir():
  target=OUT/"rejected-model-output";target.mkdir(exist_ok=True)
  for path in diagnostics.glob("rejected-visual-*.txt"):
   if path.stat().st_size<=64*1024:shutil.copy2(path,target/path.name)
 proof["status"]="failed";proof["error"]=str(error);save()
 (OUT/(stage+"-failure.txt")).write_text(traceback.format_exc(),encoding="utf-8")
 raise
