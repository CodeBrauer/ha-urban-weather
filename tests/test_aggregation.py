"""Tests for combining station readings into one estimate."""

from __future__ import annotations

import logging
import statistics
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.urban_weather.aggregation import (
    Estimate,
    StationReading,
    absolute_humidity,
    apparent_temperature,
    dew_point,
    estimate,
    latest_valid,
    rejected_temperature,
    relative_humidity,
)
from custom_components.urban_weather.const import MAX_MEASUREMENT_AGE, Field
from custom_components.urban_weather.provider import Measurement

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=UTC)


def make_reading(  # noqa: PLR0913
    code: str,
    temperature: float | None,
    humidity: float | None = None,
    *,
    distance_m: float = 0.0,
    timestamp: datetime = NOW,
    extra: dict[str, float] | None = None,
    reference: bool = True,
) -> StationReading:
    """Return a station reading; None values are left out like missing API fields."""
    values = {Field.TEMPERATURE: temperature, Field.HUMIDITY: humidity, **(extra or {})}
    return StationReading(
        code,
        distance_m,
        Measurement(timestamp, {k: v for k, v in values.items() if v is not None}),
        reference=reference,
    )


def added(code: str, temperature: float) -> StationReading:
    """Return a reading of a station added from another network (not a reference)."""
    return make_reading(code, temperature, reference=False)


def measurement(minutes_ago: int, values: dict[str, float]) -> Measurement:
    """Return a measurement taken minutes_ago before NOW."""
    return Measurement(NOW - timedelta(minutes=minutes_ago), values)


# Formulas


def test_dew_point_matches_reference_table() -> None:
    """20 °C at 50 % has a dew point of about 9.3 °C."""
    assert dew_point(20.0, 50.0) == pytest.approx(9.3, abs=0.1)


@pytest.mark.parametrize(("temperature", "humidity"), [(-10, 85), (0, 100), (35, 20)])
def test_relative_humidity_inverts_dew_point(
    temperature: float, humidity: float
) -> None:
    """Humidity -> dew point -> humidity returns the original humidity."""
    assert relative_humidity(
        temperature, dew_point(temperature, humidity)
    ) == pytest.approx(humidity)


def test_absolute_humidity_matches_reference_table() -> None:
    """20 °C at 50 % holds about 8.65 g/m³ water vapour."""
    assert absolute_humidity(20.0, 50.0) == pytest.approx(8.65, abs=0.1)


def test_apparent_temperature_decreases_with_wind() -> None:
    """Steadman: 20 °C at 50 % feels like ~19.8 °C in calm air, 0.7 K less per m/s."""
    calm = apparent_temperature(20.0, 50.0, 0.0)
    assert calm == pytest.approx(19.85, abs=0.05)
    assert apparent_temperature(20.0, 50.0, 2.0) == pytest.approx(calm - 1.4)


# latest_valid


@pytest.mark.parametrize(
    ("minutes", "temperature", "reason"),
    [
        (100, 18, "too_old"),
        (-10, 17, "future"),
        (1, 150, "implausible"),
    ],
)
def test_rejected_temperature(minutes: int, temperature: float, reason: str) -> None:
    """Explain the rejected value without using it in the estimate."""
    row = measurement(minutes, {Field.TEMPERATURE: temperature})
    rejected = rejected_temperature([row], NOW, MAX_MEASUREMENT_AGE)
    assert rejected.measurement == row
    assert rejected.reason == reason


def test_latest_valid_returns_newest_measurement() -> None:
    """Measurements are newest first; the first one within max age wins."""
    newest = measurement(5, {Field.TEMPERATURE: 12.0})
    result = latest_valid(
        [newest, measurement(15, {Field.TEMPERATURE: 11.0})],
        NOW,
        MAX_MEASUREMENT_AGE,
    )
    assert result == newest


def test_latest_valid_rejects_measurements_older_than_max_age() -> None:
    """A station whose newest value is too old provides nothing."""
    too_old = measurement(41, {Field.TEMPERATURE: 12.0})
    assert latest_valid([too_old], NOW, MAX_MEASUREMENT_AGE) is None


