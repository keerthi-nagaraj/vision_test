<script lang="ts">
	import VisualAcuityGame from '$lib/components/VisualAcuityGame.svelte';
	import { page } from '$app/stores';
	import { derived } from 'svelte/store';

	// derive suiteMode reactively from url search params
	const suiteMode = derived(page, $page => $page.url.searchParams.get('suite') === 'true');
</script>

<svelte:head>
	<title>Visual Acuity Screening Game</title>
</svelte:head>


<div class="circular-container">
	<VisualAcuityGame {suiteMode} />
</div>

<style>
	.circular-container {
		width: 100%	;
		height: 100%;
		display: flex;
		align-items: center;
		justify-content: center;
	}
</style>
