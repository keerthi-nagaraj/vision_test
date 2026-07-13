import { T as escape_html, a as ensure_array_like, w as attr } from "../../chunks/server.js";
//#region src/routes/+page.svelte
function _page($$renderer) {
	const tests = [
		{
			href: "/visualacuity",
			icon: "👁️",
			name: "Visual Acuity Test",
			description: "15 timed questions of shrinking letters, numbers, words, shapes, and objects."
		},
		{
			href: "/red-desaturation",
			icon: "🔴",
			name: "Red Desaturation Test",
			description: "Fades a red circle per eye to check for asymmetry between them."
		},
		{
			href: "/colorvision",
			icon: "🌈",
			name: "Color Vision Test",
			description: "Assesses the ability to distinguish between different colors and identify color deficiencies."
		}
	];
	$$renderer.push(`<div class="page svelte-1uha8ag"><div class="game-container svelte-1uha8ag"><div class="menu-screen svelte-1uha8ag"><h1 class="title svelte-1uha8ag">Eye Tests</h1> <p class="subtitle svelte-1uha8ag">Choose a test to begin</p> <div class="test-list svelte-1uha8ag"><!--[-->`);
	const each_array = ensure_array_like(tests);
	for (let $$index = 0, $$length = each_array.length; $$index < $$length; $$index++) {
		let test = each_array[$$index];
		$$renderer.push(`<a class="test-card svelte-1uha8ag"${attr("href", test.href)}><div class="test-icon svelte-1uha8ag">${escape_html(test.icon)}</div> <div class="test-copy svelte-1uha8ag"><h2 class="test-name svelte-1uha8ag">${escape_html(test.name)}</h2> <p class="test-description svelte-1uha8ag">${escape_html(test.description)}</p></div></a>`);
	}
	$$renderer.push(`<!--]--></div></div></div></div>`);
}
//#endregion
export { _page as default };
