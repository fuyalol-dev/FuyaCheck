"""Bounded, static Java archive review. Never executes or extracts archive contents."""
from __future__ import annotations
import io
import re
import struct
import time
import zipfile
import zlib
from collections import defaultdict

# Names are heuristic cues, including names shared with legitimate mods.
GROUPS = {
    "Combat": "AimAssist KillAura Aura TriggerBot AutoClicker Reach HitBoxes AutoCrystal CrystalAura AnchorAura AutoAnchor AutoTotem AutoSword AutoWeapon AutoArmor Criticals Velocity AntiKnockback WTap STap ClickAura MultiAura BowAimbot AutoBow FastBow ElytraTarget ElytraAim TargetStrafe Backtrack NoSwing AutoPot AutoGap Surround AutoTrap HoleFill BedAura AutoMine",
    "Movement": "Flight Fly Speed BHop BunnyHop Scaffold Jesus Spider Step NoFall AntiFall HighJump LongJump Timer NoSlow NoSlowDown FastSneak InventoryMove AirJump Jetpack ElytraFly ElytraBoost BoatFly PacketFly Blink Phase NoClip FastClimb",
    "Render/world": "XRay CaveFinder ESP PlayerESP EntityESP StorageESP ChestESP Tracers Freecam Fullbright WallHack Chams Nametags Radar Search BlockESP LogoutSpots BaseFinder TunnelESP OreESP",
    "Utility": "AutoFish AutoEat AutoTool FastPlace FastBreak Nuker AutoFarm Baritone ChestStealer AutoLoot InventoryCleaner NoRender AutoRespawn AutoSprint SprintReset AntiAFK AutoDisconnect PacketMine FastUse AutoMarket",
    "Client": "MeteorClient Meteor Wurst WurstClient LiquidBounce BleachHack Anubis AnubisClient Nursultan NursultanClient ThunderHack ThunderHackRecode Aristois ImpactClient InertiaClient FutureClient RusherHack LambdaClient KamiBlue AresClient Huzuni SigmaClient VapeClient RavenBPlus RavenBPlusPlus SalHack SeppukuClient PhobosClient WurstPlus WeepCraft RiseClient",
}
# Generic tokens such as "speed", "aura", "timer" and "meteor" are weak and
# only match in module-shaped class or translation identifiers, not bare constants.
AMBIGUOUS = frozenset("aura fly flight speed step timer jesus spider blink phase search radar nametags meteor velocity criticals surround scaffold".split())
EXTRA_ALIASES = {"killaura": "KillAura", "aimbot": "AimAssist", "autoclick": "AutoClicker",
                 "antikb":"AntiKnockback", "antiknockback":"AntiKnockback",
                 "nursultan":"Nursultan", "nursultanclient":"NursultanClient",
                 "elytratarget":"ElytraTarget", "stap":"STap", "wtap":"WTap"}
# "S Tap" above is represented via the explicit alias; no one-letter indicators.
CATALOG = {re.sub(r"[^a-z0-9]", "", name.lower()): (name, group)
           for group, names in GROUPS.items() for name in names.split() if len(name)>2}
CATALOG.update({k: (v, "Combat" if v not in ("Nursultan","NursultanClient") else "Client") for k,v in EXTRA_ALIASES.items()})
MAX_INDEX = 35000
MAX_ENTRIES = 150000
MAX_CLASS = 1024 * 1024
MAX_RESOURCE = 256 * 1024
MAX_NESTED = 24 * 1024 * 1024
MAX_EXPANDED = 768 * 1024 * 1024
MAX_DEPTH = 2
MAX_NESTED_COUNT = 96
IDENT = re.compile(r"[A-Za-z0-9_ .:/\$-]{2,160}\Z")
MODULE_CONTEXT = re.compile(r"(?:^|[./_:/\\-])(?:modules?|features?|hacks?|cheats?)(?:[./_:/\\-]|$)", re.I)

def matches(value: str, source: str):
    if not IDENT.fullmatch(value):
        return set()
    context = bool(MODULE_CONTEXT.search(value))
    components = re.split(r"[./:$\\]", value)
    # Only exact whole identifiers/components after separator normalization.
    # Suffix handling detects e.g. KillAuraModule and AimAssistFeature.
    result = set()
    for component in components:
        token = re.sub(r"[^a-z0-9]", "", component.lower())
        for suffix in ("module", "feature", "hack", "mixin"):
            if token.endswith(suffix) and len(token)>len(suffix)+2:
                token = token[:-len(suffix)]
                break
        if token in CATALOG and (token not in AMBIGUOUS or context):
            result.add(CATALOG[token])
    return result

