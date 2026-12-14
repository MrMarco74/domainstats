"""
Path-based splitting of log lines that the webspace writes into the log of a
base domain although they were served by a subdomain.

Hetzner writes the access log per account domain in Combined Log Format
without a host field, so a subdomain with its own docroot (for example
game.stresserbse.de -> public_html/stresserbse-game) lands in the log of
stresserbse.de. The request path is the only hint, so a rule may only claim
paths that exist solely in the subdomain's docroot. Names that exist in both
docroots (/assets/, /media/, /tooliversum, /) stay with the base domain.
"""
from typing import Dict, List, Tuple

SPLIT_RULES: Dict[str, List[dict]] = {
    "stresserbse.de": [
        {
            "target": "game.stresserbse.de",
            # Until 2026-10-24 the game lived below stresserbse.de/game/. The
            # prefix is stripped so old and new requests share the same paths.
            "strip_prefix": "/game",
            # Top-level names found only in the stresserbse-game docroot.
            "prefixes": (
                "/projectdocu",
                "/nachtsichtung",
                "/tagesbericht-",
                "/story-",
                "/deck-",
                "/win-",
                "/dev-",
                "/peas-of-resistance",
            ),
        },
    ],
}


def split_domain(domain: str, path: str) -> Tuple[str, str]:
    """Return the (domain, path) a log line is attributed to."""
    rules = SPLIT_RULES.get(domain)
    if not rules or not path:
        return domain, path
    bare = path.split("?", 1)[0]
    for rule in rules:
        strip = rule.get("strip_prefix")
        if strip and (bare == strip or bare.startswith(strip + "/")):
            rest = path[len(strip):]
            if not rest.startswith("/"):
                rest = "/" + rest
            return rule["target"], rest
        if bare.startswith(rule["prefixes"]):
            return rule["target"], path
    return domain, path
