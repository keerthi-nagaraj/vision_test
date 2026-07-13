<script lang="ts">
	import TritanPlate from '$lib/components/TritanPlate.svelte';
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { colorVisionApi } from '$lib/services/mcpClient';
	import { connectWebSocket, onToolEvent, type McpToolEvent } from '$lib/services/wsClient';

	const TRITAN_TOOLS = new Set([
		'restart_tritan_test',
		'initialize_tritan_session',
		'get_tritan_round',
		'submit_tritan_answer',
		'get_tritan_results'
	]);

	const TOTAL_ROUNDS = 6;

	interface TestResult {
		round: number;
		target: string;
		response: string;
		correct: boolean;
	}

	let suiteMode = false;
	let sessionId = '';
	let round = 0;
	let currentShape = '';
	let answer = '';
	let completed = false;
	let showAnswer = false;
	let results: TestResult[] = [];
	let testStarted = false;
	let apiError = '';

	let score = 0;
	let diagnosis = '';

	let visionReady = true;
	let wsConnected = false;
	let testEndedDueToNoFace = false;
	let displayDistanceStatus: 'no_face' | 'no_distance' | 'too_near' | 'too_far' | 'perfect' = 'perfect';

	onMount(() => {
		suiteMode = $page.url.searchParams.get('suite') === 'true';
		connectWebSocket();
		return onToolEvent(handleToolEvent);
	});

	function handleToolEvent(msg: McpToolEvent) {
		if (!TRITAN_TOOLS.has(msg.tool)) return;
		const payload = msg.payload;
		if (!payload) return;

		if (typeof payload.error === 'string') {
			if (!sessionId || msg.sessionId === sessionId) apiError = payload.error;
			return;
		}

		switch (msg.tool) {
			case 'restart_tritan_test':
				resetTest();
				break;
			case 'initialize_tritan_session': {
				const id = payload.sessionId;
				if (typeof id !== 'string') break;
				resetTest();
				sessionId = id;
				round = 0;
				currentShape = String(payload.shape);
				testStarted = true;
				break;
			}
			case 'get_tritan_round':
				if (msg.sessionId !== sessionId) return;
				if (payload.finished) {
					completed = true;
					return;
				}
				round = Number(payload.roundNumber) - 1;
				currentShape = String(payload.shape);
				break;
			case 'submit_tritan_answer':
				if (msg.sessionId !== sessionId) return;
				answer = '';
				showAnswer = false;
				if (payload.finished) {
					completed = true;
				} else if (payload.nextShape !== undefined) {
					round = Number(payload.nextRoundNumber) - 1;
					currentShape = String(payload.nextShape);
				}
				break;
			case 'get_tritan_results':
				if (msg.sessionId !== sessionId) return;
				completed = true;
				score = Number(payload.score);
				diagnosis = String(payload.diagnosis);
				results = ((payload.rounds as TestResult[]) ?? []).map((r, i) => ({
					round: i,
					target: r.target,
					response: r.response,
					correct: r.correct
				}));
				break;
		}
	}

	function resetTest() {
		sessionId = '';
		round = 0;
		currentShape = '';
		answer = '';
		completed = false;
		showAnswer = false;
		results = [];
		testStarted = false;
		testEndedDueToNoFace = false;
		apiError = '';
		score = 0;
		diagnosis = '';
	}

	async function startTest() {
		if (!visionReady) return;
		apiError = '';
		try {
			await colorVisionApi.initializeSession('tritan');
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to start test';
		}
	}

	async function handleKey(e: KeyboardEvent) {
		if (e.key !== 'Enter' || !sessionId || !answer.trim()) return;

		const userAnswer = answer.trim();
		try {
			const result = await colorVisionApi.submitTritanAnswer(sessionId, userAnswer);
			const payload = result as {
				correct: boolean;
				target: string;
				finished?: boolean;
			};
			results = [
				...results,
				{
					round,
					target: payload.target,
					response: userAnswer,
					correct: payload.correct
				}
			];
			if (payload.finished) {
				await colorVisionApi.getAnalysis('tritan', sessionId);
			}
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to submit answer';
		}
	}

	function calculateScore() {
		return score || (results.length ? Math.round((results.filter((r) => r.correct).length / results.length) * 100) : 0);
	}

	function getDiagnosis() {
		return diagnosis || 'Strong Tritan Deficiency';
	}

	async function resetAndRestart() {
		if (sessionId) {
			try {
				await colorVisionApi.restart('tritan', sessionId);
			} catch {
				resetTest();
			}
		} else {
			resetTest();
		}
	}
</script>

