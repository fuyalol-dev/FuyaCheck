import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import scanner

class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/"minecraft"
        self.root.mkdir()
        (self.root/"mods").mkdir()
        (self.root/"versions").mkdir()
    def tearDown(self):self.tmp.cleanup()
    def writejar(self,directory,name,meta=None,metadata=None):
        path=directory/name
        with zipfile.ZipFile(path,"w") as z:
            if meta:z.writestr(meta,metadata)
            z.writestr("test.txt","fixture not real cheat")
        return path
    def test_default_unverified_and_no_personal_paths(self):
        self.writejar(self.root/"mods","private-filename.jar","fabric.mod.json",'{"id":"sodium"}')
        (self.root/"saves").mkdir()
        self.writejar(self.root/"saves","must-not-read.jar")
        (self.root/"accounts.json").write_text("secret-never-read")
        report=scanner.scan(str(self.root),False)
        self.assertEqual(report["coverage"]["files_scanned"],1)
        self.assertEqual(report["classification"],"unverified")
        self.assertEqual(report["process"]["status"],"not_authorized")
        encoded=json.dumps(report)
        self.assertNotIn("private-filename",encoded)
        self.assertNotIn("secret-never-read",encoded)
        self.assertNotIn(str(self.root),encoded)
        self.assertEqual(report["jars"][0]["mod_ids"],["sodium"])
    def test_suspicious_id_is_review_only(self):
        self.writejar(self.root/"mods","fixture.jar","fabric.mod.json",'{"id":"meteor-client"}')
        r=scanner.scan(str(self.root),False)
        self.assertEqual(r["classification"],"review")
        self.assertEqual(r["counts"]["known_signature"],0)
    def test_exact_catalog_hash(self):
        path=self.writejar(self.root/"mods","fixture.jar")
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        catalog=Path(self.tmp.name)/"test-rules.json"
        catalog.write_text(json.dumps({"schema":1,"revision":"synthetic-test","sha256":{digest:{"verdict":"known_cheat","reference":"test fixture only"}}}))
        r=scanner.scan(str(self.root),False,rules_file=catalog)
        self.assertEqual(r["classification"],"known_signature")
        self.assertEqual(r["counts"]["known_signature"],1)
    def test_symlinks_not_followed(self):
        outside=Path(self.tmp.name)/"external"
        outside.mkdir()
        sentinel=self.writejar(outside,"external.jar")
        try:
            (self.root/"mods"/"link.jar").symlink_to(sentinel)
            (self.root/"mods"/"other").symlink_to(outside,target_is_directory=True)
        except OSError:
            self.skipTest("OS symlink permission unavailable")
        self.assertEqual(scanner.scan(str(self.root),False)["coverage"]["files_scanned"],0)
    def test_bad_archive_and_javaagent_manifest(self):
        (self.root/"mods"/"bad.jar").write_bytes(b"not a zip")
        self.writejar(self.root/"mods","agent.jar","META-INF/MANIFEST.MF","Premain-Class: Example\n")
        r=scanner.scan(str(self.root),False)
        self.assertEqual(r["counts"]["review"],2)
        self.assertEqual(r["counts"]["known_signature"],0)
    def test_size_budget_and_cancel(self):
        (self.root/"mods"/"large.jar").write_bytes(b"X"*256)
        with patch.object(scanner,"MAX_FILE",32):
            r=scanner.scan(str(self.root),False)
        self.assertTrue(r["coverage"]["incomplete"])
        self.assertEqual(r["coverage"]["files_skipped"],1)
        self.assertEqual(scanner.scan(str(self.root),False,cancelled=lambda:True),{"status":"cancelled"})
    def test_root_scope(self):
        with self.assertRaises(ValueError):scanner.scan(self.tmp.name,False)
    def test_forge_metadata(self):
        self.writejar(self.root/"mods","forge.jar","META-INF/mods.toml",'[[mods]]\nmodId="sample_forge"\n')
        r=scanner.scan(str(self.root),False)
        self.assertEqual(r["jars"][0]["mod_ids"],["sample_forge"])
    def test_process_refusal_no_subprocess(self):
        with patch("scanner.subprocess.run") as call:
            r=scanner.inspect_process(self.root,False)
            call.assert_not_called()
        self.assertEqual(r,{"status":"not_authorized"})

if __name__=="__main__":unittest.main()
