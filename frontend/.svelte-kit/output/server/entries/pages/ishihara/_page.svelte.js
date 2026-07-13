import "../../../chunks/index-server.js";
import { d as unsubscribe_stores, w as attr } from "../../../chunks/server.js";
import "../../../chunks/wsClient.js";
import "../../../chunks/mcpClient.js";
import "../../../chunks/stores.js";
//#endregion
//#region src/routes/ishihara/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		var $$store_subs;
		$$renderer.push(`<div class="container svelte-1jguvwe">`);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<h1 class="svelte-1jguvwe">Ishihara Color Vision Test</h1> <p class="subtitle svelte-1jguvwe">Color vision test with Ishihara plates</p> <div class="vision-status svelte-1jguvwe"><div class="status-item svelte-1jguvwe"><span class="status-label svelte-1jguvwe">Connection:</span> <span class="status-value disconnected svelte-1jguvwe">Disconnected</span></div> <div class="status-item svelte-1jguvwe"><span class="status-label svelte-1jguvwe">Vision System:</span> <span class="status-value ready svelte-1jguvwe">Ready</span></div></div> `);
		$$renderer.push("<!--[3-->");
		$$renderer.push(`<div class="distance-warning warning-perfect svelte-1jguvwe">✅ Perfect distance! You are at the optimal position (130cm).</div>`);
		$$renderer.push(`<!--]--> <button${attr("disabled", false, true)} class="start-button enabled svelte-1jguvwe">Start Test</button>`);
		$$renderer.push(`<!--]--></div>`);
		if ($$store_subs) unsubscribe_stores($$store_subs);
	});
}
//#endregion
export { _page as default };
