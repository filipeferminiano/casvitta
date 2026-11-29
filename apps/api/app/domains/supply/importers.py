"""Record importers by source name. Each SUP milestone registers its sources here
(agency_site in SUP-3, portal_<name> in SUP-2); a run from an unregistered source fails clearly."""

from __future__ import annotations

from app.domains.supply.inbox import RecordImporter

IMPORTERS: dict[str, RecordImporter] = {}
