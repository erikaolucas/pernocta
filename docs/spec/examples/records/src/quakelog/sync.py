"""Fetch a window of events and store them (stand-in)."""


def run_fetch(client, store, window, filters):
    return store.upsert(client.query(window, filters))
