"""Local report views: no file paths, no additional scanning or network."""
from collections import defaultdict

CATEGORIES=("Combat","Movement","Render/world","Utility","Client")
CATEGORY_LABELS={"Combat":"Combat","Movement":"Movement","Render/world":"Render / World",
                 "Utility":"Utility","Client":"İstemciler"}

def index_report(report):
    # Group identical file hashes; counts are separate for file copies and unique content.
    jars={}
    modules={name:{} for name in CATEGORIES}
    for entry in report.get("jars",[]):
        digest=entry["sha256"]
        details=entry.get("deep_scan",{})
        existing=jars.get(digest)
        if existing:
            existing["copies"]+=1
        else:
            jars[digest]={"entry":entry,"copies":1}
        for hit in details.get("findings",[]):
            category=hit.get("category","Utility")
            group=modules.setdefault(category,{})
            key=hit["module"]
            item=group.setdefault(key,{"jars":{},"filename_count":0})
            item["jars"][digest]=hit
        for name in details.get("client_name_indicators",[]):
            item=modules["Client"].setdefault(name,{"jars":{},"filename_count":0})
            item["jars"].setdefault(digest,{"confidence":"identifier_only","evidence":{"client_filename":1}})
    filename=dict(report.get("client_filename_indicators",{}))
    for name,count in filename.items():
        modules["Client"].setdefault(name,{"jars":{},"filename_count":0})["filename_count"]+=count
    suspicious=[]
    for digest,item in jars.items():
        entry=item["entry"]
        details=entry.get("deep_scan",{})
        # Corrupt/incomplete archives without cheat indicators are coverage issues, not matches.
        cues={"review_mod_id","agent_manifest","module_identifier_match","client_filename_indicator"}
        if entry.get("verdict")=="known_cheat" or details.get("findings") or details.get("client_name_indicators") or cues.intersection(entry.get("signals",[])):
            suspicious.append((digest,item))
    runtime=report.get("process",{})
    return {"jars":jars,"modules":modules,"suspicious":suspicious,"filename":filename,"runtime":runtime,
            "matches":len(suspicious)+sum(filename.values()),
            "module_count":sum(len(group) for group in modules.values()),
            "live_count":len({row["name"] for row in runtime.get("named_indicators",[])})}

def module_lines(index, category=None):
    groups=index["modules"]
    selected=[category] if category else list(groups)
    lines=[]
    for group in selected:
        items=groups.get(group,{})
        lines.append(f"{CATEGORY_LABELS.get(group,group).upper()}  •  {len(items)} farklı gösterge")
        if not items:lines.append("  Eşleşme bulunmadı.")
        for name,data in sorted(items.items(),key=lambda x:x[0].casefold()):
            lines.append(f"• {name}  |  {len(data['jars'])} farklı JAR"+(f" + {data['filename_count']} dosya adı" if data['filename_count'] else ""))
            for digest,hit in sorted(data["jars"].items()):
                label="İsim eşleşmesi" if hit.get("confidence")=="identifier_only" else "Bağlamsal gösterge"
                evidence=", ".join(f"{key}: {value}" for key,value in hit.get("evidence",{}).items())
                lines.append(f"    JAR {digest[:12]}  •  {label}  •  {evidence}")
        lines.append("")
    return lines

def match_lines(index):
    lines=[f"HİLE EŞLEŞMESİ  •  {index['matches']} farklı JAR / dosya adı göstergesi",
           "Aynı SHA-256 tek kez sayılır; kopyalar ayrıca belirtilir.",
           "Ad eşleşmesi veya agent işareti tek başına kesin hile kanıtı değildir.",""]
    for digest,item in index["suspicious"]:
        jar=item["entry"];deep=jar.get("deep_scan",{})
        exact="Doğrulanmış katalog imzası" if jar.get("verdict")=="known_cheat" else "İncelenecek gösterge"
        modules=sorted({f["module"] for f in deep.get("findings",[])} | set(deep.get("client_name_indicators",[])),key=str.casefold)
        lines.append(f"• JAR {digest[:12]}  |  {exact}  |  {item['copies']} kopya")
        if jar.get("mod_ids"):lines.append(f"    Mod ID: {', '.join(jar['mod_ids'])}")
        if modules:lines.append(f"    Göstergeler: {', '.join(modules)}")
        elif jar.get("signals"):lines.append(f"    İşaret: {', '.join(jar['signals'])}")
    for name,count in sorted(index["filename"].items()):
        lines.append(f"• {name}  |  {count} dosya adı eşleşmesi (içerik okunmadı)")
    if not index["matches"]:lines.append("Eşleşme yok. Bu, hilesiz olduğunu kanıtlamaz.")
    return lines

def runtime_lines(index):
    runtime=index["runtime"]; status=runtime.get("status","unavailable")
    labels={"ok":"İşlem bulundu","not_found":"Minecraft işlemi bulunamadı","unavailable":"İşlem verisi alınamadı",
            "not_authorized":"İzin verilmedi","windows_only":"Yalnız Windows"}
    lines=["AÇIK HİLELER  •  ANLIK MINECRAFT İŞLEMİ",labels.get(status,"İşlem verisi sınırlı"),
           "Diskteki JAR göstergeleri bu bölüme dahil edilmez.","",
           f"Tanımlanan Minecraft işlemi: {runtime.get('matched',0)}",
           f"JVM agent işareti olan işlem: {runtime.get('agent_flag_count',0)}",
           f"Normal modül listesi okunabilen: {runtime.get('module_lists_ok',0)}",
           f"Okunamayan: {runtime.get('module_lists_failed',0)}",
           f"Standart dizin dışında yüklenmiş yerel modül: {runtime.get('nonstandard_module_count',0)}","",
           f"BİLİNEN İSİM GÖSTERGESİ • {index['live_count']}"]
    source_labels={"startup_agent":"JVM başlangıç agent adı","startup_classpath":"JVM başlangıç classpath adı",
                   "loaded_native_module":"Yüklenmiş yerel modül adı"}
    for row in runtime.get("named_indicators",[]):
        lines.append(f"• {row['name']}  |  {source_labels.get(row['source'],row['source'])}  |  {row['count']}")
    if not index["live_count"]:lines.append("Bilinen isim eşleşmesi bulunmadı.")
    lines.extend(["","Not: Agent ve alışılmadık DLL göstergeleri meşru araçlarda da olabilir. Classpath bir başlangıç parametresidir; etkin hile modülünü kanıtlamaz. Bellek içi/gizlenmiş kod ve kapatılmış oyun tespit garantisi değildir."])
    return lines

def coverage_lines(report):
    c=report.get("coverage",{});d=report.get("deep_scan",{})
    return ["TARAMA KAPSAMI",
            f"İncelenen ilgili JAR: {c.get('files_scanned',0)}",
            f"Atlanan dosya: {c.get('files_skipped',0)}",
            f"İlgisiz ve rapora alınmayan JAR: {c.get('unrelated_jars_omitted',0)}",
            f"Kontrol edilen dosya / dizin adı: {c.get('local_entries_examined',0)}",
            f"Bulunan oyun profili: {c.get('game_profiles_found',0)}",
            f"Sınıf: {d.get('class_entries',0)} • Gömülü JAR: {d.get('nested_archives',0)}",
            f"İsim kataloğu: {d.get('heuristic_catalog_entries',0)} • Doğrulanmış imza: {report.get('catalog_entries',0)}",
            f"Kapsam sınırlı: {'Evet' if c.get('incomplete') else 'Hayır'}","",
            "Rapor yereldir; otomatik cezalandırma ve veri gönderme yoktur."]
