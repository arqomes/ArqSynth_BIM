"""(0.734) The sun on a plane under a clear sky, hour by hour (docs/ARQSYNTH_AUTOMEP.md §7-K): what the thermal loads of a room and the
solar panels both need. Pure numbers, no model.

- Where the sun is, in solar time: the declination by the day of the year (Cooper), the hour angle, the altitude and the azimuth
  (from the north by the east, as the plans').
- What reaches a plane: the clear-sky model of the ASHRAE handbook (A, B, C of the 21st of each month) — straight from the sun, from the
  sky (as much of it as the plane sees), and back from the ground.

A clear sky is what a room is cooled against, not what a year is like: how much sun a place has in a year is never worked out from here."""

import math

# the 21st of each month: (A, W/m²: the sun over the air; B: what the air takes; C: the sky's share)
MONTHS = ((1230, 0.142, 0.058), (1215, 0.144, 0.060), (1186, 0.156, 0.071), (1136, 0.180, 0.097), (1104, 0.196, 0.121), (1088, 0.205, 0.134),
          (1085, 0.207, 0.136), (1107, 0.201, 0.122), (1151, 0.177, 0.092), (1192, 0.160, 0.073), (1221, 0.149, 0.063), (1233, 0.142, 0.057))
DAYS = (21, 52, 80, 111, 141, 172, 202, 233, 264, 294, 325, 355)       # the 21st of each month in the year
GROUND = 0.20                       # how much of the light the ground gives back


def position(latitude, month, hour):
    """(altitude, azimuth) of the sun in degrees on the 21st of a month (1 to 12) at an hour of solar time; the azimuth from the north
    by the east. Under the horizon: the altitude is negative."""
    lat = math.radians(latitude)
    dec = math.radians(23.45 * math.sin(math.radians(360.0 * (284 + DAYS[month - 1]) / 365.0)))
    ha = math.radians(15.0 * (hour - 12.0))
    high = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)
    east = -math.cos(dec) * math.sin(ha)
    north = math.cos(lat) * math.sin(dec) - math.sin(lat) * math.cos(dec) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, high)))), math.degrees(math.atan2(east, north)) % 360.0


def on_plane(latitude, month, hour, tilt, azimuth, ground=GROUND):
    """W/m² on a plane tilted `tilt` degrees (0: flat, 90: a wall) that faces `azimuth`, under a clear sky: (straight from the sun, from
    the sky and the ground)."""
    high, way = position(latitude, month, hour)
    if high <= 1.0:
        return 0.0, 0.0
    a, b, c = MONTHS[month - 1]
    normal = a * math.exp(-b / math.sin(math.radians(high)))
    beta, slope = math.radians(high), math.radians(tilt)
    face = math.cos(beta) * math.sin(slope) * math.cos(math.radians(way - azimuth)) + math.sin(beta) * math.cos(slope)
    sky = c * normal * (1.0 + math.cos(slope)) / 2.0
    back = normal * (c + math.sin(beta)) * ground * (1.0 - math.cos(slope)) / 2.0
    return normal * max(face, 0.0), sky + back


def day(latitude, month, tilt, azimuth):
    """Wh/m² a plane takes in the whole of that day, under a clear sky (every half hour)."""
    return sum(sum(on_plane(latitude, month, k / 2.0, tilt, azimuth)) for k in range(6, 43)) / 2.0


def hot_months(latitude):
    """The months a room is looked at against the heat: the summer's, by the side of the equator."""
    return (7, 8, 9) if latitude >= 0 else (1, 2, 3)
