/**
 * Play a sound when Pi finishes a run and is waiting for your input.
 *
 * Uses `agent_settled` (not `agent_end`) because `agent_end` also fires for
 * auto-retry, auto-compact, and queued follow-ups — you'd hear several noises
 * for one answer. `agent_settled` fires only when Pi is truly idle again.
 *
 * Override the sound file with PI_DONE_SOUND=/path/to/file.aiff
 */

import { spawn } from "node:child_process";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const SOUND = process.env.PI_DONE_SOUND ?? "/System/Library/Sounds/Glass.aiff";

function play(): void {
	if (process.platform === "darwin") {
		const child = spawn("afplay", [SOUND], { stdio: "ignore", detached: true });
		child.on("error", () => {
			// afplay missing or file unreadable — fall back to the terminal bell
			process.stdout.write("\x07");
		});
		child.unref();
	} else {
		// Linux / WSL / Windows: terminal bell (OSC 777 may also work)
		process.stdout.write("\x07");
	}
}

export default function (pi: ExtensionAPI) {
	pi.on("agent_settled", async (event) => {
		// Escape/abort: you stopped it yourself, no chime needed
		if (event.aborted) return;
		play();
	});
}
