"""
City weather monitoring network of Tampere.

Run by the Finnish Meteorological Institute (FMI) like the one of Helsinki: the same
producer, limits and access, with a station list of its own. The humidity reads far
below FMI's own stations here too, so only the temperature is offered.
"""

from __future__ import annotations

from dataclasses import replace

from .fmi import FmiCity
from .helsinki import HELSINKI

CITY = FmiCity(
    producer="tapsi_qc",
    markers=(
        "https://tapsi-pretest.s3.eu-north-1.amazonaws.com"
        "/assets/data/stations/city3-markers.json"
    ),
)

TAMPERE = replace(
    HELSINKI,
    id="tampere",
    name="FMI City Weather Tampere",
    area="Tampere",
)
