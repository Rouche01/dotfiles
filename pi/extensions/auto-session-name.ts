/**
 * Auto-name Pi sessions from the first user message.
 *
 * Pi falls back to showing the raw first message in the session picker; this
 * gives every session a short, readable title (and preserves manual names set
 * via /name or --name).
 *
 * Uses a deterministic heuristic (no model call): first non-empty line,
 * trimmed to ~64 chars, collapsed whitespace. A `/session-name [name]`
 * command is provided for manual overrides.
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const MAX_TITLE = 64;

function deriveTitle(prompt: string): string | null {
	const text = prompt
		.replace(/\r\n?/g, "\n")
		.split("\n")
		.map((line) => line.trim())
		.find((line) => line.length > 0);
	if (!text) return null;
	// Drop markdown/quote decoration on the first line.
	const cleaned = text
		.replace(/^[#>*\-\s]+/, "")
		.replace(/`/g, "")
		.replace(/\s+/g, " ")
		.trim();
	if (!cleaned) return null;
	if (cleaned.length <= MAX_TITLE) return cleaned;
	return `${cleaned.slice(0, MAX_TITLE - 1).trimEnd()}…`;
}

export default function (pi: ExtensionAPI) {
	pi.on("before_agent_start", async (event) => {
		if (event.messageType !== "user") return;
		if (!event.prompt?.trim()) return;
		if (pi.getSessionName()) return;
		const title = deriveTitle(event.prompt);
		if (title) pi.setSessionName(title);
	});

	pi.registerCommand("session-name", {
		description: "Set or show the session title (usage: /session-name [new title])",
		handler: async (args, ctx) => {
			const name = args.trim();
			if (name) {
				pi.setSessionName(name);
				ctx.ui.notify(`Session named: ${name}`, "info");
			} else {
				const current = pi.getSessionName();
				ctx.ui.notify(current ? `Session: ${current}` : "No session name set", "info");
			}
		},
	});
}
