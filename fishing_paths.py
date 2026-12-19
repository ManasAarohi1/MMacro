"""Imported AHK walks (FishSol or plain .ahk -> fishing_paths.json) for MMacro's Fisher.

    make_fisher(**kw)    fishing.Fisher, or PathFisher when fishing_paths.json exists in game.APP_DIR
    import_files(paths)  import .ahk files (FishSol detected by its pathingMode), returns a summary
    status()             what fishing_paths.json holds now

Walk shapes (fishing_paths.json is re-read on every walk, never cached):
    continuous  spawn -> shop (sell) -> spot: MMacro's to_spot with the imported routes
    from_spot   reset, fish walk + spot -> shop, sell, then the back walk (or reset + fish walk)
    from_spawn  reset, spawn -> shop, sell, then the back walk (or reset + fish walk)
    fish_only   reset, fish walk, no selling
Keys go through fishing.walk / fishing.respawn (game.down / game.up, halted by Stop).
"""
import json
import time

import fishing
import game
import import_ahk
import import_fishsol


def _file():
    return import_fishsol._paths_json_file()


def _steps(steps):
    """Hand-written `<walk>_steps`: [{"key", "hold", "gap"=0.075}] -> raw events, one key at a time."""
    events, t = [], 0.0
    for s in steps:
        try:
            key, hold = str(s.get("key", "")).strip().lower(), max(0.0, float(s.get("hold", 0)))
            gap = min(10.0, max(0.0, float(s.get("gap", 0.075))))
        except (AttributeError, TypeError, ValueError):
            continue
        if key:
            events += [{"t": t, "type": "key_down", "key": key}, {"t": t + hold, "type": "key_up", "key": key}]
            t += hold + gap
    return events


def _raw(data, base):
    """`<base>_steps` (expanded) wins over the raw `<base>` events. None if absent."""
    steps = data.get(base + "_steps")
    if isinstance(steps, list) and _steps(steps):
        return _steps(steps)
    return data.get(base) if isinstance(data.get(base), list) else None


def _route(events):
    """Raw events -> MMacro route [(t, 'down'|'up', key)]. Mouse moves and keys game.VK can't send drop."""
    out = []
    for e in events or []:
        key = str(e.get("key", "")).lower()
        key = " " if key == "space" else key
        if e.get("type") in ("key_down", "key_up") and key in game.VK:
            out.append((float(e.get("t", 0)), "down" if e["type"] == "key_down" else "up", key))
    out.sort(key=lambda r: r[0])
    # start at the first key, so a leading Sleep doesn't stand still
    return [(t - out[0][0], how, key) for t, how, key in out] if out else None


