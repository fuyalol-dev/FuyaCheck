import importlib.util
import struct
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

spec=importlib.util.spec_from_file_location("store_pack",Path(__file__).parents[1]/"packaging"/"store_pack.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class StoreTests(unittest.TestCase):
    def test_manifest_uses_supplied_identity(self):
        root=ET.fromstring(m.make_manifest("Example.FuyaCheck","CN=Test & Co","Test & Co"))
        identity=root.find(m.tag(m.FOUND,"Identity"))
        self.assertEqual(identity.attrib["Name"],"Example.FuyaCheck")
        self.assertEqual(identity.attrib["Publisher"],"CN=Test & Co")
        self.assertEqual(identity.attrib["Version"],"1.0.0.0")
        self.assertEqual(root.find(".//"+m.tag(m.RESCAP,"Capability")).attrib["Name"],"runFullTrust")
    def test_logo_sizes(self):
        for size in (44,50,150):
            png=m.png_icon(size)
            self.assertEqual(png[:8],b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II",png[16:24]),(size,size))
    def test_invalid_identity_and_version_rejected(self):
        with self.assertRaises(ValueError):m.make_manifest("a/b","CN=Test","Test")
        with self.assertRaises(ValueError):m.make_manifest("Example.FuyaCheck","no","Test")
        with self.assertRaises(ValueError):m.make_manifest("Example.FuyaCheck","CN=Test","Test","1.0.0.1")

if __name__=="__main__":unittest.main()
