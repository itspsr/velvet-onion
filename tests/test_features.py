import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import velvet_features as vf


class TotpTests(unittest.TestCase):
    # RFC 6238 Appendix B: secret ASCII "12345678901234567890", SHA1.
    SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

    def test_rfc_vector(self):
        code, counter = vf.totp_code(self.SECRET, at=59, digits=8)
        self.assertEqual(code, "94287082")
        self.assertEqual(counter, 1)
        code, _ = vf.totp_code(self.SECRET, at=1111111109, digits=8)
        self.assertEqual(code, "07081804")

    def test_verify_and_replay(self):
        code, counter = vf.totp_code(self.SECRET, at=59)
        self.assertEqual(vf.verify_totp(self.SECRET, code, at=59), counter)
        self.assertIsNone(
            vf.verify_totp(self.SECRET, code, at=59, last_counter=counter))
        self.assertIsNone(vf.verify_totp(self.SECRET, "000000", at=59))
        self.assertIsNone(vf.verify_totp(self.SECRET, "abc", at=59))


class TokenTests(unittest.TestCase):
    def test_hash_verify(self):
        salt, digest = vf.hash_secret("s3cret-token")
        self.assertTrue(vf.verify_secret("s3cret-token", salt, digest))
        self.assertFalse(vf.verify_secret("wrong", salt, digest))
        self.assertFalse(vf.verify_secret("", salt, digest))

    def test_recovery_codes(self):
        codes = vf.new_recovery_codes(10)
        self.assertEqual(len(codes), 10)
        self.assertEqual(len(set(codes)), 10)
        self.assertEqual(vf.normalize_recovery_code(codes[0].lower()),
                         codes[0].replace("-", ""))


class FilenameTests(unittest.TestCase):
    def test_traversal_rejected(self):
        for bad in ("../etc/passwd", "a/b", "a\\b", "..", ".hidden",
                    "", "x\x00y", " lead", "trail ", "a" * 201):
            self.assertIsNone(vf.safe_filename(bad), bad)

    def test_good_names(self):
        self.assertEqual(vf.safe_filename("report (1).pdf"), "report (1).pdf")
        self.assertEqual(vf.safe_filename("नमस्ते.txt"), "नमस्ते.txt")


class SettingsTests(unittest.TestCase):
    def test_validate(self):
        merged = vf.validate_settings({"securityLevel": "safest"})
        self.assertEqual(merged["securityLevel"], "safest")
        self.assertEqual(merged["searchEngine"], "duckduckgo")
        for bad in ({"securityLevel": "yolo"}, {"searchEngine": "bing"},
                    {"fingerprint": "yes"}, {"nope": 1}):
            with self.assertRaises(ValueError):
                vf.validate_settings(bad)

    def test_prefs(self):
        safest = vf.settings_prefs(vf.validate_settings(
            {"securityLevel": "safest", "searchEngine": "mojeek"}))
        self.assertIn('user_pref("javascript.enabled", false);', safest)
        self.assertIn('user_pref("privacy.resistFingerprinting", true);', safest)
        self.assertTrue(any("Mojeek" in line for line in safest))
        standard = vf.settings_prefs(vf.DEFAULT_SETTINGS)
        self.assertFalse(any("javascript.enabled" in line for line in standard))


class TorrcTests(unittest.TestCase):
    HASH = "16:" + "A" * 58

    def test_full(self):
        text = vf.generate_torrc(
            control_hash=self.HASH, exit_country="DE",
            bridges=["obfs4 1.2.3.4:443 " + "B" * 40 + " cert=x iat-mode=0",
                     "garbage; rm -rf /"])
        self.assertIn("ControlPort 172.29.196.10:9051", text)
        self.assertIn("ExitNodes {de}", text)
        self.assertIn("UseBridges 1", text)
        self.assertIn("ClientTransportPlugin obfs4 exec /usr/bin/obfs4proxy", text)
        self.assertNotIn("rm -rf", text)

    def test_no_control_without_hash(self):
        self.assertNotIn("ControlPort", vf.generate_torrc())
        with self.assertRaises(ValueError):
            vf.generate_torrc(control_hash="plaintext")
        with self.assertRaises(ValueError):
            vf.generate_torrc(exit_country="deu")

    def test_bootstrap(self):
        self.assertEqual(vf.parse_bootstrap(
            "250-status/bootstrap-phase=NOTICE BOOTSTRAP PROGRESS=85"), 85)
        self.assertIsNone(vf.parse_bootstrap("250 OK"))


class AllowlistTests(unittest.TestCase):
    def test_policies(self):
        data = {"extensions": [{
            "id": "uBlock0@raymondhill.net", "name": "uBlock Origin",
            "url": "https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi",
            "mode": "force_installed"}]}
        fragment = vf.allowlist_policies(data)
        self.assertEqual(fragment["ExtensionSettings"]["*"]["installation_mode"],
                         "blocked")
        self.assertEqual(
            fragment["ExtensionSettings"]["uBlock0@raymondhill.net"]["installation_mode"],
            "force_installed")
        self.assertEqual(len(fragment["Extensions"]["Install"]), 1)

    def test_bad_url_rejected(self):
        with self.assertRaises(ValueError):
            vf.validate_allowlist({"extensions": [{
                "id": "x@y.z", "url": "https://evil.example/x.xpi"}]})


class MiscTests(unittest.TestCase):
    def test_version(self):
        self.assertTrue(vf.version_newer("v0.6.0"))
        self.assertFalse(vf.version_newer("v0.5.0"))
        self.assertFalse(vf.version_newer("v0.4.9"))
        self.assertIsNone(vf.version_newer("nightly"))

    def test_csv(self):
        rows, errors = vf.parse_workspace_csv(
            "name,slot,cpu,ram,storage,origin,template,expiresAt,schedule\n"
            "alice,3,,,,,privacy,2027-01-01,weekdays\n"
            "Bad Name,4,2,2048,1024,,,,\n"
            "bob,5,2,2048,1024,,,,\n")
        self.assertEqual([r["name"] for r in rows], ["alice", "bob"])
        self.assertEqual(rows[0]["cpu"], vf.TEMPLATES["privacy"]["cpu"])
        self.assertEqual(len(errors), 1)

    def test_templates(self):
        self.assertEqual(set(vf.TEMPLATES), {"privacy", "research", "family"})


if __name__ == "__main__":
    unittest.main()
