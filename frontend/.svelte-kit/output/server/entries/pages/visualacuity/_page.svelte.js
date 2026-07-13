import { n as onDestroy } from "../../../chunks/index-server.js";
import { D as derived, lt as fallback, o as head, r as bind_props } from "../../../chunks/server.js";
import "../../../chunks/index-server2.js";
import "../../../chunks/wsClient.js";
import { n as visualAcuityApi } from "../../../chunks/mcpClient.js";
import { t as page } from "../../../chunks/stores.js";
//#region src/lib/components/VisualAcuityGame.svelte
function VisualAcuityGame($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let suiteMode = fallback($$props["suiteMode"], false);
		onDestroy(() => {
			visualAcuityApi.disconnect();
		});
		$$renderer.push(`<div class="game-container svelte-1b5l469">`);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> `);
		$$renderer.push("<!--[0-->");
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<div class="intro-screen svelte-1b5l469">`);
		$$renderer.push("<!--[1-->");
		$$renderer.push(`<div class="eye-icon svelte-1b5l469">👁️</div> <h1 class="title svelte-1b5l469">Visual Acuity Test</h1> <button class="start-button svelte-1b5l469">Continue</button>`);
		$$renderer.push(`<!--]--></div>`);
		$$renderer.push(`<!--]-->`);
		$$renderer.push(`<!--]--></div>`);
		bind_props($$props, { suiteMode });
	});
}
//#endregion
//#region src/routes/visualacuity/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		const suiteMode = derived(page, ($page) => $page.url.searchParams.get("suite") === "true");
		head("18gin2a", $$renderer, ($$renderer) => {
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Visual Acuity Screening Game</title>`);
			});
		});
		$$renderer.push(`<div class="circular-container svelte-18gin2a">`);
		VisualAcuityGame($$renderer, { suiteMode });
		$$renderer.push(`<!----></div>`);
	});
}
//#endregion
export { _page as default };