def walks():
    """fishing_paths.json as routes {"continuous", "fish", "sell", "back", "from_spot"}, or None (no import).

    fish: walk to the spot (shop -> spot when continuous). sell: walk to the shop (from the spot when
    from_spot). back: shop -> spot after selling, or None (reset, then walk fish). A walk the file lacks
    stays None, never the previous import's."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    try:                            # bad event in a hand-edited file: return None, no crash
        fish, sell = _route(_raw(data, "walk_to_fish")), _route(_raw(data, "walk_to_sell_fish"))
        sp = [x for x in data.get("sell_paths") or [] if isinstance(x, dict)]
        back = _route(sp[0].get("walk_to_fish")) if sp else None
    except (AttributeError, TypeError, ValueError):
        return None
    if not fish and not sell:
        return None
    from_spot = bool(data.get("sell_from_spot"))
    # older files: infer from shape (FishSol has no sell_paths)
    continuous = data["continuous_path"] if "continuous_path" in data else ("sell_paths" not in data and not from_spot)
    return {"continuous": bool(continuous and fish and sell), "fish": fish, "sell": sell,
            "back": back, "from_spot": from_spot}


def shape(plan):
    if not plan or not plan["fish"]:
        return None
    if plan["continuous"]:
        return "continuous"
    if plan["sell"]:
        return "from_spot" if plan["from_spot"] else "from_spawn"
    return "fish_only"


def _splice(a, b):
    """Route b straight after route a."""
    end = a[-1][0] if a else 0.0
    return list(a) + [(t + end, how, key) for t, how, key in b]


class PathFisher(fishing.Fisher):
    """MMacro's Fisher walking the imported routes; its own walks when fishing_paths.json has none."""

    _no_cast = False
    _full = False                   # bag reported full: a fish-only import can't sell it
    _walked_at = 0.0                # monotonic time of the last walk to the spot
    _at_spawn = False               # no walk since the last server join: the character is still at spawn
    joined = staticmethod(lambda: 0.0)      # the app sets it: monotonic time of last server join

    def full_bag(self, why=None):
        self._full = True
        return super().full_bag(why)

    def cast(self, halt, zoom=None):
        if self._no_cast:           # shop leg of a reset-and-walk-again route: cast after the fish walk
            return not halt()
        return super().cast(halt, zoom)

    def to_spot(self, halt, selling=True):
        plan, full, self._full = walks(), self._full, False
        self._at_spawn = self.joined() > self._walked_at        # just joined: no reset before the fish walk
        self._walked_at = time.monotonic()
        if plan and not plan["fish"] and plan["sell"]:  # sell path only: its walk back, else MMacro's Flarg -> spot
            plan = dict(plan, fish=plan["back"] or self.spot_route, continuous=True)
        kind = shape(plan)
        if kind is None:
            if plan:
                self.say('WARN imported_path no_fish_walk then=builtin_walks')
            return super().to_spot(halt, selling)
        fish, sell, back = plan["fish"], plan["sell"], plan["back"]
        if kind == "continuous":
            shop, spot, then = sell, fish, None
        elif sell:
            shop = _splice(fish, sell) if kind == "from_spot" else sell
            spot, then = back or [], None if back else fish
        elif self.to_buy:           # nothing to sell on the import: MMacro's walk to Flarg buys
            shop, spot, then = self.shop_route, [], fish
        elif full:                  # full bag, no shop walk imported: MMacro's own walk sells it
            self.say('walk_to_spot path=builtin why=full_bag_fish_only_import')
            ok = super().to_spot(halt, selling)
            self._full = self._full or not ok       # not sold yet: the next walk tries again
            return ok
        else:
            self.say('walk_to_spot path=imported shape=fish_only flarg=none')
            fishing.fclick('fishingMinigameResultCloseButton', 0.2)
            self.since_sell, self.after_sell = 0, False  # ponytail: nothing to sell; sell_every still re-walks every N catches
            return self._walk_cast(halt, fish)
        self.say('walk_to_spot path=imported shape=%s back=%s' % (kind, 'walk' if then is None else 'reset'))
        builtin = self.shop_route, self.spot_route
        self.shop_route, self.spot_route, self._no_cast = shop, spot, then is not None
        try:
            ok = super().to_spot(halt, selling)
        finally:
            (self.shop_route, self.spot_route), self._no_cast = builtin, False
        self._at_spawn = False                  # it walked (and sold): back to spawn before the fish walk
        return ok and (then is None or self._walk_cast(halt, then))

    def _walk_cast(self, halt, route):
        """Reset at spawn (not when just joined: already there), walk `route` to the spot and cast."""
        self.at_spot = self.zoomed = False      # respawn resets the camera
        fresh, self._at_spawn = self._at_spawn, False
        if fresh:
            self.say('walk_to_spot reset=skipped why=just_joined')
        if not (fresh or fishing.respawn(halt)) or not game.align_camera(halt):
            if game.align_fails >= fishing.ALIGN_REJOIN and not halt():
                self.rejoin = 'Collection would not open or shut %d times in a row' % game.align_fails
                self.failsafe('%s: rejoining' % self.rejoin)
            return False
        if not fishing.walk(route, halt, fishing.on_spot):
            return False
        self.at_spot, self.nudged = True, False
        if not self.cast(halt):
            self.at_spot = False
            return False
        return True


def make_fisher(**fisher_kwargs) -> fishing.Fisher:
    """PathFisher when fishing_paths.json exists in game.APP_DIR, else MMacro's plain Fisher."""
    return (PathFisher if _file().exists() else fishing.Fisher)(**fisher_kwargs)


def _import_one(src):
    """FishSol scripts (they set pathingMode) go through import_fishsol, anything else is plain AHK.
    ; PATH routes appended after FishSol's code become its sell_paths."""
    with open(src, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if "pathingMode" not in text:
        return {"kind": "plain AHK", **import_ahk.import_file(src)}
    r = import_fishsol.import_file(src)
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if import_ahk._PATH_MARK.match(ln)), None)
    attached = import_ahk.parse("\n".join(lines[start:]))["sell_paths"] if start is not None else []
    if attached:
        p = _file()
        data = json.loads(p.read_text(encoding="utf-8"))
        # the attached route replaces FishSol's sell walk; continuous would ignore it
        data["sell_paths"], data["sell_from_spot"] = attached, bool(attached[0].get("from_spot"))
        data["walk_to_sell_fish"], data["continuous_path"] = attached[0]["walk_to_sell"], False
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"kind": "FishSol", "paths": [x["name"] for x in attached], **r}


def import_files(paths) -> dict:
    """Import each .ahk in turn (a later file replaces an earlier one's walks).
    {"ok", "msg", "results": [{file, ok, kind, fish_steps, sell_steps, paths, notes | error}], "status"}"""
    if isinstance(paths, (str, bytes)) or hasattr(paths, "__fspath__"):
        paths = [paths]
    results = []
    for src in paths or []:
        try:
            r = _import_one(src)
            results.append({"file": str(src), "ok": True, "kind": r["kind"], "fish_steps": r["fish_steps"],
                            "sell_steps": r["sell_steps"], "paths": r.get("paths", []), "notes": r.get("notes", [])})
        except Exception as e:
            results.append({"file": str(src), "ok": False, "error": str(e)})
    msg = "; ".join("%s: %s" % (r["file"].replace("\\", "/").rsplit("/", 1)[-1],
                                "%s, fish %d steps, sell %d steps" % (r["kind"], r["fish_steps"], r["sell_steps"])
                                if r["ok"] else "failed: " + r["error"]) for r in results)
    return {"ok": bool(results) and all(r["ok"] for r in results), "msg": msg or "No file selected.",
            "results": results, "status": status()}