def class_constants(raw: bytes):
    """Read JVM constant-pool UTF8 entries; no decompilation or code execution."""
    if len(raw)<10 or raw[:4]!=b"\xca\xfe\xba\xbe":
        raise ValueError("class header")
    count = struct.unpack_from(">H", raw, 8)[0]
    pos, index = 10, 1
    while index < count:
        if pos >= len(raw):
            raise ValueError("short constant pool")
        tag = raw[pos]
        pos += 1
        if tag == 1:
            if pos+2>len(raw): raise ValueError("short UTF8")
            size=struct.unpack_from(">H",raw,pos)[0]
            pos+=2
            if pos+size>len(raw): raise ValueError("short UTF8 payload")
            if 2 <= size <= 160:
                # Names are ASCII; discard other text (never export raw strings).
                try: yield raw[pos:pos+size].decode("ascii")
                except UnicodeError: pass
            pos+=size
        elif tag in (3,4,9,10,11,12,17,18):
            pos+=4
        elif tag in (5,6):
            pos+=8; index+=1
        elif tag in (7,8,16,19,20):
            pos+=2
        elif tag==15:
            pos+=3
        else:
            raise ValueError("unknown constant tag")
        if pos>len(raw): raise ValueError("short constant")
        index+=1

class Budget:
    def __init__(self, deadline, cancelled):
        self.deadline=deadline
        self.cancelled=cancelled
        self.entries=0
        self.expanded=0
        self.nested=0
    def active(self):
        return not self.cancelled() and time.monotonic()<self.deadline and self.entries<MAX_ENTRIES and self.expanded<MAX_EXPANDED
    def read(self,z,info,limit):
        if not self.active() or info.file_size>limit or self.expanded+info.file_size>MAX_EXPANDED:
            return None
        with z.open(info) as stream:
            raw=stream.read(limit+1)
        self.expanded+=len(raw)
        if len(raw)>limit or len(raw)!=info.file_size:
            return None
        return raw

def inspect(path, budget):
    findings=defaultdict(lambda: defaultdict(int))
    coverage={"minecraft_marker":False,"class_entries":0,"resource_entries":0,"nested_archives":0,"skipped_entries":0,"incomplete":False}
    def add(found,source):
        for name,group in found:
            findings[(name,group)][source]+=1
    def skip():
        coverage["skipped_entries"]+=1
        coverage["incomplete"]=True
    def walk(z, depth):
        entries=z.infolist()
        if len(entries)>MAX_INDEX:
            skip(); return
        for info in entries:
            if not budget.active():
                skip(); return
            budget.entries+=1
            name=info.filename
            low=name.lower()
            if info.is_dir(): continue
            if low in ("fabric.mod.json","quilt.mod.json","meta-inf/mods.toml","meta-inf/neoforge.mods.toml") or low.startswith(("net/minecraft/","net/fabricmc/","net/minecraftforge/","net/neoforged/","org/quiltmc/")):
                coverage["minecraft_marker"]=True
            try:
                if low.endswith(".class"):
                    add(matches(name[:-6],"class_name"),"class_name")
                    raw=budget.read(z, info, MAX_CLASS)
                    if raw is None: skip(); continue
                    found=set()
                    for i,value in enumerate(class_constants(raw)):
                        if i % 256==0 and not budget.active(): skip(); return
                        found.update(matches(value,"constant_pool"))
                    coverage["class_entries"]+=1
                    add(found,"constant_pool")
                elif low.endswith(".jar"):
                    if depth>=MAX_DEPTH or budget.nested>=MAX_NESTED_COUNT:
                        skip(); continue
                    raw=budget.read(z, info, MAX_NESTED)
                    if raw is None: skip(); continue
                    budget.nested+=1
                    coverage["nested_archives"]+=1
                    with zipfile.ZipFile(io.BytesIO(raw)) as child: walk(child,depth+1)
                elif low.endswith((".json",".toml",".properties",".lang")) and (
                    MODULE_CONTEXT.search(low) or "/lang/" in low or low in (
                        "fabric.mod.json","quilt.mod.json","meta-inf/mods.toml","meta-inf/neoforge.mods.toml")):
                    raw=budget.read(z,info,MAX_RESOURCE)
                    if raw is None: skip(); continue
                    # Scan identifiers only: raw text, values, names and paths never appear in reports.
                    found=set()
                    for match in re.finditer(rb"[A-Za-z0-9_.:/\$ -]{2,160}",raw):
                        found.update(matches(match.group().decode("ascii").strip(),"resource_identifier"))
                    coverage["resource_entries"]+=1
                    add(found,"resource_identifier")
            except (OSError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile,EOFError,zlib.error):
                skip()
    try:
        with zipfile.ZipFile(path) as archive: walk(archive,0)
    except (OSError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile,EOFError,zlib.error):
        skip()
    return {"findings":[{"module":name,"category":group,"evidence":dict(sorted(sources.items()))}
                       for (name,group),sources in sorted(findings.items())],**coverage}

def client_filename(filename):
    """Known client tokens only; never return the filename or its path."""
    stem = filename.rsplit(".",1)[0]
    stem = re.sub(r"(?:[-_ .]v?\d[\w. -]*)$", "", stem, flags=re.I)
    return sorted({name for name,group in matches(stem,"filename") if group=="Client"})
