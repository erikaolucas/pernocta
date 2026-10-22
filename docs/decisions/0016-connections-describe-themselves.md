# ADR 0016: Connections describe themselves; protocols constrain them

**Status:** accepted (2026-10-22, project owner). Partly superseded the same day by
[ADR 0017](0017-templates.md): protocols are removed, and templates constrain connections instead (§2,
§3, and the protocol fields of §1). A connection still holds its own kinds and payload type.
**Supersedes:** types.md T-2 (a connection's `carries.<message>`) and T-3 (every protocol
message has a type, and protocol messages are listed in full).
**Amends:**
- [ADR 0013](0013-ports-parents-isolation.md) and
  [ADR 0015](0015-kinds-graphs-invariants.md): the `sync` flag on protocol messages is
  dropped; waiting is a connection kind
- [ADR 0015](0015-kinds-graphs-invariants.md) §7: `role_kinds.<role>` becomes
  `role.<r> = { kinds = [...] }`, in the same style as messages

## Context

Connections hold what crosses them only through a protocol: `carries.<message>` names one
of the protocol's messages and narrows its type. But many connections, maybe most, are not
an implementation of any protocol. They are connections a modeller draws: this component
hands that one a value, or causes it to act. They have kinds and a payload of their own.

Protocols, meanwhile, listed every message in full (`{ name, from, to, kinds, sync, type }`),
which invited enumerating outcomes as messages: a `result`, a `bad_request` and an
`unavailable`, each its own message. With one-way connections, a reply is one connection
whichever outcome it carries; the outcomes are values of its type. Whether pernocta's type
system should model such values (status codes, for documentation export or OpenAPI) is a
question about types, not protocols.

## Decision

### 1. A connection holds its own payload type and kinds

| Field | Meaning |
|---|---|
| `kinds` | As in ADR 0015 §3 |
| `type` | An interval of types: what crosses the connection. Replaces `carries.<message>` |
| `protocol` | Optional. A connection without one is a custom connection, and no protocol constrains it |
| `message` | The protocol message this connection implements, one name. Required with `protocol`, and only allowed with it |

- **A connection's `type` is checked against its ports' types:** it must lie within what
  the producing port can produce, and is graded against what the consuming port accepts
  (partial-knowledge §5). An absent `type` is `[⊥, ⊤]` (types.md T-11).
- **One connection implements one message.** A reply that can succeed or fail is one
  message whose type covers both; it is not one message per outcome.
- **The message name is what maps a protocol onto the graphs:** which connection is the
  request and which the reply. So a connection that names a protocol names its message
  too.

### 2. A protocol constrains the connections that implement it

```toml
[[protocol]]
name = "custom.usgs_fdsn_event@2"
over = "http@1.1"
version_scheme = "semver"
roles = ["client", "server"]
role.server = { kinds = ["c4.software_system"] }
messages = ["query", "results"]
message.query = { from = "client", to = "server", kinds = ["data", "trigger"], type = "custom.usgs_query" }
message.results = { from = "server", to = "client", kinds = ["data"], type = "custom.usgs_events_documented" }
sequence = "query . results"
```

- **`roles` and `messages` are sets of names, and both are required:** they are the
  protocol's structure. The order of messages is in `sequence`.
- **`role.<r>`** constrains the elements playing a role: `kinds`, the element kinds each
  must have, all of them (ADR 0015 §7, which wrote this `role_kinds.<role>`).
- **`message.<m>`** describes one message, each key optional:

  | Key | Meaning |
  |---|---|
  | `from`, `to` | The roles that send and receive it. A connection implementing it runs from a port in the `from` role to one in the `to` role |
  | `kinds` | Connection kinds the implementing connection must have, all of them (ADR 0015 §7) |
  | `type` | A type the implementing connection's payload must be a subtype of. Absent means `any` |

  A message listed without a `message.<m>` table constrains nothing beyond its name. A
  `role.<r>` or `message.<m>` for a name the protocol doesn't list, or a message naming a
  role it doesn't list, is an error.
- **What a type means is the type system's business.** `custom.usgs_events_documented`
  may be a named type pointing into a JSON Schema, an abstract type, or an alias; the
  protocol only requires the payload to fit it.
- **`sync` is dropped.** That a sender waits for a reply is a connection kind on the reply
  (a waiting kind in its `kinds`, ADR 0015).

### 3. What checks follow (slice 1 step 4c)

For a connection that implements message *m* of protocol *P*:
- its kinds include `message.<m>.kinds` (G2, reworked)
- its `type` is a subtype of `message.<m>.type`
- its producing port plays `from` and its consuming port plays `to`
- its protocol agrees with its ports' protocols

For every connection, protocol or not:
- its `type` lies within its producing port's type, and is graded against its consuming
  port's type

## Consequences

- **record-format revision 6:**
  - the `connection` record gains `type` and `message`, and loses `carries.<message>`
  - the `protocol` record's `messages` becomes a set of names, with `message.<m>` inline
    tables; the inline message records and `sync` go
  - `role_kinds.<role>` becomes `role.<r> = { kinds }`
- **types.md** restates T-2 and T-3: a connection holds its payload type; a protocol
  message's types bound the payloads of connections implementing it.
- **G2 is reworked** to read `message.<m>.kinds`, and step 4c adds the type and role checks
  above.
- **The example project, the test packs and the spec snippets are rewritten.** The USGS
  protocol's outcomes (`result`, `bad_request`, `unavailable`) become one `results`
  message; which outcomes occur is left to requirements and code.
- **Modelling values within types** (status codes, enumerated outcomes), for documentation
  export or OpenAPI, stays an open question for the type system.
