/**
 * Plan Mode Extension
 *
 * Read-only exploration mode for safe code analysis.
 * When enabled, built-in write tools are disabled.
 *
 * Features:
 * - /plan command or Ctrl+Alt+P to toggle
 * - Bash restricted to allowlisted read-only commands
 * - Extracts numbered plan steps from "Plan:" sections
 * - [DONE:n] markers to complete steps during execution
 * - Progress tracking widget during execution
 */

import type { AgentMessage } from "@earendil-works/pi-agent-core";
import type { AssistantMessage, TextContent } from "@earendil-works/pi-ai";
import { mkdir, readFile, readdir, unlink, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import {
	CONFIG_DIR_NAME,
	withFileMutationQueue,
	type ExtensionAPI,
	type ExtensionContext,
} from "@earendil-works/pi-coding-agent";
import { Key } from "@earendil-works/pi-tui";
import {
	allStepsComplete,
	extractPlanDocument,
	isSafeCommand,
	markCompletedSteps,
	renderPlanDocument,
	slugify,
	type PlanDocument,
	type TodoItem,
} from "./utils.ts";

// Tools
const PLAN_MODE_TOOLS = ["read", "bash", "grep", "find", "ls", "questionnaire"];
const NORMAL_MODE_TOOLS = ["read", "bash", "edit", "write"];
const PLAN_MODE_DISABLED_TOOLS = new Set<string>(["edit", "write"]);
const PLAN_MANAGED_TOOLS = new Set<string>([...PLAN_MODE_TOOLS, ...NORMAL_MODE_TOOLS]);

interface PlanModeState {
	enabled: boolean;
	todos?: TodoItem[];
	executing?: boolean;
	toolsBeforePlanMode?: string[];
	planFile?: string;
	document?: PlanDocument;
}

// Type guard for assistant messages
function isAssistantMessage(m: AgentMessage): m is AssistantMessage {
	return m.role === "assistant" && Array.isArray(m.content);
}

// Extract text content from an assistant message.
// Includes thinking blocks: with reasoning-max models the [DONE:n] tags and
// plan drafts usually land in thinking, not the visible text.
function getTextContent(message: AssistantMessage): string {
	return message.content
		.map((block) => {
			if (block.type === "text") return block.text;
			if (block.type === "thinking") return (block as { thinking?: string }).thinking ?? "";
			return "";
		})
		.join("\n");
}

export default function planModeExtension(pi: ExtensionAPI): void {
	let planModeEnabled = false;
	let executionMode = false;
	let todoItems: TodoItem[] = [];
	let toolsBeforePlanMode: string[] | undefined;
	let planFile: string | undefined;
	let planDoc: PlanDocument | undefined;

	pi.registerFlag("plan", {
		description: "Start in plan mode (read-only exploration)",
		type: "boolean",
		default: false,
	});

	function updateStatus(ctx: ExtensionContext): void {
		// Footer status
		if (executionMode && todoItems.length > 0) {
			const completed = todoItems.filter((t) => t.completed).length;
			ctx.ui.setStatus("plan-mode", ctx.ui.theme.fg("accent", `📋 ${completed}/${todoItems.length}`));
		} else if (planModeEnabled) {
			ctx.ui.setStatus("plan-mode", ctx.ui.theme.fg("warning", "⏸ plan"));
		} else {
			ctx.ui.setStatus("plan-mode", undefined);
		}

		// Widget showing todo list
		if (executionMode && todoItems.length > 0) {
			const lines = todoItems.map((item) => {
				const text = item.text.length > 60 ? `${item.text.slice(0, 57)}...` : item.text;
				if (item.completed) {
					return ctx.ui.theme.fg("success", "☑ ") + ctx.ui.theme.fg("muted", ctx.ui.theme.strikethrough(text));
				}
				return `${ctx.ui.theme.fg("muted", "☐ ")}${text}`;
			});
			ctx.ui.setWidget("plan-todos", lines);
		} else {
			ctx.ui.setWidget("plan-todos", undefined);
		}
	}

	function uniqueToolNames(toolNames: string[]): string[] {
		return [...new Set(toolNames)];
	}

	function getPlanModeTools(activeToolNames: string[]): string[] {
		return uniqueToolNames([
			...activeToolNames.filter((name) => !PLAN_MODE_DISABLED_TOOLS.has(name)),
			...PLAN_MODE_TOOLS,
		]);
	}

	function getNormalModeTools(activeToolNames: string[]): string[] {
		return uniqueToolNames([
			...NORMAL_MODE_TOOLS,
			...activeToolNames.filter((name) => !PLAN_MANAGED_TOOLS.has(name)),
		]);
	}

	function enablePlanModeTools(): void {
		if (toolsBeforePlanMode === undefined) {
			toolsBeforePlanMode = pi.getActiveTools();
		}
		pi.setActiveTools(getPlanModeTools(toolsBeforePlanMode));
	}

	function restoreNormalModeTools(): void {
		pi.setActiveTools(toolsBeforePlanMode ?? getNormalModeTools(pi.getActiveTools()));
		toolsBeforePlanMode = undefined;
	}

	function persistState(): void {
		pi.appendEntry("plan-mode", {
			enabled: planModeEnabled,
			todos: todoItems,
			executing: executionMode,
			toolsBeforePlanMode,
			planFile,
			document: planDoc,
		});
	}

	/** Absolute path of the plan file for this session, or for an explicit name. */
	function planPath(ctx: ExtensionContext, name?: string): string {
		const stem =
			slugify(name ?? "") ||
			slugify(planDoc?.name ?? "") ||
			slugify(ctx.sessionManager.getSessionName() ?? "") ||
			slugify(ctx.sessionManager.getSessionId()) ||
			"plan";
		return resolve(ctx.cwd, CONFIG_DIR_NAME, "plans", `${stem}.md`);
	}

	/** Rewrite the saved plan file with the current todo progress. */
	async function writePlanFile(path: string): Promise<void> {
		const document: PlanDocument = planDoc ?? { name: "Plan", isProject: false, body: "", todos: todoItems };
		const markdown = renderPlanDocument(document, todoItems);
		await withFileMutationQueue(path, async () => {
			await mkdir(dirname(path), { recursive: true });
			await writeFile(path, markdown, "utf8");
		});
	}

	/** Save the current plan document. Returns the path, or undefined when there is no plan. */
	async function savePlan(ctx: ExtensionContext, name?: string): Promise<string | undefined> {
		if (todoItems.length === 0) return undefined;
		const path = name ? planPath(ctx, name) : (planFile ?? planPath(ctx));
		await writePlanFile(path);
		planFile = path;
		persistState();
		return path;
	}

	/** Ask what to do with the current plan: save, execute, refine, or stay. */
	async function offerPlanNextActions(ctx: ExtensionContext): Promise<void> {
		const todoListText = todoItems.map((t, i) => `${i + 1}. ☐ ${t.text}`).join("\n");
		const planTodoListMessage = {
			customType: "plan-todo-list",
			content: `**Plan Steps (${todoItems.length}):**\n\n${todoListText}`,
			display: true,
		};

		// ACP clients (e.g. pi-acp) support only select/confirm: editor/input
		// requests are cancelled with a "not supported in ACP yet" message. Keep
		// the multiline editor for the TUI and fall back to chatting elsewhere.
		const canEditRefinement = ctx.mode === "tui";
		const refineChoice = canEditRefinement ? "Refine the plan" : "Refine the plan (type next message)";
		const choices = [
			"Execute the plan (track progress)",
			"Save plan to file",
			"Stay in plan mode",
			refineChoice,
		];

		// Saving keeps the plan open, so ask again until the user picks something else.
		let choice: string | undefined;
		while (true) {
			choice = await ctx.ui.select("Plan mode - what next?", choices);

			if (choice !== "Save plan to file") break;

			const path = await savePlan(ctx);
			if (path) {
				ctx.ui.notify(`Saved plan to ${path}`, "info");
			}
		}

		if (choice?.startsWith("Execute")) {
			const firstTodoItem = todoItems[0];
			if (!firstTodoItem) return;

			planModeEnabled = false;
			executionMode = true;
			restoreNormalModeTools();
			updateStatus(ctx);
			persistState();

			const remainingList = todoItems.map((t) => `${t.step}. ${t.text}`).join("\n");
			const execMessage = `Execute the plan.

Remaining steps:
${remainingList}

Start with: ${firstTodoItem.text}
After completing a step, include a [DONE:n] tag in your response.`;
			pi.sendMessage(planTodoListMessage, { deliverAs: "followUp" });
			pi.sendMessage(
				{ customType: "plan-mode-execute", content: execMessage, display: true },
				{ triggerTurn: true, deliverAs: "followUp" },
			);
		} else if (choice === refineChoice) {
			if (canEditRefinement) {
				const refinement = await ctx.ui.editor("Refine the plan:", "");
				if (refinement?.trim()) {
					pi.sendMessage(planTodoListMessage, { deliverAs: "followUp" });
					pi.sendUserMessage(refinement.trim(), { deliverAs: "followUp" });
				}
			} else {
				// No free-text dialog available: ask the user to type the
				// refinement as their next chat message. Plan mode stays active.
				const hint =
					'Describe the refinement in your next message (for example: "Change phase 2 to ..."). The plan will be revised and saved in place.';
				ctx.ui.notify(hint, "info");
				pi.sendMessage(
					{ customType: "plan-refine-hint", content: `**Refine the plan**\n\n${hint}`, display: true },
					{ triggerTurn: false },
				);
			}
		}
	}

	/** Load a saved plan from .pi/plans back into plan mode. */
	async function loadPlan(
		ctx: ExtensionContext,
		name?: string,
	): Promise<{ path: string; document: PlanDocument } | undefined> {
		const dir = resolve(ctx.cwd, CONFIG_DIR_NAME, "plans");
		const files = (await readdir(dir).catch(() => [] as string[]))
			.filter((file) => file.toLowerCase().endsWith(".md"))
			.sort();
		if (files.length === 0) {
			ctx.ui.notify(`No saved plans found in ${dir}`, "warning");
			return undefined;
		}

		let file: string | undefined;
		if (name) {
			const wanted = name.toLowerCase().endsWith(".md") ? name : `${name}.md`;
			file =
				files.find((candidate) => candidate === wanted) ??
				files.find((candidate) => slugify(candidate.replace(/\.md$/i, "")) === slugify(name));
			if (!file) {
				ctx.ui.notify(`No saved plan named "${name}" in ${dir}`, "warning");
				return undefined;
			}
		} else if (ctx.hasUI) {
			const choice = await ctx.ui.select("Load which plan?", files);
			if (!choice) return undefined;
			file = choice;
		} else {
			ctx.ui.notify("Usage: /plan-load <name>", "warning");
			return undefined;
		}

		const path = resolve(dir, file);
		let content: string;
		try {
			content = await readFile(path, "utf8");
		} catch (error) {
			ctx.ui.notify(`Failed to read ${path}: ${(error as Error).message}`, "error");
			return undefined;
		}

		const document = extractPlanDocument(content);
		if (!document) {
			ctx.ui.notify(`No plan with todo items found in ${path}`, "warning");
			return undefined;
		}

		planDoc = document;
		todoItems = document.todos;
		planFile = path;
		planModeEnabled = true;
		executionMode = false;
		enablePlanModeTools();
		updateStatus(ctx);
		persistState();
		return { path, document };
	}

	function togglePlanMode(ctx: ExtensionContext): void {
		planModeEnabled = !planModeEnabled;
		executionMode = false;
		todoItems = [];
		planFile = undefined;
		planDoc = undefined;

		if (planModeEnabled) {
			enablePlanModeTools();
			ctx.ui.notify("Plan mode enabled. Built-in write tools disabled.");
		} else {
			restoreNormalModeTools();
			ctx.ui.notify("Plan mode disabled. Full access restored.");
		}
		updateStatus(ctx);
		persistState();
	}

	pi.registerCommand("plan", {
		description: "Toggle plan mode (read-only exploration)",
		handler: async (_args, ctx) => togglePlanMode(ctx),
	});

	pi.registerCommand("todos", {
		description: "Show current plan todo list",
		handler: async (_args, ctx) => {
			if (todoItems.length === 0) {
				ctx.ui.notify("No todos. Create a plan first with /plan", "info");
				return;
			}
			const list = todoItems.map((item, i) => `${i + 1}. ${item.completed ? "✓" : "○"} ${item.text}`).join("\n");
			const saved = planFile ? `\n\nSaved to: ${planFile}` : "";
			ctx.ui.notify(`Plan Progress:\n${list}${saved}`, "info");
		},
	});

	pi.registerCommand("plan-save", {
		description: "Save the current plan todos to a markdown file",
		handler: async (args, ctx) => {
			const path = await savePlan(ctx, args.trim() || undefined);
			if (!path) {
				ctx.ui.notify("No plan to save. Create one first with /plan.", "warning");
				return;
			}
			ctx.ui.notify(`Saved plan to ${path}`, "info");
		},
	});

	pi.registerCommand("plan-load", {
		description: "Load a saved plan from .pi/plans to refine or execute it",
		handler: async (args, ctx) => {
			const loaded = await loadPlan(ctx, args.trim() || undefined);
			if (!loaded) return;
			ctx.ui.notify(`Loaded plan "${loaded.document.name}" from ${loaded.path}`, "info");
			if (ctx.hasUI) {
				await offerPlanNextActions(ctx);
			}
		},
	});

	pi.registerShortcut(Key.ctrlAlt("p"), {
		description: "Toggle plan mode",
		handler: async (ctx) => togglePlanMode(ctx),
	});

	// Block destructive bash commands in plan mode
	pi.on("tool_call", async (event) => {
		if (!planModeEnabled || event.toolName !== "bash") return;

		const command = event.input.command as string;
		if (!isSafeCommand(command)) {
			return {
				block: true,
				reason: `Plan mode: command blocked (not allowlisted). Use /plan to disable plan mode first.\nCommand: ${command}`,
			};
		}
	});

	// Filter out stale plan mode context when not in plan mode
	pi.on("context", async (event) => {
		if (planModeEnabled) return;

		return {
			messages: event.messages.filter((m) => {
				const msg = m as AgentMessage & { customType?: string };
				if (msg.customType === "plan-mode-context") return false;
				if (msg.role !== "user") return true;

				const content = msg.content;
				if (typeof content === "string") {
					return !content.includes("[PLAN MODE ACTIVE]");
				}
				if (Array.isArray(content)) {
					return !content.some(
						(c) => c.type === "text" && (c as TextContent).text?.includes("[PLAN MODE ACTIVE]"),
					);
				}
				return true;
			}),
		};
	});

	// Inject plan/execution context before a user prompt. Runs started by custom messages, such as
	// background task notifications, skip it: the context from the last prompt is still in the
	// conversation, and adding it again on every notification would only repeat it.
	pi.on("before_agent_start", async (event) => {
		if (event.messageType !== "user") return;

		if (planModeEnabled) {
			const savedPlanNote = planFile
				? `The current plan is saved at ${planFile}. Read that file before revising it; when the user asks for changes, output the full updated plan document in the required shape below.\n\n`
				: "";
			return {
				message: {
					customType: "plan-mode-context",
					content: `[PLAN MODE ACTIVE]
You are in plan mode - a read-only exploration mode for safe code analysis.

Restrictions:
- Built-in edit and write tools are disabled
- Other currently active tools remain available
- Bash is restricted to an allowlist of read-only commands

Ask clarifying questions using the questionnaire tool.
Use brave-search skill via bash for web research.

${savedPlanNote}Create a detailed plan document. Output it directly (do not wrap it in a code fence). Start with the title as the first line, with no YAML frontmatter or metadata above it:

# <Short descriptive title in Title Case>

Explore the relevant code first so the plan is grounded in reality - cite the specific files, modules, functions, data shapes, and call sites involved, and do not guess at paths or behavior.

Open the body with a "## Goal" section (or "## Overview") that summarizes in one or two sentences what we are changing and why.

Then continue with a reasoned explanation of this feature. Include the key details that make the plan actionable and the reasoning behind it:
- What exists today: the concrete files and symbols involved and how they interact.
- The proposed change and why: the approach you chose, alternatives considered and why they lose, assumptions, and open questions.
- Fit and constraints: existing patterns to follow, invariants to preserve, and effects on other parts of the system.
- Risks and edge cases: what could break and how the plan handles it.

Subheadings are optional - add them only where they help organize genuinely distinct parts of this plan; a short plan may need none. Do not pad the document, restate the Todos list, or add generic boilerplate. Use lists, tables, code blocks, or mermaid diagrams only where they add clarity.

End the document with the Todos checklist as its last section:

## Todos

- [ ] <concrete, ordered step used to track execution>
- [ ] <concrete, ordered step used to track execution>

Rules:
- Do not add YAML frontmatter or any metadata block above the title.
- The Todos checklist must be the last section of the document and list the concrete, ordered, independently verifiable steps used to track execution (2-8 items), each as a "- [ ]" checkbox on one line.
- The title is the document's "#" heading; keep it specific to this feature.
- Do NOT attempt to make changes - just describe what you would do.`,
					display: false,
				},
			};
		}

		if (executionMode && todoItems.length > 0) {
			const remaining = todoItems.filter((t) => !t.completed);
			const todoList = remaining.map((t) => `${t.step}. ${t.text}`).join("\n");
			return {
				message: {
					customType: "plan-execution-context",
					content: `[EXECUTING PLAN - Full tool access enabled]

Remaining steps:
${todoList}

Execute each step in order.
After completing a step, include a [DONE:n] tag in your response.`,
					display: false,
				},
			};
		}
	});

	// Track progress after each turn
	pi.on("turn_end", async (event, ctx) => {
		if (!executionMode || todoItems.length === 0) return;
		if (!isAssistantMessage(event.message)) return;

		markCompletedSteps(getTextContent(event.message), todoItems);
		// Always refresh: cheap, keeps the widget consistent even when nothing matched.
		updateStatus(ctx);
		persistState();
		if (planFile) {
			try {
				await writePlanFile(planFile);
			} catch (error) {
				ctx.ui.notify(`Failed to update plan file: ${(error as Error).message}`, "error");
			}
		}
	});

	// Handle plan completion and plan mode UI
	pi.on("agent_end", async (event, ctx) => {
		// Check if execution is complete
		if (executionMode && todoItems.length > 0) {
			// Fallback: the model wrapped up without [DONE:n] tags ("All steps complete").
			const lastAssistant = [...event.messages].reverse().find(isAssistantMessage);
			if (lastAssistant && allStepsComplete(getTextContent(lastAssistant))) {
				for (const t of todoItems) t.completed = true;
			}
			if (todoItems.every((t) => t.completed)) {
				if (planFile) {
					try {
						await writePlanFile(planFile);
					} catch (error) {
						ctx.ui.notify(`Failed to update plan file: ${(error as Error).message}`, "error");
					}
				}
				const completedList = todoItems.map((t) => `~~${t.text}~~`).join("\n");
				pi.sendMessage(
					{ customType: "plan-complete", content: `**Plan Complete!** ✓\n\n${completedList}`, display: true },
					// nextTurn: delivered with the next user prompt instead of triggering an
					// extra (expensive, reasoning-max) LLM turn to acknowledge the card.
					{ deliverAs: "nextTurn" },
				);
				executionMode = false;
				todoItems = [];
				planFile = undefined;
				planDoc = undefined;
				updateStatus(ctx);
				persistState(); // Save cleared state so resume doesn't restore old execution mode
			}
			return;
		}

		if (!planModeEnabled || !ctx.hasUI) return;

		// Extract the plan document (frontmatter + body) from the last assistant message.
		const lastAssistant = [...event.messages].reverse().find(isAssistantMessage);
		if (lastAssistant) {
			const document = extractPlanDocument(getTextContent(lastAssistant));
			if (document) {
				// If the plan was already saved, upsert it so refinements update the file.
				const previousAutoPath = planFile ? planPath(ctx) : undefined;
				planDoc = document;
				todoItems = document.todos;
				if (planFile) {
					let target = planFile;
					// Auto-named files follow the plan title: move the file if the
					// refined plan renamed it. Explicitly named files keep their path.
					const nextAutoPath = planPath(ctx);
					if (previousAutoPath === planFile && nextAutoPath !== planFile) {
						target = nextAutoPath;
						try {
							await unlink(planFile);
						} catch {
							// Old file may already be gone.
						}
						planFile = target;
					}
					try {
						await writePlanFile(target);
						ctx.ui.notify(`Updated plan file ${target}`, "info");
					} catch (error) {
						ctx.ui.notify(`Failed to update plan file: ${(error as Error).message}`, "error");
					}
				}
			}
		}

		if (todoItems.length === 0) return;
		persistState();

		await offerPlanNextActions(ctx);
	});

	// Restore state on session start/resume
	pi.on("session_start", async (_event, ctx) => {
		if (pi.getFlag("plan") === true) {
			planModeEnabled = true;
		}

		const entries = ctx.sessionManager.getEntries();

		// Restore persisted state
		const planModeEntry = entries
			.filter((e: { type: string; customType?: string }) => e.type === "custom" && e.customType === "plan-mode")
			.pop() as { data?: PlanModeState } | undefined;

		if (planModeEntry?.data) {
			planModeEnabled = planModeEntry.data.enabled ?? planModeEnabled;
			todoItems = planModeEntry.data.todos ?? todoItems;
			executionMode = planModeEntry.data.executing ?? executionMode;
			toolsBeforePlanMode = planModeEntry.data.toolsBeforePlanMode ?? toolsBeforePlanMode;
			planFile = planModeEntry.data.planFile ?? planFile;
			planDoc = planModeEntry.data.document ?? planDoc;
		}

		// On resume: re-scan messages to rebuild completion state
		// Only scan messages AFTER the last "plan-mode-execute" to avoid picking up [DONE:n] from previous plans
		const isResume = planModeEntry !== undefined;
		if (isResume && executionMode && todoItems.length > 0) {
			// Find the index of the last plan-mode-execute entry (marks when current execution started)
			let executeIndex = -1;
			for (let i = entries.length - 1; i >= 0; i--) {
				const entry = entries[i] as { type: string; customType?: string };
				if (entry.customType === "plan-mode-execute") {
					executeIndex = i;
					break;
				}
			}

			// Only scan messages after the execute marker
			const messages: AssistantMessage[] = [];
			for (let i = executeIndex + 1; i < entries.length; i++) {
				const entry = entries[i];
				if (entry.type === "message" && "message" in entry && isAssistantMessage(entry.message as AgentMessage)) {
					messages.push(entry.message as AssistantMessage);
				}
			}
			const allText = messages.map(getTextContent).join("\n");
			markCompletedSteps(allText, todoItems);
		}

		if (planModeEnabled) {
			enablePlanModeTools();
		}
		updateStatus(ctx);
	});
}
