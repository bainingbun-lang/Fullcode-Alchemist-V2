import unittest

from fca.rules.permissions import infer_permissions, manifest_permissions_xml


class InferPermissionsTests(unittest.TestCase):
    def test_maps_each_feature_to_its_permissions(self):
        self.assertEqual(infer_permissions({"network": True}), ["android.permission.INTERNET"])
        self.assertEqual(infer_permissions({"capture": True}), ["android.permission.RECORD_AUDIO"])
        self.assertEqual(
            infer_permissions({"external_storage": True}),
            ["android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE"],
        )

    def test_order_is_deterministic_whatever_the_input_order(self):
        expected = [
            "android.permission.INTERNET",
            "android.permission.RECORD_AUDIO",
            "android.permission.READ_EXTERNAL_STORAGE",
            "android.permission.WRITE_EXTERNAL_STORAGE",
        ]
        self.assertEqual(infer_permissions({"external_storage": True, "capture": True, "network": True}), expected)
        self.assertEqual(infer_permissions({"network": True, "capture": True, "external_storage": True}), expected)

    def test_only_true_enables_a_feature(self):
        features = {"network": False, "capture": None, "external_storage": 0, "unknown": True}
        self.assertEqual(infer_permissions(features), [])
        self.assertEqual(infer_permissions({"network": "yes"}), [])
        self.assertEqual(infer_permissions({}), [])


class ManifestPermissionsXmlTests(unittest.TestCase):
    def test_writes_one_indented_line_per_permission(self):
        self.assertEqual(
            manifest_permissions_xml(["android.permission.INTERNET", "android.permission.RECORD_AUDIO"]),
            '    <uses-permission android:name="android.permission.INTERNET" />\n'
            '    <uses-permission android:name="android.permission.RECORD_AUDIO" />\n',
        )

    def test_removes_duplicates_and_accepts_empty_input(self):
        self.assertEqual(
            manifest_permissions_xml(["a.b", "a.b"]), '    <uses-permission android:name="a.b" />\n'
        )
        self.assertEqual(manifest_permissions_xml([]), "")


if __name__ == "__main__":
    unittest.main()