def test_latest_valid_skips_future_measurements(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A clock far ahead cannot mask the latest valid reading or extend its age."""
    future = measurement(-24 * 60, {Field.TEMPERATURE: 18.0})
    older = measurement(10, {Field.TEMPERATURE: 12.0})
    measurements = [future, measurement(-60, {Field.TEMPERATURE: 19.0}), older]

    with caplog.at_level(logging.DEBUG):
        assert latest_valid(measurements, NOW, MAX_MEASUREMENT_AGE) == older
    assert [message for message in caplog.messages if "ahead of now" in message] == [
        "Skipping a measurement 1 day, 0:00:00 ahead of now"
    ]
    expired = older.timestamp + MAX_MEASUREMENT_AGE + timedelta(seconds=1)
    assert latest_valid(measurements, expired, MAX_MEASUREMENT_AGE) is None


@pytest.mark.parametrize(("minutes_ahead", "accepted"), [(2, True), (3, False)])
def test_latest_valid_allows_small_clock_skew(
    minutes_ahead: int, *, accepted: bool
) -> None:
    """The future timestamp allowance includes its upper limit."""
    reading = measurement(-minutes_ahead, {Field.TEMPERATURE: 12.0})

    assert (latest_valid([reading], NOW, MAX_MEASUREMENT_AGE) == reading) is accepted


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        # -999 is the "no value" marker of the network's daily archives.
        (
            {Field.TEMPERATURE: -999.0, Field.HUMIDITY: 80.0},
            {Field.HUMIDITY: 80.0},
        ),
        # Humidity 0 would make the dew point formula fail (log(0)).
        ({Field.TEMPERATURE: 12.0, Field.HUMIDITY: 0.0}, {Field.TEMPERATURE: 12.0}),
        (
            {Field.TEMPERATURE: 55.0, Field.WIND_DIRECTION: 360.0},
            {Field.TEMPERATURE: 55.0, Field.WIND_DIRECTION: 360.0},
        ),
        # Southern Spain reached 47.6 °C (La Rambla, 2021): a real heat wave stays.
        ({Field.TEMPERATURE: 47.6}, {Field.TEMPERATURE: 47.6}),
        ({Field.TEMPERATURE: -45.1, Field.PRESSURE: 1013.0}, {Field.PRESSURE: 1013.0}),
        # Helsinki reached -34.3 °C (1987): a real cold wave stays.
        ({Field.TEMPERATURE: -34.3}, {Field.TEMPERATURE: -34.3}),
        ({Field.MIN_TEMPERATURE: -45.0}, {Field.MIN_TEMPERATURE: -45.0}),
        (
            {
                Field.TEMPERATURE: 12.0,
                Field.MIN_TEMPERATURE: -999.0,
                Field.MAX_TEMPERATURE: 55.1,
            },
            {Field.TEMPERATURE: 12.0},
        ),
        (
            {Field.WIND_DIRECTION: 0.0, Field.WIND_GUST_DIRECTION: 360.1},
            {Field.WIND_DIRECTION: 0.0},
        ),
        # Fields without a known range are kept as delivered.
        ({"precipitationTick": 3.0}, {"precipitationTick": 3.0}),
    ],
)
def test_latest_valid_drops_implausible_values(
    values: dict[str, float], expected: dict[str, float]
) -> None:
    """Values outside the plausible range are removed, range limits are valid."""
    result = latest_valid([measurement(0, values)], NOW, MAX_MEASUREMENT_AGE)
    assert result is not None
    assert result.values == expected


def test_latest_valid_falls_back_when_newest_has_only_implausible_values() -> None:
    """A measurement without any plausible value is skipped."""
    older = measurement(10, {Field.TEMPERATURE: 12.0})
    result = latest_valid(
        [measurement(0, {Field.TEMPERATURE: -999.0}), older], NOW, MAX_MEASUREMENT_AGE
    )
    assert result == older


def test_latest_valid_skips_measurements_without_the_needed_field() -> None:
    """A newer measurement without a plausible temperature does not hide older ones."""
    older = measurement(10, {Field.TEMPERATURE: 18.0, Field.HUMIDITY: 55.0})
    measurements = [
        measurement(0, {Field.HUMIDITY: 50.0}),
        measurement(5, {Field.TEMPERATURE: -999.0, Field.HUMIDITY: 52.0}),
        older,
    ]
    result = latest_valid(
        measurements, NOW, MAX_MEASUREMENT_AGE, needs=Field.TEMPERATURE
    )
    assert result == older
    assert (
        latest_valid(
            measurements[:2], NOW, MAX_MEASUREMENT_AGE, needs=Field.TEMPERATURE
        )
        is None
    ), "no measurement with a temperature"


def test_latest_valid_returns_none_without_plausible_values() -> None:
    """Only implausible values means no measurement at all."""
    result = latest_valid(
        [measurement(0, {Field.TEMPERATURE: -999.0})], NOW, MAX_MEASUREMENT_AGE
    )
    assert result is None


# estimate


def test_optional_fields_use_only_valid_reporting_stations() -> None:
    """A missing value is not a zero and a shaded box does not lower the light."""
    readings = [
        make_reading(
            "a",
            10,
            extra={Field.PM1: 0, Field.ILLUMINANCE: 10},
        ),
        make_reading("b", 11, extra={Field.PM1: 6, Field.ILLUMINANCE: 20}),
        make_reading("c", 10),
    ]
    combined = estimate(readings, None, 0)
    assert combined.pm1 == 3
    assert combined.illuminance == 20


def test_estimate_single_station() -> None:
    """One station is used as is, humidity survives the dew point round trip."""
    reading = make_reading("a", 20.0, 50.0)
    result = estimate([reading], None, 0.0)
    assert result.temperature == 20.0
    assert result.spread == 0.0
    assert result.humidity == pytest.approx(50.0)
    assert result.dew_point == pytest.approx(dew_point(20.0, 50.0))
    assert result.absolute_humidity == pytest.approx(absolute_humidity(20.0, 50.0))
    assert result.last_measurement == NOW
    assert result.used == [reading]
    assert result.dropped == []


@pytest.mark.parametrize(
    ("temperatures", "expected"), [([10.0, 12.0, 14.0], 12.0), ([10.0, 12.0], 11.0)]
)
def test_estimate_uses_median_temperature(
    temperatures: list[float], expected: float
) -> None:
    """Temperature is the median, for odd and even station counts."""
    readings = [make_reading(str(i), t) for i, t in enumerate(temperatures)]
    assert estimate(readings, None, 0.0).temperature == expected


def test_estimate_drops_outlier_from_four_stations() -> None:
    """With 4+ stations, a station more than 2.5 K from the median is dropped."""
    readings = [
        make_reading("a", 10.0),
        make_reading("b", 10.5),
        make_reading("c", 11.0),
        make_reading("d", 20.0),
    ]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["d"]
    assert result.temperature == 10.5
    assert result.spread == 1.0


def test_estimate_keeps_station_exactly_at_outlier_limit() -> None:
    """A deviation of exactly 2.5 K is not an outlier."""
    readings = [make_reading(code, 10.0) for code in "abc"] + [make_reading("d", 12.5)]
    result = estimate(readings, None, 0.0)
    assert result.dropped == []
    assert len(result.used) == 4


def test_estimate_keeps_outliers_below_four_stations() -> None:
    """With fewer than 4 stations there is no reliable median to judge outliers."""
    readings = [
        make_reading("a", 10.0),
        make_reading("b", 10.0),
        make_reading("c", 20.0),
    ]
    result = estimate(readings, None, 0.0)
    assert result.dropped == []
    assert result.temperature == 10.0
    assert result.spread == 10.0


def test_far_off_station_does_not_decide_about_the_others() -> None:
    """
    A box 10 K too warm is dropped alone, not together with the two cool boxes.

    Readings of an openSenseMap location (#168): the median of all five, 7.50 °C,
    is pulled up by the 17.78 °C box. Judged against it, 4.10 and 4.41 °C would be
    dropped as well and the warm pair would decide.
    """
    temperatures = {"a": 4.10, "b": 4.41, "c": 7.50, "d": 8.21, "e": 17.78}
    readings = [make_reading(code, t) for code, t in temperatures.items()]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["e"]
    assert result.temperature == pytest.approx(5.955)


def test_outlier_filter_drops_stations_one_at_a_time() -> None:
    """After the furthest station, the next is judged against the new median."""
    temperatures = [10.0, 10.2, 10.4, 10.6, 14.0, 30.0]
    readings = [make_reading(str(t), t) for t in temperatures]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["14.0", "30.0"]
    assert result.temperature == pytest.approx(10.3)


def test_outlier_filter_never_drops_half_of_the_stations() -> None:
    """Two groups far apart are both kept; the spread shows the disagreement."""
    readings = [make_reading(str(i), t) for i, t in enumerate([10.0, 10.0, 20.0, 20.0])]
    result = estimate(readings, None, 0.0)
    assert result.dropped == []
    assert result.spread == 10.0


def test_outlier_filter_drops_equally_far_stations_together() -> None:
    """
    Stations equally far from the median count as one step, despite float rounding.

    0.1 and 19.9 °C are both 9.9 K from 10 °C, but the float differences are not
    exactly equal. Dropping them together would drop half, so both stay.
    """
    readings = [make_reading(str(t), t) for t in [0.1, 10.0, 10.0, 19.9]]
    result = estimate(readings, None, 0.0)
    assert result.dropped == []
    assert result.temperature == 10.0


def test_outlier_filter_stops_before_dropping_half() -> None:
    """The steps taken stay, the step that would drop half is not taken."""
    temperatures = [10.0, 10.1, 13.0, 16.5, 30.0]
    readings = [make_reading(str(t), t) for t in temperatures]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["16.5", "30.0"]
    assert result.temperature == 10.1


def test_added_stations_are_checked_against_the_own_stations() -> None:
    """
    Two boxes 3 K warmer than two city stations are dropped.

    With all four counted alike, the median would be 1.5 K too warm and no station
    would deviate more than 2.5 K from it.
    """
    readings = [
        make_reading("a", 10.0),
        make_reading("b", 10.4),
        added("box1", 13.2),
        added("box2", 13.4),
    ]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["box1", "box2"]
    assert result.temperature == pytest.approx(10.2)


def test_one_own_station_is_enough_as_reference() -> None:
    """A single city station judges the boxes, below four stations in total too."""
    result = estimate([make_reading("a", 10.0), added("box", 13.0)], None, 0.0)
    assert [r.code for r in result.dropped] == ["box"]
    assert result.temperature == 10.0


def test_added_stations_never_outvote_the_own_stations() -> None:
    """Four boxes agreeing with each other do not drop the city station."""
    readings = [make_reading("a", 10.0)] + [added(f"box{i}", 14.0) for i in range(4)]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.used] == ["a"]
    assert len(result.dropped) == 4


def test_added_stations_within_the_limit_count_like_own_stations() -> None:
    """A box within 2.5 K of the city stations enters the median like them."""
    readings = [make_reading("a", 10.0), make_reading("b", 10.4), added("box", 12.0)]
    result = estimate(readings, None, 0.0)
    assert result.dropped == []
    assert result.temperature == 10.4


def test_added_stations_alone_are_filtered_among_themselves() -> None:
    """Without city readings the boxes are filtered like a network of their own."""
    readings = [added("box1", 10.0), added("box2", 10.5), added("box3", 11.0)]
    result = estimate([*readings, added("box4", 20.0)], None, 0.0)
    assert [r.code for r in result.dropped] == ["box4"]
    result = estimate([*readings[:2], added("box4", 20.0)], None, 0.0)
    assert result.dropped == [], "fewer than 4 boxes are not filtered"


def test_estimate_derives_humidity_from_median_dew_point() -> None:
    """Humidity comes from the median dew point, not from the median humidity."""
    readings = [make_reading("cool", 10.0, 90.0), make_reading("warm", 20.0, 40.0)]
    result = estimate(readings, None, 0.0)
    median_dew_point = statistics.median([dew_point(10.0, 90.0), dew_point(20.0, 40.0)])
    assert result.dew_point == pytest.approx(median_dew_point)
    assert result.humidity == pytest.approx(relative_humidity(15.0, median_dew_point))
    assert result.humidity != pytest.approx(65.0, abs=1.0), (
        "humidity must not be the plain median of 90 % and 40 %"
    )


def test_estimate_applies_negative_dew_point_offset() -> None:
    """A negative offset lowers dew point and humidity, the raw value stays."""
    result = estimate([make_reading("a", 20.0, 50.0)], None, -1.3)
    assert result.dew_point == pytest.approx(dew_point(20.0, 50.0) - 1.3)
    assert result.humidity < 50.0
    assert result.humidity_uncorrected == pytest.approx(50.0)


def test_estimate_caps_positive_dew_point_offset_at_saturation() -> None:
    """The corrected dew point never exceeds the temperature (max. 100 %)."""
    result = estimate([make_reading("a", 20.0, 95.0)], None, 3.0)
    assert result.dew_point == 20.0
    assert result.humidity == 100.0


def test_estimate_uses_humidity_of_stations_that_have_it() -> None:
    """Stations without humidity still count for the temperature."""
    readings = [make_reading("a", 20.0, 50.0), make_reading("b", 22.0)]
    result = estimate(readings, None, 0.0)
    assert result.temperature == 21.0
    assert result.dew_point == pytest.approx(dew_point(20.0, 50.0))


def test_estimate_without_any_humidity() -> None:
    """Without humidity there is no dew point and no apparent temperature."""
    wind = Measurement(NOW, {Field.WIND_SPEED: 3.0})
    result = estimate([make_reading("a", 20.0)], wind, 0.0)
    assert result.temperature == 20.0
    assert result.humidity is None
    assert result.dew_point is None
    assert result.absolute_humidity is None
    assert result.apparent_temperature is None


def test_estimate_irradiance_maximum_and_pressure_median() -> None:
    """Irradiance is the maximum (shading), pressure the median of its stations."""
    readings = [
        make_reading(
            "a", 20.0, extra={Field.IRRADIANCE: 100.0, Field.PRESSURE: 1010.0}
        ),
        make_reading("b", 20.0, extra={Field.IRRADIANCE: 300.0}),
        make_reading("c", 20.0),
    ]
    result = estimate(readings, None, 0.0)
    assert result.irradiance == 300.0
    assert result.irradiance_stations == 2
    assert result.pressure == 1010.0


def test_estimate_min_max_temperature_median_without_outliers() -> None:
    """Minimum and maximum are medians of the used stations, outliers don't count."""

    def reading(code: str, temperature: float) -> StationReading:
        return make_reading(
            code,
            temperature,
            extra={
                Field.MIN_TEMPERATURE: temperature - 1,
                Field.MAX_TEMPERATURE: temperature + 1,
            },
        )

    readings = [reading("a", 10.0), reading("b", 10.5), reading("c", 11.0)]
    readings += [reading("outlier", 20.0), make_reading("no_min_max", 10.5)]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["outlier"]
    assert result.min_temperature == 9.5
    assert result.max_temperature == 11.5


OTHER_VALUES = {
    Field.PRESSURE: 1010.0,
    Field.PRECIPITATION: 2.0,
    Field.ILLUMINANCE: 60_000.0,
    Field.IRRADIANCE: 600.0,
    Field.PM1: 3.0,
    Field.PM25: 5.0,
    Field.PM10: 9.0,
}


@pytest.mark.parametrize(
    "readings",
    [
        [make_reading("a", 10.0), make_reading("b", 10.5), make_reading("c", 11.0)],
        [make_reading("a", 10.0)],
    ],
    ids=["own_stations", "added_to_one_station"],
)
def test_outlier_keeps_its_other_values(readings: list[StationReading]) -> None:
    """The only station measuring a value delivers it, even with a sunlit sensor."""
    outlier = make_reading(
        "sunlit", 20.0, 40.0, extra=OTHER_VALUES, reference=len(readings) > 1
    )
    wind = Measurement(NOW, {Field.WIND_SPEED: 3.0})
    result = estimate([*readings, outlier], wind, 0.0)
    assert result.dropped == [outlier]
    assert {key: getattr(result, key.value) for key in OTHER_VALUES} == OTHER_VALUES
    assert result.irradiance_stations == 1
    assert result.temperature < 11
    assert result.humidity is None, "its humidity belongs to the wrong temperature"
    assert result.dew_point is None
    assert result.absolute_humidity is None
    assert result.apparent_temperature is None


def test_outlier_counts_like_the_others_for_its_other_values() -> None:
    """Medians and maxima include the outlier next to other stations."""
    readings = [
        make_reading(
            code, temperature, extra={Field.PRESSURE: value, Field.IRRADIANCE: value}
        )
        for code, temperature, value in [
            ("a", 10.0, 1000.0),
            ("b", 10.5, 1001.0),
            ("c", 11.0, 1002.0),
            ("sunlit", 20.0, 1003.0),
        ]
    ]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.dropped] == ["sunlit"]
    assert result.pressure == 1001.5
    assert result.irradiance == 1003.0
    assert result.irradiance_stations == 4


def test_estimate_without_min_max_temperature() -> None:
    """Stations that don't measure minimum and maximum leave them empty."""
    result = estimate([make_reading("a", 20.0)], None, 0.0)
    assert result.min_temperature is None
    assert result.max_temperature is None


def test_estimate_wind_values() -> None:
    """Wind comes from the wind station and enables the apparent temperature."""
    wind = Measurement(
        NOW,
        {
            Field.WIND_SPEED: 3.0,
            Field.WIND_GUST: 7.0,
            Field.WIND_DIRECTION: 270.0,
            Field.WIND_GUST_DIRECTION: 250.0,
        },
    )
    result = estimate([make_reading("a", 20.0, 50.0)], wind, 0.0)
    assert result.wind_speed == 3.0
    assert result.wind_gust == 7.0
    assert result.wind_direction == 270.0
    assert result.wind_gust_direction == 250.0
    assert result.apparent_temperature == pytest.approx(
        apparent_temperature(20.0, result.humidity, 3.0)
    )


def test_estimate_falls_back_to_one_second_gust() -> None:
    """Older wind sensors only deliver the 1 s gust."""
    wind = Measurement(NOW, {Field.WIND_SPEED: 3.0, Field.WIND_GUST_1S: 9.0})
    assert estimate([], wind, 0.0).wind_gust == 9.0


def test_estimate_without_wind_has_no_apparent_temperature() -> None:
    """Apparent temperature needs wind."""
    result = estimate([make_reading("a", 20.0, 50.0)], None, 0.0)
    assert result.wind_speed is None
    assert result.apparent_temperature is None


@pytest.mark.parametrize(
    "readings", [[], [make_reading("a", None, 50.0)]], ids=["none", "no_temperature"]
)
def test_estimate_without_temperature_is_empty(readings: list[StationReading]) -> None:
    """Readings without temperature give an empty estimate."""
    assert estimate(readings, None, 0.0) == Estimate()


def test_estimate_sorts_used_stations_by_distance() -> None:
    """Used stations are listed nearest first; the newest timestamp is reported."""
    newest = NOW + timedelta(minutes=10)
    readings = [
        make_reading("far", 20.0, distance_m=300.0),
        make_reading("near", 20.0, distance_m=100.0, timestamp=newest),
        make_reading("middle", 20.0, distance_m=200.0),
    ]
    result = estimate(readings, None, 0.0)
    assert [r.code for r in result.used] == ["near", "middle", "far"]
    assert result.last_measurement == newest
