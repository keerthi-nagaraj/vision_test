import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
//#region src/lib/services/mcpClient.ts
function resolveMcpUrl() {
	return `http://${window.location.hostname}:8000/mcp`;
}
var VisualAcuityMcpClient = class {
	client = null;
	transport = null;
	async ensureConnected() {
		if (this.client) return this.client;
		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith("http") ? new URL(mcpUrl) : new URL(mcpUrl, window.location.origin);
		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({
			name: "visual-acuity-ui",
			version: "1.0.0"
		});
		await this.client.connect(this.transport);
		return this.client;
	}
	parseToolResult(result) {
		if (result.isError) {
			const message = (Array.isArray(result.content) ? result.content : []).map((item) => "text" in item ? item.text : "").filter(Boolean).join("\n") || "MCP tool call failed";
			throw new Error(message);
		}
		if (result.structuredContent && typeof result.structuredContent === "object") return result.structuredContent;
		const text = (Array.isArray(result.content) ? result.content : []).find((item) => "text" in item)?.text;
		if (text) return JSON.parse(text);
		throw new Error("Empty MCP tool response");
	}
	async callTool(name, args = {}) {
		const result = await (await this.ensureConnected()).callTool({
			name,
			arguments: args
		});
		return this.parseToolResult(result);
	}
	async initializeTestSession(sessionId) {
		const args = { session_id: sessionId ?? null };
		return this.callTool("initialize_test_session", args);
	}
	async getQuestion(sessionId) {
		return this.callTool("get_question", { session_id: sessionId });
	}
	async submitAnswer(sessionId, userAnswer, responseTimeMs, timeout = false) {
		return this.callTool("submit_answer", {
			session_id: sessionId,
			user_answer: userAnswer,
			response_time_ms: responseTimeMs,
			timeout
		});
	}
	async completeTest(sessionId) {
		return this.callTool("complete_test", { session_id: sessionId });
	}
	async disconnect() {
		if (this.client) await this.client.close();
		this.client = null;
		this.transport = null;
	}
};
var visualAcuityApi = new VisualAcuityMcpClient();
var RedDesaturationMcpClient = class {
	client = null;
	transport = null;
	async ensureConnected() {
		if (this.client) return this.client;
		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith("http") ? new URL(mcpUrl) : new URL(mcpUrl, window.location.origin);
		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({
			name: "red-desaturation-ui",
			version: "1.0.0"
		});
		await this.client.connect(this.transport);
		return this.client;
	}
	parseToolResult(result) {
		if (result.isError) {
			const message = (Array.isArray(result.content) ? result.content : []).map((item) => "text" in item ? item.text : "").filter(Boolean).join("\n") || "MCP tool call failed";
			throw new Error(message);
		}
		if (result.structuredContent && typeof result.structuredContent === "object") return result.structuredContent;
		const text = (Array.isArray(result.content) ? result.content : []).find((item) => "text" in item)?.text;
		if (text) return JSON.parse(text);
		throw new Error("Empty MCP tool response");
	}
	async callTool(name, args = {}) {
		const result = await (await this.ensureConnected()).callTool({
			name,
			arguments: args
		});
		return this.parseToolResult(result);
	}
	async initializeSession(sessionId) {
		const args = { session_id: sessionId ?? null };
		return this.callTool("initialize_red_desaturation_session", args);
	}
	async beginEyeTest(sessionId) {
		return this.callTool("begin_eye_test", { session_id: sessionId });
	}
	async recordThreshold(sessionId, eye, threshold) {
		const args = {
			session_id: sessionId,
			eye
		};
		if (threshold !== void 0) args.threshold = threshold;
		return this.callTool("record_eye_threshold", args);
	}
	async getResults(sessionId) {
		return this.callTool("get_red_desaturation_results", { session_id: sessionId });
	}
	async restart(sessionId) {
		const args = { session_id: sessionId ?? null };
		return this.callTool("restart_red_desaturation_test", args);
	}
	async disconnect() {
		if (this.client) await this.client.close();
		this.client = null;
		this.transport = null;
	}
};
var redDesaturationApi = new RedDesaturationMcpClient();
var ColorVisionMcpClient = class {
	client = null;
	transport = null;
	async ensureConnected() {
		if (this.client) return this.client;
		const mcpUrl = resolveMcpUrl();
		const url = mcpUrl.startsWith("http") ? new URL(mcpUrl) : new URL(mcpUrl, window.location.origin);
		this.transport = new StreamableHTTPClientTransport(url);
		this.client = new Client({
			name: "color-vision-ui",
			version: "1.0.0"
		});
		await this.client.connect(this.transport);
		return this.client;
	}
	parseToolResult(result) {
		if (result.isError) {
			const message = (Array.isArray(result.content) ? result.content : []).map((item) => "text" in item ? item.text : "").filter(Boolean).join("\n") || "MCP tool call failed";
			throw new Error(message);
		}
		if (result.structuredContent && typeof result.structuredContent === "object") return result.structuredContent;
		const text = (Array.isArray(result.content) ? result.content : []).find((item) => "text" in item)?.text;
		if (text) return JSON.parse(text);
		throw new Error("Empty MCP tool response");
	}
	async callTool(name, args = {}) {
		const result = await (await this.ensureConnected()).callTool({
			name,
			arguments: args
		});
		return this.parseToolResult(result);
	}
	async startTest(test) {
		return this.callTool("start_test", { test });
	}
	async initializeSession(test, sessionId) {
		return this.callTool("initialize_session", {
			test,
			session_id: sessionId ?? null
		});
	}
	async getIshiharaPlate(sessionId) {
		return this.callTool("get_ishihara_plate", { session_id: sessionId });
	}
	async submitIshiharaAnswer(sessionId, userAnswer) {
		return this.callTool("submit_ishihara_answer", {
			session_id: sessionId,
			user_answer: userAnswer
		});
	}
	async getTritanRound(sessionId) {
		return this.callTool("get_tritan_round", { session_id: sessionId });
	}
	async submitTritanAnswer(sessionId, userAnswer) {
		return this.callTool("submit_tritan_answer", {
			session_id: sessionId,
			user_answer: userAnswer
		});
	}
	async getHuePuzzle(sessionId) {
		return this.callTool("get_hue_puzzle", { session_id: sessionId });
	}
	async submitHueArrangement(sessionId, capOrder) {
		return this.callTool("submit_hue_arrangement", {
			session_id: sessionId,
			cap_order: capOrder
		});
	}
	async getAnalysis(test, sessionId) {
		return this.callTool("get_analysis", {
			test,
			session_id: sessionId
		});
	}
	async restart(test, sessionId) {
		return this.callTool("restart_test", {
			test,
			session_id: sessionId ?? null
		});
	}
	async disconnect() {
		if (this.client) await this.client.close();
		this.client = null;
		this.transport = null;
	}
};
new ColorVisionMcpClient();
//#endregion
export { visualAcuityApi as n, redDesaturationApi as t };
