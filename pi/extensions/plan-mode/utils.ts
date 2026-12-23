/**
 * Pure utility functions for plan mode.
 * Extracted for testability.
 */

// Destructive commands blocked in plan mode
const DESTRUCTIVE_PATTERNS = [
	/\brm\b/i,
	/\brmdir\b/i,
	/\bmv\b/i,
	/\bcp\b/i,
	/\bmkdir\b/i,
	/\btouch\b/i,
	/\bchmod\b/i,
	/\bchown\b/i,
	/\bchgrp\b/i,
	/\bln\b/i,
	/\btee\b/i,
	/\btruncate\b/i,
	/\bdd\b/i,
	/\bshred\b/i,
	/(^|[^<])>(?!>)/,
	/>>/,
	/\bnpm\s+(install|uninstall|update|ci|link|publish)/i,
	/\byarn\s+(add|remove|install|publish)/i,
	/\bpnpm\s+(add|remove|install|publish)/i,
	/\bpip\s+(install|uninstall)/i,
	/\bapt(-get)?\s+(install|remove|purge|update|upgrade)/i,
	/\bbrew\s+(install|uninstall|upgrade)/i,
	/\bgit\s+(add|commit|push|pull|merge|rebase|reset|checkout|branch\s+-[dD]|stash|cherry-pick|revert|tag|init|clone)/i,
	/\bsudo\b/i,
	/\bsu\b/i,
	/\bkill\b/i,
	/\bpkill\b/i,
	/\bkillall\b/i,
	/\breboot\b/i,
	/\bshutdown\b/i,
	/\bsystemctl\s+(start|stop|restart|enable|disable)/i,
	/\bservice\s+\S+\s+(start|stop|restart)/i,
	/\b(vim?|nano|emacs|code|subl)\b/i,
];

// Safe read-only commands allowed in plan mode
const SAFE_PATTERNS = [
	/^\s*cat\b/,
	/^\s*head\b/,
	/^\s*tail\b/,
	/^\s*less\b/,
	/^\s*more\b/,
	/^\s*grep\b/,
	/^\s*find\b/,
	/^\s*ls\b/,
	/^\s*pwd\b/,
	/^\s*echo\b/,
	/^\s*printf\b/,
	/^\s*wc\b/,
	/^\s*sort\b/,
	/^\s*uniq\b/,
	/^\s*diff\b/,
	/^\s*file\b/,
	/^\s*stat\b/,
	/^\s*du\b/,
	/^\s*df\b/,
	/^\s*tree\b/,
	/^\s*which\b/,
	/^\s*whereis\b/,
	/^\s*type\b/,
	/^\s*env\b/,
	/^\s*printenv\b/,
	/^\s*uname\b/,
	/^\s*whoami\b/,
	/^\s*id\b/,
	/^\s*date\b/,
	/^\s*cal\b/,
	/^\s*uptime\b/,
	/^\s*ps\b/,
	/^\s*top\b/,
	/^\s*htop\b/,
	/^\s*free\b/,
	/^\s*git\s+(status|log|diff|show|branch|remote|config\s+--get)/i,
	/^\s*git\s+ls-/i,
	/^\s*npm\s+(list|ls|view|info|search|outdated|audit)/i,
	/^\s*yarn\s+(list|info|why|audit)/i,
	/^\s*node\s+--version/i,
	/^\s*python\s+--version/i,
	/^\s*curl\s/i,
	/^\s*wget\s+-O\s*-/i,
	/^\s*jq\b/,
	/^\s*sed\s+-n/i,
	/^\s*awk\b/,
	/^\s*rg\b/,
	/^\s*fd\b/,
	/^\s*bat\b/,
	/^\s*eza\b/,
];

export function isSafeCommand(command: string): boolean {
	const isDestructive = DESTRUCTIVE_PATTERNS.some((p) => p.test(command));
	const isSafe = SAFE_PATTERNS.some((p) => p.test(command));
	return !isDestructive && isSafe;
}

export interface TodoItem {
	step: number;
	text: string;
	completed: boolean;
	id?: string;
}

