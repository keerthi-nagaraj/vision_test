import { writable } from 'svelte/store';

const RECONNECT_DELAY_MS = 2000;

// Default to the host the page was loaded from, so the app works whether the
// browser runs on the backend machine (localhost) or another machine on the LAN.
function resolveWsUrl(): string {
	return import.meta.env.VITE_WS_URL ?? `ws://${window.location.hostname}:8000/ws`;
}

export interface McpToolEvent {
	type: string;
	tool: string;
	sessionId?: string;
	payload?: Record<string, unknown>;
	timestamp?: string;
}

type ToolEventHandler = (msg: McpToolEvent) => void;

export const wsConnected = writable(false);

const handlers = new Set<ToolEventHandler>();
let socket: WebSocket | null = null;

// Opens the app-wide WebSocket to the MCP backend. Safe to call repeatedly;
// only one connection is kept and it reconnects automatically.
export function connectWebSocket() {
	if (socket || typeof window === 'undefined') return;

	const url = resolveWsUrl();
	const ws = new WebSocket(url);
	socket = ws;

	ws.onopen = () => {
		console.log(`[ws] connected to ${url}`);
		wsConnected.set(true);
	};

	ws.onmessage = (event) => {
		try {
			const msg = JSON.parse(event.data) as McpToolEvent;
			if (msg.type === 'mcp_tool') {
				console.log(`[ws] tool event: ${msg.tool}`, msg.payload);
				for (const handler of handlers) {
					handler(msg);
				}
			}
		} catch {
			// ignore non-JSON messages
		}
	};

	ws.onclose = () => {
		console.log(`[ws] disconnected from ${url}, retrying in ${RECONNECT_DELAY_MS}ms`);
		wsConnected.set(false);
		socket = null;
		setTimeout(connectWebSocket, RECONNECT_DELAY_MS);
	};

	ws.onerror = () => {
		ws.close();
	};
}

// Registers a handler for broadcast MCP tool events. Returns an unsubscribe function.
export function onToolEvent(handler: ToolEventHandler): () => void {
	handlers.add(handler);
	return () => {
		handlers.delete(handler);
	};
}
