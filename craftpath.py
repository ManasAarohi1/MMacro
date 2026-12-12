"""Walk to Stella's cauldron, from spawn after the Collection camera squaring."""

# The user's path: holds on the bridge better than the 1.2.4 walk
ROUTE = [
    (0.0, 'down', 's'), (0.0, 'down', 'a'), (3.0, 'up', 'a'), (5.65, 'up', 's'), (5.7, 'down', 'd'), (6.5, 'up', 'd'),
    (6.55, 'down', 'a'), (7.15, 'up', 'a'), (7.2, 'down', 'w'), (7.27, 'up', 'w'), (7.32, 'down', ' '), (7.32, 'down', 's'),
    (7.37, 'up', ' '), (14.27, 'up', 's'), (14.32, 'down', 'a'), (15.92, 'up', 'a'), (15.97, 'down', 's'), (17.37, 'down', 'a'),
    (17.45, 'up', 'a'), (20.05, 'up', 's'), (20.1, 'down', 'a'), (20.5, 'up', 'a'), (20.55, 'down', 'd'), (20.75, 'up', 'd'),
    (20.8, 'down', ' '), (20.8, 'down', 'a'), (21.3, 'up', ' '), (24.6, 'up', 'a'), (24.65, 'down', 's'), (26.65, 'up', 's'),
    (27.65, 'down', 'a'), (29.25, 'up', 'a'), (29.3, 'down', 'f'), (29.33, 'up', 'f'),
]
ROUTE_FREE = [(round(t * 1.25, 4), how, key) for t, how, key in ROUTE]     # no VIP: walks 1.25x as long
# The cave walk ends against the cauldron; Stella is a step back and west of it
END = ROUTE[-3][0]
STELLA = [e for e in ROUTE if e[2] != 'f'] + [(END + 0.1, 'down', 'd'), (END + 0.25, 'up', 'd'),
                                             (END + 0.35, 'down', 'w'), (END + 0.65, 'up', 'w')]

# Spawn -> Memory Match stand; no VIP = longer D
MEMORY = [(0.0, 'down', 'w'), (0.8, 'down', 'a'), (9.0, 'up', 'a'), (9.0, 'up', 'w'), (9.2, 'down', 's'),
          (9.35, 'up', 's'), (9.45, 'down', 'd'), (12.0, 'up', 'd'), (12.1, 'down', 'w'), (12.9, 'up', 'w')]
MEMORY_FREE = [(0.0, 'down', 'w'), (1.4, 'down', 'a'), (9.0, 'up', 'a'), (9.0, 'up', 'w'), (9.2, 'down', 's'),
               (9.35, 'up', 's'), (9.45, 'down', 'd'), (12.64, 'up', 'd'), (12.74, 'down', 'w'), (13.54, 'up', 'w')]