export function cleanStepText(text: string): string {
	let cleaned = text
		.replace(/\*{1,2}([^*]+)\*{1,2}/g, "$1") // Remove bold/italic
		.replace(/`([^`]+)`/g, "$1") // Remove code
		// Keep the leading verb: "Read hello.js, then add..." must stay readable
		// once the plan is saved as a checklist.
		.replace(/\s+/g, " ")
		.trim();

	if (cleaned.length > 0) {
		cleaned = cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
	}
	// Keep full text: the exec message and widget display need the whole step.
	// The widget truncates for display (see updateStatus in index.ts).
	return cleaned;
}

export function extractTodoItems(message: string): TodoItem[] {
	const items: TodoItem[] = [];
	// Take the LAST "Plan:" section: since getTextContent includes thinking blocks,
	// a draft in the reasoning block can precede the user-visible plan in the text
	// block — the text block comes last in content order.
	const headers = [...message.matchAll(/\*{0,2}Plan:\*{0,2}\s*\n/gi)];
	if (headers.length === 0) return items;
	const lastHeader = headers[headers.length - 1];
	const planSection = message.slice((lastHeader.index ?? 0) + lastHeader[0].length);
	// Full-line capture: step titles may contain bold/italic/backticks ("1. **Step** \`x\` …").
	// cleanStepText strips the markdown; / and - items are still skipped below.
	const numberedPattern = /^\s*(\d+)[.)]\s+(.+)$/gm;

	for (const match of planSection.matchAll(numberedPattern)) {
		const text = match[2]
			.trim()
			.replace(/\*{1,2}$/, "")
			.trim();
		if (text.length > 5 && !text.startsWith("/") && !text.startsWith("-")) {
			const cleaned = cleanStepText(text);
			if (cleaned.length > 3) {
				items.push({ step: items.length + 1, text: cleaned, completed: false });
			}
		}
	}
	return items;
}

export function extractDoneSteps(message: string): number[] {
	const steps: number[] = [];
	// Canonical and bracket variants: [DONE:1], [DONE: 1], [DONE 1], [Done:1]
	for (const match of message.matchAll(/\[DONE\s*:?\s*(\d+)\]/gi)) {
		steps.push(Number(match[1]));
	}
	// "Done: 1" without brackets
	for (const match of message.matchAll(/\bDone\s*:\s*(\d+)\b/gi)) {
		steps.push(Number(match[1]));
	}
	// "Step 1 done", "Step 2 is complete", "Step 3 finished" — adjacency-anchored,
	// so "Step 9 is not done" / "Step 9 incomplete" never match.
	for (const match of message.matchAll(/\bStep\s*(\d+)\s+(?:is\s+)?(?:done|complete|completed|finished)\b/gi)) {
		steps.push(Number(match[1]));
	}
	return [...new Set(steps)];
}

export function markCompletedSteps(text: string, items: TodoItem[]): number {
	const doneSteps = extractDoneSteps(text);
	let marked = 0;
	for (const step of doneSteps) {
		const item = items.find((t) => t.step === step && !t.completed);
		if (item) {
			item.completed = true;
			marked++;
		}
	}
	return marked;
}

// Whole-plan completion phrasing, used as a fallback when the model summarizes
// without [DONE:n] tags. Only consulted on the run's final message (agent_end).
export function allStepsComplete(message: string): boolean {
	return (
		/(?:all|every)\s+steps?\s+(?:are|is\s+)?(?:done|complete|completed|finished)/i.test(message) ||
		/\b(?:the\s+)?plan\s+(?:is\s+)?(?:complete|completed|done)\b/i.test(message)
	);
}

// Turn a human-provided name into a safe file stem.
export function slugify(text: string): string {
	return text
		.toLowerCase()
		.trim()
		.replace(/[^a-z0-9]+/g, "-")
		.replace(/^-+|-+$/g, "")
		.slice(0, 60);
}

export interface PlanDocument {
	name: string;
	overview?: string;
	isProject: boolean;
	body: string;
	todos: TodoItem[];
}

interface ParsedTodo {
	id?: string;
	content?: string;
	status?: string;
}

interface ParsedFrontmatter {
	name?: string;
	overview?: string;
	isProject?: boolean;
	todos: TodoItem[];
}

const COMPLETED_STATUSES = new Set(["completed", "complete", "done", "finished"]);

function unquoteYaml(value: string): string {
	const trimmed = value.trim();
	if (trimmed.length >= 2 && trimmed.startsWith('"') && trimmed.endsWith('"')) {
		try {
			return JSON.parse(trimmed) as string;
		} catch {
			return trimmed.slice(1, -1);
		}
	}
	if (trimmed.length >= 2 && trimmed.startsWith("'") && trimmed.endsWith("'")) {
		return trimmed.slice(1, -1).replace(/''/g, "'");
	}
	return trimmed;
}

function yamlScalar(value: string): string {
	const single = value.replace(/\s+/g, " ").trim();
	if (/^[A-Za-z0-9][A-Za-z0-9 _.,()/'+-]*$/.test(single) && !single.includes(": ") && !single.includes(" #")) {
		return single;
	}
	return JSON.stringify(single);
}

function assignTodoField(todo: ParsedTodo, text: string): void {
	const match = text.match(/^([A-Za-z_][\w-]*):\s*(.*)$/);
	if (!match) return;
	const key = match[1].toLowerCase();
	const value = unquoteYaml(match[2]);
	if (key === "id") todo.id = value;
	else if (key === "content") todo.content = value;
	else if (key === "status") todo.status = value;
}

function parseFrontmatter(content: string): ParsedFrontmatter | undefined {
	let name: string | undefined;
	let overview: string | undefined;
	let isProject: boolean | undefined;
	const rawTodos: ParsedTodo[] = [];
	let inTodos = false;
	let current: ParsedTodo | undefined;

	for (const rawLine of content.split("\n")) {
		const line = rawLine.replace(/\s+$/, "");
		if (!line.trim()) continue;
		const indent = line.length - line.trimStart().length;
		const body = line.trim();

		if (indent === 0) {
			inTodos = false;
			current = undefined;
			const match = body.match(/^([A-Za-z_][\w-]*):\s*(.*)$/);
			if (!match) continue;
			const key = match[1].toLowerCase();
			const value = match[2];
			if (key === "name") name = unquoteYaml(value);
			else if (key === "overview") overview = unquoteYaml(value);
			else if (key === "isproject") isProject = value.trim().toLowerCase() === "true";
			else if (key === "todos") inTodos = true;
			continue;
		}

		if (!inTodos) {
			if (overview !== undefined) overview = `${overview} ${unquoteYaml(body)}`.trim();
			continue;
		}

		if (body.startsWith("-")) {
			current = {};
			rawTodos.push(current);
			const rest = body.replace(/^-\s*/, "");
			if (rest) assignTodoField(current, rest);
			continue;
		}
		if (current) assignTodoField(current, body);
	}

	const todos: TodoItem[] = [];
	for (const raw of rawTodos) {
		const text = (raw.content ?? "").trim();
		if (!text) continue;
		const step = todos.length + 1;
		const status = (raw.status ?? "").trim().toLowerCase();
		const id = (raw.id ?? "").trim() || slugify(text) || `step-${step}`;
		todos.push({ step, text, completed: COMPLETED_STATUSES.has(status), id });
	}

	if (name === undefined && overview === undefined && isProject === undefined && todos.length === 0) {
		return undefined;
	}
	return { name, overview, isProject, todos };
}

interface FoundFrontmatter extends ParsedFrontmatter {
	fmStart: number;
	bodyStart: number;
}

function findLastFrontmatter(message: string): FoundFrontmatter | undefined {
	const lines = message.split("\n");
	let best: FoundFrontmatter | undefined;
	let i = 0;
	while (i < lines.length) {
		if (lines[i].trim() !== "---") {
			i++;
			continue;
		}
		let j = i + 1;
		while (j < lines.length && lines[j].trim() !== "---") j++;
		if (j >= lines.length) break;
		const parsed = parseFrontmatter(lines.slice(i + 1, j).join("\n"));
		if (!parsed) {
			i++;
			continue;
		}
		let fmStart = 0;
		for (let k = 0; k < i; k++) fmStart += lines[k].length + 1;
		let bodyStart = 0;
		for (let k = 0; k <= j; k++) bodyStart += lines[k].length + 1;
		best = { ...parsed, fmStart, bodyStart };
		i = j + 1;
	}
	return best;
}

function findHeading(text: string): string | undefined {
	let heading: string | undefined;
	for (const match of text.matchAll(/^#\s+(.+?)\s*#*\s*$/gm)) {
		heading = match[1].trim();
	}
	return heading;
}

function extractCheckboxTodos(message: string): TodoItem[] {
	const items: TodoItem[] = [];
	for (const match of message.matchAll(/^\s*[-*]\s+\[( |x|X)\]\s+(.+)$/gm)) {
		const text = match[2].trim();
		if (text.length <= 3) continue;
		items.push({
			step: items.length + 1,
			text,
			completed: match[1].toLowerCase() === "x",
			id: slugify(text) || undefined,
		});
	}
	return items;
}

function fallbackBody(message: string, name: string): string {
	const planHeaders = [...message.matchAll(/\*{0,2}Plan:\*{0,2}\s*\n/gi)];
	let section = message;
	if (planHeaders.length > 0) {
		section = message.slice(planHeaders[planHeaders.length - 1].index ?? 0);
	} else {
		const headingIndex = message.search(/^#\s+/m);
		if (headingIndex >= 0) section = message.slice(headingIndex);
	}
	section = section.trim();
	if (/^#\s+/.test(section)) return section;
	return `# ${name}\n\n${section}`;
}

