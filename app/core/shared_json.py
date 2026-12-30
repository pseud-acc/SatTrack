"""Parse a dataset with each repeated text value held once.

The catalogue repeats a few thousand names (owners, sites, rockets) across 33,000 records. json.loads makes a new
string for every one; here each value is looked up as its record is read, so the copies are freed at once.
"""
import gzip
import json


def load(body, seen=None):
    """json.loads(gzip.decompress(body)), equal strings shared. `seen`: pass one dict to share across datasets."""
    seen = {} if seen is None else seen
    share = seen.setdefault

    def hook(record):
        for key, value in record.items():
            if type(value) is str:
                record[key] = share(value, value)
        return record

    text = gzip.decompress(body).decode("utf-8")
    return json.loads(text, object_hook=hook)
