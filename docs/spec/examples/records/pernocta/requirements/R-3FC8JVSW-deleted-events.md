---
format: 0.18.0
id: R-3FC8JVSW
title: What happens to events deleted upstream
kind: functional
---

With `includedeleted=true` the service reports deleted events with `status: deleted`.
How the local database reflects that is **not decided yet**.

## Options

- Mark the stored event as deleted and keep it.
- Remove the stored event.
- Ignore deleted events entirely.

<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-D70BVZM8](../model/elements.toml) event_store (custom.repository), section [Options](#options)
<!-- pernocta:end implemented-by -->
