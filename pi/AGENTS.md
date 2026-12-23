# Global rules

- Use the package manager and tooling the repo already uses.
- Don't add dependencies without asking.
- Keep changes scoped to the task; don't touch unrelated files.
- Run the repo's check/test command before saying you're done, and report the result.
- Never commit secrets or real `.env` values.

## Communication

- Explain in plain language: say what it means and why it matters, then how it works.
- Prefer plain words over jargon; if a term or acronym is needed, define it the first time.
- Keep exact technical details: real file paths, symbol names, commands, and numbers stay as-is.
- Don't trade precision for simplicity — explain the detail rather than dropping it.

## Delegation
- Decide whether to delegate before you read any code.
- Broad searches (where something is handled, every caller of a function): launch a `scout`.
- A change that touches more than three files: launch a `worker` with the goal; don't read those files first.
- Independent parts: one subagent each, launched in parallel.
- A quick lookup in one file or a one-line edit: do it yourself.
- Don't redo a subagent's work to check it; read only the lines its report cites.
- You keep the decisions and write the final answer.

## Review before commit

- Never run `git commit` until the user has read the change.
- Before committing, show the diff of exactly what would be committed
  (`git diff` plus any untracked files, or `git diff --cached` if already
  staged), explain what it does, and wait for explicit approval.
- Stage only what was reviewed. If anything changes after the review, show the
  new diff before committing.
- If a commit was already made without review, say so and offer
  `git reset --soft <parent>` so the change can be reviewed before re-committing.
