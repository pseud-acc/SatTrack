"""The orbit changes of the last 7 days, for the In orbit page's Orbit changes tile (app/core/in_orbit_entry.py; D-112, D-153):
the likely manoeuvres (D-092, D-102) counted as the front page's Now card counts them. The rest of the retired Events
page's cards (D-147) are gone. Drawn only while the Orbit changes pages are (SATTRACK_ORBIT_CHANGES, D-107) and the file is
held; nothing is typed in.
"""
from datetime import timedelta


def orbit_changes_this_week(data):
    """How many likely manoeuvres fall in the 7 days before the recent-manoeuvres file was made (as the Orbit changes
    page's "Last 7 days" counts them); None when its page isn't drawn or the file isn't held."""
    s = data.get("orbit_change_summary")
    if "orbit-changes" not in data.get("explore_html", {}) or not s:
        return None
    since = s["generated_at"] - timedelta(days=7)
    return sum(1 for t, _ in s["events"] if since <= t <= s["generated_at"])
