# Before / after

Same source material (the Field Note on prompt caching). The "before" is
what the agent produced with no style guide; the "after" applies
`../SKILL.md`. Use this as the contrast, not as a template to copy.

## Before (dry, no skill)

> Prompt caching is a bet on reuse, not a discount you get for turning it
> on. If your agent keeps changing the beginning of its prompt, that bet
> can lose.
>
> I looked at a multi-step agent run with the same system prompt at every
> step. It still missed cache when new tools unlocked mid-run.
>
> On Claude, the prefix order is simple: tools, system, messages. Change
> the tool list, and everything after it starts over. A breakpoint further
> down cannot repair that.

Why it fails the guide: opens with a definition, no admission or surprise,
every sentence explains, no honesty beat, no specific invitation, reads
like the article's abstract.

## After (voice applied)

> For a while I assumed prompt caching was a discount you turn on.
>
> It isn't. It's a bet on reuse, and if your agent keeps rewriting the
> start of its prompt, that bet loses.
>
> I hit this while measuring a multi-step agent run. Same system prompt at
> every step, so I expected cache hits. It still missed once new tools
> unlocked mid-run and the tool list changed under it.
>
> On Claude the order is tools, system, messages. Touch the tool list and
> everything after it starts over. A breakpoint further down can't repair
> that.
>
> So the rule is boring: freeze the start, then append the rest.
>
> The economics are the part I hadn't done properly. With Sonnet's
> 5-minute cache, a write costs 1.25× normal input and a read costs 0.05×.
> Break-even came out near a 21% read share. On the 1-hour cache the write
> is 2.0×, so you need about 51%.
>
> I built a small CLI to score a finished run, so the policy gets chosen
> from numbers instead of a hunch.
>
> If you're running multi-step agents, I'd like to hear where your prefix
> shifts without anyone noticing.
>
> 📄 Writeup: https://fieldnotes.theemate.com/prompt-cache-pays-when-the-prefix-stays-still/

What changed: wrong-assumption opener (S4), concrete moment ("I hit this
while..."), one honesty beat ("the part I hadn't done properly"), numbers
named, a specific invitation (S1/S2), no em dashes.
