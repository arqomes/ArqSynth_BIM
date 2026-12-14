"""(0.713) The components' codes (pedido §13): BC-001, ARM-001, P-001… — one a group of equal pieces, its prefix by
its category (and, when asked, by its block, storey or discipline before it: «A-BC-001»), its number three digits.

Kept, as the steel's part marks (core/steel_marks): a group keeps the code most of its pieces had while no other
group has it; a new group, or one whose pieces all changed, takes the first number free after the highest of its
prefix — a code once given is never given to another group in the same run, and nothing is numbered again because
a piece was added."""

import re

DIGITS = 3
_CODE = re.compile(r"^(?P<prefix>.+)-(?P<n>\d+)$")


def make(prefix, number, digits=DIGITS):
    return "{}-{:0{}d}".format(prefix, int(number), int(digits))


def split(code):
    """(prefix, number) of a code, or (None, None)."""
    m = _CODE.match(str(code or ""))
    return (m.group("prefix"), int(m.group("n"))) if m else (None, None)


def assign(groups, digits=DIGITS, reserved=()):
    """groups: [(key, prefix, [the codes its pieces have now, "" for none])] — {key: code}. `reserved`: codes held
    elsewhere (another map, an issued ficha): never given to a new group."""
    owners, counts = {}, {}
    for k, (key, prefix, now) in enumerate(groups):
        for code in now:
            if code:
                owners.setdefault(code, set()).add(key)
                counts[(code, key)] = counts.get((code, key), 0) + 1
    # (a code several groups have — a group split in two: the one with most of its pieces keeps it, the first if
    # as many)
    order = {key: k for k, (key, _p, _n) in enumerate(groups)}
    heir = {code: min(keys, key=lambda g: (-counts[(code, g)], order[g])) for code, keys in owners.items()}
    out, taken = {}, set(c for c in reserved if c)
    pending = []
    for key, prefix, now in groups:
        votes = {}
        for code in now:
            p, n = split(code)
            if code and p == prefix and n is not None and heir[code] == key and code not in taken:
                votes[code] = votes.get(code, 0) + 1
        if votes:
            code = max(votes, key=lambda c: (votes[c], -split(c)[1]))
            taken.add(code)
            out[key] = code
        else:
            pending.append((key, prefix))
    highest = {}
    for code in taken | set(owners):
        p, n = split(code)
        if p is not None:
            highest[p] = max(highest.get(p, 0), n)
    for key, prefix in pending:
        n = highest.get(prefix, 0) + 1
        while make(prefix, n, digits) in taken:
            n += 1
        code = make(prefix, n, digits)
        highest[prefix] = n
        taken.add(code)
        out[key] = code
    return out


def sort_key(code):
    p, n = split(code)
    return (p or str(code), n if n is not None else 0)
