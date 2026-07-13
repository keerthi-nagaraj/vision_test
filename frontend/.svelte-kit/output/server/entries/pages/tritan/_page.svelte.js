import "../../../chunks/index-server.js";
import { d as unsubscribe_stores, w as attr } from "../../../chunks/server.js";
import "../../../chunks/wsClient.js";
import "../../../chunks/mcpClient.js";
import "../../../chunks/stores.js";
//#endregion
//#region src/routes/tritan/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		var $$store_subs;
		$$renderer.push(`<div class="container svelte-psl29l">`);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<h1 class="svelte-psl29l">Tritan Color Vision Test</h1> <p class="subtitle svelte-psl29l">Color vision test with tritan plates</p> <div class="vision-status svelte-psl29l"><div class="status-item svelte-psl29l"><span class="status-label svelte-psl29l">Connection:</span> <span class="status-value disconnected svelte-psl29l">Disconnected</span></div> <div class="status-item svelte-psl29l"><span class="status-label svelte-psl29l">Vision System:</span> <span class="status-value ready svelte-psl29l">Ready</span></div></div> `);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<div class="distance-warning warning-perfect svelte-psl29l">✅ Perfect distance! You are at the optimal position (130cm).</div>`);
		$$renderer.push(`<!--]--> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <button${attr("disabled", false, true)} class="start-button enabled svelte-psl29l">Start Test</button>`);
		$$renderer.push(`<!--]--></div>`);
		if ($$store_subs) unsubscribe_stores($$store_subs);
	});
}
//#endregion
export { _page as default };
