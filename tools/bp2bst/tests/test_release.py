"""Tests for what is read from build/release and build/soong."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from bp2bst import release_config, soong_flags


class TestReleaseConfig(unittest.TestCase):

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.dir = tmpdir.name
        self._write("release_config_map.textproto", 'aliases: {\n  name: "current"\n  target: "b"\n}\n')
        self._write("release_configs/a.textproto", 'name: "a"\n')
        self._write("release_configs/b.textproto", 'name: "b"\ninherits: "a"\n')
        self._flag("flag_declarations", "BOOL", "bool_value: false")
        self._flag("flag_declarations", "STRING", 'string_value: ""')
        self._flag("flag_declarations", "NONE", "unspecified_value: true")
        self._flag("flag_values/a", "BOOL", "bool_value: true")
        self._flag("flag_values/a", "STRING", 'string_value:  "a"')
        self._flag("flag_values/b", "STRING", 'string_value: "b"')

    def _write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def _flag(self, directory, name, value):
        self._write(f"{directory}/{name}.textproto", f'name: "{name}"\nvalue: {{\n  {value}\n}}\n')

    def test_inheritance(self):
        self.assertEqual(release_config.load(self.dir, "a"), {"BOOL": True, "STRING": "a"})
        self.assertEqual(release_config.load(self.dir, "b"), {"BOOL": True, "STRING": "b"})

    def test_alias(self):
        self.assertEqual(release_config.load(self.dir, "current")["STRING"], "b")

    def test_build_variant(self):
        self._write("release_configs/userdebug.textproto", 'name: "userdebug"\n')
        self._flag("flag_values/userdebug", "STRING", 'string_value: "u"')
        self.assertEqual(release_config.load(self.dir, "b", "userdebug")["STRING"], "b")
        self._flag("flag_values/b", "RELEASE_BUILD_USE_VARIANT_FLAGS", "bool_value: true")
        self.assertEqual(release_config.load(self.dir, "b", "userdebug")["STRING"], "u")

    def test_unknown(self):
        with self.assertRaises(release_config.ReleaseConfigError):
            release_config.load(self.dir, "c")


class TestSoongFlags(unittest.TestCase):

    SOURCE = '''var (
	some = []string{
		// Not a "-Wflag"
		"-O2",

		"-DX=\\"y\\"", // http://b/1
	}
	empty = []string{}
	joined = slices.Concat([]string{
		"-Wl,-z,now",
	}, others)
	variants = map[string][]string{
		"":     []string{"-march=x"},
		"v2":   {"-march=v2", "-mfoo"},
	}
)
'''

    def test_lists(self):
        self.assertEqual(soong_flags.go_string_list(self.SOURCE, "some"), ["-O2", '-DX="y"'])
        self.assertEqual(soong_flags.go_string_list(self.SOURCE, "empty"), [])
        self.assertEqual(soong_flags.go_string_list(self.SOURCE, "joined"), ["-Wl,-z,now"])
        with self.assertRaises(soong_flags.FlagsError):
            soong_flags.go_string_list(self.SOURCE, "missing")

    def test_variants(self):
        self.assertEqual(soong_flags.go_variant_flags(self.SOURCE, ""), ["-march=x"])
        self.assertEqual(soong_flags.go_variant_flags(self.SOURCE, "v2"), ["-march=v2", "-mfoo"])


if __name__ == "__main__":
    unittest.main()
