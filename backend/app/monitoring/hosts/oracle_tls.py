"""Expected Oracle server certificate subject DN for python-oracledb 26.0.0 TCPS identity checks.

26.0.0 sets check_hostname=False on the SSL context it receives; stdlib hostname verification
does not apply. With ssl_server_dn_match=True and an ssl_server_cert_dn, the driver parses the
expected DN and the certificate subject's RFC 4514 string into attribute dictionaries with one
regular expression and requires them to be equal; CERT_REQUIRED chain verification still runs.
Without an expected DN it falls back to a host match that accepts the CN despite a mismatching
SAN and allows partial-label wildcards, so the Oracle transport always requires a configured DN.

The accepted grammar keeps both parses identical: comma-separated ATTR=value pairs, no spaces
around separators, each supported attribute at most once (the native dictionary would collapse
duplicates), CN required, and values without escapes, quotes, '=', '+', ',' or wildcards.
"""

import re

DN_ATTRIBUTES = frozenset({"CN", "O", "OU", "C", "L", "ST", "DC"})
MAX_DN_LENGTH = 2048
MAX_DN_ATTRIBUTES = 16
DN_VALUE = re.compile(r"[A-Za-z0-9._'&()-](?:[A-Za-z0-9 ._'&()-]{0,254}[A-Za-z0-9._'&()-])?")
COUNTRY = re.compile(r"[A-Z]{2}")


def valid_server_dn(value: object) -> bool:
    if type(value) is not str or not 0 < len(value) <= MAX_DN_LENGTH:
        return False
    parts = value.split(",")
    if len(parts) > MAX_DN_ATTRIBUTES:
        return False
    seen = set()
    for part in parts:
        name, separator, text = part.partition("=")
        if not separator or name not in DN_ATTRIBUTES or name in seen or not DN_VALUE.fullmatch(text):
            return False
        if name == "C" and not COUNTRY.fullmatch(text):
            return False
        seen.add(name)
    return "CN" in seen
