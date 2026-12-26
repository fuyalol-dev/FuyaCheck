import io
import json
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import deep_scan
import scanner

def fake_class(*values):
    # Minimal constant-pool fixture, not executable code.
    entries=[b"\x01"+struct.pack(">H",len(s.encode()))+s.encode() for s in values]
    return b"\xca\xfe\xba\xbe"+struct.pack(">HHH",0,65,len(entries)+1)+b"".join(entries)

class DeepTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.game=self.root/"game"
        (self.game/"mods").mkdir(parents=True)
    def tearDown(self):self.temp.cleanup()
    def write(self,path,entries):
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for k,v in entries.items():z.writestr(k,v)
    def test_class_names_and_constants(self):
        path=self.game/"mods"/"renamed.jar"
        self.write(path,{"client/modules/combat/KillAura.class":fake_class("Aim Assist","ElytraTarget","private-example","net/minecraft/client/Minecraft"),
                         "client/modules/Velocity.class":fake_class("AutoCrystal")})
        report=scanner.scan(str(self.game),False)
        findings={x["module"]:x["evidence"] for x in report["jars"][0]["deep_scan"]["findings"]}
        self.assertIn("KillAura",findings)
        self.assertIn("AimAssist",findings)
        self.assertIn("ElytraTarget",findings)
        self.assertIn("AutoCrystal",findings)
        self.assertIn("Velocity",findings)
        self.assertEqual(report["classification"],"review")
        self.assertEqual(report["counts"]["known_signature"],0)
        self.assertNotIn("private-example",json.dumps(report))
    def test_nested_jar_and_client_aliases(self):
        inner=io.BytesIO()
        with zipfile.ZipFile(inner,"w") as z:
            z.writestr("foo/X.class",fake_class("KillAura","Nursultan","MeteorClient","Anubis"))
        self.write(self.game/"mods"/"outer.jar",{"META-INF/jars/inner.jar":inner.getvalue()})
        r=scanner.scan(str(self.game),False)
        self.assertEqual(r["deep_scan"]["nested_archives"],1)
        self.assertEqual(r["deep_scan"]["distinct_module_indicators"],4)
    def test_ambiguous_normal_terms_are_weak_in_mod_scope(self):
        self.write(self.game/"mods"/"ordinary.jar",{"app/Timer.class":fake_class("speed","flight","timer","waterfall","cat")})
        r=scanner.scan(str(self.game),False)
        fs={f["module"]:f["confidence"] for f in r["jars"][0]["deep_scan"]["findings"]}
        self.assertEqual(fs,{"Flight":"identifier_only","Speed":"identifier_only","Timer":"identifier_only"})
        self.assertEqual(r["classification"],"review")
        self.assertEqual(r["counts"]["known_signature"],0)
    def test_requested_indicators_and_aliases(self):
        path=self.game/"mods"/"unknown.jar"
        self.write(path,{"a/B.class":fake_class("Speed","Flight","Fly","XRay","ESP","BlockESP","Stash ESP","stash_finder","Kill Aura","Aura"),
                         "client/modules/ModuleSpeed.class":fake_class("ModuleFlight"),
                         "client/features/AuraModule.class":fake_class("Meteor","NoRender","Fullbright")})
        r=scanner.scan(str(self.game),False)
        found={f["module"]:f["confidence"] for f in r["jars"][0]["deep_scan"]["findings"]}
        for key in ("Speed","Flight","Fly","XRay","ESP","BlockESP","StashESP","StashFinder","KillAura","Aura","Meteor","NoRender","Fullbright"):
            self.assertIn(key,found)
        self.assertEqual(found["Speed"],"contextual_indicator")
        self.assertEqual(found["Fly"],"identifier_only")
        self.assertEqual(found["StashESP"],"contextual_indicator")
        self.assertEqual(r["counts"]["known_signature"],0)
    def test_bare_generic_names_do_not_create_unrelated_jar_report(self):
        path=self.root/"company.jar"
        self.write(path,{"company/Speed.class":fake_class("speed","flight","aura","timer","reach","fullbright")})
        with patch.object(scanner,"discover_game_roots",return_value=[]):
            r=scanner.scan(None,False,automatic=True,search_roots=[self.root])
        self.assertEqual(r["coverage"]["files_scanned"],0)
        self.assertEqual(r["coverage"]["unrelated_jars_omitted"],1)
        self.assertEqual(r["deep_scan"]["distinct_module_indicators"],0)
    def test_incomplete_budget(self):
        self.write(self.game/"mods"/"huge.jar",{"app/Foo.class":fake_class("KillAura")})
        with patch.object(deep_scan,"MAX_CLASS",10):
            r=scanner.scan(str(self.game),False)
        self.assertTrue(r["coverage"]["incomplete"])
        self.assertEqual(r["deep_scan"]["skipped_entries"],1)
    def test_auto_jar_discovery_and_private_files_omitted(self):
        downloads=self.root/"Downloads";downloads.mkdir()
        arbitrary=self.root/"custom"/"client";arbitrary.mkdir(parents=True)
        private=self.root/"Users";private.mkdir()
        self.write(downloads/"random.jar",{"x/KillAura.class":fake_class("AimAssist")})
        self.write(arbitrary/"not-known-name.jar",{"a/b.class":fake_class("ElytraTarget")})
        self.write(downloads/"normal-private.jar",{"corporate/X.class":fake_class("company-secret")})
        self.write(private/"ignored.jar",{"X.class":fake_class("KillAura")})
        (downloads/"Anubis-2.1.exe").write_bytes(b"do not execute or read")
        (downloads/"private.txt").write_text("never read or report this")
        with patch.object(scanner,"discover_game_roots",return_value=[]):
            r=scanner.scan(None,False,automatic=True,search_roots=[downloads,self.root])
        self.assertEqual(r["coverage"]["files_scanned"],2)
        self.assertEqual(r["coverage"]["unrelated_jars_omitted"],1)
        self.assertEqual(r["client_filename_indicators"],{"Anubis":1})
        self.assertEqual(r["deep_scan"]["distinct_module_indicators"],3)
        self.assertNotIn("company-secret",json.dumps(r))
        self.assertNotIn("normal-private",json.dumps(r))
        self.assertNotIn(str(self.root),json.dumps(r))
    def test_cancelled_automatic(self):
        with patch.object(scanner,"discover_game_roots",return_value=[]):
            r=scanner.scan(None,False,automatic=True,search_roots=[self.root],cancelled=lambda:True)
        self.assertEqual(r,{"status":"cancelled"})
    def test_walk_limit_reported(self):
        with patch.object(scanner,"discover_game_roots",return_value=[]),patch.object(scanner,"MAX_WALK_ENTRIES",0):
            r=scanner.scan(None,False,automatic=True,search_roots=[self.root])
        self.assertTrue(r["coverage"]["incomplete"])

if __name__=="__main__":unittest.main()
