"""FuyaCheck: local, consent-based Minecraft-only inspection. No networking."""
from __future__ import annotations
import datetime as dt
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

VERSION = "0.1.0-preview"
MAX_FILES = 400
MAX_FILE = 128 * 1024 * 1024
MAX_BYTES = 2 * 1024**3
MAX_SECONDS = 85
MAX_META = 64 * 1024
# Exact metadata identifiers are review cues, never proof. Anarchy rules may permit them.
REVIEW_IDS = frozenset({"meteor-client", "wurst", "liquidbounce", "bleachhack"})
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
# It returns only counts, generic startup-agent flags and loaded module counts.
PS_SCAN = r"""
$ErrorActionPreference='Stop'
$root=[System.IO.Path]::GetFullPath($env:FUYACHECK_ROOT).TrimEnd('\')
$out=[ordered]@{status='ok';matched=0;agent_flag_count=0;module_lists_ok=0;module_lists_failed=0;nonstandard_module_count=0}
try {
 $java=Get-CimInstance Win32_Process -Filter "Name='java.exe' OR Name='javaw.exe'"
 foreach($proc in $java) {
  $line=$proc.CommandLine
  if (-not $line -or $line -notmatch '(?i)(?:^|\s)(net\.minecraft\.client\.main\.Main|net\.fabricmc\.loader(?:\.impl)?\.launch\.knot\.KnotClient|org\.quiltmc\.loader\.impl\.launch\.knot\.KnotClient|cpw\.mods\.modlauncher\.Launcher)(?:\s|$)') { continue }
  $m=[regex]::Match($line,'(?i)(?:^|\s)--gameDir\s+(?:"([^"]+)"|([^\s]+))')
  if(-not $m.Success){continue}
  $d=if($m.Groups[1].Success){$m.Groups[1].Value}else{$m.Groups[2].Value}
  try { if([System.IO.Path]::GetFullPath($d).TrimEnd('\') -ine $root){continue} } catch {continue}
  $out.matched++
  if($line -match '(?i)(?:^|\s|")-(?:javaagent:|agentlib:|agentpath:)'){$out.agent_flag_count++}
  try {
   $p=Get-Process -Id $proc.ProcessId -ErrorAction Stop
   $javaHome=[System.IO.Path]::GetDirectoryName($p.Path)
   $system=[System.IO.Path]::GetFullPath($env:SystemRoot).TrimEnd('\')+'\'
   $selected=$root+'\'
   foreach($mod in $p.Modules){
    $f=$mod.FileName
    if($f -and -not $f.StartsWith($system,[StringComparison]::OrdinalIgnoreCase) -and -not $f.StartsWith($javaHome+'\',[StringComparison]::OrdinalIgnoreCase) -and -not $f.StartsWith($selected,[StringComparison]::OrdinalIgnoreCase)){
      $out.nonstandard_module_count++
    }
   }
   $out.module_lists_ok++
  } catch {$out.module_lists_failed++}
 }
 if($out.matched -eq 0){$out.status='not_found'}
} catch {$out.status='unavailable'}
$out | ConvertTo-Json -Compress
"""

def inspect_process(root: Path, enabled: bool) -> dict:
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
    try:
        p = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", PS_SCAN],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=20, env=env, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        data = json.loads(p.stdout)
        if not isinstance(data, dict) or data.get("status") not in ("ok","not_found","unavailable"):
            return {"status":"unavailable"}
        return {"status": data["status"], **{k:max(0,min(100000,int(data.get(k,0)))) for k in ("matched","agent_flag_count","module_lists_ok","module_lists_failed","nonstandard_module_count")}}
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        return {"status":"unavailable"}

def scan(root_text: str, process_opt_in: bool, progress=lambda *a:None, cancelled=lambda:False, rules_file: Path | None=None) -> dict:
    root = validate_root(root_text)
    started = time.monotonic()
    deadline = started + MAX_SECONDS
    revision, rules = load_rules(rules_file)
    records = []
    incomplete = False
    examined = 0
    skipped = 0
    total = 0
    progress("Minecraft JAR dosyaları", 12)
    try:
        for path, category in candidates(root):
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
                digest = hash_file(path, deadline, cancelled)
                ids, cues = archive_metadata(path)
                rule = rules.get(digest)
                verdict = rule["verdict"] if rule else ("review" if cues else "unclassified")
                # No filenames or paths in report: mod IDs and hashes are enough for lookup.
                record = {"category":category, "size_bytes":size, "sha256":digest, "mod_ids":ids, "signals":cues, "verdict":verdict}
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
    proc = inspect_process(root, process_opt_in)
    if cancelled():
        return {"status":"cancelled"}
    incomplete = incomplete or (process_opt_in and (proc["status"] != "ok" or proc.get("module_lists_failed",0)>0))
    known = sum(r["verdict"]=="known_cheat" for r in records)
    review = sum(r["verdict"]=="review" for r in records)
    unknown = sum(r["verdict"]=="unclassified" for r in records)
    approved = sum(r["verdict"]=="approved" for r in records)
    process_review = bool(proc.get("agent_flag_count",0) or proc.get("nonstandard_module_count",0))
    result = "known_signature" if known else "review" if review or process_review else "unverified" if incomplete or unknown or not records or not rules else "no_verified_match"
    report = {
      "schema":1, "tool_version":VERSION, "created_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
      "catalog_revision":revision, "catalog_entries":len(rules), "status":"complete", "classification":result,
      "coverage":{"files_scanned":len(records),"files_skipped":skipped,"bytes_scanned":total,"incomplete":incomplete,"process_opt_in":process_opt_in},
      "counts":{"known_signature":known,"review":review,"unclassified":unknown,"approved":approved},
      "process":proc, "jars":records,
      "notice":"Bu yerel kullanıcı raporu kesin hile kanıtı değildir. Bilinmeyen dosya veya farklı modül tek başına ceza gerekçesi değildir; rapor değiştirilebilir."
    }
    progress("Rapor hazır; hiçbir veri gönderilmedi",100)
    return report
