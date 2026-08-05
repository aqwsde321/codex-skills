from __future__ import annotations


GENERATOR = "project-context"
GENERATOR_VERSION = "39"
SCHEMA_VERSION = 3
PLAN_SCHEMA_VERSION = 1
INVENTORY_VERSION = 1

ROUTE_TYPES = frozenset({"guide", "search"})
PLAN_RESOLUTIONS = frozenset({"pending", *ROUTE_TYPES, "excluded"})
RECORDED_RESOLUTIONS = frozenset({*ROUTE_TYPES, "excluded"})
EXCLUDED_REASON_CODES = frozenset({"detector_false_positive"})
