import { n as onDestroy } from "../../../chunks/index-server.js";
import { lt as fallback, r as bind_props } from "../../../chunks/server.js";
import "../../../chunks/wsClient.js";
import { t as redDesaturationApi } from "../../../chunks/mcpClient.js";
//#region src/lib/components/RedDesaturationTest.svelte
function RedDesaturationTest($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let suiteMode = fallback($$props["suiteMode"], false);
		let interval = null;
		function stopSaturationDecay() {
			if (interval) {
				clearInterval(interval);
				interval = null;
			}
		}
		onDestroy(() => {
			stopSaturationDecay();
			redDesaturationApi.disconnect();
		});
		$$renderer.push(`<div class="page-wrapper svelte-165gc14"><div class="game-container svelte-165gc14">`);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> `);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<div class="intro-screen svelte-165gc14">`);
		$$renderer.push("<!--[0-->");
		$$renderer.push(`<div class="eye-icon svelte-165gc14">🔴</div> <h1 class="title svelte-165gc14">Red Desaturation Test</h1> <button class="start-button svelte-165gc14">Continue</button>`);
		$$renderer.push(`<!--]--></div>`);
		$$renderer.push(`<!--]--></div></div>`);
		bind_props($$props, { suiteMode });
	});
}
//#endregion
//#region src/routes/red-desaturation/+page.svelte
function _page($$renderer) {
	RedDesaturationTest($$renderer, {});
}
//#endregion
export { _page as default };
