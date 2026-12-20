"""Regression tests for incident triage and negative controls."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .__main__ import main
from .file_burst.detect import scan as files
from .mail_triage.detect import scan as mail
from .sign_in_watch.detect import scan as signins

AUTH = "time,source_ip,account,result\n"
FILE = "time,host,file_id,action\n"
SENDER = "From: Example <one@example.org>\n"


class Checks(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def sample(self, contents):
        path = Path(self.temp.name) / "input"
        path.write_text(contents, encoding="utf-8")
        return path

    def test_clean_message(self):
        self.assertEqual(mail(self.sample(SENDER + "\nHello")), [])

    def test_same_domain(self):
        data = SENDER + "Reply-To: team@EXAMPLE.ORG\n\nhttps://example.org"
        self.assertEqual(mail(self.sample(data)), [])

    def test_missing_sender(self):
        self.assertIn("ambiguous_sender", mail(self.sample("\nhello"))[0]["signals"])

    def test_active_attachment(self):
        data = SENDER + 'Content-Disposition: attachment; filename="invoice.XLSM"\n\n'
        self.assertIn("active_attachment_type", mail(self.sample(data))[0]["signals"])

    def test_link_display(self):
        data = SENDER + 'Content-Type: text/html\n\n<a href="https://a.example">https://<b>b.example</b></a>'
        self.assertEqual(mail(self.sample(data))[0]["signals"], ["link_label_mismatch"])

    def test_plain_ip_link(self):
        self.assertIn("ip_address_link", mail(self.sample(SENDER + "\nhttp://192.0.2.9"))[0]["signals"])

    def test_unordered_offset_inclusive_boundary(self):
        data = AUTH + ("2026-01-10T12:01:00Z,192.0.2.1,b,failure\n"
                       "2026-01-10T17:30:00+05:30,192.0.2.1,a,failure\n")
        self.assertEqual(signins(self.sample(data), 2, 60)[0]["peak_accounts"], 2)
        self.assertEqual(signins(self.sample(data), 2, 59), [])

    def test_repeated_account(self):
        row = "2026-01-10T12:01:00Z,192.0.2.1,b,failure\n"
        self.assertEqual(signins(self.sample(AUTH + row * 10)), [])

    def test_separate_ips(self):
        data = AUTH + ("2026-01-10T12:01:00Z,192.0.2.1,b,failure\n"
                       "2026-01-10T12:01:00Z,192.0.2.2,a,failure\n")
        self.assertEqual(signins(self.sample(data), 2), [])

    def test_success_outside_target_accounts(self):
        data = AUTH + ("2026-01-10T12:01:00Z,192.0.2.1,b,failure\n"
                       "2026-01-10T12:02:00Z,192.0.2.1,a,failure\n"
                       "2026-01-10T12:03:00Z,192.0.2.1,c,success\n")
        self.assertEqual(signins(self.sample(data), 2)[0]["priority"], "review")

    def test_expired_failure(self):
        data = AUTH + ("2026-01-10T12:01:00Z,192.0.2.1,b,failure\n"
                       "2026-01-10T12:02:00Z,192.0.2.1,a,failure\n"
                       "2026-01-10T12:14:00Z,192.0.2.1,a,success\n")
        self.assertEqual(signins(self.sample(data), 2)[0]["matched_successes"], 0)

    def test_noise(self):
        data = FILE + ("2026-01-10T12:01:00Z,H1,A,write\n" * 9 +
                       "2026-01-10T12:01:00Z,H1,B,read\n"
                       "2026-01-10T12:01:00Z,H2,B,delete\n")
        self.assertEqual(files(self.sample(data), 2), [])

    def test_file_window(self):
        data = FILE + ("2026-01-10T12:01:00Z,H1,A,rename\n"
                       "2026-01-10T12:02:01Z,H1,B,write\n"
                       "2026-01-10T12:02:02Z,H1,C,delete\n")
        self.assertEqual(files(self.sample(data), 2)[0]["priority"], "review")

    def test_missing_zone_or_invalid_fields(self):
        for data in [FILE, "bad headers", FILE + "2026-01-10T12:01:00,H,A,write",
                     FILE + "2026-01-10T12:01:00Z,H,A,other", FILE + "a,b,c"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                files(self.sample(data))

    def test_invalid_address(self):
        with self.assertRaises(ValueError):
            signins(self.sample(AUTH + "2026-01-10T12:01:00Z,invalid,B,failure"))

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            files(self.sample(FILE), 1)

    def test_cli_samples(self):
        for tool in ["mail", "signins", "files"]:
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([tool, "--fail-on-alert"]), 1)
            result = json.loads(output.getvalue())
            self.assertTrue(result["sample"])
            self.assertEqual(result["alerts"][0]["priority"], "high")

    def test_cli_negative(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["mail", str(self.sample(SENDER + "\nHi")), "--fail-on-alert"]), 0)
        self.assertFalse(json.loads(output.getvalue())["sample"])
