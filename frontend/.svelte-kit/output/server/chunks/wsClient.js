import { k as writable } from "./server.js";
import "./index-server2.js";
//#region src/lib/services/wsClient.ts
var RECONNECT_DELAY_MS = 2e3;
function resolveWsUrl() {
	return `ws://${window.location.hostname}:8000/ws`;
}
var wsConnected = writable(false);
var handlers = /* @__PURE__ */ new Set();
var socket = null;
function connectWebSocket() {
	if (socket || typeof window === "undefined") return;
	const url = resolveWsUrl();
	const ws = new WebSocket(url);
	socket = ws;
	ws.onopen = () => {
		console.log(`[ws] connected to ${url}`);
		wsConnected.set(true);
	};
	ws.onmessage = (event) => {
		try {
			const msg = JSON.parse(event.data);
			if (msg.type === "mcp_tool") {
				console.log(`[ws] tool event: ${msg.tool}`, msg.payload);
				for (const handler of handlers) handler(msg);
			}
		} catch {}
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
function onToolEvent(handler) {
	handlers.add(handler);
	return () => {
		handlers.delete(handler);
	};
}
//#endregion
export { onToolEvent as n, connectWebSocket as t };
