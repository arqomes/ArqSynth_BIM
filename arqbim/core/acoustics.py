"""(0.620) Airborne sound insulation of a wall or slab, estimated (chapter C, step 1, of
docs/PLANO-RECURSOS-EM-FALTA.md): its weighted sound reduction index Rw (dB) by its mass per square metre — the mass law,
as the simplified method has it for a single heavy leaf:

    m' ≥ 150 kg/m²:  Rw = 37,5 lg m' − 42        (EN ISO 12354-1, annex B)
    m' < 150 kg/m²:  Rw = 16,6 lg m' + 5         (the lighter single leaves; never more than the heavy one's at 150)

An estimate to warn early with — the acoustic project is the specialist's. A light double leaf (plasterboard on studs,
wood frame) does far better than its mass says: its type's value comes from the catalogue or is written by hand.
The formulas' numbers are to confirm (docs/VALORES-A-CONFIRMAR.md)."""

import math
import re

HEAVY = 150.0                               # kg/m²: from here on a leaf is «heavy»
_PROGRAM = re.compile(r"^Rw ≈ (\d+) dB$")   # what the program writes (label): anything else was written by hand


def _heavy(mass):
    return 37.5 * math.log10(mass) - 42.0


def mass_law(mass):
    """Rw (dB) of a single leaf of `mass` kg/m², or None without a mass."""
    if not mass or mass <= 0:
        return None
    if mass >= HEAVY:
        return _heavy(mass)
    return max(0.0, min(16.6 * math.log10(mass) + 5.0, _heavy(HEAVY)))


# (0.621) a double wall — two heavy leaves with mineral wool in the cavity between them — does better than its mass
# alone says: this much more (a prudent value; rigid foam in the cavity gives nothing). To confirm.
CAVITY_BONUS = 2.0                          # dB
CAVITY = 0.03                               # m: the least cavity
LEAF = 80.0                                 # kg/m²: the least mass of each leaf
_ABSORBENT = ("la mineral", "la de rocha", "la de vidro", "la de ovelha", "mineral wool", "rock wool", "glass wool",
              "stone wool", "fibra de vidro", "fibra mineral")


def _plain(text):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if not unicodedata.combining(c))


def absorbent(name):
    """(0.621) Is a material of this name a sound-absorbing fill of a cavity (a mineral or glass wool)?"""
    plain = _plain(name)
    return any(word in plain for word in _ABSORBENT)


# (0.621) between two rooms, as built: what is lost by the paths round the separating element (the floors, the side
# walls) — R'w = Rw − K. The simplified method of EN ISO 12354-1 works K out path by path; with rigid junctions
# between heavy elements of like mass it comes to 2 to 4 dB: here 3. With light walls or floors at its sides it is
# more. To confirm (docs/VALORES-A-CONFIRMAR.md)
FLANKING = 3.0
REFERENCE_TIME = 0.5                        # s: the reverberation time the standardised difference refers to


def dntw(rw, volume=None, shared=None, flanking=FLANKING):
    """(0.621) The standardised level difference DnT,w (dB) between two rooms from the separating element's Rw:

        DnT,w = Rw − K + 10 lg(0,16 V / (T0 S))        (EN ISO 12354-1; T0 = 0,5 s → 0,32 V / S)

    V the receiving room's volume (m³), S the area the element shares with it (m²); without them the last term is
    left out (0,32 V = S). None without an Rw."""
    if rw is None:
        return None
    gain = 10.0 * math.log10(0.16 * volume / (REFERENCE_TIME * shared)) if volume and shared and volume > 0 \
        and shared > 0 else 0.0
    return float(rw) - float(flanking) + gain


def rw_needed(asked, volume=None, shared=None, flanking=FLANKING):
    """(0.621) The Rw a separating element needs for this DnT,w (dntw the other way round)."""
    return float(asked) - dntw(0.0, volume, shared, flanking)


# (0.622) a closed window's Rw (dB) by its glazing's overall thickness (m): single glass, double (4/16/4), thicker
# (6/16/4 and over, laminated, triple) — usual values of a window with good seals; a sliding one does worse. A door
# to the outside that is not glazed: a solid entrance door with seals round it (an inner, hollow door would do far
# worse). All to confirm: the maker's test report says the real one.
WINDOW_RW = ((0.010, 27.0), (0.030, 31.0), (None, 34.0))
DOOR_RW = 28.0
FACADE_FLANKING = 0.0                       # dB: round a façade the other paths count little (EN ISO 12354-3)


