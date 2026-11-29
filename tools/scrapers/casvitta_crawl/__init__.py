"""Casvitta's crawlers (CLAUDE.md §8.3): run on the crawl host, write runs to the crawl inbox.

This package never imports the API (apps/api) and holds no database credentials. The contract
with the API is the run folder: JSONL records + images + ``manifest.json`` (see manifest.py).
"""

__version__ = "0.1.0"
