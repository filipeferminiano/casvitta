"""python -m casvitta_crawl selfcheck — isolation check for this host (CLAUDE.md §8.3).

Source crawlers add their own subcommands as each SUP milestone lands (portals in SUP-2, agency
sites in SUP-3). Every live run needs the owner's go; CI never crawls.
"""

from __future__ import annotations

import argparse
import os
import sys

from casvitta_crawl import __version__
from casvitta_crawl.isolation import allowed_to_run
from casvitta_crawl.politeness import USER_AGENT


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m casvitta_crawl")
    parser.add_argument("command", choices=["selfcheck"])
    parser.parse_args(argv)
    ok, found = allowed_to_run(os.environ)
    print(f"casvitta_crawl {__version__} · {USER_AGENT}")
    print(f"crawl inbox: {os.environ.get('CRAWL_INBOX_DIR', '(CRAWL_INBOX_DIR not set)')}")
    if found:
        print("API secrets on this host: " + ", ".join(found))
        if not ok:
            print("refusing to crawl here; run on the crawl host or set CRAWL_ALLOW_SHARED_HOST=1")
            return 2
        print("CRAWL_ALLOW_SHARED_HOST=1: continuing on a shared host")
    else:
        print("isolation ok: no API secrets in the environment")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
