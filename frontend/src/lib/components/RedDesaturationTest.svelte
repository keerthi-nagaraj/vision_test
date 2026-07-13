<script lang="ts">
	import { onMount, onDestroy } from "svelte";
	import { redDesaturationApi } from "$lib/services/mcpClient";
	import {
		connectWebSocket,
		onToolEvent,
		type McpToolEvent,
	} from "$lib/services/wsClient";

	export let suiteMode = false;

	// Local animation constants — must mirror the values the backend sends
	// back on initialize_red_desaturation_session (kept here as safe
	// fallbacks in case a broadcast is missed).
	let saturationStart = 100;
	let saturationDecrement = 1;
	let saturationMin = 0;
	let intervalDurationMs = 150;

	const DIFF_THRESHOLD_NORMAL = 10;
	const DIFF_THRESHOLD_MILD = 20;

	// Only these tool calls belong to the red desaturation test. Every other
	// broadcast (e.g. visual-acuity tools) must be ignored entirely here —
	// the backend broadcasts ALL tool calls to ALL connected pages, so
	// without this filter an unrelated visual-acuity error (wrong test,
	// wrong session_id) would get picked up and shown on this page, even
	// though this page's own session is fine.
	const RED_DESATURATION_TOOLS = new Set([
		"restart_red_desaturation_test",
		"initialize_red_desaturation_session",
		"begin_eye_test",
		"record_eye_threshold",
		"get_red_desaturation_results",
	]);

	type Eye = "left" | "right";
	type IntroStep = "title" | "instructions";
	// "intro"    -> title/instructions, nothing started yet
	// "prepare"  -> eye-cover instruction screen for currentEye, shown before
	//               the fade starts (entered on session init, and again
	//               between the left and right eye)
	// "test"     -> actively fading the circle for currentEye
	// "waiting"  -> both eyes done, backend session finished, waiting for the
	//               user to ask to see results (no auto-navigation)
	// "result"   -> results screen, entered only via get_red_desaturation_results
	type Phase = "intro" | "prepare" | "test" | "waiting" | "result";

	let sessionId = "";
	let phase: Phase = "intro";
	let introStep: IntroStep = "title";
	let currentEye: Eye = "left";
	let saturation = saturationStart;
	let interval: ReturnType<typeof setInterval> | null = null;

	let leftThreshold: number | null = null;
	let rightThreshold: number | null = null;

	let resultData: {
		leftThreshold: number | null;
		rightThreshold: number | null;
		difference: number;
		status: string;
		recommendation: string;
	} | null = null;

	let apiError = "";

	// The page is a template rendered from broadcast MCP tool events: every
	// tool call (from this UI or an external MCP client/agent) is broadcast
	// by the backend, and this handler fills the UI state from the event
	// payload. Local MCP calls only trigger tools — they never render their
	// responses directly.
	function handleToolEvent(msg: McpToolEvent) {
		// Ignore every broadcast that isn't one of THIS test's tools —
		// crucially, this includes ignoring errors from other tests
		// (e.g. a visual-acuity "Session not found" for an unrelated
		// session_id) so they never surface on this page.
		if (!RED_DESATURATION_TOOLS.has(msg.tool)) return;

		const payload = msg.payload;
		if (!payload) return;

		if (typeof payload.error === "string") {
			// Only show the error if it's for the session we actually have
			// (or we don't have one yet, e.g. an init failure) — never let a
			// stale/mismatched session's error paint over a session that's
			// otherwise fine.
			if (!sessionId || msg.sessionId === sessionId) {
				apiError = payload.error;
			}
			return;
		}

		switch (msg.tool) {
			case "restart_red_desaturation_test": {
				// Voice/agent-driven "restart"/"replay the test" — jump
				// straight back to the instructions screen. Does not start
				// the eye-by-eye test until "start test" is said.
				resetTest();
				introStep = "instructions";
				break;
			}
			case "initialize_red_desaturation_session": {
				const id = payload.sessionId;
				if (typeof id !== "string") break;
				if (id === sessionId && (phase === "test" || phase === "prepare"))
					break; // duplicate

				resetTest();
				sessionId = id;
				if (typeof payload.saturationStart === "number")
					saturationStart = payload.saturationStart;
				if (typeof payload.saturationDecrement === "number")
					saturationDecrement = payload.saturationDecrement;
				if (typeof payload.saturationMin === "number")
					saturationMin = payload.saturationMin;
				if (typeof payload.intervalDurationMs === "number")
					intervalDurationMs = payload.intervalDurationMs;

				currentEye = "left";
				saturation = saturationStart;
				// Show the "cover your other eye" instruction first; the
				// fade only begins once the user/agent says "start"
				// (begin_eye_test), or the local "I'm Ready" button/SPACE.
				phase = "prepare";
				break;
			}
			case "begin_eye_test": {
				// Chat/voice-driven "start" — same effect as clicking the
				// button or pressing SPACE on the "cover your eye" screen.
				// Only acts if we're actually sitting on that screen for
				// this session, so a stray/duplicate broadcast can't
				// restart an already-running fade.
				if (msg.sessionId !== sessionId) return;
				if (phase !== "prepare") return;
				phase = "test";
				beginSaturationDecay();
				break;
			}
			case "record_eye_threshold": {
				if (msg.sessionId !== sessionId) return;
				stopSaturationDecay();

				       if (payload.eye === "left") {
					       leftThreshold = typeof payload.threshold === 'number' ? payload.threshold : leftThreshold;
					       if (!payload.finished) {
						       currentEye = "right";
						       saturation = saturationStart;
						       // Pause on a fresh instruction screen for the
						       // right eye before fading starts.
						       phase = "prepare";
					       }
				       } else if (payload.eye === "right") {
					       rightThreshold = typeof payload.threshold === 'number' ? payload.threshold : rightThreshold;
				}

				if (payload.finished) {
					// Both eyes recorded. Do NOT auto-navigate to results —
					// only get_red_desaturation_results does that.
					phase = "waiting";
				}
				break;
			}
			case "get_red_desaturation_results": {
				if (msg.sessionId !== sessionId) return;
				stopSaturationDecay();
				       resultData = {
					       leftThreshold: typeof payload.leftThreshold === 'number' ? payload.leftThreshold : leftThreshold,
					       rightThreshold: typeof payload.rightThreshold === 'number' ? payload.rightThreshold : rightThreshold,
					difference: payload.difference as number,
					status: payload.status as string,
					recommendation: payload.recommendation as string,
				};
				phase = "result";
				break;
			}
		}
	}

	function stopSaturationDecay() {
		if (interval) {
			clearInterval(interval);
			interval = null;
		}
	}

	function beginSaturationDecay() {
		stopSaturationDecay();
		saturation = saturationStart;
		interval = setInterval(() => {
			if (saturation > saturationMin) {
				saturation -= saturationDecrement;
			}
		}, intervalDurationMs);
	}

	function resetTest() {
		stopSaturationDecay();
		sessionId = "";
		phase = "intro";
		introStep = "title";
		currentEye = "left";
		saturation = saturationStart;
		leftThreshold = null;
		rightThreshold = null;
		resultData = null;
		apiError = "";
	}

	// Starts a new session; the UI state for the left eye is filled in by
	// the WebSocket broadcast that initialize_red_desaturation_session
	// produces.
	async function startTest() {
		apiError = "";
		try {
			await redDesaturationApi.initializeSession();
		} catch (error) {
			apiError =
				error instanceof Error ? error.message : "Failed to start test";
		}
	}

	// Leaves the "cover your eye" instruction screen and starts the fade
	// for currentEye. Triggered locally (button/SPACE) — starts the visual
	// animation immediately, and also tells the backend the fade began (best
	// effort) so it has a start timestamp in case the user later says
	// "stop" via chat instead of pressing SPACE/clicking again themselves.
	function beginEyeTest() {
		if (phase !== "prepare") return;
		phase = "test";
		beginSaturationDecay();

		if (sessionId) {
			void redDesaturationApi.beginEyeTest(sessionId).catch(() => {
				// Non-fatal: the local fade still runs either way. This only
				// matters if the user later says "stop" in chat rather than
				// pressing SPACE/clicking themselves — in that case the
				// backend needs its own start timestamp to compute a value.
			});
		}
	}

	// Sends the recorded threshold for the eye currently under test; the
	// next step (right eye, or "waiting") flows back through the broadcast.
	async function recordThreshold() {
		if (!sessionId || phase !== "test") return;
		try {
			await redDesaturationApi.recordThreshold(
				sessionId,
				currentEye,
				saturation,
			);
		} catch (error) {
			apiError =
				error instanceof Error
					? error.message
					: "Failed to record threshold";
		}
	}

	// Requests the results screen; only called on an explicit user action
	// (button press or "show me the results" via an agent), never
	// automatically after the second eye finishes.
	async function showResults() {
		if (!sessionId) return;
		try {
			await redDesaturationApi.getResults(sessionId);
		} catch (error) {
			apiError =
				error instanceof Error
					? error.message
					: "Failed to load results";
		}
	}

	async function restartTest() {
		try {
			await redDesaturationApi.restart(sessionId || undefined);
		} catch (error) {
			apiError =
				error instanceof Error ? error.message : "Failed to restart test";
		}
	}

	function handleKey(event: KeyboardEvent) {
		if (event.code !== "Space") return;
		event.preventDefault();

		if (phase === "intro" && introStep === "title") {
			introStep = "instructions";
		} else if (phase === "prepare") {
			beginEyeTest();
		} else if (phase === "test") {
			void recordThreshold();
		}
	}

	onMount(() => {
		connectWebSocket();
		return onToolEvent(handleToolEvent);
	});

	onDestroy(() => {
		stopSaturationDecay();
		void redDesaturationApi.disconnect();
	});
