<script lang="ts">
	import { onMount, onDestroy } from "svelte";
	import { visualAcuityApi } from "$lib/services/mcpClient";
	import {
		connectWebSocket,
		onToolEvent,
		wsConnected,
		type McpToolEvent,
	} from "$lib/services/wsClient";
	import type { CurrentTarget, TestResult } from "$lib/types/visualAcuity";

	export let suiteMode = false;

	const TOTAL_QUESTIONS = 15;

	let sessionId = "";
	let currentTarget: CurrentTarget | null = null;
	let currentProgress = 1;
	let answerInput = "";
	let testFinished = false;
	let testStarted = false;
	let testResult: TestResult | null = null;
	let resultsPage: "score" | "analysis" = "score";
	let loadingRecommendations = false;
	let recommendationError = "";
	let apiError = "";

	let visionReady = true;
	let testEndedDueToNoFace = false;
	let introStep: "title" | "instructions" = "title";
	let displayDistanceStatus:
		| "no_face"
		| "no_distance"
		| "too_near"
		| "too_far"
		| "perfect" = "perfect";

	// The page is a template rendered from broadcast MCP tool events: every tool
	// call (from this UI or an external MCP client) is broadcast by the backend,
	// and this handler fills the UI state from the event payload. Local MCP calls
	// only trigger tools — they never render their responses directly.
	function handleToolEvent(msg: McpToolEvent) {
		const payload = msg.payload;
		if (!payload || typeof payload.error === "string") return;

		switch (msg.tool) {
			case "restart_test": {
				// Voice/agent-driven "restart"/"replay the test" — jump straight
				// to the instructions screen, not the title screen, and don't
				// start generating questions until "start test" is said.
				restartToInstructions();
				break;
			}
			case "initialize_test_session": {
				const id = payload.sessionId;
				if (
					typeof id === "string" &&
					(id !== sessionId || !testStarted)
				) {
					resetTest();
					sessionId = id;
					testStarted = true;
					void requestQuestion(id);
				}
				break;
			}
			case "get_question": {
				if (msg.sessionId !== sessionId || testFinished) return;
				if (payload.finished) {
					void finishTest();
					return;
				}
				const questionNumber = payload.questionNumber as number;
				if (currentTarget && currentProgress === questionNumber) return; // duplicate event
				currentProgress = questionNumber;
				currentTarget = {
					display: String(payload.display),
					size: Number(payload.size),
					sizeGroup: payload.sizeGroup as CurrentTarget["sizeGroup"],
					shownAt: Date.now(),
				};
				answerInput = "";
				break;
			}
			case "submit_answer": {
				if (msg.sessionId !== sessionId || testFinished) return;
				answerInput = "";
				if (payload.finished) {
					void finishTest();
				} else {
					void requestQuestion(sessionId);
				}
				break;
			}
			case "complete_test":
			case "get_results": {
				if (msg.sessionId !== sessionId) return;
				testFinished = true;
				loadingRecommendations = false;
				testResult = payload as unknown as TestResult;
				break;
			}
			case "get_vision_analysis": {
				// Previously had no handler at all, so asking for the AI
				// analysis never navigated anywhere in the browser UI. Now:
				// merge the analysis fields into the existing result (or
				// build a minimal one if analysis was requested before
				// get_results/complete_test) and flip to the analysis page.
				if (msg.sessionId !== sessionId) return;
				testFinished = true;
				loadingRecommendations = false;
				recommendationError = "";

				const visionCategory = payload.visionCategory as string;
				const recommendations = payload.recommendations as string[];
				const overallAccuracy = payload.overallAccuracy as number;

				if (testResult) {
					testResult = {
						...testResult,
						visionCategory,
						recommendations,
						overallAccuracy,
					};
				} else {
					testResult = {
						sessionId,
						totalQuestions: 0,
						correctAnswers: 0,
						incorrectAnswers: 0,
						overallAccuracy,
						large: { total: 0, correct: 0, incorrect: 0, accuracy: 0 },
						medium: { total: 0, correct: 0, incorrect: 0, accuracy: 0 },
						small: { total: 0, correct: 0, incorrect: 0, accuracy: 0 },
						averageResponseTime: 0,
						visionCategory,
						recommendations,
						timestamp: new Date().toISOString(),
					} as unknown as TestResult;
				}

				resultsPage = "analysis";
				break;
			}
		}
	}

	// Resets the entire test state back to its initial values, clearing UI flags.
	function resetTest() {
		sessionId = "";
		currentTarget = null;
		currentProgress = 1;
		answerInput = "";
		testFinished = false;
		testStarted = false;
		testResult = null;
		resultsPage = "score";
		loadingRecommendations = false;
		recommendationError = "";
		apiError = "";
		testEndedDueToNoFace = false;
		displayDistanceStatus = "perfect";
		introStep = "title";
	}

	// Used by both the "Retake Test" button and the restart_test tool event:
	// resets everything, then goes straight to the instructions screen
	// instead of the title screen. Does NOT start the test — only "Start
	// Test" (startTest()) generates questions.
	function restartToInstructions() {
		resetTest();
		introStep = "instructions";
	}

	// Asks the backend for the current question; the question renders when its
	// broadcast arrives over the WebSocket (handleToolEvent).
	async function requestQuestion(id: string) {
		try {
			await visualAcuityApi.getQuestion(id);
		} catch (error) {
			apiError =
				error instanceof Error
					? error.message
					: "Failed to load question";
		}
	}

	// Starts a new session; the UI state and first question are filled in by the
	// WebSocket broadcasts that the tool calls produce.
	async function startTest() {
		apiError = "";
		resetTest();

		try {
			await visualAcuityApi.initializeTestSession();
			console.log("Visual Acuity Test started");
		} catch (error) {
			apiError =
				error instanceof Error ? error.message : "Failed to start test";
		}
	}

	// Sends the user's answer; the next question / completion flows back through
	// the WebSocket broadcast. Only this call advances current_question_index on
	// the backend, so the question on screen never changes until an answer has
	// actually been submitted.
	async function processAnswer(input: string) {
		if (!sessionId || !currentTarget || testFinished) return;

		const responseTime = Date.now() - currentTarget.shownAt;

		try {
			await visualAcuityApi.submitAnswer(
				sessionId,
				input,
				responseTime,
				false,
			);
		} catch (error) {
			apiError =
				error instanceof Error
					? error.message
					: "Failed to submit answer";
		}
	}

	// Requests final results; the results screen renders when the complete_test
	// broadcast arrives.
	async function finishTest() {
		if (!sessionId || loadingRecommendations || testResult) return;

		loadingRecommendations = true;
		recommendationError = "";

		try {
			await visualAcuityApi.completeTest(sessionId);
		} catch (error) {
			recommendationError =
				error instanceof Error
					? error.message
					: "Failed to load test results";
			loadingRecommendations = false;
		}
	}

	// Svelte lifecycle hook: subscribe to broadcast MCP tool-call events on mount.
	onMount(() => {
		connectWebSocket();
		return onToolEvent(handleToolEvent);
	});

	// Svelte lifecycle hook: disconnect the MCP client on destroy.
	onDestroy(() => {
		void visualAcuityApi.disconnect();
	});
