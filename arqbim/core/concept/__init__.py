"""(0.661) The Concept's core (docs/CONCEPCAO-ARQUITETURA.md): what the architect means before there are walls —
rooms as bubbles with the area wanted, zones, the relations between them — and the plain algorithms that turn it into
regular geometry: no Qt, no IFC, no Document here, so the same code can serve another program of the suite.

    data        the data model and its exchange format ("arqsynth-concept", versioned)
    library     building typologies and room templates
    spatial     the spatial engine: orthogonal regularisation, constraints, scoring
    topology    shared boundaries, nodes, leftover spaces
    axes        composition axes from the boundaries
    validate    the issues: geometry, sizes, function
"""
