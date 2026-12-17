"""Collect sessions from every provider."""
from .providers import PROVIDERS
from .providers.base import Session, clean  # noqa: F401  (used by cli)


def find(before, hours, roots=None):
    """Sessions active within `hours` before `before`, newest first.

    `roots` maps a provider name to its data folder; the default is each
    provider's own. Passing it limits the search to the providers named.
    """
    if roots is None:
        roots = {name: module.default_root() for name, module in PROVIDERS.items()}
    found = []
    for name, root in roots.items():
        found += PROVIDERS[name].sessions(root, before)
    since = before - hours * 3600
    keep = [s for s in found
            if s.last >= since or before - 7200 < s.touched < before + 60]
    return sorted(keep, key=lambda s: s.last, reverse=True)
