# Developing this project with Claude Code

How the repository is set up, and the reasoning behind it. Based on Anthropic's Claude Code documentation and on published studies and practitioner reports, all read on 2026-12-05. Sources are at the end.

## The workflow

1. **Spec.** Run `/spec <feature>`. Claude interviews you and writes `docs/specs/NNN-name/spec.md`. You approve it.
2. **Build.** Start a fresh session (`/clear`) and run `/implement NNN`. Claude works test-first and runs `just check` after each task.
3. **Review.** `/implement` ends by launching the `spec-reviewer` agent, which checks the change against the spec with fresh eyes.
4. **Commit.** You review the diff and ask Claude to commit.

Bug fixes and small changes skip the spec: describe the problem, and ask for a failing test first.

Habits that matter:

- Use `/clear` between unrelated tasks. A long session full of old context gives worse results.
- If Claude has been corrected twice on the same thing, `/clear` and start again with a better prompt.
- Use plan mode (Shift+Tab) for anything you are unsure how to approach.
- Ask for evidence (the command and its output), not for "done".

## What is in the repository

| Path | Purpose | Loaded |
| --- | --- | --- |
| `CLAUDE.md` | Facts every session needs: where things are, the commands, the working rules, the boundaries | Every session |
| `.claude/rules/*.md` | Rules for one area of the code, scoped by path | Only when Claude touches matching files |
| `.claude/skills/spec`, `implement`, `adr` | The procedures behind `/spec`, `/implement` and `/adr` | Only when used |
| `.claude/agents/spec-reviewer.md` | A read-only reviewer with its own context | When `/implement` launches it |
| `.claude/settings.json` | Permissions and hooks shared by everyone who clones the repository | Every session |
| `.claude/hooks/format.py` | Formats each file after Claude edits it, once `ruff` and `prettier` are installed | After every edit |
| `docs/decisions/` | Architecture decision records | When relevant |
| `docs/specs/` | Feature specs | When relevant |

Personal overrides go in `CLAUDE.local.md` and `.claude/settings.local.json`, which are not committed.

## Why it is set up this way

**A short, hand-written `CLAUDE.md`.** A 2026 study from ETH Zurich tested context files across several coding agents. Generated files did not improve success and raised cost by about 20%, and hand-written ones gave a small, statistically insignificant gain. Repository overviews did not help agents find files. Anthropic's guidance agrees: every line takes some of Claude's attention on every task. So the file holds only what the code cannot show, and points to `docs/` for the rest. Add a line only after a mistake you had to correct, and remove lines that stop earning their place.

**Path-scoped rules, not one long file.** Rules for the backend load only when Claude works in the backend. This keeps the always-loaded context small.

**Skills for procedures.** A skill's instructions load only when it is used, so multi-step procedures cost nothing the rest of the time.

**Hooks and permissions for what must always happen.** Instructions are advisory; hooks and permission rules are enforced. Reading or editing `.env` is denied in `settings.json`, not merely discouraged in `CLAUDE.md`.

**Light specs, for features only.** In one 2026 benchmark, specs raised the share of merged agent changes for features and for changes spanning several files, and did little for bug fixes and refactors. Heavy spec frameworks added time and review burden without a matching gain. So a spec here is one page: goal, non-goals, acceptance criteria and edge cases.

**Decision records.** Practitioners report that agents otherwise re-open settled choices or quietly reverse them. The records are short, state the decision in force, and carry a status so an outdated one is not followed blindly. This rests on practitioner experience, not on a measured study.

**One check command and a strict mocking policy.** Claude works best with a pass/fail check it can run itself. A study of 1.2 million commits found agents add mocks more often than human developers do, so `CLAUDE.md` limits mocking to external services. Tests run against a real database.

**A reviewer with fresh context.** Anthropic's guidance is that asking the same session to recheck its own work adds little, while a separate reviewer that has not seen the reasoning finds more.

## What to add later

- **A Stop hook that runs `just check`**, so a turn cannot end with failing checks. Add it once spec 001 has created the command.
- **Continuous integration**, as the trusted run of the same checks.
- **A deployment skill** with `disable-model-invocation: true`, so only you can trigger a deployment.
- **More rules**, each one after a real mistake.

## Sources

- Anthropic, Claude Code documentation: [best practices](https://code.claude.com/docs/en/best-practices.md), [memory and `CLAUDE.md`](https://code.claude.com/docs/en/memory.md), [skills](https://code.claude.com/docs/en/skills.md), [subagents](https://code.claude.com/docs/en/sub-agents.md), [hooks](https://code.claude.com/docs/en/hooks.md), [settings](https://code.claude.com/docs/en/settings.md), [large codebases](https://code.claude.com/docs/en/large-codebases.md)
- ETH Zurich, evaluation of repository context files for coding agents: [arXiv 2602.11988](https://arxiv.org/abs/2602.11988)
- Efficiency study of `AGENTS.md` files: [arXiv 2601.20404](https://arxiv.org/abs/2601.20404)
- Hora and Robbes, mocking in agent-written commits: [arXiv 2602.00409](https://arxiv.org/abs/2602.00409)
- OpenAI, [Harness engineering](https://openai.com/index/harness-engineering/)
- Birgitta Böckeler, [spec-driven development tools](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Uvik, [spec-driven development benchmark](https://uvik.net/?p=7598) (a single vendor's benchmark, not peer reviewed)
- [MADR](https://adr.github.io/madr/), the decision record format
- O'Reilly Radar, [Coding agents love decision records](https://oreilly.com/radar/coding-agents-love-decision-records/)
