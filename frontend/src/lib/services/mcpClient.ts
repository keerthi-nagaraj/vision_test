import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';

import type {
	InitSessionResult,
	QuestionResult,
	SubmitAnswerResult,
	TestResult
} from '$lib/types/visualAcuity';

import type {
	RedDesaturationInitResult,
	RedDesaturationThresholdResult,
	RedDesaturationResult
} from '$lib/types/redDesaturation';

// Default to the host the page was loaded from, so the app works whether the
// browser runs on the backend machine (localhost) or another machine on the LAN.
function resolveMcpUrl(): string {
	return import.meta.env.VITE_MCP_URL ?? `http://${window.location.hostname}:8000/mcp`;
}

class VisualAcuityMcpClient {
	private client: Client | null = null;
	private transport: StreamableHTTPClientTransport | null = null;

	private async ensureConnected(): Promise<Client> {
		if (this.client) {
			return this.client;
		}

		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith('http')
			? new URL(mcpUrl)
			: new URL(mcpUrl, window.location.origin);

		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({ name: 'visual-acuity-ui', version: '1.0.0' });
		await this.client.connect(this.transport);
		return this.client;
	}

	private parseToolResult<T>(result: Awaited<ReturnType<Client['callTool']>>): T {
  if (result.isError) {
    const content = Array.isArray(result.content) ? result.content : [];
    const message = content
      .map((item: any) => ('text' in item ? item.text : ''))
      .filter(Boolean)
      .join('\n') || 'MCP tool call failed';
    throw new Error(message);
  }

  if (result.structuredContent && typeof result.structuredContent === 'object') {
    return result.structuredContent as T;
  }

  const content = Array.isArray(result.content) ? result.content : [];

  const text = content.find((item: any) => 'text' in item)?.text;
  if (text) {
    return JSON.parse(text) as T;
  }

  throw new Error('Empty MCP tool response');
}

	async callTool<T>(name: string, args: Record<string, unknown> = {}): Promise<T> {
		const client = await this.ensureConnected();
		const result = await client.callTool({ name, arguments: args });
		return this.parseToolResult<T>(result);
	}

	async initializeTestSession(sessionId?: string): Promise<InitSessionResult> {
		const args: Record<string, any> = { session_id: sessionId ?? null };
		return this.callTool<InitSessionResult>('initialize_test_session', args);
	}

	async getQuestion(sessionId: string): Promise<QuestionResult> {
		return this.callTool<QuestionResult>('get_question', { session_id: sessionId });
	}

	async submitAnswer(
		sessionId: string,
		userAnswer: string,
		responseTimeMs: number,
		timeout = false
	): Promise<SubmitAnswerResult> {
		return this.callTool<SubmitAnswerResult>('submit_answer', {
			session_id: sessionId,
			user_answer: userAnswer,
			response_time_ms: responseTimeMs,
			timeout
		});
	}

	async completeTest(sessionId: string): Promise<TestResult> {
		return this.callTool<TestResult>('complete_test', { session_id: sessionId });
	}

	async disconnect(): Promise<void> {
		if (this.client) {
			await this.client.close();
		}
		this.client = null;
		this.transport = null;
	}
}

export const visualAcuityApi = new VisualAcuityMcpClient();

// ==================== RED DESATURATION ====================
//
// Same MCP transport/parsing pattern as VisualAcuityMcpClient above, just
// pointed at the red desaturation tools (initialize_red_desaturation_session,
// begin_eye_test, record_eye_threshold, get_red_desaturation_results,
// restart_red_desaturation_test). Kept as its own client/connection so the
// two tests' sessions never share a socket or get disconnected by each
// other's page lifecycle.

class RedDesaturationMcpClient {
	private client: Client | null = null;
	private transport: StreamableHTTPClientTransport | null = null;

	private async ensureConnected(): Promise<Client> {
		if (this.client) {
			return this.client;
		}

		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith('http')
			? new URL(mcpUrl)
			: new URL(mcpUrl, window.location.origin);

		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({ name: 'red-desaturation-ui', version: '1.0.0' });
		await this.client.connect(this.transport);
		return this.client;
	}

	private parseToolResult<T>(result: Awaited<ReturnType<Client['callTool']>>): T {
		if (result.isError) {
			const content = Array.isArray(result.content) ? result.content : [];
			const message =
				content
					.map((item: any) => ('text' in item ? item.text : ''))
					.filter(Boolean)
					.join('\n') || 'MCP tool call failed';
			throw new Error(message);
		}

		if (result.structuredContent && typeof result.structuredContent === 'object') {
			return result.structuredContent as T;
		}

		const content = Array.isArray(result.content) ? result.content : [];

		const text = content.find((item: any) => 'text' in item)?.text;
		if (text) {
			return JSON.parse(text) as T;
		}

		throw new Error('Empty MCP tool response');
	}

	async callTool<T>(name: string, args: Record<string, unknown> = {}): Promise<T> {
		const client = await this.ensureConnected();
		const result = await client.callTool({ name, arguments: args });
		return this.parseToolResult<T>(result);
	}

	async initializeSession(sessionId?: string): Promise<RedDesaturationInitResult> {
		const args: Record<string, any> = { session_id: sessionId ?? null };
		return this.callTool<RedDesaturationInitResult>(
			'initialize_red_desaturation_session',
			args
		);
	}

