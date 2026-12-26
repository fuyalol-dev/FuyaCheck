"""FuyaCheck: local, consent-based Minecraft-only inspection. No networking."""
from __future__ import annotations
import datetime as dt
from collections import deque, Counter
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
import tomllib
import zipfile
from pathlib import Path
from typing import Callable
import deep_scan

VERSION = "0.3.1-preview"
MAX_FILES = 600
MAX_FILE = 128 * 1024 * 1024
MAX_BYTES = 2 * 1024**3
MAX_SECONDS = 110
MAX_META = 64 * 1024
# Exact metadata identifiers are review cues, never proof. Anarchy rules may permit them.
REVIEW_IDS = frozenset({"meteor-client", "meteor", "wurst", "liquidbounce", "bleachhack", "anubis", "anubis-client", "anubisclient", "nursultan", "nursultan-client", "nursultanclient", "thunderhack", "thunderhack-recode", "aristois", "inertia", "impact", "kami-blue", "wurstplus", "ravenbplus"})
IDENT = re.compile(r"[A-Za-z0-9_.-]{1,80}\Z")
ATTR_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)

def rules_path() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "signatures.json"

def load_rules(path: Path | None = None):
    try:
        data = json.loads((path or rules_path()).read_text(encoding="utf-8"))
        if data.get("schema") != 1 or not isinstance(data.get("sha256"), dict):
            raise ValueError("schema")
        valid = {}
        for digest, value in data["sha256"].items():
            if re.fullmatch(r"[a-f0-9]{64}", digest) and isinstance(value, dict) and value.get("verdict") in ("approved", "known_cheat") and isinstance(value.get("reference"), str) and value["reference"].strip():
                valid[digest] = {"verdict": value["verdict"], "reference": value["reference"][:180]}
        return str(data.get("revision", "unknown"))[:80], valid
    except (ValueError, OSError, TypeError, AttributeError):
        return "catalog-unavailable", {}

def blocked_path(path: Path) -> bool:
    """Reject symbolic links and Windows reparse points along every existing component."""
    for current in (path, *path.parents):
        try:
            item = current.lstat()
        except OSError:
            return True
        if stat.S_ISLNK(item.st_mode) or getattr(item, "st_file_attributes", 0) & ATTR_REPARSE:
            return True
    return False

def validate_root(value: str) -> Path:
    root = Path(os.path.abspath(os.path.expanduser(value)))
    if root == root.parent or not root.is_dir() or blocked_path(root):
        raise ValueError("Geçerli, bağlantı olmayan bir Minecraft oyun klasörü seç.")
    # A mods folder or versions folder is the scope marker. Never descend into other folders.
    markers = [root / "mods", root / "versions"]
    if not any(p.is_dir() and not blocked_path(p) for p in markers):
        raise ValueError("Minecraft klasöründe mods veya versions klasörü bulunamadı.")
    return root

def discover_game_roots() -> list[Path]:
    """Inspect only known launcher layouts, not the disk or Downloads tree."""
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", str(home / ".config")))
    roots = [appdata / ".minecraft", home / ".minecraft"]
    instance_dirs = [
        (appdata / "PrismLauncher" / "instances", (".minecraft", "minecraft", "")),
        (appdata / "MultiMC" / "instances", (".minecraft", "minecraft", "")),
        (appdata / "ModrinthApp" / "profiles", ("",)),
        (appdata / "com.modrinth.theseus" / "profiles", ("",)),
        (home / "curseforge" / "minecraft" / "Instances", ("",)),
        (home / "CurseForge" / "Minecraft" / "Instances", ("",)),
        (appdata / "ATLauncher" / "instances", ("",)),
        (appdata / "GDLauncher" / "instances", ("",)),
    ]
    for parent, children in instance_dirs:
        if not parent.is_dir() or blocked_path(parent):
            continue
        try:
            for i, instance in enumerate(parent.iterdir()):
                if i >= 80: break
                if instance.is_dir() and not blocked_path(instance):
                    roots.extend(instance / child for child in children)
        except OSError:
            continue
    found = []
    for value in roots:
        try:
            valid = validate_root(str(value))
            if valid not in found: found.append(valid)
        except (ValueError, OSError):
            continue
    return found

