<script lang="ts">
  // The drawing surface. Moving the view is one transform and always continuous: dragging
  // and the wheel follow the hand, held keys move at a steady rate, and buttons and Fit
  // animate. The drawing can't be moved off screen.
  import type { Scene } from "../core/types";
  import { bounds } from "../core/scene";
  import {
    between,
    contain,
    ease,
    fit,
    panBy,
    transform,
    zoomAt,
    type Viewport,
  } from "../core/viewport";
  import SceneView from "./SceneView.svelte";

  interface Props {
    scene: Scene;
    icons: Record<string, string>;
    selected: string | undefined;
    onselect: (element: string | undefined) => void;
    onenter: (element: string) => void;
  }
  let { scene, icons, selected, onselect, onenter }: Props = $props();

  let svg = $state<SVGSVGElement>();
  let width = $state(0);
  let height = $state(0);
  let viewport = $state<Viewport>({ x: 0, y: 0, zoom: 1 });
  let fitted = "";
  const CLICK = 4; // pixels a press may move and still be a click
  const ANIMATION = 180; // milliseconds, for buttons and Fit
  const PAN_SPEED = 700; // pixels a second, while an arrow key is held
  const ZOOM_SPEED = 1.5; // e-folds a second, while + or − is held

  const area = $derived(bounds(scene));

  function show(next: Viewport): void {
    viewport = contain(next, area, { width, height }, scene.style.grid);
  }

  // ---- animations, for buttons and Fit

  let animation = 0;

  function animateTo(target: Viewport): void {
    cancelAnimationFrame(animation);
    const from = viewport;
    const to = contain(target, area, { width, height }, scene.style.grid);
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ANIMATION);
      viewport = between(from, to, ease(t), scene.style.grid);
      if (t < 1) animation = requestAnimationFrame(step);
    };
    animation = requestAnimationFrame(step);
  }

  export function fitScene(): void {
    animateTo(fit(area, { width, height }, scene.style.grid));
  }

  export function zoom(factor: number): void {
    animateTo(zoomAt(viewport, { x: width / 2, y: height / 2 }, factor));
  }

  // Fit at once (not animated) when a view or mode is first drawn: later scenes of it keep
  // the viewport, so nothing on screen moves unless the model moved it.
  $effect(() => {
    const key = `${scene.view} ${scene.mode}`;
    if (key !== fitted && width > 0 && height > 0) {
      fitted = key;
      cancelAnimationFrame(animation);
      viewport = fit(area, { width, height }, scene.style.grid);
    }
  });

  // ---- held keys: arrows pan, + and − zoom, at a steady rate while held

  // Read every frame while keys are held, never drawn from: no need to be reactive.
  // eslint-disable-next-line svelte/prefer-svelte-reactivity
  const held = new Set<string>();
  const MOTION = new Set(["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "=", "-"]);
  let moving = 0;

  function motion(now: number, last: number): void {
    const seconds = Math.min(0.05, (now - last) / 1000);
    let next = viewport;
    const pan = PAN_SPEED * seconds;
    if (held.has("ArrowLeft")) next = panBy(next, pan, 0);
    if (held.has("ArrowRight")) next = panBy(next, -pan, 0);
    if (held.has("ArrowUp")) next = panBy(next, 0, pan);
    if (held.has("ArrowDown")) next = panBy(next, 0, -pan);
    const zooming = (held.has("+") || held.has("=") ? 1 : 0) - (held.has("-") ? 1 : 0);
    if (zooming !== 0) {
      next = zoomAt(next, { x: width / 2, y: height / 2 }, Math.exp(zooming * ZOOM_SPEED * seconds));
    }
    show(next);
    moving = held.size > 0 ? requestAnimationFrame((time) => motion(time, now)) : 0;
  }

  function keydown(event: KeyboardEvent): void {
    if (!MOTION.has(event.key) || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
    event.preventDefault();
    if (held.has(event.key)) return; // the key's own repeats
    held.add(event.key);
    pressed.set(event.key, performance.now());
    cancelAnimationFrame(animation);
    if (moving === 0) {
      const now = performance.now();
      moving = requestAnimationFrame((time) => motion(time, now));
    }
  }

  // eslint-disable-next-line svelte/prefer-svelte-reactivity
  const pressed = new Map<string, number>(); // when each held key went down, never drawn
  const TAP = 150; // milliseconds: a tap glides at least this long

  function keyup(event: KeyboardEvent): void {
    const since = performance.now() - (pressed.get(event.key) ?? 0);
    const release = () => {
      held.delete(event.key);
      pressed.delete(event.key);
    };
    if (since >= TAP) release();
    else setTimeout(release, TAP - since);
  }

  // ---- the wheel zooms about the pointer; Ctrl+wheel is left to the browser

  $effect(() => {
    const element = svg;
    if (element === undefined) return;
    const wheel = (event: WheelEvent) => {
      if (event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      cancelAnimationFrame(animation);
      const lines = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16 : 1;
      const box = element.getBoundingClientRect();
      const at = { x: event.clientX - box.left, y: event.clientY - box.top };
      show(zoomAt(viewport, at, Math.exp(-event.deltaY * lines * 0.002)));
    };
    element.addEventListener("wheel", wheel, { passive: false });
    return () => element.removeEventListener("wheel", wheel);
  });

  // ---- dragging pans; a press that doesn't move is a click

  let drag: { id: number; x: number; y: number; moved: number } | undefined;

  function down(event: PointerEvent) {
    if (event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: 0 };
  }

  function move(event: PointerEvent) {
    if (drag === undefined || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    drag = { ...drag, x: event.clientX, y: event.clientY, moved: drag.moved + Math.abs(dx) + Math.abs(dy) };
    if (drag.moved <= CLICK) return;
    // A drag from here on: capture the pointer (only now, so clicks keep their targets).
    if (!svg?.hasPointerCapture(event.pointerId)) svg?.setPointerCapture(event.pointerId);
    cancelAnimationFrame(animation);
    show(panBy(viewport, dx, dy));
  }

  function up(event: PointerEvent) {
    if (drag === undefined || drag.id !== event.pointerId) return;
    const click = drag.moved <= CLICK;
    drag = undefined;
    if (!click) return;
    const target = (event.target as Element).closest("[data-element]");
    onselect(target?.getAttribute("data-element") ?? undefined);
  }

  function doubleClick(event: MouseEvent) {
    const target = (event.target as Element).closest("[data-enter]");
    const element = target?.getAttribute("data-enter");
    if (element) onenter(element);
  }
</script>

<svelte:window
  onkeydown={keydown}
  onkeyup={keyup}
  onblur={() => {
    held.clear();
    pressed.clear();
  }}
/>

<div class="canvas" bind:clientWidth={width} bind:clientHeight={height}>
  <svg
    bind:this={svg}
    class="scene"
    role="img"
    aria-label="view {scene.name}"
    data-view={scene.view}
    data-mode={scene.mode}
    onpointerdown={down}
    onpointermove={move}
    onpointerup={up}
    onpointercancel={() => (drag = undefined)}
    ondblclick={doubleClick}
  >
    <SceneView {scene} {icons} {selected} transform={transform(viewport, scene.style.grid)} />
  </svg>
</div>

<style>
  .canvas {
    position: absolute;
    inset: 0;
    overflow: hidden;
  }
  .scene {
    display: block;
    width: 100%;
    height: 100%;
    touch-action: none;
    user-select: none;
    cursor: grab;
  }
  .scene:active {
    cursor: grabbing;
  }
</style>
