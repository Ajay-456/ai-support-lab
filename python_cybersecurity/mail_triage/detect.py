"""Inspect email metadata and HTML links without rendering or fetching them."""
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from ipaddress import ip_address
from urllib.parse import urlsplit
import re

MAX_BYTES = 5 * 1024 * 1024


def host(url):
    try:
        parts = urlsplit(url.strip())
        if parts.scheme.lower() in ("http", "https"):
            return (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    return None


def inspect_url(url, flags):
    domain = host(url)
    if not domain:
        if url.lower().startswith(("https:", "http:")):
            flags.add("malformed_link")
        return
    if urlsplit(url.strip()).username is not None:
        flags.add("link_has_userinfo")
    if any(part.startswith("xn--") for part in domain.split(".")):
        flags.add("internationalized_link")
    try:
        ip_address(domain)
    except ValueError:
        return
    flags.add("ip_address_link")


class LinkReader(HTMLParser):
    def __init__(self, flags):
        super().__init__()
        self.flags = flags
        self.target = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.target = dict(attrs).get("href") or ""
            self.label = []
            inspect_url(self.target, self.flags)

    def handle_data(self, data):
        if self.target:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.target:
            shown, actual = host("".join(self.label)), host(self.target)
            if shown and actual and shown != actual:
                self.flags.add("link_label_mismatch")
            self.target = None


def scan(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("email exceeds 5 MiB limit")
    message = BytesParser(policy=policy.default).parsebytes(raw)
    flags = set()
    senders = message.get_all("From", [])
    if len(senders) != 1 or len(senders[0].addresses) != 1 or not senders[0].addresses[0].domain:
        flags.add("ambiguous_sender")
    else:
        sender = senders[0].addresses[0].domain.casefold()
        for header in message.get_all("Reply-To", []):
            if any(a.domain.casefold() != sender for a in header.addresses):
                flags.add("reply_domain_mismatch")
    for part in message.walk():
        if part.defects:
            flags.add("message_format_warning")
        filename = part.get_filename()
        if filename and filename.casefold().rstrip(" .").endswith(
            (".exe", ".js", ".bat", ".cmd", ".scr", ".vbs", ".lnk", ".docm", ".xlsm")
        ):
            flags.add("active_attachment_type")
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        if part.get_content_type() not in {"text/html", "text/plain"}:
            continue
        try:
            body = part.get_content()
        except (LookupError, UnicodeError, ValueError):
            flags.add("unreadable_body")
            continue
        if part.get_content_type() == "text/html":
            reader = LinkReader(flags)
            reader.feed(body)
            reader.close()
        else:
            for link in re.findall(r'https?://[^\s<>"\x27]+', body, re.I):
                inspect_url(link, flags)
    if not flags:
        return []
    return [{"priority": "high" if "link_label_mismatch" in flags or
             "active_attachment_type" in flags else "review", "signals": sorted(flags)}]