</script>

<svelte:window on:keydown={handleKey} />

<div class="page-wrapper">
	<div class="game-container">
		{#if apiError}
			<div class="api-error">{apiError}</div>
		{/if}

		{#if phase === "intro"}
			<div class="intro-screen">
				{#if introStep === "title"}
					<div class="eye-icon">🔴</div>
					<h1 class="title">Red Desaturation Test</h1>
					<button
						class="start-button"
						on:click={() => (introStep = "instructions")}
					>
						Continue
					</button>
				{:else}
					<p class="description-test">Before you begin:</p>
					<ul class="description-list">
						<li>✔️ Cover your right eye first, then your left</li>
						<li>✔️ A red circle will slowly fade</li>
						<li>✔️ Say "stop" the moment it stops looking clearly red</li>
						<li>✔️ Each eye is tested separately</li>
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
		{:else if phase === "prepare"}
			<div class="intro-screen">
				<div class="eye-icon">
					{currentEye === "left" ? " " : " "}
				</div>
				<h1 class="title">
					Cover Your {currentEye === "left" ? "RIGHT" : "LEFT"} Eye
				</h1>
				<p class="description-test">
					Now testing your {currentEye === "left" ? "Left" : "Right"}
					eye. Keep your {currentEye === "left" ? "right" : "left"} eye
					closed or covered, and look at the circle only with your
					{currentEye === "left" ? "left" : "right"} eye.
				</p>
				<button class="start-button" on:click={beginEyeTest}>
					I'm Ready
				</button>
				<p class="hint">Or say "start" when ready</p>
			</div>
		{:else if phase === "test"}
			<div class="game-screen">
				<h2 class="eye-heading">
					Testing {currentEye === "left" ? "Left Eye" : "Right Eye"}
				</h2>
				

				<div
					class="red-circle"
					style="background-color:hsl(0, {saturation}%, 50%)"
				></div>

				<div class="value">Current Saturation: {saturation}%</div>

				<p class="hint">
					Say "stop" when the circle becomes too faint to clearly
					recognize as red.
				</p>
			</div>
		{:else if phase === "waiting"}
			<div class="intro-screen">
				<h1 class="title">Both Eyes Tested</h1>
				<!-- <p class="description-test">
					Ready when you are — ask to see your results.
				</p> -->
				<button class="start-button" on:click={showResults}>
					Show Results
				</button>
			</div>
		{:else if phase === "result" && resultData}
			<div class="results-screen">
				<h2 class="results-title">Results</h2>

				<div class="metric">
					Left Eye Threshold:
					<strong>{resultData.leftThreshold}%</strong>
				</div>
				<div class="metric">
					Right Eye Threshold:
					<strong>{resultData.rightThreshold}%</strong>
				</div>
				<div class="metric">
					Difference:
					<strong>{resultData.difference}%</strong>
				</div>

				<div class="status">{resultData.status}</div>
				<p class="recommendation">{resultData.recommendation}</p>

				<div class="button-group">
					<button class="restart-button" on:click={restartTest}>
						Retake Test
					</button>
					{#if suiteMode}
						<a href="/ishihara?suite=true" class="home-button"
							>Next Test →</a
						>
					{:else}
						<a href="/" class="home-button">Back to Home</a>
					{/if}
				</div>
			</div>
		{/if}
	</div>
</div>

<style>
	.page-wrapper {
		width: 100vw;
		height: 100vh;
		display: flex;
		align-items: center;
		justify-content: center;
	}

	/* Palette kept consistent with the visual acuity test page. */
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

	.intro-screen,
	.results-screen {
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
		margin: 0 0 20px;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		-webkit-background-clip: text;
		-webkit-text-fill-color: transparent;
		background-clip: text;
	}

	.description-test {
		font-size: 32px;
		font-weight: 600;
		margin-top: 20px;
		margin-bottom: 40px;
		color: #333;
	}

	.description-list {
		list-style: none;
		padding: 0;
		margin: 0 0 40px;
		text-align: left;
	}

	.description-list li {
		font-size: 26px;
		color: #666;
		margin-bottom: 24px;
		line-height: 1.6;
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
		gap: 16px;
		text-align: center;
		color: #ffffff;
		padding: 40px;
	}

	.eye-heading {
		font-size: 28px;
		font-weight: 700;
		margin: 0;
	}

	.red-circle {
		width: 300px;
		height: 300px;
		border-radius: 50%;
		margin: 20px auto;
		border: 4px solid rgba(255, 255, 255, 0.4);
		box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
	}

	.value {
		font-size: 20px;
		font-weight: 700;
	}

	.hint {
		font-size: 16px;
		color: rgba(255, 255, 255, 0.8);
	}

	.results-title {
		font-size: 36px;
		font-weight: 800;
		margin-bottom: 30px;
		color: #0d3844;
	}

	.metric {
		margin: 1rem 0;
		font-size: 18px;
		color: #4a4a4a;
		padding: 14px;
		background: #f5f5f5;
		border-radius: 12px;
		border-left: 4px solid #1b4b5c;
		width: 100%;
		max-width: 380px;
	}

	.metric strong {
		color: #1b1b1b;
		font-size: 20px;
	}

	.status {
		font-size: 26px;
		font-weight: 800;
		margin: 24px 0 10px;
		padding: 14px 20px;
		border-radius: 12px;
		background: linear-gradient(135deg, #1b4b5c 0%, #0d3844 100%);
		color: #ffffff;
	}

	.recommendation {
		font-size: 16px;
		color: #4a4a4a;
		max-width: 460px;
		margin-bottom: 20px;
	}

	.restart-button,
	.home-button {
		padding: 12px 24px;
		font-size: 16px;
		font-weight: 600;
		border: none;
		border-radius: 8px;
		cursor: pointer;
		transition: background 0.2s;
		text-decoration: none;
		display: inline-block;
	}

	.restart-button {
		background: #5c6e7e;
		color: #ffffff;
	}

	.restart-button:hover {
		background: #1a2a38;
	}

	.home-button {
		background: #5c6e7e;
		color: #ffffff;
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