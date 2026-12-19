"""Import the walks of a FishSol .ahk macro into fishing_paths.json.

FishSol walks with runs of key lines and sleeps, for example:
    Send, {a Down}      ; or {%keyA% Down}, {Space Down}  (case-insensitive, comma optional)
    Sleep, 300          ; or  sleep 300
    Send, {a Up}
Keys can be held together (diagonals, jump-strafes). Each run becomes timed key_down / key_up events on a
virtual clock, keeping the overlaps. fishing_paths replays them through fishing.walk. Mouse lines are
skipped on purpose: the app clicks its own calibrated points.

The file's own `pathingMode` and Auto-Sell Pathing block are read, falling back to the RunSnowmanPathing walk.

CLI:  python import_fishsol.py path\\to\\FishSol.ahk
"""
import json
import re
from pathlib import Path

_DOWN = re.compile(r"Send\s*,?\s*\{\s*%?(\w+)%?\s+down\s*\}", re.IGNORECASE)
_UP = re.compile(r"Send\s*,?\s*\{\s*%?(\w+)%?\s+up\s*\}", re.IGNORECASE)
_SLEEP = re.compile(r"^\s*Sleep\s*,?\s*(\d+)", re.IGNORECASE)
_MODE_IF = re.compile(r'if\s*\(\s*pathingMode\s*=\s*"([^"]+)"', re.IGNORECASE)


def _norm_key(raw: str) -> str:
    """%keyA% -> a, keySpace/space -> space, Space -> space. FishSol key<X> vars default to WASD."""
    k = raw.strip().lower()
    if k.startswith("key") and len(k) > 3:
        k = k[3:]
    if k in ("spc", "spacebar"):
        k = "space"
    return k


def _pathing_mode(text: str) -> str:
    """The file's active pathing mode: 'nonvip' | 'abyssal' | 'vip' (default vip)."""
    m = re.search(r'pathingMode\s*:=\s*"([^"]+)"', text)
    mode = (m.group(1) if m else "Vip Pathing").lower()
    if "non" in mode and "vip" in mode:
        return "nonvip"
    if "abyssal" in mode:
        return "abyssal"
    return "vip"


def _func_body(text: str, name: str) -> list[str]:
    """Lines inside `name() { ... }`, matched by brace counting. [] if not found."""
    m = re.search(re.escape(name) + r"\s*\(\)\s*\{", text)
    if not m:
        return []
    i, depth, start = m.end(), 1, m.end()
    while i < len(text) and depth > 0:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    return text[start:i - 1].splitlines()


def _branch_mode(name: str) -> str:
    name = name.lower()
    if "non" in name and "vip" in name:
        return "nonvip"
    if "abyssal" in name:
        return "abyssal"
    return "vip"


_STOP_SELL = re.compile(r"while\s*\(\s*loopCount", re.IGNORECASE)  # start of the shop-click loop


def _paths_json_file() -> Path:
    """fishing_paths.json in the settings folder, created if missing. fishing_paths.walks() reads it."""
    import game
    Path(game.APP_DIR).mkdir(parents=True, exist_ok=True)
    return Path(game.APP_DIR) / "fishing_paths.json"


def _events(lines: list[str], stop_re: re.Pattern | None = None) -> list[dict]:
    """Parse key down/up and Sleep lines into timed events, keeping simultaneous holds.

    The clock starts at the first key press, so leading camera-setup sleeps are ignored. Mouse and
    other lines are skipped. Stops at the first line matching `stop_re`, if given (cuts the walk before the shop-click loop)."""
    events: list[dict] = []
    t = 0.0
    started = False
    held: set[str] = set()
    for line in lines:
        s = line.strip()
        if stop_re is not None and started and stop_re.search(s):
            break
        md = _DOWN.search(s)
        if md:
            key = _norm_key(md.group(1))
            events.append({"t": round(t, 3), "type": "key_down", "key": key})
            held.add(key)
            started = True
            continue
        mu = _UP.search(s)
        if mu:
            if started:
                key = _norm_key(mu.group(1))
                events.append({"t": round(t, 3), "type": "key_up", "key": key})
                held.discard(key)
            continue
        m = _SLEEP.match(s)
        if m and started:
            t += int(m.group(1)) / 1000.0
    for key in sorted(held):
        events.append({"t": round(t, 3), "type": "key_up", "key": key})
    return events


_NEXT_BRANCH = re.compile(r"else\s+if\s*\(\s*pathingMode", re.IGNORECASE)


# Each resolution has its own Auto-Sell block, and the timings differ, so use the one for the screen.
_RES_LABEL = {"1080p": "DoMouseMove", "1440p": "DoMouseMove2", "1366x768": "DoMouseMove3"}
_DEFAULT_RES = "1440p"


def detect_res() -> str:
    """The FishSol resolution string for the primary monitor. Falls back to the default if detection fails."""
    try:
        import ctypes
        u = ctypes.windll.user32
        u.SetProcessDPIAware()
        w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    except Exception:
        return _DEFAULT_RES
    if (w, h) == (1366, 768):
        return "1366x768"
    if h >= 1440:
        return "1440p"
    if h >= 1080 or (w, h) == (1920, 1080):
        return "1080p"
    return _DEFAULT_RES


