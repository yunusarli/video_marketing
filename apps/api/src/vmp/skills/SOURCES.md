# Where the skills come from

The skills in this folder are written for this platform. They were not copied from anywhere:
the files of public skills named below were read line by line, the parts that hold up for
code-rendered app marketing videos were kept as ideas, and each skill was then written here
in our own words and fitted to our kit, our tools and our formats.

Nothing in this folder is fetched or updated while an agent runs. A skill changes only
through a commit, and `tests/test_skills.py` checks every file on each run (no links, no
commands, no hidden characters, no text addressed to the model). See ADR-0018.

## What was read, on 2026-12-12

| Source | License | What it gave |
|---|---|---|
| Melvynx/video-agent-skill: `short-editing` (its `SKILL.md`, `design-system`, `music`, `sfx`, `shorts-codes`) and `studio-script` (its `SKILL.md`, `hooks`, `script-rules`, `ai-tells`, `viral`) | MIT | Pacing and "every beat is an action", exit and entrance rules, the tableau idea, safe areas, calm music under a voice, hits only on payoffs, hook formulas and the hook score, script structure, machine-written tells, measuring outliers against an account's median |
| remotion-dev/skills: `remotion-markup` (its `SKILL.md`, `audio`, `sfx`, `transitions`, `timing`) | Remotion's own guidance | Frame-driven animation, clamped interpolation and easing, sequencing, audio props |

Also found and not used: mohitagw15856/pm-claude-skills (`short-form-script`),
boring-marketing-com/ai-short-form-video-skill (no license stated) and
Neelshah1810/Claude-Video-Skills (built around its own HTML renderer).

## What was left out on purpose

- Everything tied to another tool chain: their render engines, setup scripts, command lines,
  folder layouts, talking-head camera editing.
- Lines that tell the agent to send the user to a web page or to promote a paid product.
- Steps that download songs from video sites or use well-known songs. Our music is generated
  for us and described by sound, never by artist or title.
- Steps that read key files or install software.
- Remote sound files referenced by address. Our sounds are files of the template.
- Remotion features our installed version or kit does not have.

## The skills

| Skill | Given to | Drawn from |
|---|---|---|
| `short-video-script` | the script writer | studio-script (script rules, tells) |
| `hook-craft` | hook research, analytics | studio-script (hook formulas, hook score) |
| `format-research` | competitor research, format research | studio-script (viral research) |
| `motion-design` | the video agent, the variation step | short-editing (design system, pacing, safe areas) |
| `remotion-craft` | the video agent, the variation step | remotion-markup, and our own kit |
| `sound-design` | the video agent | short-editing (music, sound effects), and our own tools |
| `quality-bar` | the video agent, the reviewer | short-editing (quality bar), and our own review rules |
