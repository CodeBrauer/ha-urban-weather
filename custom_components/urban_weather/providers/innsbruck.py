"""
GeoSphere Austria TAWES weather stations within Innsbruck.

Left out: Höttinger Alm and Rastlboden, which report no temperature, and the stations
outside the city (Patscherkofel, Rinn).
"""

from __future__ import annotations

from .geosphere import city_network

# Station id -> name.
STATIONS = {
    "11320": "Universität",
    "11121": "Flughafen",
    "8989037": "Hauptbahnhof",
    "8989038": "Olympisches Dorf",
    "8989036": "Alpenzoo",
    # At 920 m, about 340 m above the city centre.
    "8989035": "Hungerburg",
}

INNSBRUCK = city_network(
    "innsbruck", name="GeoSphere Austria Innsbruck", area="Innsbruck"
)
