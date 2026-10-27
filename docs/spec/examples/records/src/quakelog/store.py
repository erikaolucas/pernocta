"""The SQLite event store (stand-in)."""


class EventStore:
    def upsert(self, events):
        return len(events)
