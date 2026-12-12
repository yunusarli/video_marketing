# Spec 008: Skills and sound

- **Status:** done
- **Plan:** `plan.md` sections 4, 5.2 and 5.3
- **Decisions:** ADR-0018, ADR-0019, ADR-0004, ADR-0013, ADR-0014

## Goal

Videos that hold attention: scenes that act out the script, a music bed, a few sound hits, and scripts and hooks written to a known craft. The agents get that craft as skills kept in this repository, and the video agent gets tools to have music and sounds made for its format.

## Non-goals

- Public skills installed or fetched as they are.
- Well-known songs, or music picked per video.
- AI image generation, which stays undecided.
- Rebuilding the formats that already exist: their video agents do that when asked in chat.

## Behavior

Each agent's instructions include the skills of its job: script writing for the script writer, hooks for hook research and analytics, format research for the two research agents, motion design, Remotion, sound design and the quality bar for the video agent, and the quality bar for the reviewer.

The video agent orders a music bed (`make_music`) and sound effects (`make_sound`) by describing them. They are saved in the template's `audio/` folder, and the template plays them through the kit's `Music` and `Sfx`. `list_audio` shows what a template has; `delete_audio` removes a file. The kit also gives timing helpers that land visuals on the spoken word and move things in and out cleanly.

The automated review also fails a video that is lifeless: a first frame without a promise, a long stretch where nothing changes, or a slideshow of text cards.

## Acceptance criteria

- [x] Every skill folder holds a `SKILL.md` with a name and a description, and each role's skills exist. (`tests/test_skills.py`)
- [x] A skill file with a link, a command, a hidden character, a comment or text addressed to the model fails the tests. (`tests/test_skills.py`)
- [x] Each agent's system prompt holds the skills of its role and no others. (`tests/test_skills.py`)
- [x] `make_music` and `make_sound` save an MP3 in the template's `audio/` folder and say how to use it. (`tests/test_video_agent_tools.py`)
- [x] Audio is saved with template versions. (`tests/test_video_agent_tools.py`)
- [x] A name that is not a plain short word, a length out of bounds and an empty description are refused before anything is generated. (`tests/test_video_agent_tools.py`)
- [x] A format's allowance of generations holds, also after an older version is restored. (`tests/test_video_agent_tools.py`)
- [x] What ElevenLabs refuses reaches the agent in plain words. (`tests/test_video_agent_tools.py`, `tests/test_elevenlabs.py`)
- [x] A template that imports its own music and sound renders, and the music is heard in the file. (`tests/test_render.py`, slow)
- [x] The music is lower while the voice speaks, does not pump between words, and fades at both ends. (`packages/video-templates/src/kit/motion.test.ts`)

## Edge cases

- ElevenLabs not configured, or the plan without music: the tool tells the agent, which tells the owner and carries on without that file.
- A word the template waits for is not in the voiceover: `wordTime` gives nothing and the template falls back to a fraction of the length.
- A bed shorter than the video loops.

## Open questions

- None.
