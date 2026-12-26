"""Generate a Store MSIX staging directory. No signing credentials or publisher IDs stored."""
import argparse
import re
import shutil
import struct
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

FOUND="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
UAP="http://schemas.microsoft.com/appx/manifest/uap/windows10"
UAP10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
RESCAP="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
for prefix,uri in [("",FOUND),("uap",UAP),("uap10",UAP10),("rescap",RESCAP)]:
    ET.register_namespace(prefix,uri)

def tag(ns,name):return f"{{{ns}}}{name}"
def elem(parent,name,text=None,attrs=None,ns=FOUND):
    node=ET.SubElement(parent,tag(ns,name),attrs or {})
    if text is not None:node.text=text
    return node

def make_manifest(name,publisher,publisher_display,version="1.0.0.0"):
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}",name):raise ValueError("Invalid Microsoft package name")
    if not publisher.startswith("CN=") or not publisher_display.strip():raise ValueError("Exact Partner Center Publisher and PublisherDisplayName required")
    if not re.fullmatch(r"\d+\.\d+\.\d+\.0",version) or any(int(n)>65535 for n in version.split(".")):
        raise ValueError("Store version must consist of four bounded integers, ending in zero")
    package=ET.Element(tag(FOUND,"Package"),{"IgnorableNamespaces":"uap uap10 rescap"})
    elem(package,"Identity",attrs={"Name":name,"Publisher":publisher,"Version":version,"ProcessorArchitecture":"x64"})
    props=elem(package,"Properties")
    elem(props,"DisplayName","FuyaCheck")
    elem(props,"PublisherDisplayName",publisher_display)
    elem(props,"Description","Minecraft için gönüllü, yerel dosya ve işlem göstergesi incelemesi.")
    elem(props,"Logo","Assets\\StoreLogo.png")
    resources=elem(package,"Resources")
    elem(resources,"Resource",attrs={"Language":"tr-TR"})
    deps=elem(package,"Dependencies")
    elem(deps,"TargetDeviceFamily",attrs={"Name":"Windows.Desktop","MinVersion":"10.0.19041.0","MaxVersionTested":"10.0.26100.0"})
    caps=elem(package,"Capabilities")
    elem(caps,"Capability",attrs={"Name":"runFullTrust"},ns=RESCAP)
    apps=elem(package,"Applications")
    app=elem(apps,"Application",attrs={"Id":"FuyaCheck","Executable":"FuyaCheck.exe",
        tag(UAP10,"RuntimeBehavior"):"packagedClassicApp",tag(UAP10,"TrustLevel"):"mediumIL"})
    elem(app,"VisualElements",attrs={"DisplayName":"FuyaCheck","Description":"Yerel Minecraft incelemesi",
        "Square150x150Logo":"Assets\\Square150x150Logo.png","Square44x44Logo":"Assets\\Square44x44Logo.png","BackgroundColor":"transparent"},ns=UAP)
    ET.indent(package)
    return ET.tostring(package,encoding="utf-8",xml_declaration=True)

def png_icon(size):
    # Geometric shield with check, neutral palette, transparent background.
    # Rasterized from a tiny original polygon drawing with supersampling.
    def polygon(x,y,pts):
        inside=False
        j=len(pts)-1
        for i,(xi,yi) in enumerate(pts):
            xj,yj=pts[j]
            if ((yi>y)!=(yj>y)) and x<(xj-xi)*(y-yi)/(yj-yi)+xi:inside=not inside
            j=i
        return inside
    shield=[(.5,.1),(.83,.23),(.77,.62),(.5,.87),(.23,.62),(.17,.23)]
    check=[(.30,.48),(.36,.42),(.46,.54),(.66,.32),(.73,.39),(.46,.68)]
    raw=bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            rgba=[0,0,0,0]
            for sy in (.125,.375,.625,.875):
                for sx in (.125,.375,.625,.875):
                    xx=(x+sx)/size;yy=(y+sy)/size
                    pixel=(120,187,151,255) if polygon(xx,yy,check) else (35,38,41,255) if polygon(xx,yy,shield) else (0,0,0,0)
                    for k,v in enumerate(pixel):rgba[k]+=v
            raw.extend(round(v/16) for v in rgba)
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",size,size,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")

def stage(exe,out,name,publisher,display,version):
    if not exe.is_file() or exe.read_bytes()[:2]!=b"MZ":raise ValueError("FuyaCheck Windows executable required")
    if out.exists():raise ValueError("New staging directory required")
    out.mkdir(parents=True)
    (out/"Assets").mkdir()
    shutil.copyfile(exe,out/"FuyaCheck.exe")
    (out/"AppxManifest.xml").write_bytes(make_manifest(name,publisher,display,version))
    for filename,n in [("StoreLogo.png",50),("Square150x150Logo.png",150),("Square44x44Logo.png",44)]:
        (out/"Assets"/filename).write_bytes(png_icon(n))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe",type=Path,required=True);ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--package-name",required=True);ap.add_argument("--publisher",required=True)
    ap.add_argument("--publisher-display-name",required=True);ap.add_argument("--version",default="1.0.0.0")
    a=ap.parse_args();stage(a.exe,a.out,a.package_name,a.publisher,a.publisher_display_name,a.version)
if __name__=="__main__":main()
