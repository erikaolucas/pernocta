<script lang="ts">
  // Draws one scene (ADR 0021 §7) in grid units, in layers: box fills, regions and outlines,
  // then box borders, labels, icons and badges, then edges and ports on top. Drawing fills
  // before borders lets overlapping parents (Euler regions) show both borders.
  import { badges } from "../core/badges";
  import { midpoint } from "../core/scene";
  import type { Edge, Point, Scene } from "../core/types";

  interface Props {
    scene: Scene;
    icons: Record<string, string>;
    selected: string | undefined;
    transform: string;
  }
  let { scene, icons, selected, transform }: Props = $props();

  const style = $derived(scene.style);
  const BADGE = 2; // grid units per badge slot
  const SMALL = 10; // pixels, the badges' text

  function points(route: readonly Point[]): string {
    return route.map((p) => `${p.x},${p.y}`).join(" ");
  }

  /** An edge's route split into its solid and dotted runs. */
  function runs(edge: Edge): { dotted: boolean; route: Point[]; last: boolean }[] {
    const parts =
      edge.dotted === null
        ? [{ dotted: false, route: edge.route }]
        : [
            { dotted: false, route: edge.route.slice(0, edge.dotted[0] + 1) },
            { dotted: true, route: edge.route.slice(edge.dotted[0], edge.dotted[1] + 1) },
            { dotted: false, route: edge.route.slice(edge.dotted[1]) },
          ];
    const kept = parts.filter((run) => run.route.length > 1);
    return kept.map((run, index) => ({ ...run, last: index === kept.length - 1 }));
  }
</script>

<defs>
  <marker
    id="arrow"
    viewBox="0 0 10 10"
    refX="10"
    refY="5"
    markerWidth="1"
    markerHeight="1"
    markerUnits="userSpaceOnUse"
    orient="auto"
  >
    <path d="M0,1 L10,5 L0,9 z" class="arrow" />
  </marker>
</defs>

