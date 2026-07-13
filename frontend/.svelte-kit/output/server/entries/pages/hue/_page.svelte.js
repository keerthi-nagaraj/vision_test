import { w as attr } from "../../../chunks/server.js";
import "../../../chunks/mcpClient.js";
//#region src/routes/hue/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		$$renderer.push(`<div class="circular-container svelte-1jd1mg9"><div class="content-wrapper svelte-1jd1mg9">`);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<h1 class="svelte-1jd1mg9">Hue Arrangement Test</h1> <p class="subtitle svelte-1jd1mg9">Color vision test with hue arrangement</p> <div class="vision-status svelte-1jd1mg9"><div class="status-item svelte-1jd1mg9"><span class="status-label svelte-1jd1mg9">Connection:</span> <span class="status-value disconnected svelte-1jd1mg9">Disconnected</span></div> <div class="status-item svelte-1jd1mg9"><span class="status-label svelte-1jd1mg9">Vision System:</span> <span class="status-value ready svelte-1jd1mg9">Ready</span></div></div> `);
		$$renderer.push("<!--[3-->");
		$$renderer.push(`<div class="distance-warning warning-perfect svelte-1jd1mg9">✅ Perfect distance! You are at the optimal position (130cm).</div>`);
		$$renderer.push(`<!--]--> <button${attr("disabled", false, true)} class="start-button enabled svelte-1jd1mg9">Start Test</button>`);
		$$renderer.push(`<!--]--></div></div>`);
	});
}
//#endregion
export { _page as default };
