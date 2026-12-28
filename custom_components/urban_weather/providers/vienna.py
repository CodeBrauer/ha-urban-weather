"""GeoSphere Austria TAWES weather stations within Vienna."""

from __future__ import annotations

from .geosphere import city_network

# Station id -> name.
STATIONS = {
    "11034": "Innere Stadt",
    "11035": "Hohe Warte",
    "11040": "Unterlaa",
    "11042": "Stammersdorf",
    "11044": "Jubiläumswarte",
    "11080": "Mariabrunn",
    "11090": "Donaufeld",
}

VIENNA = city_network("vienna", name="GeoSphere Austria Wien", area="Wien")
