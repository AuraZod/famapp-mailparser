import unittest
import os
import re
import email
import sys
import importlib.util

src_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../src"))
spec = importlib.util.spec_from_file_location("famapp_mailparser", os.path.join(src_path, "__init__.py"))
module = importlib.util.module_from_spec(spec)
sys.modules["famapp_mailparser"] = module
spec.loader.exec_module(module)

from famapp_mailparser.parser import parse_famapp_email, verify_email_headers

class TestFamAppMailParser(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        # Locate trash/mails.txt in the workspace
        cls.mails_file_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "../../../trash/mails.txt")
        )
        if not os.path.exists(cls.mails_file_path):
            raise FileNotFoundError(f"Fixture file not found at: {cls.mails_file_path}")
            
        with open(cls.mails_file_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Split by separator headers like =============1============
        parts = re.split(r"={10,}\d+={10,}", content)
        # Filter out empty blocks and clean
        cls.raw_mails = [p.strip() for p in parts if p.strip()]

    def _extract_bodies(self, raw_email_str: str):
        msg = email.message_from_string(raw_email_str)
        subject = msg.get("Subject")
        
        headers = {}
        for key, val in msg.items():
            headers[key.lower()] = val

        html_body = ""
        text_body = ""

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                if part.get_content_disposition() == "attachment":
                    continue
                payload = part.get_payload(decode=False)  # keep transfer encoding raw
                if not payload:
                    continue
                
                # Check for encoding type (e.g. quoted-printable)
                # quopri or email decoder will be checked in parser
                if content_type == "text/html":
                    html_body += payload
                elif content_type == "text/plain":
                    text_body += payload
        else:
            payload = msg.get_payload(decode=False)
            if msg.get_content_type() == "text/html":
                html_body = payload
            else:
                text_body = payload

        return subject, html_body, text_body, headers

    def test_parse_email_1(self):
        # Email 1: ₹16.0 from Amit, no UTR, has purpose QP7d39cfbf9d0e5135f98bb8066bb4e40e
        self.assertTrue(len(self.raw_mails) >= 1)
        subject, html, text, headers = self._extract_bodies(self.raw_mails[0])
        
        # Verify email header checks
        self.assertTrue(verify_email_headers(headers))

        # Parse body
        parsed = parse_famapp_email(subject, html, text)

        self.assertEqual(parsed["amount"], 16.0)
        self.assertEqual(parsed["txn_id"], "FMPIB6080056581")
        self.assertEqual(parsed["sender_name"], "Amit")
        self.assertEqual(parsed["purpose"], "QP7d39cfbf9d0e5135f98bb8066bb4e40e")
        self.assertIsNone(parsed["utr"])

    def test_parse_email_2(self):
        # Email 2: ₹29.0 from SARITA WO KISHAN PAL SINGH, UTR 210766238795
        self.assertTrue(len(self.raw_mails) >= 2)
        subject, html, text, headers = self._extract_bodies(self.raw_mails[1])
        
        # Verify email header checks
        self.assertTrue(verify_email_headers(headers))

        # Parse body
        parsed = parse_famapp_email(subject, html, text)

        self.assertEqual(parsed["amount"], 29.0)
        self.assertEqual(parsed["txn_id"], "FMPIB6160402220")
        self.assertEqual(parsed["utr"], "210766238795")
        self.assertEqual(parsed["sender_name"], "SARITA WO KISHAN PAL SINGH")
        self.assertEqual(parsed["purpose"], "Sent using Paytm UPI")

    def test_parse_email_3(self):
        # Email 3: ₹50.0 from suman, no UTR, no purpose
        self.assertTrue(len(self.raw_mails) >= 3)
        subject, html, text, headers = self._extract_bodies(self.raw_mails[2])
        
        # Verify email header checks
        self.assertTrue(verify_email_headers(headers))

        # Parse body
        parsed = parse_famapp_email(subject, html, text)

        self.assertEqual(parsed["amount"], 50.0)
        self.assertEqual(parsed["txn_id"], "FMPIB6008853931")
        self.assertEqual(parsed["sender_name"], "suman")
        self.assertIsNone(parsed["utr"])
        self.assertIsNone(parsed["purpose"])

if __name__ == "__main__":
    unittest.main()
