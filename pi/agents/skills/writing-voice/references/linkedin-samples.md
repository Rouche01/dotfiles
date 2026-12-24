# LinkedIn samples

Richard's own posts, verbatim. Sources of truth for `../SKILL.md`.
Do not edit these to "improve" them: they are evidence, not drafts.

## S1 — VoltMem launch

Started from pure serendipity and following my curiosity with AI/ML, I created a mini open-sourced project "VoltMem"; a memory layer for LLM agents that scales protection by how fast each type of fact actually changes.

What started as a philosophical conversation about how human minds handle stale beliefs; when to trust an old habit, when to question it, ended as a mathematical model then a working library.

The core problem: most LLM memory systems treat every stored fact the same. Your current mood and your hometown get equal protection. That's wrong because they age at completely different rates.

VoltMem scales protection by domain volatility:
→ "I prefer direct communication" (stable for years) — protected strongly
→ "I'm working on a database migration" (changes weekly) — held loosely
→ "I live in Berlin" — updates cleanly when you move to Paris

I tested it against Mem0 on three scenarios where current-truth retrieval matters. VoltMem retrieved the correct current fact in all three. The full benchmark is reproducible in the repo.

Honest caveat: this isn't a general benchmark beater. The pitch is current-truth retrieval on mixed-volatility personal memory specifically.

If you're building anything with persistent LLM memory, I'd genuinely like to hear where the stale-knowledge problem shows up in your work.

🔗 GitHub: https://lnkd.in/enu2arEQ
📄 Full writeup: https://lnkd.in/e-MmbSHN

#AI #LLM #MachineLearning #OpenSource #Python #BuildingInPublic

Notes: origin opener. "The core problem:" label lead-in. Arrow list of
quoted examples. Names the competitor and the result. Explicit
"Honest caveat:" beat. Specific invitation. Link block + 6 tags.
~260 words. Heavy em dash use (to be reduced per SKILL.md).

## S2 — three weeks later, sleep-time compute

Three weeks ago I wrote about VoltMem — a memory layer for LLM agents that protects facts by how fast they actually change.

The response was better than I expected. But it also surfaced something I hadn't fully worked through: VoltMem handles the write-time tradeoff well (protect stable facts, let volatile ones update), but it misses changes that don't arrive as dramatic contradictions. They build slowly, across multiple weak observations, over weeks.

A career change that emerges from four casual "my new job" mentions. A preference shift that only looks real in hindsight. The escalation math, correctly calibrated to reject noise, also misses the signal.

I went looking for how other people solve this. Found Letta's work on sleep-time compute — using idle cycles for memory consolidation, pattern detection, and retrospective audit. And realized I'd been staring at the human version my whole life without naming it.

The shower thoughts. The 3 AM drift where distant associations connect. The mental filing that happens when the task queue is empty but the system is still running.

Wrote up the full mapping: how sleep-time compute addresses VoltMem's hardest open problem, what it doesn't fix, and why the maintenance window matters for any agent with persistent memory.

Full writeup: https://lnkd.in/dBk8DXMr

If you're building anything with LLM memory — where does the stale-knowledge problem show up in your work? The use cases I haven't thought of are usually the most interesting ones.

🔗 GitHub: https://lnkd.in/enu2arEQ
📄 First article: https://lnkd.in/e-MmbSHN

#AI #LLM #MachineLearning #OpenSource #Python #BuildingInPublic #AgentMemory

Notes: turn opener on his own earlier post. Honest gap named early.
Micro-examples as fragments ("four casual 'my new job' mentions"). Credits
Letta by name. Short-fragment paragraph for rhythm. Closer = same
invitation, varied, plus the self-aware reason. 7 tags. ~230 words.

## S3 — Fleetloom

I built Fleetloom as a fun side project for my own little fleet: a private VPS and a laptop I converted into a home server, which i access over Tailscale.

I'm not an infra engineer. I watch those hosts with Beszel, and when I need to put a new project somewhere I ask an LLM. That gets a lot easier when the model has a real picture of my servers, not just the chat prompt. Beszel gives me graphs. I wanted something that could hand my assistant the live host context too, so the advice felt grounded instead of generic.

Fleetloom is a read-only MCP server and CLI that does that. It SSHes into your inventory, checks capacity, containers, and constraints, and returns a named host with reasons, or tells you that you need another box. Placement is calculated in code. The assistant explains the answer, but it never picks the host.

I also wired optional Beszel Hub enrichment into it. If you already run Beszel, Fleetloom can log into your Hub and enrich the same live host facts with short historical load and memory windows. SSH stays the source of truth. Nothing is installed on your servers, and Hub credentials stay in a local login file, not in your inventory.

So for me it's one loop now: Beszel for history, Fleetloom for "where should this go?", the assistant for the explanation. Built it for myself, open sourced it in case it's useful to someone else.

Notes: "I built X for myself" opener, lowercase "i". Credibility
defused up front ("I'm not an infra engineer"). Contrast with what
already exists. Crisp design boundaries stated as rules. Low-key closer,
no CTA, no hashtags, no links. ~200 words.

## S4 — sentence transformers and LLMs

For a while I assumed sentence transformers were what LLMs are built on. Turns out they're more like cousins.

I ran into this while working on VoltMem, the memory layer I'm building for AI agents. I was moving its embedding model (MiniLM) off PyTorch and onto FastEmbed, which runs it on ONNX Runtime. PyTorch was heavy because it's built for training as well as running models, and I only needed to turn sentences into vectors. Then I started digging into its architecture and exactly how it works.

I ended up writing it down, and it's now the first post in a series I'm calling Understanding LLMs.

Here's roughly what I learned. The original Transformer from 2017 was built for translation and had two halves. An encoder read the whole input at once, and a decoder wrote the output one token at a time. The models that came after either kept both halves or just one.

Encoder-only models like BERT and MiniLM let every token look at every other token, before and after it, and give you back vectors. That's what you use for embeddings and search.

Decoder-only models like GPT, Llama and Gemini only look backward. They score every token in their vocabulary, pick the next one, add it, and repeat. When people say "LLM" today, they almost always mean this branch.

Encoder-decoder models like T5 and Whisper kept both halves, with the decoder reading the encoder's output. They fit tasks like translation, summarization and speech-to-text.

The part that mattered most for my own work: an embedding model tells you two sentences are similar. It doesn't tell you which one is true. "Lives in Berlin" and "lives in Paris" end up close together, because they're about the same thing. That's useful for spotting a conflict, but it can't tell you which fact is current. In VoltMem, MiniLM finds the candidate memories and a later verifier decides whether they're really the same fact.

Notes: wrong-assumption opener. Concrete tooling detail with a reason.
Explicit structure ("Here's roughly what I learned." then three parallel
paragraphs). Returns to his own work for the payoff. Closes on the
insight, no CTA, no links, no hashtags. ~430 words.
