<script lang="ts">
  import { onMount } from "svelte";
  import { Api, type Mode } from "./core/api";
  import { eventsPath, Scenes } from "./core/events";
  import { Icons } from "./core/icons";
  import { crumbs, formatPlace, parentRef, parsePlace, type Place } from "./core/navigation";
  import type { Scene } from "./core/types";
  import { listen, transport, type Connection } from "./browser/http";
  import Canvas from "./render/Canvas.svelte";
  import Help from "./panels/Help.svelte";

  const api = new Api(transport);
  const iconLoader = new Icons(api);

  let place = $state<Place>(parsePlace(window.location.hash));
  let scene = $state.raw<Scene | undefined>();
  let problem = $state<string | undefined>();
  let unloadable = $state<string[]>([]);
  let connection = $state<Connection>("connecting");
  let revision = $state(0);
  let icons = $state<Record<string, string>>({});
  let help = $state(false);
  let canvas = $state<ReturnType<typeof Canvas>>();

  function go(next: Place, replace = false): void {
    const hash = formatPlace(next);
    if (replace) window.history.replaceState(null, "", hash);
    else window.history.pushState(null, "", hash);
    place = parsePlace(hash);
  }

  async function enter(ref?: string): Promise<void> {
    const entered = await api.enter(ref);
    if (!entered.ok) {
      problem = entered.error.message;
      return;
    }
    if (entered.value.view.id !== place.view) go({ view: entered.value.view.id });
  }

  function select(element: string | undefined): void {
    const next: Place = { ...place };
    if (element === undefined) delete next.select;
    else next.select = element;
    go(next, true);
  }

  function toggleMode(): void {
    if (scene === undefined || scene.of === null) return;
    const mode: Mode = scene.mode === "centered" ? "focused" : "centered";
    go({ ...place, mode });
  }

  function up(): void {
    if (scene === undefined) return;
    const parent = parentRef(scene);
    if (parent !== null) void enter(parent);
  }

  onMount(() => {
    const changed = () => (place = parsePlace(window.location.hash));
    window.addEventListener("popstate", changed);
    window.addEventListener("hashchange", changed);
    return () => {
      window.removeEventListener("popstate", changed);
      window.removeEventListener("hashchange", changed);
    };
  });

  // No view named: the root view, without a history entry of its own.
  $effect(() => {
    if (place.view !== undefined) return;
    void api.enter().then((entered) => {
      if (entered.ok) go({ ...place, view: entered.value.view.id }, true);
      else problem = entered.error.message;
    });
  });

  // One stream for the view shown; a new one when the view or its mode changes.
  $effect(() => {
    const view = place.view;
    const mode = place.mode;
    if (view === undefined) return;
    const scenes = new Scenes();
    let close: (() => void) | undefined;
    let stopped = false;
    problem = undefined;
    void api.call("resolve", { ref: view }).then((resolved) => {
      if (stopped) return;
      if (!resolved.ok) {
        problem = resolved.error.message;
        return;
      }
      close = listen(
        eventsPath([view], mode),
        (event) => {
          const changed = scenes.receive(event);
          revision = scenes.revision;
          unloadable = scenes.problems;
          if (changed === view) {
            scene = scenes.scenes.get(view);
            if (scene === undefined) problem = "this view was removed";
          }
        },
        (status) => (connection = status),
      );
    });
    return () => {
      stopped = true;
      close?.();
    };
  });

  // Icons are read once each, as scenes name them.
  $effect(() => {
    for (const box of scene?.boxes ?? []) {
      const uri = box.icon;
      if (uri === null || uri in icons) continue;
      void iconLoader.load(uri).then((url) => {
        if (url !== null) icons = { ...icons, [uri]: url };
      });
    }
  });

  // Keys that move the view (arrows, + and −) belong to the canvas, which moves it
  // continuously while they are held.
  function key(event: KeyboardEvent): void {
    if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
    if (event.ctrlKey || event.metaKey) return;
    const actions: Record<string, () => void> = {
      Enter: () => place.select !== undefined && void enter(place.select),
      e: () => place.select !== undefined && void enter(place.select),
      Backspace: () => window.history.back(),
      u: up,
      Home: () => void enter(),
      r: () => void enter(),
      f: toggleMode,
      "0": () => canvas?.fitScene(),
      // Escape steps back one thing: the help, then the selection, then up a view.
      Escape: () => {
        if (help) help = false;
        else if (place.select !== undefined) select(undefined);
        else up();
      },
      "?": () => (help = !help),
    };
    if (event.altKey && event.key === "ArrowLeft") {
      event.preventDefault();
      window.history.back();
      return;
    }
    const action = event.altKey ? undefined : actions[event.key];
    if (action !== undefined) {
      event.preventDefault();
      action();
    }
  }
</script>

<svelte:window onkeydown={key} />

