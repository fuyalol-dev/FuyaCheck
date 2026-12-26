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
    "Combat": "AimAssist KillAura Aura TriggerBot AutoClicker Reach HitBoxes AutoCrystal CrystalAura AnchorAura AutoAnchor AutoTotem AutoSword AutoWeapon AutoArmor Criticals Velocity AntiKnockback WTap STap ClickAura MultiAura BowAimbot AutoBow FastBow ElytraTarget ElytraAim TargetStrafe Backtrack NoSwing AutoPot AutoGap Surround AutoTrap HoleFill BedAura AutoMine AimBot AutoAttack AttackAura AutoHit SilentAim TargetAura ClickAssist ReachAssist DoubleClick HitSelect HitDelayFix NoHitDelay AutoPearl CrystalOptimizer CrystalAssist AnchorAssist PearlAura AutoExplosion AutoShield ShieldBreaker AutoMace MaceAura FastTotem AutoRefill ProjectileAura HitboxExpand AntiBot",
    "Movement": "Flight Fly Speed BHop BunnyHop Scaffold Jesus Spider Step NoFall AntiFall HighJump LongJump Timer NoSlow NoSlowDown FastSneak InventoryMove AirJump Jetpack ElytraFly ElytraBoost BoatFly PacketFly Blink Phase NoClip FastClimb AirWalk AirStrafe FastFall FastSwim WaterWalk WaterSpeed SpeedHack FlyHack FlightHack ElytraFlight ElytraSpeed ElytraControl ElytraGlide JetpackFly Glide Dolphin DolphinSwim LongJumpAssist NoWeb NoPush ReverseStep AutoWalk SafeWalk Parkour FastLadder FastBridge PhaseWalk GhostWalk AntiVoid NoJumpDelay Sprint OmniSprint Strafe IceSpeed BoatSpeed VehicleFly EntitySpeed EntityFly FastTrident RiptideFly",
    "Render/world": "XRay CaveFinder ESP PlayerESP EntityESP StorageESP ChestESP Tracers Freecam Fullbright WallHack Chams Nametags Radar Search BlockESP LogoutSpots BaseFinder TunnelESP OreESP StashESP StashFinder StashLogger StashDetector ChunkFinder ChunkESP EntityFinder PlayerFinder HoleESP HoleFinder MobESP CrystalESP ItemESP ShulkerESP EnderChestESP ChestFinder TileEntityESP BlockFinder OreFinder CaveESP DungeonFinder SpawnerESP SpawnerFinder PortalESP PortalFinder AncientDebrisESP AncientDebrisFinder TracerESP FreeLook FreeCamera WallESP XRayVision BetterXRay AdvancedXRay PlayerRadar StorageRadar NoFog NightVision NametagESP ChestTracker PlayerTracker",
    "Utility": "AutoFish AutoEat AutoTool FastPlace FastBreak Nuker AutoFarm Baritone ChestStealer AutoLoot InventoryCleaner NoRender AutoRespawn AutoSprint SprintReset AntiAFK AutoDisconnect PacketMine FastUse AutoMarket AutoSell AutoBuy AutoTrade AutoCraft AutoEnchant AutoRepair AutoMinecart AutoCart AutoBed AutoAnchorPlace AutoAnchorCharge AutoAnchorBreak FastInteract FastConsume FastEat FastUseItem AutoDisconnectOnDeath AutoReconnect AutoLogin AutoLeave NoInteractDelay FastInventory InventoryManager AutoSort AutoPickup ChestAura ItemLooter FastLoot AutoBuild Builder BedBreaker Fucker Exploit PacketExploit PacketSpoof CrashExploit AutoWither",
    "Client": "MeteorClient Meteor Wurst WurstClient LiquidBounce BleachHack Anubis AnubisClient Nursultan NursultanClient ThunderHack ThunderHackRecode Aristois ImpactClient InertiaClient FutureClient RusherHack LambdaClient KamiBlue AresClient Huzuni SigmaClient VapeClient RavenBPlus RavenBPlusPlus SalHack SeppukuClient PhobosClient WurstPlus WeepCraft RiseClient",
}
# Common Minecraft/Java words alone are weak evidence. In mod archives they
# are still listed as requested, but with a distinct confidence label.
AMBIGUOUS = frozenset("aura fly flight speed step timer jesus spider blink phase search radar nametags meteor velocity criticals surround scaffold sprint strafe glide parkour nightvision reach fullbright norender longjump esp".split())
CATALOG = {re.sub(r"[^a-z0-9]", "", name.lower()): (name, group)
           for group, names in GROUPS.items() for name in names.split() if len(name)>2}
