<script lang="ts">
	// Static list mirrors AVAILABLE_TESTS in server.py. Kept local (not
	// fetched) so the menu renders instantly even before any MCP tool call
	// has happened — a user can also just open "/" directly and click.
	const tests = [
		{
			href: "/visualacuity",
			icon: "👁️",
			name: "Visual Acuity Test",
			description:
				"15 timed questions of shrinking letters, numbers, words, shapes, and objects.",
		},
		{
			href: "/red-desaturation",
			icon: "🔴",
			name: "Red Desaturation Test",
			description:
				"Fades a red circle per eye to check for asymmetry between them.",
		},
		{
			href:"/colorvision",
			icon: "🌈",
			name: "Color Vision Test",
			description:
				"Assesses the ability to distinguish between different colors and identify color deficiencies.",	
		}
	];
</script>

<div class="page">
	<div class="game-container">
		<div class="menu-screen">
			<h1 class="title">Eye Tests</h1>
			<p class="subtitle">Choose a test to begin</p>

			<div class="test-list">
				{#each tests as test}
					<a class="test-card" href={test.href}>
						<div class="test-icon">{test.icon}</div>
						<div class="test-copy">
							<h2 class="test-name">{test.name}</h2>
							<p class="test-description">{test.description}</p>
						</div>
					</a>
				{/each}
			</div>
		</div>
	</div>
</div>

<style>
	/* Full-viewport wrapper so the fixed-size circle below is centered on
	   screen regardless of window size, matching the other test pages. */
	.page {
		width: 100%;
		height: 100%;
		display: flex;
		align-items: center;
		justify-content: center;
		box-sizing: border-box;
	}

	/* Same outer ring + inner white circle pattern as the visual acuity
	   and red desaturation test pages, so the menu matches visually. */
	.game-container {
		width: 1080px;
		height: 1080px;
		max-width: 100%;
		border-radius: 50%;
		overflow: hidden;
		background: radial-gradient(circle at center, #1b4b5c, #0d3844);
		display: flex;
		align-items: center;
		justify-content: center;
	}

	.menu-screen {
		text-align: center;
		width: 1000px;
		height: 1000px;
		border-radius: 50%;
		background: #ffffff;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		padding: 100px 140px;
		box-sizing: border-box;
		overflow: hidden;
	}

	.title {
		font-size: 70px;
		font-weight: 800;
		line-height: 1.3;
		margin: 0 0 12px;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		-webkit-background-clip: text;
		-webkit-text-fill-color: transparent;
		background-clip: text;
	}

	.subtitle {
		font-size: 24px;
		color: #4a4a4a;
		margin: 0 0 50px;
	}

	.test-list {
		display: flex;
		flex-direction: column;
		gap: 24px;
		width: 100%;
		max-width: 560px;
	}

	.test-card {
		background: #f5f5f5;
		border: 2px solid #e8e8e8;
		border-radius: 20px;
		padding: 28px 32px;
		text-align: left;
		text-decoration: none;
		display: flex;
		align-items: center;
		gap: 20px;
		transition: transform 0.2s ease, border-color 0.2s ease;
	}

	.test-card:hover {
		transform: scale(1.03);
		border-color: #1b4b5c;
	}

	.test-icon {
		font-size: 44px;
		flex-shrink: 0;
	}

	.test-copy {
		min-width: 0;
	}

	.test-name {
		font-size: 24px;
		font-weight: 700;
		color: #0d3844;
		margin: 0 0 6px;
	}

	.test-description {
		font-size: 15px;
		color: #4a4a4a;
		line-height: 1.5;
		margin: 0;
	}
</style>