	// Chat/voice equivalent of the "I'm Ready" button / SPACE press: tells
	// the backend the fade for the current eye is starting NOW, so it has
	// its own start timestamp. Needed so record_eye_threshold can later
	// compute a threshold from elapsed time when the user says "stop" via
	// chat instead of the browser reporting a live saturation value.
	async beginEyeTest(sessionId: string): Promise<{
		sessionId: string;
		eye: 'left' | 'right';
		saturationStart: number;
		saturationDecrement: number;
		saturationMin: number;
		intervalDurationMs: number;
	}> {
		return this.callTool('begin_eye_test', { session_id: sessionId });
	}

	async recordThreshold(
		sessionId: string,
		eye: 'left' | 'right',
		threshold?: number
	): Promise<RedDesaturationThresholdResult> {
		const args: Record<string, unknown> = { session_id: sessionId, eye };
		// Omit `threshold` entirely when not provided (e.g. a chat-only
		// "stop") so the backend computes it from elapsed time since
		// begin_eye_test, instead of sending an undefined/null value over
		// the wire.
		if (threshold !== undefined) {
			args.threshold = threshold;
		}
		return this.callTool<RedDesaturationThresholdResult>('record_eye_threshold', args);
	}

	async getResults(sessionId: string): Promise<RedDesaturationResult> {
		return this.callTool<RedDesaturationResult>('get_red_desaturation_results', {
			session_id: sessionId
		});
	}

	async restart(sessionId?: string): Promise<{ message: string }> {
		const args: Record<string, any> = { session_id: sessionId ?? null };
		return this.callTool<{ message: string }>('restart_red_desaturation_test', args);
	}

	async disconnect(): Promise<void> {
		if (this.client) {
			await this.client.close();
		}
		this.client = null;
		this.transport = null;
	}
}

export const redDesaturationApi = new RedDesaturationMcpClient();

// ==================== COLOR VISION (ISHIHARA, TRITAN, HUE) ====================

type ColorVisionTest = 'ishihara' | 'tritan' | 'hue';
type ColorVisionRoute = ColorVisionTest | 'colorvision';

class ColorVisionMcpClient {
	private client: Client | null = null;
	private transport: StreamableHTTPClientTransport | null = null;

	private async ensureConnected(): Promise<Client> {
		if (this.client) {
			return this.client;
		}

		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith('http')
			? new URL(mcpUrl)
			: new URL(mcpUrl, window.location.origin);

		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({ name: 'color-vision-ui', version: '1.0.0' });
		await this.client.connect(this.transport);
		return this.client;
	}

	private parseToolResult<T>(result: Awaited<ReturnType<Client['callTool']>>): T {
		if (result.isError) {
			const content = Array.isArray(result.content) ? result.content : [];
			const message =
				content
					.map((item: any) => ('text' in item ? item.text : ''))
					.filter(Boolean)
					.join('\n') || 'MCP tool call failed';
			throw new Error(message);
		}

		if (result.structuredContent && typeof result.structuredContent === 'object') {
			return result.structuredContent as T;
		}

		const content = Array.isArray(result.content) ? result.content : [];
		const text = content.find((item: any) => 'text' in item)?.text;
		if (text) {
			return JSON.parse(text) as T;
		}

		throw new Error('Empty MCP tool response');
	}

	async callTool<T>(name: string, args: Record<string, unknown> = {}): Promise<T> {
		const client = await this.ensureConnected();
		const result = await client.callTool({ name, arguments: args });
		return this.parseToolResult<T>(result);
	}

	async startTest(test: ColorVisionRoute) {
		return this.callTool('start_test', { test });
	}

	async initializeSession(test: ColorVisionTest, sessionId?: string) {
		return this.callTool('initialize_session', {
			test,
			session_id: sessionId ?? null
		});
	}

	async getIshiharaPlate(sessionId: string) {
		return this.callTool('get_ishihara_plate', { session_id: sessionId });
	}

	async submitIshiharaAnswer(sessionId: string, userAnswer: string) {
		return this.callTool('submit_ishihara_answer', {
			session_id: sessionId,
			user_answer: userAnswer
		});
	}

	async getTritanRound(sessionId: string) {
		return this.callTool('get_tritan_round', { session_id: sessionId });
	}

	async submitTritanAnswer(sessionId: string, userAnswer: string) {
		return this.callTool('submit_tritan_answer', {
			session_id: sessionId,
			user_answer: userAnswer
		});
	}

	async getHuePuzzle(sessionId: string) {
		return this.callTool('get_hue_puzzle', { session_id: sessionId });
	}

	async submitHueArrangement(sessionId: string, capOrder: number[]) {
		return this.callTool('submit_hue_arrangement', {
			session_id: sessionId,
			cap_order: capOrder
		});
	}

	async getAnalysis(test: ColorVisionTest, sessionId: string) {
		return this.callTool('get_analysis', { test, session_id: sessionId });
	}

	async restart(test: ColorVisionTest, sessionId?: string) {
		return this.callTool('restart_test', { test, session_id: sessionId ?? null });
	}

	async disconnect(): Promise<void> {
		if (this.client) {
			await this.client.close();
		}
		this.client = null;
		this.transport = null;
	}
}

export const colorVisionApi = new ColorVisionMcpClient();