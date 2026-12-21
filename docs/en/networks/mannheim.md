# Smart City Mannheim

| | |
|---|---|
| Operator | Smart City Mannheim GmbH |
| Network | Urban climate network of Mannheim |
| Platform | Own REST API, [documentation](https://api.smartmannheim.de/doc) |
| Endpoint | `https://api.smartmannheim.de/climate` |
| Access | Public, no key |
| Licence | dl-de/by-2-0 |
| Attribution | Smart City Mannheim GmbH, dl-de/by-2-0 (opendata.smartmannheim.de) |
| Map tiles | basemap.de |
| Network id | `mannheim` |

## Coverage

More than 400 stations across Mannheim, many in street canyons, on roofs or in parks a few
hundred metres apart. Besides temperature and humidity: air pressure and global irradiance
(newer hardware), wind on some masts, minimum and maximum temperature and wind gusts. Which
values a station delivers varies.

## Station map

<div class="station-map"></div>

## Data

- The API lists sensor modules; modules within 15 m of each other form one station.
- One request per module returns its last 60 minutes; the newest valid value is used.
- Siting data (mounting zone, height, Local Climate Zone, district) is bundled with the
  integration: [Stations and reference data](../developer/reference-data.md).
- The station code is the first 8 characters of the sensor name (`0101-046` from
  `0101-046-21`).

## Limits

The [Klima API](https://api.smartmannheim.de/doc) documents **30 measurement requests per
hour per public IP address**. It also limits short bursts (about 5 requests per 2 minutes)
and answers `429` with a `Retry-After` header.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally; a stored copy is used if the API is unavailable |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 4 per 2 minutes and, by default, 30 per hour. Skipped stations are fetched shortly afterwards. |
| Requests planned | By default, 28 per hour for all locations together, leaving 2 for other clients |
| After a `429` | No requests until `Retry-After` has passed |

A location with more than 4 sensors (stations plus wind) is read in steps 2 minutes apart.
The update interval starts again after the last step, so with 5 to 8 sensors new values
arrive about every 17 minutes instead of 15.

Each station costs a request per update: [how many stations fit](../user/api-limits.md#one-request-per-station-mannheim).

Under *Configure*, **Lift the request limit** lets all Mannheim locations exceed the
hourly budget and select up to 15 stations each. New locations still start at 15 minutes.
The short window and the pause after a `429` still apply. The API limit stays in force
and you are responsible for any excess. To restore the limit, reduce each enabled
location to at most 6 stations and keep the combined plan within 28 requests per hour.

## Related integration

[Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) (domain
`smartmannheim_klima`) uses the same API. Both can run side by side but share the limit, so
keep the number of stations small in both.

| | Urban Weather (Stadtklima) | Smart City Mannheim |
|---|---|---|
| Approach | One location, values that represent it best: a fitting station or a combination | Pick individual sensors, values per station |
| Choosing stations | Recommendation by distance, surroundings and mounting height; interactive map | Search by sensor code or street, list sorted by distance |
| Additional values | Absolute humidity, apparent temperature, weather entity | Pollen, air quality, DWD station Mannheim |

## Quirks

- Some sensors report swapped coordinates; the integration swaps them back (in Germany the
  latitude is larger than the longitude).
- Sensors without a usable position are skipped.
- The network tends to read too humid. A
  [dew point correction](../user/setup.md#change-stations-and-settings) of −1.3 K matched the
  DWD station Mannheim in a 31-day comparison.