def safe_entry(root: Path, path: Path) -> bool:
    try:
        path.relative_to(root)
        return not blocked_path(path) and path.is_file() and stat.S_ISREG(path.lstat().st_mode)
    except (ValueError, OSError):
        return False

def candidates(root: Path):
    # Explicit allowlist, bounded depth. No saves/logs/accounts/screenshots or external drives.
    for dirname in ("mods", "versions"):
        folder = root / dirname
        if not folder.is_dir() or blocked_path(folder):
            continue
        # Allow a mod-version subdirectory or a version's own jar; do not recurse further.
        for entry in folder.iterdir():
            if entry.suffix.lower() == ".jar" and safe_entry(root, entry):
                yield entry, dirname
            elif entry.is_dir() and not blocked_path(entry):
                for child in entry.iterdir():
                    if child.suffix.lower() == ".jar" and safe_entry(root, child):
                        yield child, dirname

def hash_file(path: Path, deadline: float, cancelled: Callable[[], bool]) -> str:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            if cancelled() or time.monotonic() >= deadline:
                raise InterruptedError("limit")
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE:
                raise ValueError("size")
            h.update(chunk)
    return h.hexdigest()

def archive_metadata(path: Path) -> tuple[list[str], list[str]]:
    ids, signals = [], []
    try:
        with zipfile.ZipFile(path) as z:
            if len(z.infolist()) > 25000:
                return [], ["large_archive_index"]
            names = set(z.namelist())
            # Only metadata, never extract or execute an archive entry.
            for meta in ("fabric.mod.json", "quilt.mod.json"):
                if meta not in names:
                    continue
                item = z.getinfo(meta)
                if item.file_size > MAX_META:
                    signals.append("large_metadata")
                    continue
                with z.open(item) as f:
                    raw = f.read(MAX_META + 1)
                try:
                    data = json.loads(raw)
                    if not isinstance(data, dict):
                        continue
                    modid = data.get("id") if meta.startswith("fabric") else (data.get("quilt_loader") or {}).get("id")
                    if isinstance(modid, str) and IDENT.fullmatch(modid):
                        ids.append(modid)
                except (ValueError, AttributeError, TypeError, UnicodeError):
                    signals.append("invalid_metadata")
            for meta in ("META-INF/mods.toml","META-INF/neoforge.mods.toml"):
                if meta not in names:
                    continue
                if z.getinfo(meta).file_size > MAX_META:
                    signals.append("large_metadata")
                    continue
                try:
                    with z.open(meta) as f:
                        data = tomllib.loads(f.read(MAX_META + 1).decode("utf-8"))
                    for mod in data.get("mods", [])[:128]:
                        if isinstance(mod, dict):
                            modid = mod.get("modId")
                            if isinstance(modid,str) and IDENT.fullmatch(modid):
                                ids.append(modid)
                except (ValueError, UnicodeError, TypeError):
                    signals.append("invalid_metadata")
            manifest = "META-INF/MANIFEST.MF"
            if manifest in names and z.getinfo(manifest).file_size <= MAX_META:
                with z.open(manifest) as f:
                    text = f.read(MAX_META).decode("utf-8", errors="replace")
                if re.search(r"(?im)^(Premain-Class|Agent-Class|Launcher-Agent-Class):", text):
                    signals.append("agent_manifest")
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        signals.append("unreadable_archive")
    if any(x.lower() in REVIEW_IDS for x in ids):
        signals.append("review_mod_id")
    return sorted(set(ids)), sorted(set(signals))

