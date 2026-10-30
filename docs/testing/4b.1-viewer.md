# Test session: the viewer (phase 3, 4b.1)

For the project owner, about 45 minutes. What 4b.1 can't judge by itself is how the views
read and feel ([ADR 0024](../decisions/0024-web-app.md) §10): legibility, the look of
regions, routes and badges, and speed on low-end hardware. Write notes under each task, or
at the end; anything that surprised you counts.

## Setting up

```sh
uv sync
cd web && npm ci && npm run build && cd ..
uv run pernocta -C <a project> serve --open
```

Use a project you know: the spec example, quakelog once it is modelled, or your own. The
spec example needs a copy (entering a view writes it) and its test packs:

```sh
cp -r docs/spec/examples/records /tmp/example
PERNOCTA_PACKS_DIR=$PWD/tests/packs/quakelog uv run pernocta -C /tmp/example serve --open
```

For the large view in task 6:

```sh
uv run python tools/e2e_project.py /tmp/big synthetic   # about 15 seconds
PERNOCTA_PACKS_DIR=/tmp/big/packs uv run pernocta -C /tmp/big serve --port 8082 --open
```

Press `?` in the app for its keys.

## Tasks

1. **The root view.** Open the app. Is it clear what you are looking at? Do the labels
   read well at 100%? (They are 13 px IBM Plex Sans, on an 8 px grid.)
2. **Into an element and back.** Enter an element by double-clicking it, then by selecting
   it and pressing Enter. Go back with Backspace, the browser's back button, the
   breadcrumbs, `u` and Home. Did you ever lose your place?
3. **Centered and focused.** Switch with `f` or the switch in the header. Does the frame
   help or get in the way? Which would you want by default?
4. **What the marks say.** Hover the badges at the bottom of boxes (findings, status,
   templates, requirements, `↗` for parents elsewhere, `⧉` for a box drawn in one of its
   parents only), the end nodes of dotted connections, and a `×n` bundle count. Are they
   legible? Do the one- and two-character marks say enough before hovering?
5. **Live.** With the app open, change the model from a terminal (`pernocta element add`,
   or edit a file) and watch the view. Did anything move that you didn't expect?
6. **Speed.** On the slowest machine you have, open the large view and pan and zoom
   (drag, hold the arrows, scroll, hold `+` and `−`, `0`). Does it keep up?
7. **Panning and zooming.** Is everything continuous? Can you lose the drawing?

## Questions I have for you

- **End nodes** of connections to what a view doesn't draw sit beyond everything drawn,
  level with the port, as ADR 0022 places them, so a route sometimes runs a long way to
  reach one. Should an end node sit close to its port instead, a short stub away?
- **Double-clicking an end node** enters the element outside the view it stands for. Is
  that what an end node should do (decided in slice 4, ADR 0021 §4)?
- **A fallback** (a box drawn in only one of the parents it shares) shows a `⧉` badge; the
  link inside the other parent that ADR 0021 describes isn't drawn yet. Is the badge
  enough for now?
- **A collapsed box** (one with insides the view doesn't draw) is drawn with a second
  border behind it, like a stack. Does that read as "there's more inside"?
- **Routes can still run along a box's border** in some layouts, hiding it (ADR 0022,
  "Revised in slice 4"). Did you see any? Where?

## Notes

<!-- Your notes here: what worked, what didn't, what you expected instead. -->
