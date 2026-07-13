<script lang="ts">
	import IshiharaPlate from '$lib/components/IshiharaPlate.svelte';
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { colorVisionApi } from '$lib/services/mcpClient';
	import { connectWebSocket, onToolEvent, type McpToolEvent } from '$lib/services/wsClient';

	const ISHIHARA_TOOLS = new Set([
		'restart_ishihara_test',
		'initialize_ishihara_session',
		'get_ishihara_plate',
		'submit_ishihara_answer',
		'get_ishihara_results'
	]);

	type PlateResult = {
		plateNumber: number;
		expected: string;
		userAnswer: string;
		correct: boolean;
	};

	type IshiharaResultPayload = {
		score?: number;
		accuracy?: number;
		answeredQuestions?: number;
		unansweredQuestions?: number;
		diagnosis?: string;
		inference?: string;
		recommendation?: string;
		plates?: PlateResult[];
	};

	let suiteMode = false;
	let sessionId = '';
	let totalPlates = 6;
	let currentPlateIndex = 0;
	let currentNumber = 0;
	let userAnswers: string[] = [];
	let plateResults: PlateResult[] = [];
	let answer = '';
	let showAnswer = false;
	let testCompleted = false;
	let testStarted = false;
	let apiError = '';

	let visionReady = true;
	let wsConnected = false;
	let testEndedDueToNoFace = false;
	type DistanceStatus = 'no_face' | 'no_distance' | 'too_near' | 'too_far' | 'perfect';
	let displayDistanceStatus = 'perfect' as DistanceStatus;

	let score = 0;
	let resultText = '';
	let inference = '';
	let recommendation = '';
	let answeredCount = 0;
	let unansweredCount = 0;

	onMount(() => {
		suiteMode = $page.url.searchParams.get('suite') === 'true';
		connectWebSocket();
		return onToolEvent(handleToolEvent);
	});

	function handleToolEvent(msg: McpToolEvent) {
		if (!ISHIHARA_TOOLS.has(msg.tool)) return;
		const payload = msg.payload;
		if (!payload) return;

		if (typeof payload.error === 'string') {
			if (!sessionId || msg.sessionId === sessionId) apiError = payload.error;
			return;
		}

		switch (msg.tool) {
			case 'restart_ishihara_test':
				resetTest();
				break;
			case 'initialize_ishihara_session': {
				const id = payload.sessionId;
				if (typeof id !== 'string') break;
				resetTest();
				sessionId = id;
				totalPlates = Number(payload.totalPlates) || 6;
				currentPlateIndex = 0;
				currentNumber = Number(payload.number);
				testStarted = true;
				break;
			}
			case 'get_ishihara_plate':
				if (msg.sessionId !== sessionId) return;
				if (payload.finished) {
					testCompleted = true;
					return;
				}
				currentPlateIndex = Number(payload.plateNumber) - 1;
				currentNumber = Number(payload.number);
				totalPlates = Number(payload.totalPlates) || totalPlates;
				break;
			case 'submit_ishihara_answer':
				if (msg.sessionId !== sessionId) return;
				answer = '';
				showAnswer = false;
				if (payload.finished) {
					testCompleted = true;
				} else if (payload.nextNumber !== undefined) {
					currentPlateIndex = Number(payload.nextPlateNumber) - 1;
					currentNumber = Number(payload.nextNumber);
				}
				break;
			case 'get_ishihara_results':
				if (msg.sessionId !== sessionId) return;
				applyResults(payload as IshiharaResultPayload);
				break;
		}
	}

	function applyResults(payload: IshiharaResultPayload) {
		testCompleted = true;
		plateResults = payload.plates ?? [];
		userAnswers = plateResults.map((p) => p.userAnswer);
		answeredCount = Number(payload.answeredQuestions) || plateResults.filter((p) => p.userAnswer.trim().length > 0).length;
		unansweredCount = Number(payload.unansweredQuestions) || Math.max(totalPlates - answeredCount, 0);

		const receivedScore = Number(payload.score ?? payload.accuracy);
		score = Number.isFinite(receivedScore) ? receivedScore : calculateScoreFromPlateResults();
		resultText = payload.diagnosis ?? getDiagnosisFromScore(calculateScore());
		inference = payload.inference ?? '';
		recommendation = payload.recommendation ?? '';
	}

	function resetTest() {
		sessionId = '';
		currentPlateIndex = 0;
		currentNumber = 0;
		userAnswers = [];
		plateResults = [];
		testCompleted = false;
		testStarted = false;
		testEndedDueToNoFace = false;
		answer = '';
		showAnswer = false;
		apiError = '';
		score = 0;
		resultText = '';
		inference = '';
		recommendation = '';
		answeredCount = 0;
		unansweredCount = 0;
	}

	async function startTest() {
		if (!visionReady) return;
		apiError = '';
		try {
			await colorVisionApi.initializeSession('ishihara');
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to start test';
		}
	}

	async function handleEnterKey(event: KeyboardEvent) {
		if (event.key !== 'Enter' || !sessionId) return;

		const trimmed = answer.trim();
		userAnswers[currentPlateIndex] = trimmed;

		try {
			const result = await colorVisionApi.submitIshiharaAnswer(sessionId, trimmed);
			if ((result as { finished?: boolean }).finished) {
				const analysis = await colorVisionApi.getAnalysis('ishihara', sessionId);
				applyResults(analysis as IshiharaResultPayload);
			}
		} catch (error) {
			apiError = error instanceof Error ? error.message : 'Failed to submit answer';
		}
	}

	function calculateScoreFromPlateResults() {
		if (!plateResults.length && !totalPlates) return 0;
		const correct = plateResults.filter((plate) => plate.correct).length;
		const denominator = totalPlates || plateResults.length;
		return Math.round((correct / denominator) * 100);
	}

	function calculateScore() {
		const localScore = calculateScoreFromPlateResults();
		return localScore || score || 0;
	}

	function getDiagnosisFromScore(value: number) {
		return value >= 80 ? 'Normal Color Vision' : 'Possible Color Vision Deficiency';
	}

	function getResultText() {
		return resultText || getDiagnosisFromScore(calculateScore());
	}

	async function resetAndRestart() {
		if (sessionId) {
			try {
				await colorVisionApi.restart('ishihara', sessionId);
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
		<!-- Intro Screen -->
		<h1>Ishihara Color Vision Test</h1>
		<p class="subtitle">Color vision test with Ishihara plates</p>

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

	{:else if !testCompleted}
		<!-- Active Test Screen -->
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

		<div class="plate-info">
			<span>Plate {currentPlateIndex + 1} / {totalPlates}</span>
		</div>

		{#if apiError}
			<p class="api-error">{apiError}</p>
		{/if}

		<IshiharaPlate
			number={currentNumber}
			showAnswer={showAnswer}
		/>

		<input
			type="text" style="background-color: white;"
			bind:value={answer}
			placeholder="Enter the number you see (Press Enter to continue)"
			on:keydown={handleEnterKey}
		/>

	{:else}
		<!-- Results Screen -->
		<h1>Test Results</h1>

		<div class="results-container">
			<div class="score-display">
				<p class="score">{calculateScore()}%</p>
				<p class="result-text">{getResultText()}</p>
				<p class="answer-counts">
					Answered: {answeredCount || plateResults.length} / {totalPlates}
					{#if unansweredCount > 0}
						<span> • Unanswered: {unansweredCount}</span>
					{/if}
				</p>
			</div>

			<div class="answers-summary">
				{#each plateResults as plate}
					<div class="answer-item">
						<span class="plate-num">Plate {plate.plateNumber}:</span>
						<span class="expected">Expected: {plate.expected}</span>
						<span class="user-ans">Your answer: {plate.userAnswer || 'No answer'}</span>
						{#if plate.correct}
							<span class="correct">✓</span>
						{:else}
							<span class="incorrect">✗</span>
						{/if}
					</div>
				{/each}
			</div>

			<div class="button-group">
				<button on:click={resetAndRestart} class="retake-button">
					🔄 Retake Test
				</button>
				{#if suiteMode}
					<a href="/tritan?suite=true" class="home-button">Next Test →</a>
				{:else}
					<a href="/" class="home-button">🏠 Back to Home</a>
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
		padding: 40px 24px;
		margin: 24px auto;
		border-radius: 36px;
		background: #ffffff;
		box-shadow: 0 18px 45px rgba(15, 23, 42, 0.12);
		box-sizing: border-box;
		text-align: center;
	}

	h1 {
		font-size: 2rem;
		font-weight: 700;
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

	input {
		width: 250px;
		padding: 12px;
		border: 1px solid #ccc;
		border-radius: 10px;
		font-size: 16px;
		text-align: center;
	}

	.plate-info {
		font-size: 1.2rem;
		font-weight: 600;
		color: #666;
		margin-bottom: 10px;
	}

	.results-container {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 20px;
		width: 100%;
		max-width: 500px;
	}

	.score-display {
		text-align: center;
	}

	.score {
		font-size: 3rem;
		font-weight: 700;
		color: #3b82f6;
	}

	.result-text {
		font-size: 1.2rem;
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
		padding: 10px;
		background: white;
		border-radius: 8px;
		box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
	}

	.plate-num {
		font-weight: 600;
	}

	.expected {
		color: #666;
		font-size: 0.9rem;
	}

	.user-ans {
		color: #333;
		font-size: 0.9rem;
	}

	.correct {
		color: #10b981;
		font-weight: 700;
	}

	.incorrect {
		color: #ef4444;
		font-weight: 700;
	}

	.retake-button {
		padding: 12px 24px;
		background: #3b82f6;
		color: white;
		border: none;
		border-radius: 8px;
		font-size: 16px;
		font-weight: 600;
		cursor: pointer;
		transition: background 0.2s;
	}

	.retake-button:hover {
		background: #2563eb;
	}

	.button-group {
		display: flex;
		gap: 12px;
		justify-content: center;
		align-items: center;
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

	.api-error {
		color: #dc2626;
		font-weight: 600;
	}
</style>