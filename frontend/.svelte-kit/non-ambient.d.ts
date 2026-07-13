
// this file is generated — do not edit it


declare module "svelte/elements" {
	export interface HTMLAttributes<T> {
		'data-sveltekit-keepfocus'?: true | '' | 'off' | undefined | null;
		'data-sveltekit-noscroll'?: true | '' | 'off' | undefined | null;
		'data-sveltekit-preload-code'?:
			| true
			| ''
			| 'eager'
			| 'viewport'
			| 'hover'
			| 'tap'
			| 'off'
			| undefined
			| null;
		'data-sveltekit-preload-data'?: true | '' | 'hover' | 'tap' | 'off' | undefined | null;
		'data-sveltekit-reload'?: true | '' | 'off' | undefined | null;
		'data-sveltekit-replacestate'?: true | '' | 'off' | undefined | null;
	}
}

export {};


declare module "$app/types" {
	type MatcherParam<M> = M extends (param : string) => param is (infer U extends string) ? U : string;

	export interface AppTypes {
		RouteId(): "/" | "/colorvision" | "/colorvisiosvelte" | "/hue" | "/ishihara" | "/red-desaturation" | "/tritan" | "/visualacuity";
		RouteParams(): {
			
		};
		LayoutParams(): {
			"/": Record<string, never>;
			"/colorvision": Record<string, never>;
			"/colorvisiosvelte": Record<string, never>;
			"/hue": Record<string, never>;
			"/ishihara": Record<string, never>;
			"/red-desaturation": Record<string, never>;
			"/tritan": Record<string, never>;
			"/visualacuity": Record<string, never>
		};
		Pathname(): "/" | "/colorvision" | "/hue" | "/ishihara" | "/red-desaturation" | "/tritan" | "/visualacuity";
		ResolvedPathname(): `${"" | `/${string}`}${ReturnType<AppTypes['Pathname']>}`;
		Asset(): string & {};
	}
}