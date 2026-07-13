<script lang="ts">
	import { fly } from 'svelte/transition';
	import { onMount } from 'svelte';
	import { colorVisionApi } from '$lib/services/mcpClient';
	import { connectWebSocket, onToolEvent, type McpToolEvent } from '$lib/services/wsClient';

	const HUE_TOOLS = new Set([
		'restart_hue_test',
		'initialize_hue_session',
		'get_hue_puzzle',
		'submit_hue_arrangement',
		'get_hue_results'
	]);

	interface ColorCap {
		id: number;
		hex: string;
		hue: number;
	}

	type HueInitPayload = {
		sessionId?: string;
		caps?: ColorCap[];
		startAnchorId?: number;
		endAnchorId?: number;
		totalCaps?: number;
		error?: string;
	};

	type HueSubmitPayload = {
		sessionId?: string;
		accuracy?: number;
		tesScore?: number;
		diagnosis?: string;
		submittedOrder?: number[];
		correctOrder?: number[];
		correctOrderCaps?: ColorCap[];
		finished?: boolean;
		error?: string;
	};

	let submitted = false;
	let accuracy = 0;
	let tes = 0;
	let diagnosis = '';
	let sessionId = '';
	let totalCaps = 0;
	let apiError = '';
	let allCaps: ColorCap[] = [];
	let correctOrder: ColorCap[] = [];
	let currentOrder: ColorCap[] = [];
	let selectedOrder: ColorCap[] = [];
	let availableCaps: ColorCap[] = [];
	let inputNumber = '';
	let validationMessage = '';
	let startAnchor: ColorCap | null = null;
	let endAnchor: ColorCap | null = null;

	// Vision status variables
	// Commented out WebSocket/NATS bridge connection
	/*
	let ws: WebSocket | null = null;
	let visionReady = false;
	let distanceStatus = 'no_face'; // 'no_face', 'no_distance', 'too_near', 'too_far', 'perfect'
	let visionDistance: number | null = null;
	let wsConnected = false;
	let testStarted = false;
	let testEndedDueToNoFace = false;
	let consecutiveDistanceCount = 0;
	let displayDistanceStatus = 'no_face';
	*/

	// Set default values for commented-out WebSocket state
	let visionReady = true;
	let wsConnected = false;
	let testStarted = false;
	let testEndedDueToNoFace = false;
	type DistanceStatus = 'no_face' | 'no_distance' | 'too_near' | 'too_far' | 'perfect';
	let displayDistanceStatus = 'perfect' as DistanceStatus;

	onMount(() => {
		connectWebSocket();
		return onToolEvent(handleToolEvent);
	});

	function handleToolEvent(msg: McpToolEvent) {
		if (!HUE_TOOLS.has(msg.tool)) return;
		const payload = msg.payload;
		if (!payload) return;

		if (typeof payload.error === 'string') {
			if (!sessionId || msg.sessionId === sessionId) apiError = payload.error;
			return;
		}

		switch (msg.tool) {
			case 'restart_hue_test':
				resetState();
				break;
			case 'initialize_hue_session':
			case 'get_hue_puzzle':
				if (msg.tool === 'get_hue_puzzle' && msg.sessionId !== sessionId && sessionId) return;
				if (payload.finished) return;
				applyPuzzle(payload as HueInitPayload);
				testStarted = true;
				break;
			case 'submit_hue_arrangement':
			case 'get_hue_results':
				if (msg.sessionId !== sessionId) return;
				applyResults(payload as HueSubmitPayload);
				break;
		}
	}

	async function startTest() {
		if (!visionReady) return;
		apiError = '';
		try {
			await colorVisionApi.startTest('hue');
			const puzzle = await colorVisionApi.initializeSession('hue') as HueInitPayload;
			applyPuzzle(puzzle);
			testStarted = true;
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to start Hue test';
		}
	}

	function applyPuzzle(payload: HueInitPayload) {
		if (payload.error) throw new Error(payload.error);
		const caps = payload.caps ?? [];
		sessionId = payload.sessionId ?? '';
		totalCaps = Number(payload.totalCaps) || caps.length;
		allCaps = caps;
		availableCaps = [...caps];
		selectedOrder = [];
		currentOrder = [];
		correctOrder = [];
		startAnchor = caps.find((cap) => cap.id === payload.startAnchorId) ?? null;
		endAnchor = caps.find((cap) => cap.id === payload.endAnchorId) ?? null;
		inputNumber = '';
		validationMessage = '';
		submitted = false;
		accuracy = 0;
		tes = 0;
		diagnosis = '';
	}

	// Add Cap by Number (keyboard/voice compatible)
	function addCapByNumber() {
		const num = parseInt(inputNumber.trim());

		validationMessage = '';

		// Validate input
		if (isNaN(num)) {
			validationMessage = 'Please enter a valid number';
			return;
		}

		// Check if cap exists in available caps
		const capIndex = availableCaps.findIndex(c => c.id === num);

		if (capIndex === -1) {
			validationMessage = `Cap ${num} is not available`;
			return;
		}

		// Check if already selected
		if (selectedOrder.some(c => c.id === num)) {
			validationMessage = `Cap ${num} is already selected`;
			return;
		}

		// Add to selected order
		const cap = availableCaps[capIndex];
		selectedOrder = [...selectedOrder, cap];

		// Remove from available
		availableCaps = availableCaps.filter(c => c.id !== num);

		// Clear input
		inputNumber = '';

		// Auto-submit when all caps selected
		if (selectedOrder.length === totalCaps) {
			currentOrder = [...selectedOrder];
			submitArrangement();
		}
	}

	// Add cap by clicking on it
	function addCapByClick(capId: number) {
		const cap = availableCaps.find(c => c.id === capId);
		if (!cap) return;

		// Check if already selected
		if (selectedOrder.some(c => c.id === capId)) {
			validationMessage = `Cap ${capId} is already selected`;
			return;
		}

		validationMessage = '';

		// Add to selected order
		selectedOrder = [...selectedOrder, cap];

		// Remove from available
		availableCaps = availableCaps.filter(c => c.id !== capId);

		// Auto-submit when all caps selected
		if (selectedOrder.length === totalCaps) {
			currentOrder = [...selectedOrder];
			submitArrangement();
		}
	}

	// Handle Enter key in input
	function handleKeyDown(event: KeyboardEvent) {
		if (event.key === 'Enter') {
			addCapByNumber();
		}
	}

	// Remove cap from selected order (undo)
	function removeCapFromSelected(capId: number) {
		const cap = selectedOrder.find(c => c.id === capId);
		if (cap) {
			selectedOrder = selectedOrder.filter(c => c.id !== capId);
			availableCaps = [...availableCaps, cap];
		}
	}

	// Handle keyboard events for removing caps
	function handleCapKeyDown(event: KeyboardEvent, capId: number) {
		if (event.key === 'Enter' || event.key === ' ') {
			event.preventDefault();
			removeCapFromSelected(capId);
		}
	}

	// Submit Test

	async function submitArrangement() {
		if (!sessionId) {
			apiError = 'No active Hue session. Please restart the test.';
			return;
		}

		try {
			const result = await colorVisionApi.submitHueArrangement(
				sessionId,
				selectedOrder.map((cap) => cap.id)
			) as HueSubmitPayload;
			applyResults(result);
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to submit Hue arrangement';
		}
	}

	function applyResults(payload: HueSubmitPayload) {
		if (payload.error) throw new Error(payload.error);
		if (payload.correctOrderCaps?.length) {
			allCaps = payload.correctOrderCaps;
		}
		const capById = new Map(allCaps.map((cap) => [cap.id, cap]));
		currentOrder = (payload.submittedOrder ?? selectedOrder.map((cap) => cap.id))
			.map((id) => capById.get(id))
			.filter((cap): cap is ColorCap => Boolean(cap));
		correctOrder = (payload.correctOrder ?? [])
			.map((id) => capById.get(id))
			.filter((cap): cap is ColorCap => Boolean(cap));
		accuracy = Number(payload.accuracy) || 0;
		tes = Number(payload.tesScore) || 0;
		diagnosis = payload.diagnosis ?? '';
		submitted = true;
	}

	// Reset Test

	async function resetTest() {
		apiError = '';
		try {
			await colorVisionApi.startTest('hue');
			if (sessionId) await colorVisionApi.restart('hue', sessionId);
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to reset Hue test';
		}
		resetState();
	}

	function resetState() {
		sessionId = '';
		testStarted = false;
		testEndedDueToNoFace = false;
		allCaps = [];
		availableCaps = [];
		selectedOrder = [];
		currentOrder = [];
		correctOrder = [];
		startAnchor = null;
		endAnchor = null;
		inputNumber = '';
		validationMessage = '';
		submitted = false;
		accuracy = 0;
		tes = 0;
		diagnosis = '';
	}