<div class="container">
	{#if !testStarted && !testEndedDueToNoFace}
		<h1>Tritan Color Vision Test</h1>
		<p class="subtitle">Color vision test with tritan plates</p>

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

		{#if displayDistanceStatus === 'perfect'}
			<div class="distance-warning warning-perfect">
				✅ Perfect distance! You are at the optimal position (130cm).
			</div>
		{/if}

		{#if apiError}
			<p class="api-error">{apiError}</p>
		{/if}

		<button
			on:click={startTest}
			disabled={!visionReady}
			class="start-button {visionReady ? 'enabled' : 'disabled'}"
		>
			{visionReady ? 'Start Test' : 'Waiting for Vision Ready...'}
		</button>

	{:else if testEndedDueToNoFace}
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

	{:else if !completed}
		<h2>Round {round + 1} / {TOTAL_ROUNDS}</h2>

		{#if apiError}
			<p class="api-error">{apiError}</p>
		{/if}

		<TritanPlate shape={currentShape} showAnswer={showAnswer} />

		<input
			class="input"
			style="background-color: white; border: 2px solid black;"
			bind:value={answer}
			placeholder="Type shape and press Enter"
			on:keydown={handleKey}
		/>
	{:else}
		<h1>🎉 Tritan Test Results</h1>

		<div class="results-container">
			<div class="score-display">
				<p class="score">{calculateScore()}%</p>
				<p class="result-text">{getDiagnosis()}</p>
				<p class="correct-count">
					{results.filter((r) => r.correct).length} / {results.length} Correct
				</p>
			</div>

			<div class="answers-summary">
				{#each results as result, i}
					<div class="answer-item {result.correct ? 'correct' : 'incorrect'}">
						<div class="answer-info">
							<span class="round">Round {i + 1}</span>
							<span class="target">Target: {result.target}</span>
							<span class="user-ans">Your answer: {result.response}</span>
						</div>
						<div class="answer-status">
							{#if result.correct}
								<span class="status correct">✓</span>
							{:else}
								<span class="status incorrect">✗</span>
							{/if}
						</div>
					</div>
				{/each}
			</div>

			<div class="button-group">
				<button class="retake-button" on:click={resetAndRestart}>🔄 Retake Test</button>
				{#if suiteMode}
					<a href="/hue?suite=true" class="home-button">Next Test →</a>
				{:else}
					<a href="/colorvision" class="home-button">🏠 Back to Color Vision</a>
				{/if}
			</div>
		</div>
	{/if}
</div>

<style>
	.container {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 20px;
		width: min(980px, 94vw);
		min-height: min(780px, 90vh);
		margin: 24px auto;
		border-radius: 36px;
		background: #ffffff;
		box-shadow: 0 18px 45px rgba(15, 23, 42, 0.12);
		box-sizing: border-box;
		text-align: center;
		font-family: sans-serif;
		padding: 40px 24px;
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
		margin: 0 auto 16px;
		max-width: 320px;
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

	.status-value.connected,
	.status-value.ready {
		background: #d1fae5;
		color: #059669;
	}

	.status-value.disconnected,
	.status-value.not-ready {
		background: #fee2e2;
		color: #dc2626;
	}

	.distance-warning {
		border-radius: 8px;
		padding: 12px 16px;
		font-size: 14px;
		font-weight: 600;
		margin-bottom: 16px;
	}

	.distance-warning.warning-perfect {
		background: #d1fae5;
		border: 2px solid #10b981;
		color: #059669;
	}

	.start-button {
		padding: 12px 24px;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		border: none;
	}

	.start-button.enabled {
		background: #3b82f6;
		color: white;
	}

	.start-button.disabled {
		background: #9ca3af;
		color: white;
		cursor: not-allowed;
	}

	.input {
		width: 420px;
		max-width: 100%;
		padding: 12px;
		margin-top: 10px;
	}

	.results-container {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 20px;
		width: 100%;
		max-width: 500px;
		margin: 0 auto;
	}

	.score-display {
		text-align: center;
		background: white;
		padding: 20px;
		border-radius: 12px;
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
		width: 100%;
	}

	.score {
		font-size: 3rem;
		font-weight: 700;
		color: #3b82f6;
		margin: 10px 0;
	}

	.result-text {
		font-size: 1.2rem;
		color: #666;
	}

	.correct-count {
		font-size: 1rem;
		color: #666;
	}

	.answers-summary {
		display: flex;
		flex-direction: column;
		gap: 10px;
		width: 100%;
	}

	.answer-item {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 12px;
		background: white;
		border-radius: 8px;
		box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
	}

	.answer-item.correct {
		background: #ecfdf5;
	}

	.answer-item.incorrect {
		background: #fef2f2;
	}

	.answer-info {
		display: flex;
		flex-direction: column;
		gap: 4px;
		text-align: left;
	}

	.round {
		font-weight: 600;
	}

	.target,
	.user-ans {
		font-size: 0.9rem;
		color: #666;
	}

	.status.correct {
		color: #10b981;
		font-size: 1.5rem;
		font-weight: 700;
	}

	.status.incorrect {
		color: #ef4444;
		font-size: 1.5rem;
		font-weight: 700;
	}

	.button-group {
		display: flex;
		gap: 12px;
		justify-content: center;
		flex-wrap: wrap;
	}

	.retake-button,
	.home-button {
		padding: 12px 24px;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		border: none;
	}

	.retake-button {
		background: #3b82f6;
		color: white;
	}

	.home-button {
		background: #6b7280;
		color: white;
		text-decoration: none;
		display: inline-block;
	}

	.api-error {
		color: #dc2626;
		font-weight: 600;
	}
</style>
