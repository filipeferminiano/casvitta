"""Record importers by source name. Each SUP milestone registers its sources here
(agency_site in SUP-3, portal_<name> in SUP-2); a run from an unregistered source fails clearly."""

from __future__ import annotations

from app.domains.supply.discovery.importers import PORTALS, AgencyProbeImporter, PortalImporter
from app.domains.supply.inbox import RecordImporter

IMPORTERS: dict[str, RecordImporter] = {
    **{f"portal_{portal}": PortalImporter(portal) for portal in PORTALS},
    "agency_site_probe": AgencyProbeImporter(),
}
