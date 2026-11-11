# ADR 0007: The browser is the first-class frontend

**Status:** accepted (2026-10-27, project owner). The GUI is planned in
[phase 3](../phases/phase-3-gui.md), which also settles the items "to evaluate" below.
**Paused** by [ADR 0027](0027-exported-diagrams-gui-paused.md) (2026-11-10): diagrams are exported to LikeC4 and Mermaid, and the GUI's code is deleted. This ADR remains the intended direction when a GUI resumes; layout will then be adopted, not built.
**Amends:** [FOUNDING.md §4](../FOUNDING.md#4-non-goals) ("Not an editor.
The GUI ships as a VS Code extension, not as a fork or a new IDE"), and the VS Code
extension mention in [CLAUDE.md](../../CLAUDE.md).

## Context

FOUNDING plans the GUI as a VS Code extension. Two concerns emerged in review:

1. **Overlap with the host.** VS Code already ships git integration and an agent
   (Copilot). pernocta doesn't own version control or agents, but it does interface with
   them. Inside VS Code, it would either pay extra effort to integrate with the host's
   versions, or show duplicates: two git views, two agent surfaces.
2. **Lock-in.** A VS Code-only GUI ties the visual layer to one host, its webview limits
   and its lifecycle. Owning an IDE outright is costly, but some future frontend could
   reasonably be a full editor or IDE.

## Options considered

| Option | For | Against |
|---|---|---|
| VS Code extension first (status quo) | Fast start; users already have it | Host overlap; lock-in; webview constraints |
| Eclipse Theia product | Own the shell, choose which built-in features ship, runs VS Code extensions | Smaller ecosystem; large framework to learn up front |
| Fork Code-OSS | Most familiar UX | Permanent rebase cost; no Microsoft marketplace |
| JetBrains plugin with an embedded browser | Strong code model | Same host overlap (bundled AI, VCS); JVM |
| Zed | Fast, open source, external-agent support | Extensions can't draw custom panels (to verify); fork means Rust + GPUI |
| **Local web app served by the core** | Works in any browser; the same bundle can be embedded in VS Code webviews, JetBrains' embedded browser, Theia, Tauri or Electron; keeps the shell decision reversible | Needs care to stay host-agnostic (rules below) |

## Decision

1. **The first-class frontend is a local web app served by the pernocta core**, the way
   `likec4 start` serves LikeC4. It is the MVP GUI.
2. **Host integrations embed the same app and add host-native features instead of
   duplicating the host.** In VS Code, for example:
   - drift findings go to the Problems panel (SARIF or LSP diagnostics)
   - agents use pernocta through MCP
   - "open in editor" uses the host's editor
   - the host's own git UI is used, not a second one
3. **A frontend that is a full editor or IDE is not excluded** in future. It is not part of
   the MVP.

### Architecture rules that keep non-web frontends possible

| Rule | Why |
|---|---|
| **Thin clients.** The core holds all state, queries, edit operations and validation; frontends hold only view state | Any new frontend reimplements rendering only (P6) |
| **Layout is computed in the core**, deterministically, and sent as positioned scene data | A native, terminal or IDE renderer just draws boxes and edges. Manual positions are committed view records (ADR 0002); automatic layout is derived. |
| **One UI protocol**, for example JSON-RPC over WebSocket or stdio, alongside MCP | The same protocol serves the browser app, a desktop shell and IDE plugins |
| **Stable URIs for everything** (`pernocta://element/E-XXXX`, `…/requirement/R-XXXX`, `…/view/<name>`) | Deep links between frontends, editors, Markdown and agents. They are already MCP resource names. |
| **Editor features through LSP**: hover, go to element or requirement from a code symbol, diagnostics | Works unchanged in VS Code, JetBrains, Zed, Neovim and Theia |
| **The view model is plain TypeScript, separate from the UI framework**, with no browser-only APIs below the rendering layer | Lets the same logic run in Node, webviews, Tauri or Electron |

To evaluate during GUI planning (now [phase 3](../phases/phase-3-gui.md)):

- **Eclipse GLSP** (the Graphical Language Server Platform): the "LSP for diagrams", with a
  diagram server and ready-made clients for Theia, VS Code, Eclipse and standalone web.
- **xyflow** (React Flow) or sprotty, as the renderer.
- **The layout engine** (open since LikeC4 was dropped, ADR 0002). Graphviz (`dot`) is
  mature, deterministic and callable from the Python core. ELK (elkjs) produces better
  layered architecture diagrams, but runs in JavaScript or Java, which would put it in the
  frontend or a sidecar.

## Consequences

- FOUNDING §4 changes to: "Not an editor *in the MVP*. The first-class GUI is a local web
  app; host integrations (VS Code first) embed it and use host-native features rather
  than duplicating them." The GUI is planned as phase 3, around the web app; the VS Code
  integration is its first host, later.
- The core needs a UI protocol and a layout service in Phase 2 or 3.
- Each host integration becomes an integration under P5 (detect → propose → apply →
  verify → remove), not a separate product.