FISH_KEYS = ("walk_to_fish", "walk_to_fish_steps")
SELL_KEYS = ("walk_to_sell_fish", "walk_to_sell_fish_steps", "sell_paths", "sell_from_spot", "continuous_path")
PARTS = {"fish": (FISH_KEYS, "fish_from"), "sell": (SELL_KEYS, "sell_from")}


def _load():
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(data):
    """Write the walks, or remove the file once neither is left (MMacro's own walks again)."""
    p = _file()
    if any(data.get(k) for k in FISH_KEYS + SELL_KEYS[:3]):
        data["continuous_path"] = False         # fish and sell are separate walks, never joined into one continuous walk
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    elif p.exists():
        p.unlink()


def import_part(src, part) -> dict:
    """One walk from its own .ahk, the other one kept (a fish walk and a sell walk, each its own file):
    'fish' = spawn -> fishing spot; 'sell' = spawn -> the shop, sold at its end or at a ; SELL line, the moves
    after ; SELL walk back to the spot. A FishSol script is a sell path (spawn -> shop -> spot)."""
    keys, tag = PARTS[part]
    name = str(src).replace("\\", "/").rsplit("/", 1)[-1]
    text = open(src, encoding="utf-8", errors="replace").read()
    fishsol = "pathingMode" in text
    if fishsol and part == "fish":
        raise ValueError("A FishSol script walks spawn -> shop -> spot: import it as the sell path")
    marks = (import_ahk._PATH_MARK, import_ahk._SHOP_MARK, import_ahk._FISH_MARK)
    if part == "sell" and not fishsol and not any(m.match(ln) for ln in text.splitlines() for m in marks):
        text = "; PATH Shop\n" + text           # a bare walk is the walk to the shop
    old = _load()
    tmp = _file().with_name("import_%s.ahk" % part)
    tmp.write_text(text, encoding="utf-8")
    try:
        r = _import_one(tmp)                    # writes the whole file: read it, then put the old one back
        new = _load()
    finally:
        tmp.unlink(missing_ok=True)
        if old:
            _file().write_text(json.dumps(old, indent=2), encoding="utf-8")
        else:
            _file().unlink(missing_ok=True)
    if fishsol:                                 # its fish walk is the shop -> spot leg of the sell path
        new["sell_paths"] = [{"name": "FishSol", "walk_to_sell": new.get("walk_to_sell_fish"),
                              "walk_to_fish": new.get("walk_to_fish")}]
        new["sell_from_spot"] = False
    if not new.get(keys[0]):
        raise ValueError("No %s walk in %s (no Send {key Down} / Sleep lines)" % (part, name))
    data = {k: v for k, v in old.items() if k not in keys}
    data.update({k: new[k] for k in keys if k in new}, **{tag: name})
    data.pop("_comment", None)
    _save(data)
    n = sum(1 for e in new[keys[0]] if e.get("type") == "key_down")
    return {"ok": True, "msg": "%s path: %s, %d key press%s" % (part.title(), name, n, "" if n == 1 else "es"),
            "notes": r.get("notes", []), "status": status()}


def clear_part(part) -> dict:
    keys, tag = PARTS[part]
    data = {k: v for k, v in _load().items() if k not in keys and k != tag}
    _save(data)
    return {"ok": True, "status": status()}


def status() -> dict:
    """{"loaded", "path", "shape", "fish_steps", "fish_dur", "sell_steps", "sell_dur", "paths", "comment"} or
    {"loaded": False, "path"[, "error"]}."""
    p = _file()
    try:
        if not p.exists():
            return {"loaded": False, "path": str(p)}
        d = json.loads(p.read_text(encoding="utf-8"))
        downs = lambda k: sum(1 for ev in _raw(d, k) or [] if ev.get("type") == "key_down")
        dur = lambda k: round(max([ev.get("t", 0) for ev in _raw(d, k) or []], default=0), 1)
        return {"loaded": True, "path": str(p), "shape": shape(walks()),
                "fish_steps": downs("walk_to_fish"), "fish_dur": dur("walk_to_fish"),
                "sell_steps": downs("walk_to_sell_fish"), "sell_dur": dur("walk_to_sell_fish"),
                "paths": [x.get("name") for x in d.get("sell_paths") or [] if isinstance(x, dict)],
                "fish_from": d.get("fish_from") or ("imported" if _raw(d, "walk_to_fish") else ""),
                "sell_from": d.get("sell_from") or ("imported" if _raw(d, "walk_to_sell_fish") else ""),
                "comment": d.get("_comment", "")}
    except Exception as e:
        return {"loaded": False, "path": str(p), "error": str(e)}
