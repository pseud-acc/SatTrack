"""Clears the cookies SatTrack's earlier Google Analytics tag left in visitors' browsers (D-137).

The tag set _ga and _ga_<property> on .sattrackapp.com, each lasting about 400 days. The site sets no cookie of its own
and no script reads these any more, so the next page a browser with one opens tells it to drop them. The only
Set-Cookie header the site ever sends is this one, already expired, and only to a browser that sent such a cookie.
"""
import re

from flask import request

OLD = re.compile(r"_ga(?:_[A-Za-z0-9]+)?")
SITE_DOMAIN = "sattrackapp.com"
MOST = 10   # cookies cleared in one answer: a made-up Cookie header can't make a long one


def register_old_cookie_removal(server):
    @server.after_request
    def clear_old_cookies(response):
        if "_ga" not in request.headers.get("Cookie", "") or not (response.mimetype == "text/html" or response.status_code == 304):
            return response
        host = request.host.split(":")[0].lower()
        ours = host == SITE_DOMAIN or host.endswith("." + SITE_DOMAIN)
        for name in [n for n in request.cookies if OLD.fullmatch(n)][:MOST]:
            response.delete_cookie(name, path="/", domain=SITE_DOMAIN if ours else None)   # the tag's own scope
        return response