<div class="app">
  <header>
    <nav aria-label="Path">
      {#if scene !== undefined}
        {#each crumbs(scene) as crumb, index (index)}
          {#if index > 0}<span class="separator">›</span>{/if}
          <button class="crumb" onclick={() => void enter(crumb.ref)}>{crumb.label}</button>
        {/each}
      {/if}
    </nav>
    {#if scene !== undefined}
      {#if scene.name !== crumbs(scene).at(-1)?.label}
        <span class="view-name" title="view {scene.view}">view {scene.name}</span>
      {/if}
      <div class="controls">
        <div class="switch" role="group" aria-label="How the view is drawn (f)">
          {#each ["centered", "focused"] as const as mode (mode)}
            <button
              aria-pressed={scene.mode === mode}
              disabled={scene.of === null}
              title={mode === "centered"
                ? "The element drawn as a frame around its insides (f)"
                : "The element's insides alone (f)"}
              onclick={() => scene?.mode !== mode && toggleMode()}>{mode}</button
            >
          {/each}
        </div>
        <button onclick={() => canvas?.zoom(0.8)} title="Zoom out (−)" aria-label="Zoom out">−</button>
        <button onclick={() => canvas?.zoom(1.25)} title="Zoom in (+)" aria-label="Zoom in">+</button>
        <button onclick={() => canvas?.fitScene()} title="Fit the view (0)">Fit</button>
        <button onclick={() => (help = !help)} title="Keys (?)" aria-label="Keys">?</button>
      </div>
    {/if}
  </header>

  <div class="stage">
    {#if problem !== undefined}
      <p class="problem" role="alert">{problem} <a href="#/" onclick={() => (problem = undefined)}>Go to the root view</a></p>
    {:else if scene !== undefined}
      <Canvas
        bind:this={canvas}
        {scene}
        {icons}
        selected={place.select}
        onselect={select}
        onenter={(element) => void enter(element)}
      />
    {:else}
      <p class="waiting">Loading…</p>
    {/if}
    {#if help}<Help onclose={() => (help = false)} />{/if}
  </div>

  <footer>
    <span
      class="connection {connection}"
      title="Revision {revision}: the server numbers each version of the project it sees, counting from 1 when it starts. Any change to the project's files makes a new one, whoever makes it: this page (opening an element's view the first time creates it), the command line, an agent or an editor."
      >{connection}</span
    >
    {#if unloadable.length > 0}
      <span class="unloadable" title={unloadable.join("\n")}>
        the project doesn't load ({unloadable.length} problem{unloadable.length === 1 ? "" : "s"}); showing
        the last good state
      </span>
    {/if}
    {#if scene !== undefined && scene.problems.length > 0}
      <span class="scene-problems" title={scene.problems.join("\n")}>
        {scene.problems.length} layout problem{scene.problems.length === 1 ? "" : "s"}
      </span>
    {/if}
  </footer>
</div>

<style>
  .app {
    display: grid;
    grid-template-rows: auto 1fr auto;
    height: 100%;
  }
  header,
  footer {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 6px 12px;
    background: var(--paper);
    border-bottom: 1px solid var(--rule);
    font-size: 14px;
    min-width: 0;
  }
  footer {
    border-top: 1px solid var(--rule);
    border-bottom: none;
    font-size: 12px;
    color: var(--muted);
  }
  nav {
    display: flex;
    align-items: center;
    gap: 2px;
    min-width: 0;
    overflow: hidden;
  }
  .separator {
    color: var(--muted);
  }
  .crumb {
    border: none;
    background: none;
    padding: 2px 4px;
    font: inherit;
    color: var(--ink);
    cursor: pointer;
    border-radius: 4px;
  }
  .crumb:hover {
    background: var(--canvas);
  }
  .view-name {
    color: var(--muted);
  }
  .controls {
    margin-left: auto;
    display: flex;
    gap: 4px;
  }
  .controls button {
    font: inherit;
    min-width: 2em;
    padding: 2px 8px;
    border: 1px solid var(--rule);
    border-radius: 4px;
    background: var(--paper);
    color: var(--ink);
    cursor: pointer;
  }
  .switch {
    display: flex;
  }
  .switch button {
    border-radius: 0;
  }
  .switch button:first-child {
    border-radius: 4px 0 0 4px;
  }
  .switch button:last-child {
    border-radius: 0 4px 4px 0;
    margin-left: -1px;
  }
  .switch button[aria-pressed="true"] {
    background: var(--canvas);
    font-weight: 600;
  }
  .controls button:disabled {
    color: var(--muted);
    cursor: default;
  }
  .stage {
    position: relative;
    min-height: 0;
  }
  .problem,
  .waiting {
    margin: 2rem;
  }
  .problem {
    color: var(--error);
  }
  .connection.live {
    color: var(--ok);
  }
  .connection.reconnecting {
    color: var(--warning);
  }
  .unloadable,
  .scene-problems {
    color: var(--warning);
  }
</style>