</script>

<div class="circular-container" in:fly={{ y: 20, duration: 600 }}>
	<div class="content-wrapper">
		{#if !testStarted && !testEndedDueToNoFace}
			<!-- Intro Screen -->
			<h1>Hue Arrangement Test</h1>
			<p class="subtitle">Color vision test with hue arrangement</p>

			<!-- Vision Status -->
			<div class="vision-status">
				<div class="status-item">
					<span class="status-label">Connection:</span>
					<span class="status-value {wsConnected ? 'connected' : 'disconnected'}">
						{wsConnected ? 'Connected' : 'Disconnected'}
					</span>
				</div>
				<div class="status-item">
					<span class="status-label">Vision System:</span>
					<span class="status-value {visionReady ? 'ready' : 'not-ready'}">
						{visionReady ? 'Ready' : 'Not Ready'}
					</span>
				</div>
			</div>

			<!-- Distance Warning -->
			{#if displayDistanceStatus === 'too_near'}
				<div class="distance-warning warning-near">
					⚠️ You are too near the camera. Move back to approximately 130cm from the screen.
				</div>
			{:else if displayDistanceStatus === 'too_far'}
				<div class="distance-warning warning-far">
					⚠️ You are too far from the camera. Move closer to approximately 130cm from the screen.
				</div>
			{:else if displayDistanceStatus === 'no_face'}
				<div class="distance-warning warning-no-face">
					⚠️ No face detected. Please position yourself in front of the camera.
				</div>
			{:else if displayDistanceStatus === 'perfect'}
				<div class="distance-warning warning-perfect">
					✅ Perfect distance! You are at the optimal position (130cm).
				</div>
			{/if}

			<button
				on:click={startTest}
				disabled={!visionReady}
				class="start-button {visionReady ? 'enabled' : 'disabled'}"
			>
				{visionReady ? 'Start Test' : 'Waiting for Vision Ready...'}
			</button>

		{:else if testEndedDueToNoFace}
			<!-- Test Ended Screen -->
			<h1>Test Ended</h1>
			<p class="subtitle">Face or distance was not detected during the test.</p>
			<button
				on:click={() => {
					testEndedDueToNoFace = false;
				}}
				class="start-button enabled"
			>
				Try Again
			</button>

		{:else if !submitted}

			<!-- Active Test Screen -->
			{#if apiError}
				<p class="api-error">{apiError}</p>
			{/if}

			<!-- Distance Warning During Test -->
			{#if displayDistanceStatus === 'too_near'}
				<div class="game-distance-warning warning-near">
					⚠️ Too near! Move back to 130cm
				</div>
			{:else if displayDistanceStatus === 'too_far'}
				<div class="game-distance-warning warning-far">
					⚠️ Too far! Move closer to 130cm
				</div>
			{:else if displayDistanceStatus === 'no_face'}
				<div class="game-distance-warning warning-no-face">
					⚠️ No face detected
				</div>
			{/if}

								<!-- Available Caps -->

				<div class="caps-panel">

					<h2 class="section-title">
						Tap to Select
					</h2>

					<div class="caps-grid">

						{#each availableCaps as cap}

							<button
								class="cap-button"
								on:click={() => addCapByClick(cap.id)}
								aria-label={"Select cap " + cap.id}
							>

								<div
									class="color-cap cap-swatch"
									style="--cap-color: {cap.hex}"
								></div>

								<p class="cap-label">
									{#if cap.id === startAnchor?.id}
										START
									{:else if cap.id === endAnchor?.id}
										END
									{:else}
										{cap.id}
									{/if}
								</p>

							</button>

						{/each}

					</div>

				</div>

				{#if validationMessage}
					<p class="validation-message">{validationMessage}</p>
				{/if}
				<p class="progress-text">Selected {selectedOrder.length} / {totalCaps} caps</p>



				<!-- Selected Order -->

				<div class="caps-panel selected-panel">

					<h2 class="section-title">
						Selected Order
					</h2>

					{#if selectedOrder.length > 0}

						<div class="selected-grid">

							{#each selectedOrder as cap, index}

								<button
									class="color-cap selected-cap"
									style="--cap-color: {cap.hex}"
									on:click={() => removeCapFromSelected(cap.id)}
									on:keydown={(e) => handleCapKeyDown(e, cap.id)}
									aria-label={"Remove cap " + cap.id}
								>

									<span class="selected-cap-label">
										{cap.id}
									</span>

								</button>

							{/each}

						</div>

						<p class="hint-text">
							Tap a selected cap to remove it
						</p>

					{:else}

						<p class="empty-selection">
							No caps selected yet
						</p>

					{/if}

				</div>

				

				

			{:else}

				<!-- Results -->

				<div class="hue-results-card">

					<h2 class="results-title">
						📊 Test Results
					</h2>

					<div class="result-metrics">

						<!-- Accuracy -->

						<div class="result-metric-card">

							<h3>
								Accuracy
							</h3>

							<p class="metric-value">
								{accuracy.toFixed(
									1
								)}
								%
							</p>

						</div>

						<!-- TES -->

						<div class="result-metric-card">

							<h3>
								TES Score
							</h3>

							<p class="metric-value">
								{tes}
							</p>

						</div>

						<!-- Diagnosis -->

						<div class="result-metric-card diagnosis-card">

							<h3>
								Result
							</h3>

							<p class="diagnosis-value">
								{diagnosis}
							</p>

						</div>

					</div>

					<!-- Selected vs Correct Comparison -->

					<div class="result-comparison">
						<div class="result-order-stack">

							<!-- Selected Order -->

							<div class="result-order-panel">

								<h4
									class="text-lg md:text-xl font-semibold mb-3 text-center text-gray-700"
								>
									Your Selection
								</h4>

								<div class="result-order-row">

									{#each currentOrder as cap}

										<div class="result-cap-item">

											<div
												class="color-cap result-cap"
												style="--cap-color: {cap.hex}"
											></div>

											<p class="result-cap-label">
												{cap.id}
											</p>

										</div>

									{/each}

								</div>

							</div>

							<!-- Correct Order -->

							<div class="result-order-panel">

								<h4
									class="text-lg md:text-xl font-semibold mb-3 text-center text-gray-700"
								>
									Correct Order
								</h4>

								<div class="result-order-row">

									{#each correctOrder as cap}

										<div class="result-cap-item">

											<div
												class="color-cap result-cap"
												style="--cap-color: {cap.hex}"
											></div>

											<p class="result-cap-label">
												{cap.id}
											</p>

										</div>

									{/each}

								</div>

							</div>

						</div>

					</div>

					<div class="button-group">
						<button class="reset-button" on:click={resetTest}>
							🔄 Retake Test
						</button>
						<a href="/" class="home-button">🏠 Back to Home</a>
					</div>

				</div>

			{/if}
	</div>
</div>

<style>
	.content-wrapper {
		width: min(980px, 94vw);
		min-height: min(780px, 90vh);
		
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		padding: 40px 24px;
		margin: 24px auto;
		border-radius: 36px;
		background: #ffffff;
		box-shadow: 0 18px 45px rgba(15, 23, 42, 0.12);
		box-sizing: border-box;
		overflow: auto;
		text-align: center;
	}

	.circular-container {
		width: 100%;
		min-height: 100vh;
		display: flex;
		align-items: center;
		justify-content: center;
		background: #f8fafc;
	}

	h1 {
		font-size: 2rem;
		font-weight: 700;
		color: #333;
	}

	.subtitle {
		font-size: 1rem;
		color: #666;
	}

	.vision-status {
		display: flex;
		flex-direction: column;
		gap: 8px;
		background: white;
		padding: 16px;
		border-radius: 12px;
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
	}

	.status-item {
		display: flex;
		justify-content: space-between;
		align-items: center;
	}

	.status-label {
		font-size: 14px;
		font-weight: 600;
		color: #374151;
	}

	.status-value {
		font-size: 14px;
		font-weight: 600;
		padding: 4px 12px;
		border-radius: 8px;
	}

	.status-value.connected {
		background: #d1fae5;
		color: #059669;
	}

	.status-value.disconnected {
		background: #fee2e2;
		color: #dc2626;
	}

	.status-value.ready {
		background: #d1fae5;
		color: #059669;
	}

	.status-value.not-ready {
		background: #fee2e2;
		color: #dc2626;
	}

	.distance-warning {
		background: #fff3cd;
		border: 2px solid #ffc107;
		border-radius: 8px;
		padding: 12px 16px;
		font-size: 14px;
		font-weight: 600;
		text-align: center;
		margin-bottom: 16px;
	}

	.distance-warning.warning-near {
		background: #fee2e2;
		border-color: #ef4444;
		color: #dc2626;
	}

	.distance-warning.warning-far {
		background: #fee2e2;
		border-color: #ef4444;
		color: #dc2626;
	}

	.distance-warning.warning-no-face {
		background: #fef3c7;
		border-color: #f59e0b;
		color: #d97706;
	}

	.distance-warning.warning-perfect {
		background: #d1fae5;
		border-color: #10b981;
		color: #059669;
	}

	.game-distance-warning {
		background: rgba(255, 255, 255, 0.95);
		border: 2px solid #ffc107;
		border-radius: 8px;
		padding: 8px 12px;
		font-size: 12px;
		font-weight: 600;
		text-align: center;
		margin-bottom: 12px;
		animation: pulse 2s infinite;
	}

	.game-distance-warning.warning-near {
		background: rgba(254, 226, 226, 0.95);
		border-color: #ef4444;
		color: #dc2626;
	}

	.game-distance-warning.warning-far {
		background: rgba(254, 226, 226, 0.95);
		border-color: #ef4444;
		color: #dc2626;
	}

	.game-distance-warning.warning-no-face {
		background: rgba(254, 243, 199, 0.95);
		border-color: #f59e0b;
		color: #d97706;
	}

	@keyframes pulse {
		0%, 100% {
			opacity: 1;
		}
		50% {
			opacity: 0.7;
		}
	}

	.start-button {
		padding: 12px 24px;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		transition: all 0.2s;
		border: none;
	}

	.start-button.enabled {
		background: #3b82f6;
		color: white;
	}

	.start-button.enabled:hover {
		background: #2563eb;
	}

	.start-button.disabled {
		background: #9ca3af;
		color: white;
		cursor: not-allowed;
	}

	.button-group {
		display: flex;
		gap: 12px;
		justify-content: center;
		align-items: center;
		margin-top: 20px;
	}

	.reset-button {
		padding: 12px 24px;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		transition: all 0.2s;
		border: none;
		background: #3b82f6;
		color: white;
	}

	.reset-button:hover {
		background: #2563eb;
	}

	.home-button {
		padding: 12px 24px;
		background: #6b7280;
		color: white;
		text-decoration: none;
		border: none;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		transition: background 0.2s;
		display: inline-block;
	}

	.home-button:hover {
		background: #4b5563;
	}

	.hue-results-card {
		width: min(880px, 94vw);
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 24px;
		padding: 28px;
		border-radius: 28px;
		background: #ffffff;
		box-shadow: 0 14px 34px rgba(15, 23, 42, 0.12);
		box-sizing: border-box;
		text-align: center;
	}

	.results-title {
		font-size: 2rem;
		font-weight: 800;
		color: #111827;
		margin: 0;
		text-align: center;
	}

	.result-metrics {
		display: flex;
		justify-content: center;
		align-items: stretch;
		gap: 18px;
		width: 100%;
		flex-wrap: wrap;
	}

	.result-metric-card {
		flex: 1 1 200px;
		min-width: 190px;
		max-width: 260px;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 10px;
		padding: 24px 18px;
		border-radius: 22px;
		background: #f8fafc;
		box-shadow: inset 0 0 0 1px rgba(15, 23, 42, 0.07);
		text-align: center;
	}

	.result-metric-card h3 {
		font-size: 1.05rem;
		font-weight: 800;
		color: #374151;
		margin: 0;
	}

	.metric-value {
		font-size: 2.4rem;
		font-weight: 900;
		color: #2563eb;
		line-height: 1;
		margin: 0;
	}

	.diagnosis-card {
		background: #ecfdf5;
	}

	.diagnosis-card h3 {
		color: #065f46;
	}

	.diagnosis-value {
		font-size: 1.35rem;
		font-weight: 900;
		color: #047857;
		line-height: 1.2;
		margin: 0;
	}

	.result-comparison {
		width: min(900px, 94vw);
		margin: 0 auto 28px;
	}

	.result-order-stack {
		display: flex;
		flex-direction: column;
		gap: 18px;
	}

	.result-order-panel {
		background: #f9fafb;
		border-radius: 20px;
		padding: 20px;
		box-shadow: inset 0 0 0 1px rgba(15, 23, 42, 0.06);
	}

	.result-order-row {
		display: flex;
		flex-direction: row;
		flex-wrap: nowrap;
		justify-content: center;
		align-items: flex-start;
		gap: 14px;
		overflow-x: auto;
		padding: 6px 4px 10px;
	}

	.result-cap-item {
		display: flex;
		flex: 0 0 auto;
		flex-direction: column;
		align-items: center;
		gap: 6px;
		min-width: 64px;
	}

	.result-cap-label {
		font-size: 1rem;
		font-weight: 800;
		color: #111827;
		margin: 0;
		text-align: center;
	}

	.api-error,
	.validation-message {
		width: min(720px, 92vw);
		padding: 12px 16px;
		border-radius: 10px;
		font-weight: 700;
		text-align: center;
	}

	.api-error {
		background: #fee2e2;
		color: #b91c1c;
		border: 1px solid #fca5a5;
	}

	.validation-message {
		background: #fef3c7;
		color: #92400e;
		border: 1px solid #fbbf24;
		margin: -10px 0 12px;
	}

	.progress-text {
		font-size: 1rem;
		font-weight: 700;
		color: #374151;
		margin: -8px 0 18px;
	}

	.caps-panel {
		width: min(720px, 92vw);
		background: #ffffff;
		border-radius: 20px;
		box-shadow: 0 12px 30px rgba(15, 23, 42, 0.12);
		padding: 24px;
		margin-bottom: 24px;
	}

	.selected-panel {
		width: min(640px, 92vw);
	}

	.section-title {
		font-size: 1.6rem;
		font-weight: 700;
		text-align: center;
		margin: 0 0 18px;
		color: #111827;
	}

	.caps-grid,
	.selected-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(90px, 1fr));
		gap: 18px;
		justify-items: center;
		align-items: start;
	}

	.selected-grid {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		margin-bottom: 12px;
	}

	.cap-button {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 10px;
		width: 92px;
		padding: 8px;
		border: 0;
		border-radius: 16px;
		background: transparent;
		cursor: pointer;
		transition: transform 0.18s ease, box-shadow 0.18s ease;
	}

	.cap-button:hover,
	.cap-button:focus-visible {
		transform: translateY(-3px) scale(1.03);
		outline: none;
	}

	.cap-swatch,
	.selected-cap,
	.result-cap {
		background: var(--cap-color);
		border-radius: 50%;
		box-shadow: 0 10px 20px rgba(15, 23, 42, 0.22), inset 0 0 0 4px rgba(255, 255, 255, 0.9);
		border: 2px solid rgba(17, 24, 39, 0.12);
	}

	.cap-swatch {
		width: 72px;
		height: 72px;
	}

	.selected-cap {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 72px;
		height: 72px;
		border: 0;
		cursor: pointer;
	}

	.result-cap {
		width: 56px;
		height: 56px;
	}

	.cap-label,
	.selected-cap-label {
		font-size: 1.05rem;
		font-weight: 800;
		color: #111827;
		line-height: 1;
		text-align: center;
	}

	.selected-cap-label {
		padding: 6px 9px;
		border-radius: 999px;
		background: rgba(255, 255, 255, 0.82);
		box-shadow: 0 2px 6px rgba(15, 23, 42, 0.16);
	}

	.hint-text,
	.empty-selection {
		font-size: 0.95rem;
		color: #6b7280;
		text-align: center;
		margin: 10px 0 0;
	}

	.empty-selection {
		font-style: italic;
	}

	.color-cap {
		background: var(--cap-color);
	}


</style>