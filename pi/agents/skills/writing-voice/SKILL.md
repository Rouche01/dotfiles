---
name: writing-voice
description: Richard's LinkedIn writing voice plus how to choose the form of a post (job, reader, length, ending). Use for every LinkedIn post, rewrite, or edit.
---

# Writing voice

Two halves. **Voice** is constant. **Form** is chosen per post.

`references/linkedin-samples.md` is voice calibration only: it shows how
Richard sounds, not what shape the next post should take. All four samples
are announcements or teaching posts, so copying their structure turns
everything into a 250-word launch post. Do not do that.

## Voice (always true)

- First person, "I" and "my". Not "we", not the impersonal "one".
- Concrete names and numbers: Mem0, Letta, MiniLM, Beszel, 21%, 1.25×.
  Real examples in quotes ("I live in Berlin" → Paris).
- Name the limitation when there is one, in a clause rather than a
  boilerplate disclaimer: "one run, not a benchmark", "what it doesn't
  fix", "I hadn't fully worked through".
- Credit other people's work by name instead of "research shows".
- State design boundaries as rules: "SSH stays the source of truth."
- No em dashes unless there is genuinely no other punctuation that works.
  Use a comma, a colon, parentheses, or a sentence break.
- No emoji except the 🔗 and 📄 link markers.
- No engagement bait ("Agree?", "Thoughts?", "Here's what nobody tells
  you"), no emoji-punctuated lists.
- **Read-aloud test:** if a sentence sounds like something Richard would
  say to a friend about what happened, keep it. If it sounds like docs or a
  report, rewrite it.

## Openers

The first two lines are all LinkedIn shows before "see more", so they must
stand alone and carry a claim, a moment, or a surprise. Never a definition
or the article's thesis restated.

Known shapes, from the samples:

- origin moment (S1): "Started from pure serendipity and following my
  curiosity with AI/ML, I created..."
- a turn on his own earlier post (S2): "Three weeks ago I wrote about
  VoltMem. The response was better than I expected. But it also surfaced..."
- "I built this for myself" (S3): "I built Fleetloom as a fun side project
  for my own little fleet..."
- wrong assumption corrected (S4): "For a while I assumed sentence
  transformers were what LLMs are built on. Turns out they're more like
  cousins."
- claim plus consequence: "Turning on prompt caching can cost you more than
  leaving it off..."

**Do not repeat an opener shape twice in a row.** Before choosing one, read
the first lines of the newest files in `~/.pi/agent/outbox/linkedin/`. If
the last post opened with an assumption, pick a different shape: a claim
plus its consequence, a concrete moment, a label line, or a direct
question.

## Choosing the form (decide before drafting)

1. **The message, in one sentence.** No "and". If it needs an "and", it's
   two posts.
2. **The reader, and what they already believe.** Specific reader, not
   "people interested in AI". If the post never addresses that reader
   ("if you run multi-step agents…"), add a line that does.
3. **The job**, which picks the shape, the length, and what the ending owes:

| Job | Shape | Guidance | Ending owes |
|---|---|---|---|
| **Announce** | what it is → one design decision → one limit | 90-150 | link block + hashtags |
| **Teach** | the surprise → the named cause or mechanism → what to do about it | 90-150 | takeaway, or a question |
| **Argue** | claim → why it holds → what it costs if it does | 60-110 | the specific counter-case invited |
| **Observe** | the moment → what it made Richard realize | 60-120 | the realization |

Announce is the only job that earns the full 🔗/📄 block. Other jobs end with
a single 📄 line under a sentence saying what the article adds.

**Hashtags: 3-5 on every job, not just announcements, and never the full
seven.** Pick the niche tag a searcher would browse for the topic
(`#PromptCaching`, `#AgentMemory`) plus one audience tag (`#LLMAgents`) and
one signature tag (`#BuildingInPublic`). Skip tags the post has no angle for
(`#Python`, `#OpenSource` when there is no repo) and broadcast tags like
`#AI`. Hashtags do almost nothing for reach; they are not a substitute for
a hook.

## Length: guidance, not a cap

- Prefer the shorter rung when it carries the same idea. Most drafts have
  one cuttable paragraph.
- **But never cut texture, the honesty beat, or the reader's question to
  hit a number.** If the shorter version reads like a changelog, keep the
  longer one. Brevity that costs the human parts is a bad trade.
- The floor is not fixed: a post with no texture under ~50 words is a note,
  not a post.

## Texture vs. structure

| Cut | Protect |
|---|---|
| transitions ("The billing made the trade-off sharper") | the concrete moment ("…and still watched the cache miss") |
| restating the hook in other words | the aside or admission that sounds like a person |
| a second example that proves the first | the odd specific detail (7,000 created / 15,000 read) |
| symmetrical summary clauses | the named limitation |

## Name the thing

If the source names a pattern or mechanism, put that name in the post, once,
and give the fix in the same breath. A named cause plus a fix is a lesson;
a named cause alone is a complaint. Use the source's name, don't invent one.

## When the post points at the article

If the goal is to send readers to the Field Note, do not recap it. Give the
one rule or heuristic a reader can apply today (the number, the threshold,
the decision it settles), then say plainly what the article adds beyond the
post: the formula, the per-provider notes, the tool. The link line starts
with that sentence, not with a bare URL.

## Hard nos

- Don't open with a definition or the article's thesis sentence. Open with a
  claim and its consequence, a concrete moment, or an admission. Don't reuse
  the opener shape of the last post in the outbox.
- Don't recap the source section by section. Pick one idea.
- Don't end on a link with no question unless the thing is an announcement
  and there's nothing genuine to ask.
- Don't stack imperatives ("Do X. Then Y.") for advice. Prefer a plain
  sentence that explains the mechanism: "Leave the starting list alone.
  Add new tools after it." reads better than "Freeze the prefix, append."

## Judging a draft (three reads before it settles)

A first draft is not a post. After writing it, run these three reads
separately. Each one must record what it found and what changed, or state
"clean" explicitly: a pass that finds nothing has to say so. Cap at three
passes; if read 3 still fails, ship the best draft and say why.

**Read 1: the scroller** (two seconds, on a phone)

- Do the first two lines stand alone as something interesting?
- Does line 1 carry a claim, a moment, or a surprise, rather than a
  definition or the article's thesis?
- Is its shape different from the first line of the most recent post in
  the outbox?
- Read only the first sentence of each paragraph: does that path tell the
  whole story in order?
- Is the reader addressed anywhere ("you", "your tokens")?
- If the source is a Field Note, is the link to it present, read from the
  draft rather than invented?
- Is there anything that can be deleted with no loss?

**Read 2: the target reader** (has the problem, does not know the jargon)

- Is the named cause explained in the same breath as it is named?
- Are the numbers glossed so a skimmer knows what they mean for them?
- Does the post name one thing the reader can carry away and repeat?
- Is the closing question answerable by someone who has not read the
  source article?
- Do the question's options match what the post actually argued? Offer
  every option the post discussed, including the recommended one.
- If the evidence comes from one provider, model, or tool, is the scope
  stated in a clause so a reader outside it knows whether it applies?
  Don't scrub the name: keep it, and say whether the mechanism travels.

**Read 3: Richard, read aloud**

- Any sentence that sounds like docs or a checklist?
- Any stacked imperatives ("Freeze X, append Y")? Rewrite as a plain
  sentence explaining the mechanism.
- Is the honesty beat present, in a clause rather than a paragraph?
- Any em dash, emoji other than the link markers, or engagement bait?
- Any transition sentence that carries no claim, evidence, or limitation?

Write the result after the post in the outbox file:

```
### review
read 1 (scroller):  <one line: what changed, or clean>
read 2 (reader):    <one line>
read 3 (read aloud): <one line>
verdict: ship | revise once more
```

## Decision header

Put this at the top of the outbox file, above the post:

```
job: teach · reader: devs running multi-step agents
message: changing the tool list invalidates the whole cached prefix
length: 180 words (kept the honesty beat and the closing question)
```

It makes the shape rejectable before Richard reads the draft, and the
headers are what to review when tuning this skill.