# The script runs locally, only with separate consent. Raw command lines never enter Python or report.
# It matches known Minecraft client main classes AND an exact selected --gameDir.
# It returns only counts and fixed known-client names, never arbitrary filenames.
PS_SCAN = r"""
$ErrorActionPreference='Stop'
$root=[System.IO.Path]::GetFullPath($env:FUYACHECK_ROOT).TrimEnd('\')
$auto=$env:FUYACHECK_AUTO -eq '1'
$out=[ordered]@{status='ok';matched=0;agent_flag_count=0;module_lists_ok=0;module_lists_failed=0;nonstandard_module_count=0;named_indicators=@()}
$catalog=@{}
foreach($item in (ConvertFrom-Json $env:FUYACHECK_RUNTIME_NAMES)){
 $catalog[$item.token]=$item.name
}
$found=@{}
function Add-NameIndicator([string]$value,[string]$source){
 try{
  $base=[System.IO.Path]::GetFileNameWithoutExtension(($value -split '=',2)[0])
  $base=$base -replace '(?i)(?:[-_ .]v?\d[\w. -]*)$',''
  $token=($base -replace '[^a-zA-Z0-9]','').ToLowerInvariant()
  if($catalog.ContainsKey($token)){
   $name=$catalog[$token]
   $key=$name+'|'+$source
   if(-not $found.ContainsKey($key)){
    $found[$key]=[ordered]@{name=$name;source=$source;count=0}
   }
   $found[$key]['count'] = [int]$found[$key]['count'] + 1
  }
 }catch{}
}
try {
 $java=Get-CimInstance Win32_Process -Filter "Name='java.exe' OR Name='javaw.exe'"
 foreach($proc in $java) {
  $line=$proc.CommandLine
  if (-not $line -or $line -notmatch '(?i)(?:^|\s)(net\.minecraft\.client\.main\.Main|net\.fabricmc\.loader(?:\.impl)?\.launch\.knot\.KnotClient|org\.quiltmc\.loader\.impl\.launch\.knot\.KnotClient|cpw\.mods\.modlauncher\.Launcher)(?:\s|$)') { continue }
  $m=[regex]::Match($line,'(?i)(?:^|\s)--gameDir\s+(?:"([^"]+)"|([^\s]+))')
  if(-not $m.Success){continue}
  $d=if($m.Groups[1].Success){$m.Groups[1].Value}else{$m.Groups[2].Value}
  try {
   $gamePath=[System.IO.Path]::GetFullPath($d).TrimEnd('\')
   if($auto){
    if(-not (Test-Path -LiteralPath ($gamePath+'\mods') -PathType Container) -and -not (Test-Path -LiteralPath ($gamePath+'\versions') -PathType Container)){continue}
   } elseif($gamePath -ine $root){continue}
  } catch {continue}
  $out.matched++
  if($line -match '(?i)(?:^|\s|")-(?:javaagent:|agentlib:|agentpath:)'){$out.agent_flag_count++}
  foreach($a in [regex]::Matches($line,'(?i)(?:^|\s)"?-(?:javaagent|agentpath|agentlib):(?:"([^"]+)"|([^\s"]+))')){
   $aValue=if($a.Groups[1].Success){$a.Groups[1].Value}else{$a.Groups[2].Value}
   Add-NameIndicator $aValue 'startup_agent'
  }
  $classpath=[regex]::Match($line,'(?i)(?:^|\s)(?:-cp|-classpath|--class-path)\s+(?:"([^"]+)"|([^\s]+))')
  if($classpath.Success){
   $cp=if($classpath.Groups[1].Success){$classpath.Groups[1].Value}else{$classpath.Groups[2].Value}
   foreach($part in ($cp -split ';')){Add-NameIndicator $part 'startup_classpath'}
  }
  try {
   $p=Get-Process -Id $proc.ProcessId -ErrorAction Stop
   $javaHome=[System.IO.Path]::GetDirectoryName($p.Path)
   $system=[System.IO.Path]::GetFullPath($env:SystemRoot).TrimEnd('\')+'\'
   $selected=$gamePath+'\'
   foreach($mod in $p.Modules){
    $f=$mod.FileName
    if($f){Add-NameIndicator $f 'loaded_native_module'}
    if($f -and -not $f.StartsWith($system,[StringComparison]::OrdinalIgnoreCase) -and -not $f.StartsWith($javaHome+'\',[StringComparison]::OrdinalIgnoreCase) -and -not $f.StartsWith($selected,[StringComparison]::OrdinalIgnoreCase)){
      $out.nonstandard_module_count++
    }
   }
   $out.module_lists_ok++
  } catch {$out.module_lists_failed++}
 }
 if($out.matched -eq 0){$out.status='not_found'}
} catch {$out.status='unavailable'}
$out.named_indicators=@($found.Values)
$out | ConvertTo-Json -Compress -Depth 4
"""