<g {transform} style:--label="{style.label_size / style.grid}px" style:--small="{SMALL / style.grid}px">
  <g class="fills">
    {#each scene.boxes as box (box.element)}
      {#if box.collapsed && !box.frame}
        <rect class="stack" x={box.rect.x + 0.5} y={box.rect.y + 0.5} width={box.rect.width} height={box.rect.height} />
      {/if}
      <rect
        class="fill"
        class:frame={box.frame}
        x={box.rect.x}
        y={box.rect.y}
        width={box.rect.width}
        height={box.rect.height}
      />
    {/each}
  </g>
  {#each scene.regions as region (region.boxes.join(","))}
    <rect class="region" x={region.rect.x} y={region.rect.y} width={region.rect.width} height={region.rect.height} />
  {/each}
  {#each scene.outlines as outline (outline.instance)}
    {#each outline.rects as rect, index (index)}
      <rect class="outline" x={rect.x - 0.5} y={rect.y - 0.5} width={rect.width + 1} height={rect.height + 1} />
    {/each}
  {/each}
  {#each scene.boxes as box (box.element)}
    <g
      class="box"
      class:frame={box.frame}
      class:provisional={box.provisional}
      class:selected={box.element === selected}
      class:revealed={box.revealed}
      data-element={box.element}
      data-enter={box.element}
    >
      <rect class="hit" x={box.rect.x} y={box.rect.y} width={box.rect.width} height={box.rect.height} />
      {#if box.provisional}
        <title>Not stored in this view yet: placed for now. Moving it, or laying the view out, keeps it here.</title>
      {/if}
      <text class="label" x={box.rect.x + style.padding} y={box.rect.y + style.header / 2}>{box.label}</text>
      {#if box.icon !== null && icons[box.icon] !== undefined}
        <image
          href={icons[box.icon]}
          x={box.rect.x + box.rect.width - style.padding - style.icon}
          y={box.rect.y + (style.header - style.icon) / 2}
          width={style.icon}
          height={style.icon}
        />
      {/if}
      {#each badges(box, scene.names) as badge, index (badge.key)}
        <g class="badge {badge.tone}">
          <title>{badge.title}</title>
          <rect
            x={box.rect.x + style.padding + index * BADGE}
            y={box.rect.y + box.rect.height - 1.75}
            width={BADGE - 0.25}
            height="1.5"
            rx="0.4"
          />
          <text x={box.rect.x + style.padding + index * BADGE + (BADGE - 0.25) / 2} y={box.rect.y + box.rect.height - 1}
            >{badge.mark}</text
          >
        </g>
      {/each}
    </g>
  {/each}
  {#each scene.edges as edge (edge.connections.join(","))}
    <g class="edge" data-connections={edge.connections.join(" ")}>
      {#each runs(edge) as run, index (index)}
        <polyline class:dotted={run.dotted} points={points(run.route)} marker-end={run.last ? "url(#arrow)" : undefined} />
      {/each}
      {#if edge.count > 1}
        {@const middle = midpoint(edge.route)}
        <text class="count" x={middle.x} y={middle.y - 0.6}>×{edge.count}</text>
      {/if}
      {#if edge.end !== null}
        {@const outside = edge.end.element}
        <g class="end" data-element={outside ?? undefined} data-enter={outside ?? undefined}>
          <title>{outside === null ? "outside this view" : (scene.names[outside] ?? outside)}</title>
          <circle cx={edge.end.point.x} cy={edge.end.point.y} r="0.6" />
        </g>
      {/if}
    </g>
  {/each}
  {#each scene.ports as port (port.port)}
    <rect
      class="port {port.direction}"
      x={port.point.x - 0.375}
      y={port.point.y - 0.375}
      width="0.75"
      height="0.75"
    />
  {/each}
</g>

<style>
  rect,
  polyline,
  circle {
    vector-effect: non-scaling-stroke;
    stroke-width: 1px;
  }
  .fill,
  .stack {
    fill: var(--paper);
  }
  .stack {
    stroke: var(--frame);
  }
  .fill.frame {
    fill: none;
  }
  .hit {
    fill: transparent;
    stroke: var(--line);
    cursor: pointer;
  }
  .frame .hit {
    fill: none; /* its inside is the view's background: clicks there select nothing */
    stroke: var(--frame);
  }
  .provisional .hit {
    stroke-dasharray: 4 3;
  }
  .revealed .hit {
    stroke: var(--accent);
  }
  .selected .hit {
    stroke: var(--accent);
    stroke-width: 2.5px;
  }
  text {
    font-kerning: none;
    font-variant-ligatures: none;
    fill: var(--ink);
    pointer-events: none;
  }
  .label {
    font-size: var(--label);
    dominant-baseline: central;
  }
  .badge text,
  .count {
    font-size: var(--small);
    dominant-baseline: central;
    text-anchor: middle;
  }
  .badge rect {
    fill: var(--canvas);
    stroke: var(--frame);
  }
  .badge.error rect {
    fill: var(--error);
    stroke: none;
  }
  .badge.warning rect {
    fill: var(--warning);
    stroke: none;
  }
  .badge.info rect {
    fill: var(--info);
    stroke: none;
  }
  .badge.error text,
  .badge.warning text,
  .badge.info text {
    fill: var(--paper);
  }
  .region {
    fill: var(--region);
    stroke: none;
    pointer-events: none;
  }
  .outline {
    fill: none;
    stroke: var(--muted);
    stroke-dasharray: 2 2;
    pointer-events: none;
  }
  .edge polyline {
    fill: none;
    stroke: var(--line);
  }
  .edge polyline.dotted {
    stroke-dasharray: 1 3;
  }
  .count {
    fill: var(--muted);
  }
  .arrow {
    fill: var(--line);
  }
  .end circle {
    fill: var(--paper);
    stroke: var(--line);
    cursor: pointer;
  }
  .port {
    fill: var(--line);
    stroke: none;
  }
  .port.consumes {
    fill: var(--paper);
    stroke: var(--line);
  }
</style>
