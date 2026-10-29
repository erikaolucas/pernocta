<script lang="ts">
  import { onMount } from "svelte";
  import { Api } from "./core/api";
  import { eventsPath, Scenes } from "./core/events";
  import type { Scene } from "./core/types";
  import { listen, transport } from "./browser/http";
  import SceneView from "./render/SceneView.svelte";

  const api = new Api(transport);
  const scenes = new Scenes();
  let scene = $state.raw<Scene | undefined>();
  let problem = $state<string | undefined>();

  onMount(() => {
    let close: (() => void) | undefined;
    void (async () => {
      const entered = await api.enter();
      if (!entered.ok) {
        problem = entered.error.message;
        return;
      }
      const view = entered.value.view.id;
      close = listen(eventsPath([view]), (event) => {
        if (scenes.receive(event) === view) scene = scenes.scenes.get(view);
      });
    })();
    return () => close?.();
  });
</script>

<main>
  {#if problem !== undefined}
    <p class="problem" role="alert">{problem}</p>
  {:else if scene !== undefined}
    <SceneView {scene} />
  {:else}
    <p class="waiting">Loading…</p>
  {/if}
</main>

<style>
  main {
    height: 100%;
    overflow: auto;
  }
  .problem,
  .waiting {
    margin: 2rem;
  }
  .problem {
    color: var(--error);
  }
</style>
