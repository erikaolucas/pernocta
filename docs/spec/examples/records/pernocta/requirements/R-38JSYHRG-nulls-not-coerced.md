---
format: 0.18.0
id: R-38JSYHRG
title: Missing values are stored as NULL, never coerced
kind: constraint
---

Fields the service reports as null (`felt`, `cdi`, `mmi`, `alert`, and possibly `mag`)
are stored as SQL NULL. They are never replaced by 0, an empty string or a default.

<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->
- [E-5F97P994](../model/elements.toml) decoder (c4.component)
<!-- pernocta:end implemented-by -->
