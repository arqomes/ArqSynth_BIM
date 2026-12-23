"""(0.734) The sun on a plane under a clear sky, hour by hour (docs/ARQSYNTH_AUTOMEP.md §7-K): what the thermal loads of a room and the
solar panels both need. Pure numbers, no model.

- Where the sun is, in solar time: the declination by the day of the year (Cooper), the hour angle, the altitude and the azimuth
  (from the north by the east, as the plans').
- What reaches a plane: the clear-sky model of the ASHRAE handbook (A, B, C of the 21st of each month) — straight from the sun, from the
  sky (as much of it as the plane sees), and back from the ground.

A clear sky is what a room is cooled against, not what a year is like: how much sun a place has in a year is never worked out from here.

(0.735) A year's sun on a plane (`Year`) starts from what the place gets on the flat in a year, given by whoever knows it (a solar atlas,
a weather station): it is shared by the months as the sun over the air is — one clearness for the whole year —, its part from the sky taken
from Erbs' correlation, each hour's share from Collares-Pereira and Rabl (all of it) and Liu and Jordan (the sky's), and put on the plane
by Liu and Jordan's even sky (Duffie and Beckman, Solar Engineering of Thermal Processes, chapters 1 and 2)."""

import math

# the 21st of each month: (A, W/m²: the sun over the air; B: what the air takes; C: the sky's share)
MONTHS = ((1230, 0.142, 0.058), (1215, 0.144, 0.060), (1186, 0.156, 0.071), (1136, 0.180, 0.097), (1104, 0.196, 0.121), (1088, 0.205, 0.134),
          (1085, 0.207, 0.136), (1107, 0.201, 0.122), (1151, 0.177, 0.092), (1192, 0.160, 0.073), (1221, 0.149, 0.063), (1233, 0.142, 0.057))
DAYS = (21, 52, 80, 111, 141, 172, 202, 233, 264, 294, 325, 355)       # the 21st of each month in the year
GROUND = 0.20                       # how much of the light the ground gives back
MEAN = (17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344)       # the day most like each month's average (Klein)
LONG = (31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)             # days in each
SOLAR = 1.367                       # kW/m²: the sun over the air
CLEAR = (0.25, 0.80)                # the share of it a place gets on the flat in a year, at the least and at the most
LOW = 3.0                           # degrees: a sun lower than this is not counted as straight light


def position(latitude, month, hour):
    """(altitude, azimuth) of the sun in degrees on the 21st of a month (1 to 12) at an hour of solar time; the azimuth from the north
    by the east. Under the horizon: the altitude is negative."""
    return _position(latitude, DAYS[month - 1], hour)


def _declination(day):
    return math.radians(23.45 * math.sin(math.radians(360.0 * (284 + day) / 365.0)))


def _position(latitude, day, hour):
    lat, dec = math.radians(latitude), _declination(day)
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


# ---------------------------------------------------------------- a year (0.735)

def above(latitude):
    """[kWh/m² a day over the air, on the flat] of each month."""
    lat, out = math.radians(latitude), []
    for day in MEAN:
        dec = _declination(day)
        ws = math.acos(max(-1.0, min(1.0, -math.tan(lat) * math.tan(dec))))
        out.append(24.0 / math.pi * SOLAR * (1.0 + 0.033 * math.cos(math.radians(360.0 * day / 365.0))) *
                   (math.cos(lat) * math.cos(dec) * math.sin(ws) + ws * math.sin(lat) * math.sin(dec)))
    return out


def clearness(latitude, yearly):
    """The share of the sun over the air a place gets, by what it gets on the flat in a year (kWh/m²)."""
    return yearly / sum(h * n for h, n in zip(above(latitude), LONG))


def suns(latitude):
    """[((month, hour), the way to the sun (3,): east, north, up)] of the middle of each hour with the sun up, on each month's day."""
    out = []
    for month, day in enumerate(MEAN, 1):
        for k in range(4, 20):
            high, way = (math.radians(v) for v in _position(latitude, day, k + 0.5))
            if high > math.radians(LOW):
                out.append(((month, k + 0.5), (math.cos(high) * math.sin(way), math.cos(high) * math.cos(way), math.sin(high))))
    return out


class Year:
    """What a plane takes in a year: `beam` {(month, hour): kWh/m² straight from the sun}, `rest` {month: kWh/m² from the sky and the
    ground}. lit: {(month, hour): how much of the plane the sun reaches then}."""

    def __init__(self, latitude, yearly, tilt, azimuth, ground=GROUND):
        self.beam, self.rest, self.flat = {}, {}, {}
        lat, slope, way = math.radians(latitude), math.radians(tilt), math.radians(azimuth)
        face = (math.sin(slope) * math.sin(way), math.sin(slope) * math.cos(way), math.cos(slope))
        clear = clearness(latitude, yearly)
        at = {key: v for key, v in suns(latitude)}
        for month, (day, over, n) in enumerate(zip(MEAN, above(latitude), LONG), 1):
            dec = _declination(day)
            ws = math.acos(max(-1.0, min(1.0, -math.tan(lat) * math.tan(dec))))
            whole = clear * over
            k = max(0.3, min(clear, 0.8))
            low = math.degrees(ws) <= 81.4
            sky = 1.391 - 3.560 * k + 4.189 * k * k - 2.137 * k ** 3 if low else 1.311 - 3.022 * k + 3.427 * k * k - 1.821 * k ** 3
            a, b = 0.409 + 0.5016 * math.sin(ws - math.pi / 3), 0.6609 - 0.4767 * math.sin(ws - math.pi / 3)
            hours, base = [], math.sin(ws) - ws * math.cos(ws)
            for q in range(4, 20):
                w = math.radians(15.0 * (q + 0.5 - 12.0))
                if abs(w) < ws and base > 1e-9:
                    part = math.pi / 24.0 * (math.cos(w) - math.cos(ws)) / base
                    hours.append((q + 0.5, part * (a + b * math.cos(w)), part))
            total, parts = sum(h[1] for h in hours) or 1.0, sum(h[2] for h in hours) or 1.0
            rest = 0.0
            for hour, whole_part, sky_part in hours:            # (the hours' shares made to add up to the day's)
                all_of_it, from_sky = whole * whole_part / total, whole * sky * sky_part / parts
                straight = max(all_of_it - from_sky, 0.0)
                from_sky = all_of_it - straight
                to = at.get((month, hour))
                if to is None:
                    from_sky, straight = all_of_it, 0.0
                else:
                    turn = sum(x * y for x, y in zip(face, to)) / to[2]
                    self.beam[month, hour] = straight * max(turn, 0.0) * n
                rest += from_sky * (1.0 + math.cos(slope)) / 2.0 + all_of_it * ground * (1.0 - math.cos(slope)) / 2.0
            self.rest[month], self.flat[month] = rest * n, whole * n

    def months(self, lit=None):
        """[kWh/m²] of each month."""
        out = [self.rest[m] for m in range(1, 13)]
        for (month, hour), value in self.beam.items():
            out[month - 1] += value * (1.0 if lit is None else lit.get((month, hour), 1.0))
        return out

    def total(self, lit=None):
        return sum(self.months(lit))


def best_tilt(latitude, yearly, azimuth, tilts):
    """The one of these tilts that takes the most in a year facing that way."""
    return max(tilts, key=lambda a: (round(Year(latitude, yearly, a, azimuth).total(), 3), -a))
