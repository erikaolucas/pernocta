<script lang="ts">
  // Draws one scene (ADR 0021 §7) in SVG. Coordinates are grid units; the style says how
  // many pixels one is, and how labels are set.
  import { bounds } from "../core/scene";
  import type { Edge, Point, Scene } from "../core/types";

  let { scene }: { scene: Scene } = $props();

  const style = $derived(scene.style);
  const area = $derived(bounds(scene));

  function points(route: readonly Point[]): string {
    return route.map((p) => `${p.x},${p.y}`).join(" ");
  }

  /** An edge's route split into its solid and dotted runs. */
  function runs(edge: Edge): { dotted: boolean; route: Point[] }[] {
    if (edge.dotted === null) return [{ dotted: false, route: edge.route }];
    const [first, last] = edge.dotted;
    return [
      { dotted: false, route: edge.route.slice(0, first + 1) },
      { dotted: true, route: edge.route.slice(first, last + 1) },
      { dotted: false, route: edge.route.slice(last) },
    ].filter((run) => run.route.length > 1);
  }
</script>

<svg
  class="scene"
  viewBox="{area.x} {area.y} {area.width} {area.height}"
  width={area.width * style.grid}
  height={area.height * style.grid}
  role="img"
  aria-label="view {scene.view}"
  data-view={scene.view}
>
  {#each scene.boxes as box (box.element)}
    <g class="box" class:frame={box.frame} class:provisional={box.provisional} data-element={box.element}>
      <rect x={box.rect.x} y={box.rect.y} width={box.rect.width} height={box.rect.height} />
      <text
        x={box.rect.x + style.padding}
        y={box.rect.y + style.header / 2}
        font-size={style.label_size / style.grid}
        font-family="{style.font}, sans-serif">{box.label}</text
      >
    </g>
  {/each}
  {#each scene.regions as region (region.boxes.join(","))}
    <rect
      class="region"
      x={region.rect.x}
      y={region.rect.y}
      width={region.rect.width}
      height={region.rect.height}
    />
  {/each}
  {#each scene.outlines as outline (outline.instance)}
    {#each outline.rects as rect, index (index)}
      <rect class="outline" x={rect.x} y={rect.y} width={rect.width} height={rect.height} />
    {/each}
  {/each}
  {#each scene.edges as edge (edge.connections.join(","))}
    <g class="edge" data-connections={edge.connections.join(" ")}>
      {#each runs(edge) as run, index (index)}
        <polyline class:dotted={run.dotted} points={points(run.route)} />
      {/each}
      {#if edge.end !== null}
        <circle class="end" cx={edge.end.point.x} cy={edge.end.point.y} r="0.5" />
      {/if}
    </g>
  {/each}
  {#each scene.ports as port (port.port)}
    <rect class="port" x={port.point.x - 0.375} y={port.point.y - 0.375} width="0.75" height="0.75" />
  {/each}
</svg>

<style>
  .scene {
    display: block;
    margin: 16px;
  }
  rect,
  polyline,
  circle {
    vector-effect: non-scaling-stroke;
    stroke-width: 1px;
  }
  .box rect {
    fill: var(--paper);
    stroke: var(--line);
  }
  .box.frame rect {
    fill: none;
    stroke: var(--frame);
  }
  .box.provisional rect {
    stroke-dasharray: 4 3;
  }
  text {
    dominant-baseline: central;
    fill: var(--ink);
    font-kerning: none;
    font-variant-ligatures: none;
  }
  .region {
    fill: var(--region);
    stroke: none;
  }
  .outline {
    fill: none;
    stroke: var(--muted);
    stroke-dasharray: 2 2;
  }
  .edge polyline {
    fill: none;
    stroke: var(--line);
  }
  .edge polyline.dotted {
    stroke-dasharray: 1 3;
  }
  .end {
    fill: var(--paper);
    stroke: var(--line);
  }
  .port {
    fill: var(--line);
    stroke: none;
  }
</style>
