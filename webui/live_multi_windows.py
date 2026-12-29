"""Accounts page data for multi_windows, read every second on the Tk thread."""
import multi_tools
import multi_windows as mw


def live(app):
    return {
        'win_multi': mw.MI['say'] or ('several Roblox can open' if mw.multi_accounts._mutex else ''),
        'win_rs_locked': multi_tools.locked(),
        'win_rs_profiles': mw.profiles(),
    }
