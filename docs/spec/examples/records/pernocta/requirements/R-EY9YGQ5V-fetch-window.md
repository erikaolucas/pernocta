---
format: 0.18.0
id: R-EY9YGQ5V
title: Fetch all events in a time window into the local database
kind: functional
references:
  - https://earthquake.usgs.gov/fdsnws/event/1/
---

`quakelog fetch --start S --end E` stores every event the service reports for the window
[S, E), whatever its type or magnitude, unless a filter narrows it.

## Acceptance criteria

- After a successful run, the database contains every event the service returned for the
  window.
- An empty window is a successful run that stores nothing.

<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-4V92381F](../model/elements.toml) sync (c4.component)
- [E-Z8H0AMQJ](../model/elements.toml) fetcher (c4.component)
<!-- pernocta:end implemented-by -->
