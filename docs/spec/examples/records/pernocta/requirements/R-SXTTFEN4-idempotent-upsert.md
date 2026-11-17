---
format: 0.17.0
id: R-SXTTFEN4
title: Fetching is idempotent; newer upstream versions replace stored ones
kind: functional
---

Running the same fetch twice leaves the database unchanged. When the service reports an
event with a newer `updated` time than the stored copy, the stored copy is replaced.

## Acceptance criteria

- A second identical run reports zero inserted and zero updated events.
- An event with a newer `updated` value replaces the stored row; an older one is ignored.

<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-D70BVZM8](../model/elements.toml) event_store (custom.repository)
<!-- pernocta:end implemented-by -->
