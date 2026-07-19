import imaplib
import email
from email.header import decode_header
import asyncio
import re
from typing import List, Dict, Any, Optional
from datetime import datetime
from famapp_mailparser.parser import verify_email_headers, parse_famapp_email

class FamAppMailFetcher:
    def __init__(
        self,
        gmail_user: str,
        gmail_password: str,
        imap_host: str = "imap.gmail.com",
        imap_port: int = 993
    ):
        self.gmail_user = gmail_user
        self.gmail_password = gmail_password.replace(" ", "")
        self.imap_host = imap_host
        self.imap_port = imap_port

    def _decode_mime_words(self, s: Optional[str]) -> str:
        if not s:
            return ""
        parts = []
        try:
            for word, encoding in decode_header(s):
                if isinstance(word, bytes):
                    parts.append(word.decode(encoding or "utf-8", errors="ignore"))
                else:
                    parts.append(str(word))
        except Exception:
            return s
        return "".join(parts)

    def _parse_message(self, raw_email: bytes) -> Dict[str, Any]:
        msg = email.message_from_bytes(raw_email)
        subject = self._decode_mime_words(msg.get("Subject"))
        
        headers = {}
        for key, val in msg.items():
            headers[key.lower()] = self._decode_mime_words(val)

        html_body = ""
        text_body = ""

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition"))
                
                if "attachment" in content_disposition:
                    continue
                    
                try:
                    payload = part.get_payload(decode=True)
                    if not payload:
                        continue
                    charset = part.get_content_charset() or "utf-8"
                    decoded_text = payload.decode(charset, errors="ignore")
                    
                    if content_type == "text/html":
                        html_body += decoded_text
                    elif content_type == "text/plain":
                        text_body += decoded_text
                except Exception:
                    pass
        else:
            try:
                payload = msg.get_payload(decode=True)
                if payload:
                    charset = msg.get_content_charset() or "utf-8"
                    decoded_text = payload.decode(charset, errors="ignore")
                    if msg.get_content_type() == "text/html":
                        html_body = decoded_text
                    else:
                        text_body = decoded_text
            except Exception:
                pass

        date_str = headers.get("date")
        parsed_date = None
        if date_str:
            try:
                parsed_date = email.utils.parsedate_to_datetime(date_str)
            except Exception:
                pass

        return {
            "subject": subject,
            "html": html_body,
            "text": text_body,
            "headers": headers,
            "date": parsed_date or datetime.now()
        }

    def fetch_recent_transactions(self, limit: int = 10) -> List[Dict[str, Any]]:
        transactions = []
        mail = None
        try:
            mail = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
            mail.login(self.gmail_user, self.gmail_password)
            
            status, folders = mail.list()
            all_mail_folder = "INBOX"
            if status == "OK":
                for f in folders:
                    folder_str = f.decode("utf-8", errors="ignore")
                    if "All Mail" in folder_str or "All" in folder_str:
                        match = re.search(r'"([^"]+)"\s*$', folder_str)
                        if match:
                            all_mail_folder = match.group(1)
                        else:
                            all_mail_folder = folder_str.split()[-1]
                        break

            if " " in all_mail_folder and not all_mail_folder.startswith('"'):
                all_mail_folder = f'"{all_mail_folder}"'

            try:
                status, _ = mail.select(all_mail_folder, readonly=True)
                if status != "OK" and all_mail_folder != "INBOX":
                    mail.select("INBOX", readonly=True)
            except Exception:
                try:
                    mail.select("INBOX", readonly=True)
                except Exception:
                    pass

            query = '(FROM "no-reply@famapp.in" SUBJECT "You received")'

            status, data = mail.search(None, query)
            if status != "OK" or not data or not data[0]:
                return []

            msg_ids = data[0].split()
            msg_ids.reverse()
            msg_ids = msg_ids[:limit]

            for msg_id in msg_ids:
                status, msg_data = mail.fetch(msg_id, "(RFC822)")
                if status == "OK" and msg_data:
                    for response_part in msg_data:
                        if isinstance(response_part, tuple):
                            email_info = self._parse_message(response_part[1])
                            
                            if not verify_email_headers(email_info["headers"]):
                                continue

                            parsed = parse_famapp_email(
                                subject=email_info["subject"],
                                html_body=email_info["html"],
                                text_body=email_info["text"]
                            )
                            
                            email_date = email_info["date"]
                            parsed["date_iso"] = email_date.isoformat()
                            
                            if parsed["amount"] is not None and parsed["txn_id"]:
                                transactions.append(parsed)

        except Exception as e:
            raise e
        finally:
            if mail:
                try:
                    mail.close()
                except Exception:
                    pass
                try:
                    mail.logout()
                except Exception:
                    pass
        return transactions

    async def fetch_recent_transactions_async(self, limit: int = 10) -> List[Dict[str, Any]]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.fetch_recent_transactions, limit)
