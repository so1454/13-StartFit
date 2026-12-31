import re

# Match identifiers before phones so that an identifier beginning with 0 is never partly exposed.
_CONTACT = re.compile(
    r"(?<!\d)\d{6}[- ]?[1-8]\d{6}(?!\d)"
    r"|[\w.+-]+@[\w.-]+\.\w+"
    r"|(?<!\d)(?:\+82[- .]?|0)\d{1,2}[- .]?\d{3,4}[- .]?\d{4}(?!\d)"
    r"""|https?://[^\s"'<>\\]+""", re.I
)


def mask_contacts(text):
    return _CONTACT.sub("[REDACTED]", text)