</script>

<div class="game-container">
	{#if apiError}
		<div class="api-error">{apiError}</div>
	{/if}

	{#if !testFinished}
		{#if !testStarted}
			<div class="intro-screen">
				{#if testEndedDueToNoFace}
					<h1 class="title">Test Ended</h1>
					<p class="description ">
						Face is not detected so exited from game. Please ensure
						your face is in front of the camera and try again.
					</p>
					<button
						class="start-button"
						on:click={() => {
							testEndedDueToNoFace = false;
							introStep = "title";
						}}
					>
						Try Again
					</button>
				{:else if introStep === "title"}
					<div class="eye-icon">👁️</div>
					<h1 class="title">Visual Acuity Test</h1>
					<button
						class="start-button"
						on:click={() => (introStep = "instructions")}
					>
						Continue
					</button>
				{:else}
					<p class="description-test">Before you begin:</p>

					<ul class="description-list">
						<li>✔️ 15 vision questions</li>
						<li>✔️ Answer by speaking clearly</li>
						<li>✔️ Stay centered at the recommended distance</li>
					</ul>
					<button class="start-button" on:click={startTest}>
						Start Test
					</button>

					<button
						class="back-link"
						on:click={() => (introStep = "title")}
					>
						← Back
					</button>
				{/if}
			</div>
		{:else}
			<div class="game-screen">
				<div class="progress">
					Question {currentProgress} / {TOTAL_QUESTIONS}
				</div>

				{#if displayDistanceStatus === "too_near"}
					<div class="game-distance-warning warning-near">
						⚠️ Too near! Move back to 130cm
					</div>
				{:else if displayDistanceStatus === "too_far"}
					<div class="game-distance-warning warning-far">
						⚠️ Too far! Move closer to 130cm
					</div>
				{:else if displayDistanceStatus === "no_face"}
					<div class="game-distance-warning warning-no-face">
						⚠️ No face detected
					</div>
				{/if}

				{#if currentTarget}
					<div
						class="target-display"
						style="font-size: {currentTarget.size}px"
					>
						{currentTarget.display}
					</div>
				{/if}

				<!-- <input
					type="text"
					bind:value={answerInput}
					on:keydown={(e) => {
						if (e.key === "Enter") {
							void processAnswer(answerInput);
						}
					}}
					placeholder="Type what you see and press Enter"
					class="answer-input"
				/> -->
			</div>
		{/if}
	{:else if testResult}
		{#if resultsPage === "score"}
			<div class="results-screen">
				<h2 class="results-title">Test Complete</h2>

				<div class="score-circle">
					<span class="score-value"
						>{testResult.correctAnswers}/{TOTAL_QUESTIONS}</span
					>
					<span class="score-label">Total Score</span>
				</div>

				<div class="size-group-breakdown">
					<h3 class="breakdown-title">
						Detailed Size Group Analysis
					</h3>
					<div class="size-group-grid">
						<div class="size-group-item">
							<span class="size-group-label"
								>Large (100-120px)</span
							>
							<span class="size-group-accuracy"
								>{testResult.large.accuracy}%</span
							>
							<span class="size-group-detail"
								>Answered: {testResult.large.correct}/5</span
							>
							<span class="size-group-detail"
								>Missed: {testResult.large.incorrect}/5</span
							>
						</div>
						<div class="size-group-item">
							<span class="size-group-label"
								>Medium (60-80px)</span
							>
							<span class="size-group-accuracy"
								>{testResult.medium.accuracy}%</span
							>
							<span class="size-group-detail"
								>Answered: {testResult.medium.correct}/5</span
							>
							<span class="size-group-detail"
								>Missed: {testResult.medium.incorrect}/5</span
							>
						</div>
						<div class="size-group-item">
							<span class="size-group-label">Small (20-50px)</span
							>
							<span class="size-group-accuracy"
								>{testResult.small.accuracy}%</span
							>
							<span class="size-group-detail"
								>Answered: {testResult.small.correct}/5</span
							>
							<span class="size-group-detail"
								>Missed: {testResult.small.incorrect}/5</span
							>
						</div>
					</div>
				</div>

				<div class="button-group">
					<button
						class="nav-button"
						on:click={() => (resultsPage = "analysis")}
					>
						AI Vision Analysis →
					</button>
				</div>
			</div>
		{:else}
			<div class="results-screen">
				<h2 class="results-title">AI Vision Analysis</h2>

				<div class="accuracy-display">
					<span class="accuracy-value"
						>{testResult.overallAccuracy}%</span
					>
					<span class="accuracy-label">Overall Accuracy</span>
				</div>

				<div class="rating-box">
					<span class="rating-label">AI Vision Analysis</span>
					<span class="rating-value">{testResult.visionCategory}</span
					>
				</div>

				<div class="recommendation-box">
					<span class="recommendation-label">AI Recommendations</span>
					{#if loadingRecommendations}
						<p class="recommendation-text">
							Generating AI-powered recommendations...
						</p>
					{:else if recommendationError}
						<p class="recommendation-text">{recommendationError}</p>
					{:else}
						{#each testResult.recommendations as rec}
							<p class="recommendation-text">{rec}</p>
						{/each}
					{/if}
				</div>

				<div class="button-group">
					<button
						class="nav-button"
						on:click={() => (resultsPage = "score")}
					>
						Back to Score
					</button>
					<button class="restart-button" on:click={restartToInstructions}
						>Retake Test</button
					>
					{#if suiteMode}
						<a
							href="/red-desaturation?suite=true"
							class="nav-button"
							>Next Test →</a
						>
					{:else}
						<a href="/" class="home-button">Back to Home</a>
					{/if}
				</div>
			</div>
		{/if}
	{/if}
</div>

<style>
	/*
		Color theme tokens (from supplied palette):
		primary:              #1B4B5C   onPrimary:              #FFFFFF
		primaryContainer:     #FFFFFF   onPrimaryContainer:     #0D3844
		secondary:            #5C6E7E   onSecondary:            #FFFFFF
		secondaryContainer:   #CFD9E3   onSecondaryContainer:   #1A2A38
		tertiary:             #E8A84D   onTertiary:              #FFFFFF
		tertiaryContainer:    #FFE0B6   onTertiaryContainer:    #664000
		error:                #C9170E   onError:                 #FFFFFF
		errorContainer:       #FCDAD8   onErrorContainer:       #410400
		background:           #F5F5F5   onBackground:           #1B1B1B
		surface:              #FFFFFF   onSurface:              #1B1B1B
		surfaceVariant:       #E8E8E8   onSurfaceVariant:       #4A4A4A
		outline:              #B3B3B3   outlineVariant:         #D0D0D0
		scrim:                #000000   shadow:      rgba(0,0,0,0.12)
	*/

	.game-container {
		width: 1080px;
		height: 1080px;
		border-radius: 50%;
		overflow: hidden;
		background: radial-gradient(circle at center, #1b4b5c, #0d3844);
		display: flex;
		align-items: center;
		justify-content: center;
	}

	.api-error {
		position: absolute;
		top: 1rem;
		left: 50%;
		transform: translateX(-50%);
		background: #fcdad8;
		border: 1px solid #c9170e;
		color: #410400;
		padding: 0.75rem 1rem;
		border-radius: 8px;
		max-width: 90%;
		z-index: 10;
	}

	.intro-screen {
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

	.eye-icon {
		font-size: 70px;
		margin-bottom: 12px;
	}

	.title {
		font-size: 70px;
		font-weight: 800;
		line-height: 1.3;
		padding-top: 6px;
		margin: 0 0 20px;
		margin-bottom: 20px;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		-webkit-background-clip: text;
		-webkit-text-fill-color: transparent;
		background-clip: text;
	}

	.description {
		font-size: 50px;
		color: #4a4a4a;
		margin: 0 auto 40px;
		margin-bottom: 40px;
		line-height: 1.6;
	}
	.description-test {
	font-size: 46px;
	font-weight: 600;
	margin-top: 20px;
	margin-bottom: 70px;
	color: #333;
}

.description-list {
	list-style: none;
	padding: 0;
	margin: 0;
	text-align: left;
}

.description-list li {
	font-size: 28px;
	color: #666;
	margin-bottom: 30px;
	line-height: 1.6;
}


	.vision-status {
		background: #f5f5f5;
		border-radius: 12px;
		padding: 20px;
		margin: 0 auto 30px;
		width: 100%;
		max-width: 400px;
	}

	.status-item {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 8px 0;
		border-bottom: 1px solid #d0d0d0;
	}

	.status-item:last-child {
		border-bottom: none;
	}

	.status-label {
		font-size: 18px;
		color: #4a4a4a;
		font-weight: 600;
	}

	.status-value {
		font-size: 18px;
		font-weight: 700;
	}

	.status-value.connected,
	.status-value.ready {
		color: #1b4b5c;
	}

	.status-value.disconnected {
		color: #c9170e;
	}

	.status-value.not-ready {
		color: #e8a84d;
	}

	.distance-warning,
	.game-distance-warning {
		border-radius: 8px;
		padding: 12px 16px;
		margin-bottom: 20px;
		font-size: 18px;
		text-align: center;
		font-weight: 600;
	}

	.distance-warning.warning-near,
	.distance-warning.warning-far,
	.game-distance-warning.warning-near,
	.game-distance-warning.warning-far {
		background: #fcdad8;
		border: 2px solid #c9170e;
		color: #410400;
	}

	.distance-warning.warning-no-face,
	.game-distance-warning.warning-no-face {
		background: #ffe0b6;
		border: 2px solid #e8a84d;
		color: #664000;
	}

	.distance-warning.warning-perfect {
		background: #cfd9e3;
		border: 2px solid #1b4b5c;
		color: #0d3844;
	}

	.game-distance-warning {
		background: rgba(255, 255, 255, 0.95);
		border: 2px solid #e8a84d;
		font-size: 12px;
		animation: pulse 2s infinite;
	}

	@keyframes pulse {
		0%,
		100% {
			opacity: 1;
		}
		50% {
			opacity: 0.7;
		}
	}

	.start-button {
		padding: 16px 48px;
		font-size: 18px;
		font-weight: 700;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		color: #ffffff;
		border: none;
		border-radius: 12px;
		cursor: pointer;
		transition: transform 0.2s;
	}

	.start-button:hover {
		transform: scale(1.05);
	}

	.start-button.disabled {
		opacity: 0.5;
		cursor: not-allowed;
		transform: none;
	}

	.back-link {
		margin-top: 18px;
		background: transparent;
		border: none;
		color: #5c6e7e;
		font-size: 14px;
		font-weight: 600;
		cursor: pointer;
		text-decoration: underline;
	}

	.back-link:hover {
		color: #1a2a38;
	}

	.game-screen {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 20px;
	}

	.progress {
		font-size: 24px;
		font-weight: 700;
		color: #ffffff;
	}

	.target-display {
		font-weight: 800;
		text-align: center;
		padding: 40px;
		color: #ffffff;
		transition: font-size 0.3s ease;
	}

	.answer-input {
		padding: 16px 24px;
		font-size: 18px;
		background-color: #ffffff;
		border: 2px solid #b3b3b3;
		border-radius: 12px;
		width: 300px;
		text-align: center;
		color: #1b1b1b;
	}

	.answer-input:focus {
		outline: none;
		border-color: #1b4b5c;
	}

	.results-screen {
		text-align: center;
		width: 920px;
		height: 920px;
		border-radius: 50%;
		background: #ffffff;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		padding: 90px 130px;
		box-sizing: border-box;
		overflow: hidden;
	}

	.results-title {
		font-size: 36px;
		font-weight: 800;
		margin-bottom: 30px;
		color: #0d3844;
	}

	.score-circle {
		width: 150px;
		height: 150px;
		border-radius: 50%;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		margin: 0 auto 20px;
	}

	.score-value {
		font-size: 48px;
		font-weight: 800;
		color: #ffffff;
	}

	.score-label {
		font-size: 14px;
		color: rgba(255, 255, 255, 0.9);
	}

	.accuracy-display {
		text-align: center;
		margin-bottom: 30px;
	}

	.accuracy-value {
		font-size: 36px;
		font-weight: 800;
		color: #1b4b5c;
	}

	.accuracy-label {
		font-size: 14px;
		color: #4a4a4a;
	}

	.rating-box {
		background: #f5f5f5;
		border-radius: 12px;
		padding: 20px;
		margin-bottom: 30px;
	}

	.rating-label {
		display: block;
		font-size: 14px;
		color: #4a4a4a;
		margin-bottom: 8px;
	}

	.rating-value {
		font-size: 28px;
		font-weight: 800;
		color: #1b1b1b;
	}

	.size-group-breakdown {
		background: #f5f5f5;
		border-radius: 12px;
		padding: 24px;
		margin-bottom: 30px;
	}

	.breakdown-title {
		font-size: 18px;
		font-weight: 700;
		color: #1b1b1b;
		margin-bottom: 16px;
	}

	.size-group-grid {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 16px;
	}

	.size-group-item {
		background: #ffffff;
		border: 1px solid #e8e8e8;
		border-radius: 8px;
		padding: 16px;
		text-align: center;
	}

	.size-group-label {
		display: block;
		font-size: 12px;
		color: #4a4a4a;
		margin-bottom: 8px;
	}

	.size-group-accuracy {
		display: block;
		font-size: 24px;
		font-weight: 800;
		color: #1b4b5c;
		margin-bottom: 4px;
	}

	.size-group-detail {
		display: block;
		font-size: 12px;
		color: #4a4a4a;
	}

	.recommendation-box {
		background: #cfd9e3;
		border: 1px solid #1b4b5c;
		border-radius: 12px;
		padding: 20px;
		margin-bottom: 30px;
	}

	.recommendation-label {
		display: block;
		font-size: 14px;
		font-weight: 700;
		color: #0d3844;
		margin-bottom: 8px;
	}

	.recommendation-text {
		font-size: 16px;
		color: #1a2a38;
		line-height: 1.6;
		margin: 0 0 8px;
	}

	.restart-button,
	.nav-button,
	.home-button {
		padding: 12px 24px;
		font-size: 16px;
		font-weight: 600;
		border: none;
		border-radius: 8px;
		cursor: pointer;
		transition: background 0.2s;
	}

	.restart-button {
		background: #5c6e7e;
		color: #ffffff;
	}

	.restart-button:hover {
		background: #1a2a38;
	}

	.nav-button {
		background: #1b4b5c;
		color: #ffffff;
	}

	.nav-button:hover {
		background: #0d3844;
	}

	.home-button {
		background: #5c6e7e;
		color: #ffffff;
		text-decoration: none;
		display: inline-block;
	}

	.home-button:hover {
		background: #1a2a38;
	}

	.button-group {
		display: flex;
		gap: 12px;
		justify-content: center;
		align-items: center;
		flex-wrap: wrap;
	}
</style>