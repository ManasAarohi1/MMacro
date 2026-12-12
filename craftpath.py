"""Walk to Stella's cauldron, from spawn after the Collection camera squaring."""

# The user's path: holds on the bridge better than the 1.2.4 walk. Past the bridge it turns sooner and keeps
# Space held up the tall grass steps: let go sooner and the no-VIP walk stalls under them
ROUTE = [
    (0.0, 'down', 's'), (0.0, 'down', 'a'), (3.0, 'up', 'a'), (5.65, 'up', 's'), (5.7, 'down', 'd'), (6.5, 'up', 'd'),
    (6.55, 'down', 'a'), (7.15, 'up', 'a'), (7.2, 'down', 'w'), (7.27, 'up', 'w'), (7.32, 'down', ' '), (7.32, 'down', 's'),
    (7.37, 'up', ' '), (14.27, 'up', 's'), (14.32, 'down', 'a'), (15.92, 'up', 'a'), (15.97, 'down', 's'), (17.37, 'down', 'a'),
    (17.45, 'up', 'a'), (20.05, 'up', 's'), (20.1, 'down', 'a'), (20.25, 'up', 'a'), (20.4, 'down', 'd'), (20.5, 'up', 'd'),
    (20.55, 'down', ' '), (20.55, 'down', 'a'), (21.95, 'up', ' '), (24.35, 'up', 'a'), (24.4, 'down', 's'), (26.4, 'up', 's'),
    (27.4, 'down', 'a'), (29.0, 'up', 'a'), (29.05, 'down', 'f'), (29.08, 'up', 'f'),
]


def slow(route):
    """No VIP walks 1.25x as long."""
    return [(round(t * 1.25, 4), how, key) for t, how, key in route]


ROUTE_FREE = slow(ROUTE)
# Abyssal Hunter + VIP walks faster: the same way, retimed and tuned for it
ROUTE_ABYSSAL = [
    (0, 'down', 's'), (0, 'down', 'a'), (2, 'up', 'a'), (3.767, 'down', 'd'), (3.767, 'up', 's'), (4.3, 'up', 'd'),
    (4.334, 'down', 'a'), (4.734, 'up', 'a'), (4.8, 'down', ' '), (4.883, 'up', ' '), (4.9, 'down', 's'),
    (9.467, 'down', 'a'), (9.483, 'up', 's'), (10.533, 'down', 's'), (10.583, 'up', 'a'), (11.416, 'down', 'a'),
    (11.469, 'up', 'a'), (12.736, 'down', 'a'), (13.153, 'up', 's'), (13.286, 'up', 'a'), (13.486, 'down', ' '),
    (13.533, 'down', 'd'), (13.586, 'down', 'a'), (13.603, 'up', 'd'), (14.269, 'up', ' '), (16.153, 'down', 's'),
    (16.169, 'up', 'a'), (17.436, 'up', 's'), (19.1, 'down', 'a'), (20.167, 'up', 'a'), (20.2, 'down', 'f'),
    (20.22, 'up', 'f'),
]
# The cave walk ends against the cauldron; Stella is a step back and west of it
END = ROUTE[-3][0]
STELLA = [e for e in ROUTE if e[2] != 'f'] + [(END + 0.1, 'down', 'd'), (END + 0.25, 'up', 'd'),
                                             (END + 0.35, 'down', 'w'), (END + 0.65, 'up', 'w')]

# Spawn -> Fischl (the daily shop, under the tree by the three tents): the Stella walk to the wall past the river,
# then round the water to stand on his far side, so he is in front of the camera (E only works on what it can see)
FISCHL = [e for e in ROUTE if e[0] < 14.27] + [(14.27, 'up', 's'), (14.32, 'down', 'd'), (16.32, 'up', 'd'),
                                               (16.37, 'down', 's'), (17.22, 'up', 's'), (17.27, 'down', 'd'),
                                               (17.92, 'up', 'd'), (17.97, 'down', 'w'), (18.12, 'up', 'w')]
FISCHL_FREE = slow(FISCHL)

# Spawn -> Memory Match stand; no VIP = longer D
MEMORY = [(0.0, 'down', 'w'), (0.8, 'down', 'a'), (9.0, 'up', 'a'), (9.0, 'up', 'w'), (9.2, 'down', 's'),
          (9.35, 'up', 's'), (9.45, 'down', 'd'), (12.0, 'up', 'd'), (12.1, 'down', 'w'), (12.9, 'up', 'w')]
MEMORY_FREE = [(0.0, 'down', 'w'), (1.4, 'down', 'a'), (9.0, 'up', 'a'), (9.0, 'up', 'w'), (9.2, 'down', 's'),
               (9.35, 'up', 's'), (9.45, 'down', 'd'), (12.64, 'up', 'd'), (12.74, 'down', 'w'), (13.54, 'up', 'w')]
