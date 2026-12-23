# Global rules

- Use the package manager and tooling the repo already uses.
- Don't add dependencies without asking.
- Keep changes scoped to the task; don't touch unrelated files.
- Run the repo's check/test command before saying you're done, and report the result.
- Never commit secrets or real `.env` values.

## Review before commit

- Never run `git commit` until the user has read the change.
- Before committing, show the diff of exactly what would be committed
  (`git diff` plus any untracked files, or `git diff --cached` if already
  staged), explain what it does, and wait for explicit approval.
- Stage only what was reviewed. If anything changes after the review, show the
  new diff before committing.
- If a commit was already made without review, say so and offer
  `git reset --soft <parent>` so the change can be reviewed before re-committing.