def _res_label_start(text: str, res: str) -> int:
    """Line index of the resolution's DoMouseMove label. 0 (search from the top) if not found."""
    label = _RES_LABEL.get(res, _RES_LABEL[_DEFAULT_RES])
    for i, ln in enumerate(text.splitlines()):
        if ln.strip() == label + ":":
            return i
    return 0


def _autosell_branch(text: str, mode: str, start: int = 0):
    """(lines, index of the branch's first line) for mode, searching from `start`. None if not found."""
    lines = text.splitlines()
    marker = next((i for i in range(start, len(lines)) if "Auto-Sell Pathing" in lines[i]), None)
    if marker is None:
        return None
    for i in range(marker, min(marker + 300, len(lines))):
        m = _MODE_IF.search(lines[i])
        if m and _branch_mode(m.group(1)) == mode:
            return lines, i + 1
    return None


def _autosell_walk(text: str, mode: str, start: int = 0) -> list[dict]:
    """Walk to the shop: the branch's keys up to the sell loop. This is the bot's walk_to_sell."""
    b = _autosell_branch(text, mode, start)
    if not b:
        return []
    lines, branch = b
    return _events(lines[branch:branch + 140], stop_re=_STOP_SELL)


def _autosell_return(text: str, mode: str, start: int = 0) -> list[dict]:
    """Walk back from the shop to the fishing spot: the branch's keys after the sell loop.
    FishSol fishes in place, so this is the bot's walk_to_fish."""
    b = _autosell_branch(text, mode, start)
    if not b:
        return []
    lines, branch = b
    wi = next((i for i in range(branch, min(branch + 140, len(lines))) if _STOP_SELL.search(lines[i])), None)
    if wi is None:
        return []
    # The brace may sit on the next line. Counting from the `while` line alone replays the shop-click keys.
    ob = next((i for i in range(wi, min(wi + 4, len(lines))) if "{" in lines[i]), None)
    if ob is None:
        return _events(lines[wi + 1:wi + 41], stop_re=_NEXT_BRANCH)   # braceless single-line body
    depth = lines[ob].count("{") - lines[ob].count("}")
    j = ob + 1
    while j < len(lines) and depth > 0:
        depth += lines[j].count("{") - lines[j].count("}")
        j += 1
    return _events(lines[j:j + 40], stop_re=_NEXT_BRANCH)


def extract_walk_to_fish(text: str, mode: str, start: int = 0) -> list[dict]:
    """The return walk after the sell loop. Falls back to RunSnowmanPathing if there is no Auto-Sell block."""
    walk = _autosell_return(text, mode, start)
    if walk:
        return walk
    fn = {"nonvip": "RunSnowmanPathingNonVip",
          "abyssal": "RunSnowmanPathingAbyssal",
          "vip": "RunSnowmanPathingVip"}[mode]
    return _events(_func_body(text, fn) or _func_body(text, "RunSnowmanPathingVip"))


def extract_walk_to_sell(text: str, mode: str, start: int = 0) -> list[dict]:
    return _autosell_walk(text, mode, start)


def import_file(ahk_path: str, out_path: str | None = None, res: str | None = None) -> dict:
    """Import the Auto-Sell walks into both walks:
      walk_to_sell_fish = walk to the shop, before the sell loop.
      walk_to_fish      = walk back to the fishing spot, after the sell loop.
    Only key lines are read. Mouse and camera clicks are skipped, since selling uses the app's own clicks.
    `res` picks the resolution's block (default: the monitor's)."""
    res = res or detect_res()
    text = Path(ahk_path).read_text(encoding="utf-8", errors="ignore")
    mode = _pathing_mode(text)
    start = _res_label_start(text, res)
    sell = extract_walk_to_sell(text, mode, start)
    fish = extract_walk_to_fish(text, mode, start)
    if not sell:
        raise ValueError("No Auto-Sell Pathing walk found. Is this a FishSol 1.9.5 .ahk?")
    sell_presses = sum(1 for e in sell if e["type"] == "key_down")
    fish_presses = sum(1 for e in fish if e["type"] == "key_down")

    out = Path(out_path) if out_path else _paths_json_file()
    data = {
        "_comment": (f"Imported from {Path(ahk_path).name} (mode={mode}, res={res}). walk_to_fish = "
                     "FishSol's post-sell RETURN walk (shop->fishing spot); walk_to_sell_fish = walk "
                     "to the shop. Raw timed key events; mouse/camera not replayed. Used from the next "
                     "walk to the spot."),
        "walk_to_fish": fish,
        "walk_to_sell_fish": sell,
        # One route split at the sell loop. Joins that don't sell still walk both legs; see fishing_paths.walks().
        "continuous_path": True,
    }
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")

    notes = [f"Pathing mode: {mode} (res {res}).",
             f"walk_to_sell: {sell_presses} key presses (spawn->shop).",
             (f"walk_to_fish: {fish_presses} key presses (post-sell return walk)." if fish_presses
              else "walk_to_fish: none found - bot uses its built-in fishing walk.")]
    return {"fish_steps": fish_presses, "sell_steps": sell_presses,
            "out": str(out), "notes": notes}


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python import_fishsol.py <FishSol.ahk> [res: 1080p|1440p|1366x768]"); sys.exit(1)
    r = import_file(sys.argv[1], res=sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"Wrote {r['out']}: fish={r['fish_steps']} presses, sell={r['sell_steps']} presses")
    for n in r["notes"]:
        print(" -", n)
