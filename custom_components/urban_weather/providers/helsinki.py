"""
City weather monitoring network of Helsinki.

Run by the Finnish Meteorological Institute (FMI): sensors at 3 m height across the
city, producer `tapsi_qc` of FMI's timeseries service. Neither the producer nor the
station list (a file of FMI's map app) is documented, so the network is unofficial.
"""

from __future__ import annotations

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import OPENSTREETMAP
from .fmi import FmiCity

# Names of the values in the response -> Field. The humidity (`relativehumidity`)
# reads far below FMI's own stations, so it is not offered.
FIELDS: dict[str, Field] = {
    "temperature": Field.TEMPERATURE,
}

CITY = FmiCity(
    producer="tapsi_qc",
    markers=(
        "http://tapsi-pretest.s3-website.eu-north-1.amazonaws.com"
        "/assets/data/stations/city4-markers.json"
    ),
)

# FMI open data allows 20,000 requests per day and 600 per 5 minutes per client. The
# cap is the integration's own: what the map loads (a refresh every 5 minutes).
MEASUREMENT_LIMITS = ((2, 60), (12, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 12
PLANNED_BUDGET_PER_HOUR = 6

HELSINKI = Network(
    id="helsinki",
    name="FMI City Weather Helsinki",
    operator="Finnish Meteorological Institute (FMI)",
    area="Helsinki",
    endpoint="https://opendata.fmi.fi/timeseries",
    fields=FIELDS,
    attribution="Finnish Meteorological Institute (FMI), CC BY 4.0",
    access=NetworkAccess.UNOFFICIAL,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OPENSTREETMAP,
)
