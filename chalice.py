"""Auto Chalice: offer each biome's item at the Grail once; every new biome joins the boost and the hour starts again."""
import time

HOUR = 3600
WARN = ('Auto Chalice is unlikely to be useful for most players. It lowers your fish points a lot, and is mostly '
        'worth it if you play for the leaderboard.\n\nTurn it on anyway?')
# biome (as the logs name it) -> item offered, luck %, roll speed %
BOOST = {'WINDY': ('Wind Essence', 2, 1), 'SNOWY': ('Icicle', 2, 1), 'RAINY': ('Rainy Bottle', 2, 1),
         'SAND STORM': ('Hour Glass', 3, 1.5), 'HELL': ('Eternal Flame', 5, 2.5),
         'STARFALL': ('Piece of Star', 5, 2.5), 'HEAVEN': ('Feather Vial', 5, 2.5),
         'CORRUPTION': ('Curruptaine', 10, 5), 'NULL': ('NULL', 10, 5)}


def key(name):
    """'(Event) Sand Storm' / 'sandstorm' -> 'SAND STORM'; '' if not a boost biome."""
    name = ''.join((name or '').upper().replace('(EVENT)', '').split())
    return next((b for b in BOOST if b.replace(' ', '') == name), '')


class Boost:
    """The biomes in the boost and when it runs out (wall clock, so a restart keeps it)."""

    def __init__(self, active=(), until=0.0):
        self.active = [b for b in (active if isinstance(active, list) else []) if b in BOOST]
        self.until = float(until) if isinstance(until, (int, float)) else 0.0

    def live(self, now=None):
        if self.active and (now or time.time()) >= self.until:
            self.active = []
        return self.active

    def due(self, biome, picked, now=None):
        """A picked boost biome that isn't in the boost yet."""
        return bool(biome) and biome in picked and biome not in self.live(now)

    def offered(self, biome, now=None):
        now = now or time.time()
        if biome not in self.live(now):
            self.active.append(biome)
        self.until = now + HOUR

    def left(self, now=None):
        return max(0, int(self.until - (now or time.time()))) if self.live(now) else 0

    def luck(self, now=None):
        return sum(BOOST[b][1] for b in self.live(now))

    def speed(self, now=None):
        return sum(BOOST[b][2] for b in self.live(now))

    def saved(self):
        return {'chalice_active': list(self.active), 'chalice_until': self.until}


def pct(n):
    return ('%g' % n) + '%'


if __name__ == '__main__':
    b = Boost()
    assert key('(Event) Sand Storm') == 'SAND STORM' == key('sandstorm') and key('NORMAL') == '' and key(None) == ''
    assert b.due('HELL', BOOST, 100) and not b.due('', BOOST, 100) and not b.due('HELL', {'WINDY'}, 100)
    b.offered('HELL', 100)
    assert not b.due('HELL', BOOST, 200) and b.left(200) == HOUR - 100
    b.offered('WINDY', 1000)
    assert b.live(1000) == ['HELL', 'WINDY'] and b.left(1000) == HOUR and b.luck(1000) == 7 and b.speed(1000) == 3.5
    assert b.live(1000 + HOUR) == [] and b.due('HELL', BOOST, 1000 + HOUR)
    assert Boost(**{'active': ['HELL', 'x'], 'until': 5}).active == ['HELL'] and Boost('bad', 'bad').until == 0.0
    print('ok')
