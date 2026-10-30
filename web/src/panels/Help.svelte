<script lang="ts">
  let { onclose }: { onclose: () => void } = $props();

  const keys: [string, string][] = [
    ["Click", "Select an element"],
    ["Double-click, Enter or e", "Enter the element: open its view"],
    ["Backspace, Alt+←", "Back to the previous view"],
    ["u", "Up to the view of the element around this one"],
    ["Escape", "Clear the selection; with none, up a view"],
    ["Home or r", "The root view"],
    ["f", "Switch between centered and focused"],
    ["Drag, or hold the arrows", "Pan"],
    ["Scroll, or hold + and −", "Zoom"],
    ["0", "Fit the view"],
  ];
</script>

<div class="help" role="dialog" aria-label="Keys">
  <dl>
    {#each keys as [key, does] (key)}
      <dt>{key}</dt>
      <dd>{does}</dd>
    {/each}
  </dl>
  <button onclick={onclose}>Close</button>
</div>

<style>
  .help {
    position: absolute;
    top: 12px;
    right: 12px;
    padding: 12px 16px;
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 6px;
    font-size: 13px;
    max-width: 24rem;
  }
  dl {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 4px 12px;
    margin: 0 0 8px;
  }
  dt {
    font-weight: 600;
  }
  dd {
    margin: 0;
  }
  button {
    font: inherit;
  }
</style>
