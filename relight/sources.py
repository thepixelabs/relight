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
    since = before - hours * 3600
    # A file last written before this can hold neither recent activity
    # nor a "touched just before the crash" timestamp.
    oldest = min(since, before - 7200)
    found = []
    for name, root in roots.items():
        found += PROVIDERS[name].sessions(root, before, oldest)
    keep = [s for s in found
            if s.last >= since or before - 7200 < s.touched < before + 60]
    return sorted(keep, key=lambda s: (s.was_open, s.last), reverse=True)