def inspect_process(root: Path, enabled: bool, automatic=False) -> dict:
    if not enabled:
        return {"status": "not_authorized"}
    if sys.platform != "win32":
        return {"status": "windows_only"}
    system = os.environ.get("SystemRoot", r"C:\Windows")
    ps = Path(system) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not ps.is_file():
        return {"status": "unavailable"}
    env = dict(os.environ)
    env["FUYACHECK_ROOT"] = str(root)
    env["FUYACHECK_AUTO"] = "1" if automatic else "0"
    # Static client-specific and distinctive cheat identifier vocabulary only.
    runtime_catalog={token:name for token,(name,group) in deep_scan.CATALOG.items()
                     if group=="Client" or (token not in deep_scan.AMBIGUOUS and group in ("Combat","Movement","Render/world"))}
    env["FUYACHECK_RUNTIME_NAMES"]=json.dumps([{"token":k,"name":v} for k,v in runtime_catalog.items()])
    try:
        p = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", PS_SCAN],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=20, env=env, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        data = json.loads(p.stdout)
        if not isinstance(data, dict) or data.get("status") not in ("ok","not_found","unavailable"):
            return {"status":"unavailable"}
        accepted={}; allowed_names=set(runtime_catalog.values())
        for item in data.get("named_indicators",[])[:500]:
            if not isinstance(item,dict):continue
            name=item.get("name");source=item.get("source")
            if name in allowed_names and source in ("startup_agent","startup_classpath","loaded_native_module"):
                count=max(0,min(100000,int(item.get("count",0))))
                if count:accepted[(name,source)]=count
        return {"status": data["status"], **{k:max(0,min(100000,int(data.get(k,0)))) for k in ("matched","agent_flag_count","module_lists_ok","module_lists_failed","nonstandard_module_count")},
                "named_indicators":[{"name":name,"source":source,"count":count} for (name,source),count in sorted(accepted.items())]}
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        return {"status":"unavailable"}

MAX_WALK_ENTRIES = 180000
MAX_WALK_DIRS = 20000
# Skip OS, other Windows profiles, app installation trees, caches and network mounts.
SKIP_DIRS = frozenset({"windows","program files","program files (x86)","programdata","users",
    "system volume information","$recycle.bin","recovery","perflogs","$windows.~bt",
    "other users",".git","node_modules","__pycache__","cache","caches","temp","tmp",
    "appdata","application data","local settings","cookies","history","browser","browsers",
    "credentials","vault","microsoft","google","mozilla","onedrive","dropbox","icloud"})
NAME_EXTENSIONS = frozenset({".exe",".dll",".zip",".7z",".rar",".jar"})

def local_search_roots():
    home = Path.home()
    roots = [home/"Downloads",home/"Desktop",home]
    if sys.platform=="win32":
        try:
            import ctypes
            kernel=ctypes.windll.kernel32
            drives=kernel.GetLogicalDrives()
            for index in range(26):
                if drives & (1<<index):
                    drive=chr(65+index)+":\\"
                    if kernel.GetDriveTypeW(drive)==3:
                        roots.append(Path(drive))
        except (AttributeError,OSError):
            pass
    return roots

