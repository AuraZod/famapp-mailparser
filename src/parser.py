import re
import quopri
from typing import Dict, Any, Optional
from bs4 import BeautifulSoup

def clean_text(text: str) -> str:
    if not text:
        return ""
    return " ".join(text.split()).strip()

def decode_quoted_printable(body: str) -> str:
    if not body:
        return ""
    try:
        return quopri.decodestring(body.encode("utf-8")).decode("utf-8", errors="ignore")
    except Exception:
        return body

def decode_mime_header(s: Optional[str]) -> str:
    if not s:
        return ""
    from email.header import decode_header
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

def verify_email_headers(headers: Dict[str, str]) -> bool:
    from_header = decode_mime_header(headers.get("from", "")).lower()
    subject_header = decode_mime_header(headers.get("subject", "")).lower()
    
    if "no-reply@famapp.in" not in from_header:
        return False
        
    if "you received" not in subject_header:
        return False
        
    if "famx" not in subject_header and "fampay" not in subject_header and "famapp" not in subject_header:
        return False

    auth_results = (
        decode_mime_header(headers.get("authentication-results", "")) + "\n" +
        decode_mime_header(headers.get("arc-authentication-results", ""))
    ).lower()
    
    if auth_results.strip():
        dkim_pass = "dkim=pass" in auth_results and "@famapp.in" in auth_results
        spf_pass = "spf=pass" in auth_results and "famapp.in" in auth_results
        if not (dkim_pass or spf_pass):
            return False

    return True

def parse_famapp_email(subject: str, html_body: str, text_body: str = "") -> Dict[str, Any]:
    result = {
        "amount": None,
        "utr": None,
        "txn_id": None,
        "sender_name": None,
        "purpose": None,
        "date_str": None,
        "updated_balance": None,
    }

    subject_decoded = decode_quoted_printable(subject)
    html_decoded = decode_quoted_printable(html_body)
    text_decoded = decode_quoted_printable(text_body)

    subject_cleaned = clean_text(subject_decoded)
    amount_match = re.search(r"received\s+(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]+)?)", subject_cleaned, re.IGNORECASE)
    if amount_match:
        try:
            result["amount"] = float(amount_match.group(1))
        except ValueError:
            pass

    full_text = text_decoded + "\n"

    if html_decoded:
        soup = BeautifulSoup(html_decoded, "html.parser")
        full_text += soup.get_text(separator="\n")
        
        strings = [clean_text(s) for s in soup.stripped_strings]
        for i, s in enumerate(strings):
            s_lower = s.lower().replace(":", "").strip()
            
            if s_lower == "transaction id" and i + 1 < len(strings):
                result["txn_id"] = strings[i+1]
            elif s_lower == "utr" and i + 1 < len(strings):
                result["utr"] = strings[i+1]
            elif s_lower == "purpose" and i + 1 < len(strings):
                result["purpose"] = strings[i+1]
            elif s_lower == "date" and i + 1 < len(strings):
                result["date_str"] = strings[i+1]
            elif s_lower == "updated balance" and i + 1 < len(strings):
                result["updated_balance"] = strings[i+1]
            elif s_lower == "from" and i + 1 < len(strings):
                val = strings[i+1]
                val_lower = val.lower()
                if "famapp" not in val_lower and "@" not in val_lower and "<" not in val_lower and i > 1:
                    preceding_text = " ".join(strings[max(0, i-6):i]).lower()
                    if "received" in preceding_text or "successfully" in preceding_text:
                        result["sender_name"] = val

    if not result["utr"]:
        utr_match = re.search(r"\butr\s*[:\-]?\s*([0-9]{12})\b", full_text, re.IGNORECASE)
        if not utr_match:
            utr_match = re.search(r"\b([0-9]{12})\b", full_text)
        if utr_match:
            result["utr"] = utr_match.group(1)

    if not result["txn_id"]:
        txn_match = re.search(r"(?:txn|transaction)\s*id\s*[:\-]?\s*([a-zA-Z0-9]+)", full_text, re.IGNORECASE)
        if txn_match:
            result["txn_id"] = txn_match.group(1)

    if not result["sender_name"]:
        sender_match = re.search(r"\bfrom\s+([a-zA-Z\s]{3,40}?)\s+(?:at|with|on)\b", full_text, re.IGNORECASE)
        if not sender_match:
            sender_match = re.search(r"\bfrom\s+(?:mr\.?|ms\.?|mrs\.?)?\s*([a-zA-Z\s]{3,30})", full_text, re.IGNORECASE)
        if sender_match:
            name = clean_text(sender_match.group(1))
            name_lower = name.lower()
            if "famapp" not in name_lower and "you received" not in name_lower and "@" not in name_lower and len(name) >= 2:
                result["sender_name"] = name

    if not result["purpose"]:
        purpose_match = re.search(r"\bpurpose\s*[:\-]?\s*([a-zA-Z0-9_\-\s]{3,50}?)(\.|\s+if\b|\s*$)", full_text, re.IGNORECASE)
        if purpose_match:
            result["purpose"] = clean_text(purpose_match.group(1))

    if not result["amount"]:
        body_amount_match = re.search(r"(?:rs\.?|inr|₹|=E2=82=B9)\s*([0-9]+(?:\.[0-9]+)?)", full_text, re.IGNORECASE)
        if body_amount_match:
            try:
                result["amount"] = float(body_amount_match.group(1))
            except ValueError:
                pass

    return result
