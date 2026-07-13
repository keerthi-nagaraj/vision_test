<script lang="ts">
	import { onMount } from "svelte";
	import { goto } from "$app/navigation";
	import { connectWebSocket, onToolEvent, type McpToolEvent } from "$lib/services/wsClient";

	// Global, always-mounted listener: reacts to start_test broadcasts no
	// matter which page is currently showing, so the LLM can navigate the
	// UI (menu <-> a specific test) from anywhere, not just from within a
	// page that happens to already be listening for that event.
	function handleGlobalToolEvent(msg: McpToolEvent) {
		if (msg.tool === "start_test" && msg.payload && typeof msg.payload.page === "string") {
			goto(msg.payload.page);
		}
	}

	onMount(() => {
		connectWebSocket();
		return onToolEvent(handleGlobalToolEvent);
	});
</script>

<slot />