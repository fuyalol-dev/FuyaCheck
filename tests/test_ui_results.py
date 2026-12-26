import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
import scanner
import ui_results

class ViewTests(unittest.TestCase):
    def report(self):
        marker={"module":"KillAura","category":"Combat","confidence":"contextual_indicator","evidence":{"class_name":1}}
        fly={"module":"Fly","category":"Movement","confidence":"identifier_only","evidence":{"generic_constant_pool":1}}
        jar={"sha256":"a"*64,"verdict":"review","signals":["module_identifier_match"],"mod_ids":[],
             "deep_scan":{"findings":[marker,fly]}}
        return {"jars":[jar,jar,{"sha256":"b"*64,"verdict":"review","signals":["unreadable_archive"],
                               "deep_scan":{"findings":[]}}],
                "client_filename_indicators":{"Anubis":2},
                "process":{"status":"ok","matched":1,"agent_flag_count":1,
                           "named_indicators":[{"name":"MeteorClient","source":"loaded_native_module","count":1}]}}
    def test_matching_counts_and_duplicate_sha(self):
        index=ui_results.index_report(self.report())
        self.assertEqual(index["matches"],3)
        self.assertEqual(index["module_count"],3)
        self.assertEqual(index["live_count"],1)
        lines="\n".join(ui_results.match_lines(index))
        self.assertIn("2 kopya",lines)
        self.assertNotIn("b"*12,lines)
        self.assertIn("KillAura",lines)
    def test_category_filter(self):
        index=ui_results.index_report(self.report())
        combat="\n".join(ui_results.module_lines(index,"Combat"))
        movement="\n".join(ui_results.module_lines(index,"Movement"))
        self.assertIn("KillAura",combat)
        self.assertNotIn("Fly",combat)
        self.assertIn("Fly",movement)
        self.assertNotIn("KillAura",movement)
        self.assertIn("İsim eşleşmesi",movement)
    def test_runtime_does_not_include_disk_indicators(self):
        index=ui_results.index_report(self.report())
        live="\n".join(ui_results.runtime_lines(index))
        self.assertIn("MeteorClient",live)
        self.assertNotIn("KillAura",live)
        self.assertNotIn("Anubis",live)
        self.assertIn("Yüklenmiş yerel modül adı",live)
    def test_runtime_output_sanitization(self):
        result={"status":"ok","matched":1,"agent_flag_count":1,"named_indicators":[
            {"name":"MeteorClient","source":"startup_agent","count":2},
            {"name":"C:/private/person.dll","source":"startup_agent","count":1},
            {"name":"Anubis","source":"C:/private","count":1}]}
        fake=subprocess.CompletedProcess([],0,stdout=json.dumps(result),stderr="")
        with patch.object(scanner.sys,"platform","win32"),patch.object(Path,"is_file",return_value=True),patch.object(scanner.subprocess,"run",return_value=fake):
            report=scanner.inspect_process(Path("."),True,automatic=True)
        self.assertEqual(report["named_indicators"],[{"name":"MeteorClient","source":"startup_agent","count":2}])
        self.assertNotIn("private",json.dumps(report))
    def test_windows_powershell_parser(self):
        import sys
        if sys.platform!="win32":self.skipTest("Windows PowerShell only")
        # Parse script, do not run against any machine processes.
        import os
        env=dict(os.environ)
        env["FUYACHECK_TEST_SCRIPT"]=scanner.PS_SCAN
        result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
             "$tok=$null;$err=$null;[System.Management.Automation.Language.Parser]::ParseInput($env:FUYACHECK_TEST_SCRIPT,[ref]$tok,[ref]$err)|Out-Null;if($err.Count){$err|Out-String;exit 1}"],
             capture_output=True,text=True,env=env,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
if __name__=="__main__":unittest.main()