def window_rw(glass):
    """(0.622) A window's Rw (dB) by its glazing's overall thickness (m); None without a glazing."""
    if not glass or glass <= 0:
        return None
    for limit, rw in WINDOW_RW:
        if limit is None or glass <= limit + 1e-9:
            return rw
    return WINDOW_RW[-1][1]


def composite(parts):
    """(0.622) The Rw (dB) of a surface made of parts [(area m², Rw dB)] — a wall with its windows:

        R = −10 lg( Σ (Si / S) · 10^(−Ri / 10) )

    the weakest part rules. None with no area or a part without an Rw."""
    parts = [(float(area), rw) for area, rw in parts if area and area > 1e-9]
    total = sum(area for area, _rw in parts)
    if total <= 0 or any(rw is None for _area, rw in parts):
        return None
    through = sum(area / total * 10.0 ** (-float(rw) / 10.0) for area, rw in parts)
    return -10.0 * math.log10(through) if through > 0 else None


def d2mntw(rw, volume=None, area=None, flanking=FACADE_FLANKING):
    """(0.622) The standardised level difference of a façade D2m,nT,w (dB) from its Rw (composite):

        D2m,nT,w = R'w + ΔLfs + 10 lg(V / (6 T0 S))        (EN ISO 12354-3; T0 = 0,5 s → V / (3 S))

    ΔLfs = 0 (a plane façade, nothing in front); V the room's volume (m³), S the façade's area seen from inside (m²);
    without them the last term is left out. None without an Rw."""
    if rw is None:
        return None
    gain = 10.0 * math.log10(volume / (6.0 * REFERENCE_TIME * area)) if volume and area and volume > 0 \
        and area > 0 else 0.0
    return float(rw) - float(flanking) + gain


# (0.623) footsteps: the impact sound level under a bare, solid floor by its mass — Ln,w,eq = 164 − 35 lg m' (EN ISO
# 12354-2, annex B) — less what is laid on it takes away (ΔLw), plus the paths round it (K), for the room's volume:
#     L'nT,w = Ln,w,eq − ΔLw + K − 10 lg(0,032 V)
# The less, the better. ΔLw by what the floor's materials are called — usual values, all to confirm.
IMPACT_FLANKING = 2.0                       # dB
IMPACT_COVERINGS = (                        # (words in a material's name, ΔLw dB): the first that fits
    (("manta acustica", "manta resiliente", "membrana acustica", "betonilha flutuante", "floating screed",
      "acoustic underlay", "resilient layer", "resiliente"), 22.0),      # a floating screed on a resilient layer
    (("alcatifa", "carpet", "moquete"), 22.0),
    (("flutuante", "floating", "laminado", "laminate"), 17.0),           # a floating wood or laminate floor
    (("cortica", "cork"), 15.0),
    (("vinil", "vinyl", "linoleo", "linoleum"), 8.0),
)


def impact_bare(mass):
    """(0.623) Ln,w,eq (dB) under a bare solid floor of `mass` kg/m²; None without a mass."""
    return 164.0 - 35.0 * math.log10(mass) if mass and mass > 0 else None


def impact_improvement(names):
    """(0.623) ΔLw (dB) of what is laid on a floor, by its materials' names: the best of them; 0 with none known."""
    best = 0.0
    for name in names or ():
        plain = _plain(name)
        for words, value in IMPACT_COVERINGS:
            if any(word in plain for word in words):
                best = max(best, value)
                break
    return best


def lntw(mass, improvement=0.0, volume=None, flanking=IMPACT_FLANKING):
    """(0.623) The standardised impact sound level L'nT,w (dB) in the room under a floor; None without its mass."""
    bare = impact_bare(mass)
    if bare is None:
        return None
    room = 10.0 * math.log10(0.032 * volume) if volume and volume > 0 else 0.0
    return bare - float(improvement or 0.0) + float(flanking) - room


def label(rw):
    """«Rw ≈ 46 dB»: what the program writes in an element's AcousticRating."""
    return "Rw ≈ {} dB".format(int(round(rw)))


def is_estimate(text):
    """Was this AcousticRating written by the program (label)? Not so: by hand, or by another program."""
    return isinstance(text, str) and _PROGRAM.match(text.strip()) is not None


def read(text):
    """The decibels in an AcousticRating («Rw 52 dB», «52», «Rw ≈ 46 dB», «Rw (C; Ctr) = 54 (−1; −4) dB»): its first
    number; None when it has none."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if not isinstance(text, str):
        return None
    found = re.search(r"\d+(?:[.,]\d+)?", text)
    return float(found.group(0).replace(",", ".")) if found else None
