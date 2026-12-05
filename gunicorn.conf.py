"""gunicorn settings, read from the working directory (gunicorn loads ./gunicorn.conf.py by default, so the Procfile's
command picks it up). The command line stays in the Procfile; this file only hands each worker to the app.

post_worker_init: the app keeps a reference to its gunicorn worker so that, before restarting itself onto newly
published data, it can stop taking new connections first (app/core/data_reload.py, D-069).
"""


def post_worker_init(worker):
    from app.core import data_reload
    data_reload.set_gunicorn_worker(worker)
