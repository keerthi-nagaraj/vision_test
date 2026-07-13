import "../../chunks/index-server.js";
import { c as slot } from "../../chunks/server.js";
import "../../chunks/client.js";
import "../../chunks/wsClient.js";
//#region src/routes/+layout.svelte
function _layout($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		$$renderer.push(`<!--[-->`);
		slot($$renderer, $$props, "default", {}, null);
		$$renderer.push(`<!--]-->`);
	});
}
//#endregion
export { _layout as default };