function stripTrailingFence(body: string, wrapped: boolean): string {
	const trimmed = body.trim();
	if (!wrapped) return trimmed;
	const lines = trimmed.split("\n");
	if (lines.length >= 2 && lines[lines.length - 1].trim() === "```") {
		return lines.slice(0, -1).join("\n").trim();
	}
	return trimmed;
}

function extractTodosSection(text: string): TodoItem[] {
	const lines = text.split("\n");
	const headingIndex = lines.findIndex((line) => /^##\s+Todos\s*$/i.test(line));
	if (headingIndex < 0) return [];

	const items: TodoItem[] = [];
	for (let i = headingIndex + 1; i < lines.length; i++) {
		const line = lines[i];
		if (/^#{1,2}\s+/.test(line)) break;
		const match = line.match(/^\s*[-*]\s+\[( |x|X)\]\s+(.+)$/);
		if (!match) continue;
		const text = match[2].trim();
		if (text.length <= 3) continue;
		items.push({
			step: items.length + 1,
			text,
			completed: match[1].toLowerCase() === "x",
			id: slugify(text) || undefined,
		});
	}
	return items;
}

// Build the markdown body: an H1 title, a `## Todos` checklist (kept in sync
// with `todos`), and the rest of the plan prose. Any existing Todos section
// in the body is replaced so statuses stay in one place.
function buildPlanBody(body: string, name: string, todos: TodoItem[]): string {
	const trimmed = body.trim();
	const lines = trimmed ? trimmed.split("\n") : [];
	const firstContent = lines.findIndex((line) => line.trim() !== "");
	const rest = firstContent >= 0 && /^#\s+/.test(lines[firstContent]) ? lines.slice(firstContent + 1) : lines;

	const filtered: string[] = [];
	let skippingTodos = false;
	for (const line of rest) {
		if (/^##\s+Todos\s*$/i.test(line)) {
			skippingTodos = true;
			continue;
		}
		if (skippingTodos && /^#{1,2}\s+/.test(line)) skippingTodos = false;
		if (!skippingTodos) filtered.push(line);
	}

	const restText = filtered.join("\n").trim();
	const todoLines = todos.map((todo) => `- [${todo.completed ? "x" : " "}] ${todo.text}`);
	const out = [`# ${name}`, "", "## Todos", "", ...todoLines];
	if (restText) out.push("", restText);
	return out.join("\n");
}

/** Parse a plan message (frontmatter document or legacy `Plan:` list) into a document. */
export function extractPlanDocument(message: string): PlanDocument | undefined {
	const normalized = message.replace(/\r\n/g, "\n");
	const found = findLastFrontmatter(normalized);

	let todos = found?.todos ?? [];
	let name = found?.name?.trim();
	const overview = found?.overview?.trim();
	const isProject = found?.isProject ?? false;
	let body = found ? normalized.slice(found.bodyStart).trim() : "";

	if (todos.length === 0) todos = extractTodosSection(body);
	if (todos.length === 0) todos = extractTodoItems(normalized);
	if (todos.length === 0) todos = extractCheckboxTodos(normalized);
	if (todos.length === 0) return undefined;

	if (!name) name = findHeading(body) ?? findHeading(normalized) ?? "Plan";
	if (!body) body = fallbackBody(normalized, name);
	const wrapped = found ? /^```/m.test(normalized.slice(0, found.fmStart)) : /^```/.test(normalized.trimStart());
	body = stripTrailingFence(body, wrapped);

	return { name, overview, isProject, body, todos };
}

/** Render a plan document with up-to-date todo statuses. */
export function renderPlanDocument(doc: PlanDocument, todos: TodoItem[]): string {
	// Keep the frontmatter flat (single-line key: value pairs): Zed's markdown
	// preview renders flat frontmatter as a metadata table, but falls back to a
	// raw code block when it contains nested values such as a todos list.
	const lines: string[] = ["---", `name: ${yamlScalar(doc.name)}`];
	if (doc.overview) lines.push(`overview: ${yamlScalar(doc.overview)}`);
	lines.push(`isProject: ${doc.isProject ? "true" : "false"}`);
	lines.push("---", "");
	lines.push(buildPlanBody(doc.body, doc.name, todos));
	lines.push("");
	return lines.join("\n");
}