EXTRA_ALIASES = {
    "aimbot": "AimAssist", "autoclick": "AutoClicker", "antikb":"AntiKnockback",
    "killaura":"KillAura", "killauras":"KillAura", "hitbox":"HitBoxes",
    "elytratargeter":"ElytraTarget", "espblock":"BlockESP", "espstash":"StashESP",
    "findstash":"StashFinder", "stashfinderesp":"StashFinder", "stashfind":"StashFinder",
    "storagefinder":"StashFinder", "stashes":"StashFinder", "wallhackesp":"ESP",
    "xrayhack":"XRay", "flyhack":"Fly", "flighthack":"Flight", "speedhack":"Speed",
    "auraattack":"Aura", "stap":"STap", "wtap":"WTap", "aimassistfeature":"AimAssist",
}
for alias,name in EXTRA_ALIASES.items():
    canonical=re.sub(r"[^a-z0-9]","",name.lower())
    if canonical in CATALOG:
        CATALOG[alias]=CATALOG[canonical]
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

def split_matches(value: str):
    if not IDENT.fullmatch(value):
        return set(),set()
    context=bool(MODULE_CONTEXT.search(value))
    components=re.split(r"[./:$\\]",value)
    strong,weak=set(),set()
    for component in components:
        token=re.sub(r"[^a-z0-9]","",component.lower())
        shaped=False
        # Direct aliases are checked first, then module/wrapper prefixes and suffixes.
        candidate_tokens=[token]
        for label in ("module","feature","hack","mixin","check","handler"):
            if token.endswith(label) and len(token)>len(label)+2:
                candidate_tokens.append(token[:-len(label)]);shaped=True
            if token.startswith(label) and len(token)>len(label)+2:
                candidate_tokens.append(token[len(label):]);shaped=True
        for candidate in candidate_tokens:
            if candidate not in CATALOG: continue
            name,group=CATALOG[candidate]
            canonical=re.sub(r"[^a-z0-9]","",name.lower())
            if canonical in AMBIGUOUS and not (context or shaped):
                weak.add((name,group))
            else:
                strong.add((name,group))
            break
    return strong,weak-strong

def matches(value: str, source: str):
    return split_matches(value)[0]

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

def inspect(path, budget, game_scope=False):
    weak_findings=defaultdict(lambda: defaultdict(int))
    findings=defaultdict(lambda: defaultdict(int))
    coverage={"minecraft_marker":False,"mod_marker":False,"class_entries":0,"resource_entries":0,"nested_archives":0,"skipped_entries":0,"incomplete":False}
    def add(found,source):
        for name,group in found:
            findings[(name,group)][source]+=1
    def add_weak(found,source):
        for name,group in found:
            weak_findings[(name,group)]["generic_"+source]+=1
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
            if low in ("fabric.mod.json","quilt.mod.json","meta-inf/mods.toml","meta-inf/neoforge.mods.toml"):
                coverage["mod_marker"]=True
            if coverage["mod_marker"] or low.startswith(("net/minecraft/","net/fabricmc/","net/minecraftforge/","net/neoforged/","org/quiltmc/")):
                coverage["minecraft_marker"]=True
            try:
                if low.endswith(".class"):
                    strong,weak=split_matches(name[:-6]);add(strong,"class_name");add_weak(weak,"class_name")
                    raw=budget.read(z, info, MAX_CLASS)
                    if raw is None: skip(); continue
                    found=set();weak_set=set()
                    for i,value in enumerate(class_constants(raw)):
                        if i % 256==0 and not budget.active(): skip(); return
                        strong,weak=split_matches(value);found.update(strong);weak_set.update(weak)
                    coverage["class_entries"]+=1
                    add(found,"constant_pool");add_weak(weak_set-found,"constant_pool")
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
                    found=set();weak_set=set()
                    for match in re.finditer(rb"[A-Za-z0-9_.:/\$ -]{2,160}",raw):
                        strong,weak=split_matches(match.group().decode("ascii").strip());found.update(strong);weak_set.update(weak)
                    coverage["resource_entries"]+=1
                    add(found,"resource_identifier");add_weak(weak_set-found,"resource_identifier")
            except (OSError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile,EOFError,zlib.error):
                skip()
    try:
        with zipfile.ZipFile(path) as archive: walk(archive,0)
    except (OSError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile,EOFError,zlib.error):
        skip()
    # Weak bare names without a game/mod context are not reported from unrelated
    # Java applications or ordinary vanilla resources.
    if game_scope or coverage["mod_marker"] or findings:
        for key,sources in weak_findings.items():
            for source,count in sources.items():
                findings[key][source]+=count
    return {"findings":[{"module":name,"category":group,
                         "confidence":"identifier_only" if all(k.startswith("generic_") for k in sources) else "contextual_indicator",
                         "evidence":dict(sorted(sources.items()))}
                       for (name,group),sources in sorted(findings.items())],**coverage}

def client_filename(filename):
    """Known client tokens only; never return the filename or its path."""
    stem = filename.rsplit(".",1)[0]
    stem = re.sub(r"(?:[-_ .]v?\d[\w. -]*)$", "", stem, flags=re.I)
    strong,weak=split_matches(stem)
    return sorted({name for name,group in strong|weak if group=="Client"})
