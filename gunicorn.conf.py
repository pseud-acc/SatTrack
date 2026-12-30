"""gunicorn settings, read from the working directory (gunicorn loads ./gunicorn.conf.py by default, so the Procfile's
command picks it up). The command line stays in the Procfile; this file only hands each worker to the app.

post_worker_init: the app keeps a reference to its gunicorn worker so that, before restarting itself onto newly
published data, it can stop taking new connections first (app/core/data_reload.py, D-069).

access_log_format: one line per request without the visitor's address, browser, referring page or query string (D-137).
Heroku turns the access log on (its Python buildpack) in gunicorn's own format, which has all four.
"""

access_log_format = '"%(m)s %(U)s" %(s)s %(B)s bytes %(M)s ms'


visit_tally = None   # set in gunicorn's own process; each worker it forks inherits the same memory


def on_starting(server):
    """The day's visitor tally outlives a worker (app/core/visit_count.py, D-139): made here, before any worker starts."""
    from app.core.visit_count import shared_tally
    global visit_tally
    visit_tally = shared_tally()


def post_worker_init(worker):
    from app.core import data_reload
    data_reload.set_gunicorn_worker(worker)
    count = getattr(getattr(worker, "wsgi", None), "extensions", {}).get("visit_count")
    if count is not None and visit_tally is not None:
        count.share(visit_tally)