def automatic_candidates(game_roots, stats, progress, deadline, cancelled, search_roots=None):
    seen_files=set()
    seen_dirs=set()
    # Known game profiles first, then Downloads and other accessible local directories.
    def once(path,category):
        key=os.path.normcase(str(path))
        if key not in seen_files and safe_entry(path.parent,path):
            seen_files.add(key)
            return (path,category)
    for root in game_roots:
        try:
            for path,category in candidates(root):
                item=once(path,category)
                if item: yield item
        except OSError:
            stats["access_skipped"]+=1
    roots=local_search_roots() if search_roots is None else search_roots
    queue=deque(Path(p) for p in roots if Path(p).is_dir() and not blocked_path(Path(p)))
    while queue:
        if cancelled() or time.monotonic()>=deadline or stats["entries"]>=MAX_WALK_ENTRIES or stats["directories"]>=MAX_WALK_DIRS:
            stats["limited"]=True;return
        folder=queue.popleft()
        key=os.path.normcase(str(folder))
        if key in seen_dirs:continue
        seen_dirs.add(key)
        if blocked_path(folder):continue
        stats["directories"]+=1
        try:
            with os.scandir(folder) as listing:
                for entry in listing:
                    if cancelled() or time.monotonic()>=deadline or stats["entries"]>=MAX_WALK_ENTRIES:
                        stats["limited"]=True;return
                    stats["entries"]+=1
                    if stats["entries"]%3000==0:
                        progress(f"{stats['entries']} dosya/dizin adı kontrol edildi",min(72,20+stats["entries"]//3000))
                    try:
                        if entry.is_symlink():continue
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name.lower() not in SKIP_DIRS and not blocked_path(Path(entry.path)):
                                queue.append(Path(entry.path))
                            continue
                        suffix=Path(entry.name).suffix.lower()
                        if suffix not in NAME_EXTENSIONS:continue
                        if not entry.is_file(follow_symlinks=False):continue
                        path=Path(entry.path)
                        if suffix==".jar":
                            result=once(path,"local_jar")
                            if result:yield result
                        elif not blocked_path(path):
                            for name in deep_scan.client_filename(entry.name):
                                stats["name_indicators"][name]+=1
                    except OSError:
                        stats["access_skipped"]+=1
        except OSError:
            stats["access_skipped"]+=1

def scan(root_text: str, process_opt_in: bool, progress=lambda *a:None, cancelled=lambda:False, rules_file: Path | None=None, extra_jars=(), automatic=False, search_roots=None) -> dict:
    root = None if automatic else validate_root(root_text)
    started = time.monotonic()
    deadline = started + MAX_SECONDS
    revision, rules = load_rules(rules_file)
    records = []
    deep_budget = deep_scan.Budget(deadline, cancelled)
    game_roots = discover_game_roots() if automatic else [root]
    walk_stats={"directories":0,"entries":0,"access_skipped":0,"limited":False,"name_indicators":Counter()}
    unrelated = 0
    incomplete = False
    examined = 0
    skipped = 0
    total = 0
    progress("Minecraft JAR dosyaları ve sınıflar", 12)
    def selected_candidates():
        if automatic:
            yield from automatic_candidates(game_roots, walk_stats, progress, deadline, cancelled, search_roots)
            return
        # Optional programmatic extra files must be explicitly selected.
        # No arbitrary folder walk.
        seen = set()
        for value in extra_jars[:40]:
            path = Path(os.path.abspath(os.fspath(value)))
            if path.suffix.lower() == ".jar" and safe_entry(path.parent, path):
                gate = os.path.normcase(str(path))
                if gate not in seen:
                    seen.add(gate)
                    yield path, "selected_jar"
        for path, category in candidates(root):
            gate = os.path.normcase(str(path))
            if gate not in seen:
                seen.add(gate)
                yield path, category
    try:
        for path, category in selected_candidates():
            if cancelled() or time.monotonic() >= deadline or examined >= MAX_FILES or total >= MAX_BYTES:
                incomplete = True
                break
            examined += 1
            try:
                size = path.stat().st_size
                if size > MAX_FILE or size + total > MAX_BYTES:
                    skipped += 1
                    incomplete = True
                    continue
                total += size
                ids, cues = archive_metadata(path)
                progress(f"{examined}. JAR • sınıflar ve gömülü arşivler", min(72,12+examined))
                details = deep_scan.inspect(path, deep_budget, game_scope=category=="mods")
                name_hits=deep_scan.client_filename(path.name)
                if name_hits:
                    cues.append("client_filename_indicator")
                    details["client_name_indicators"]=name_hits
                if details["findings"]:
                    cues.append("module_identifier_match")
                if automatic and category=="local_jar" and not (details["minecraft_marker"] or details["findings"] or ids or name_hits):
                    # Unrelated JARs are not hashed or reported. If limited, mark coverage.
                    unrelated+=1
                    incomplete=incomplete or details["incomplete"]
                    continue
                digest = hash_file(path, deadline, cancelled)
                if details["incomplete"] or any(c in cues for c in ("unreadable_archive","large_archive_index","large_metadata")):
                    incomplete = True
                    cues.append("limited_archive_coverage")
                cues = sorted(set(cues))
                rule = rules.get(digest)
                verdict = rule["verdict"] if rule else ("review" if cues else "unclassified")
                # No filenames or paths in report: mod IDs and hashes are enough for lookup.
                record = {"category":category, "size_bytes":size, "sha256":digest, "mod_ids":ids, "signals":cues, "verdict":verdict, "deep_scan":details}
                if rule:
                    record["reference"] = rule["reference"]
                records.append(record)
                progress(f"{examined} Minecraft JAR dosyası incelendi", min(72,12+examined))
            except (InterruptedError, OSError, ValueError):
                skipped += 1
                incomplete = True
                if cancelled():
                    break
    except OSError:
        incomplete = True
    if cancelled():
        return {"status":"cancelled"}
    progress("İzin verilen Minecraft işlemi", 82)
    if automatic:
        # Only known Minecraft processes; profile matching avoids unrelated Java apps.
        proc={"status":"not_authorized"} if not process_opt_in else {"status":"not_found"}
        if process_opt_in:
            proc=inspect_process(game_roots[0] if game_roots else Path.home(),True,automatic=True)
        incomplete=incomplete or walk_stats["limited"] or bool(walk_stats["access_skipped"])
    else:
        proc = inspect_process(root, process_opt_in)
    if cancelled():
        return {"status":"cancelled"}
    incomplete = incomplete or (process_opt_in and (proc["status"] != "ok" or proc.get("module_lists_failed",0)>0))
    known = sum(r["verdict"]=="known_cheat" for r in records)
    review = sum(r["verdict"]=="review" for r in records)
    unknown = sum(r["verdict"]=="unclassified" for r in records)
    approved = sum(r["verdict"]=="approved" for r in records)
    deep_summary = {
        "distinct_module_indicators": len({f["module"] for r in records for f in r["deep_scan"]["findings"]}),
        "identifier_only_hits": sum(f["confidence"]=="identifier_only" for r in records for f in r["deep_scan"]["findings"]),
        "class_entries": sum(r["deep_scan"]["class_entries"] for r in records),
        "resource_entries": sum(r["deep_scan"]["resource_entries"] for r in records),
        "nested_archives": sum(r["deep_scan"]["nested_archives"] for r in records),
        "skipped_entries": sum(r["deep_scan"]["skipped_entries"] for r in records),
        "expanded_bytes": deep_budget.expanded,
        "heuristic_catalog_entries": len(deep_scan.CATALOG),
    }
    filename_review=bool(walk_stats["name_indicators"])
    process_review = bool(proc.get("agent_flag_count",0) or proc.get("nonstandard_module_count",0) or proc.get("named_indicators"))
    result = "known_signature" if known else "review" if review or process_review or filename_review else "unverified" if incomplete or unknown or not records or not rules else "no_verified_match"
    report = {
      "schema":1, "tool_version":VERSION, "created_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
      "catalog_revision":revision, "catalog_entries":len(rules), "status":"complete", "classification":result,
      "coverage":{"files_scanned":len(records),"files_skipped":skipped,"bytes_scanned":total,"incomplete":incomplete,"process_opt_in":process_opt_in,"automatic":automatic,"game_profiles_found":len(game_roots),"local_entries_examined":walk_stats["entries"],"local_directories_examined":walk_stats["directories"],"access_skipped":walk_stats["access_skipped"],"unrelated_jars_omitted":unrelated},
      "counts":{"known_signature":known,"review":review,"unclassified":unknown,"approved":approved},
      "process":proc, "deep_scan":deep_summary, "client_filename_indicators":dict(walk_stats["name_indicators"]), "jars":records,
      "notice":"Bu yerel kullanıcı raporu kesin hile kanıtı değildir. Bilinmeyen dosya veya farklı modül tek başına ceza gerekçesi değildir; rapor değiştirilebilir."
    }
    progress("Rapor hazır; hiçbir veri gönderilmedi",100)
    return report
