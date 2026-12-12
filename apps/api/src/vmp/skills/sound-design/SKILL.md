---
name: sound-design
description: How to give a format a music bed and a few sound effects that sit under the voice. Read before calling make_music or make_sound, and before adding audio to a template.
---

# Sound for short videos

A video with only a voice sounds unfinished. A video with a busy track and a noise on every
movement is worse. The target: the voice on top, one calm bed that breathes in the pauses,
and two to four designed hits.

## The music bed

One bed per format, made once with `make_music` and reused in every video of the format. It
is part of the format's identity, like its colours.

**Describe the bed, not a song.** Good descriptions name the instruments, the tempo, the
energy and what to leave out:

- "Warm lo-fi bed, soft electric piano and brushed drums, 84 bpm, mellow and steady, no
  melody on top, no vocals"
- "Minimal tension bed, low filtered pulse, muted piano notes, soft heartbeat kick, 92 bpm,
  dark but calm, no build-up, no vocals"
- "Light playful pluck ostinato with soft claps, 104 bpm, bright and bouncy, sparse, no
  lead, no vocals"

Rules:

- **Calm under a voice.** Busy, melodic or dynamic tracks fight the voice. Ask for "steady",
  "sparse", "no lead melody", "no build-up", "no drops".
- **Never name an artist, a band or a song**, and never ask for something "in the style of"
  one. Describe the sound itself.
- **Pick by what the viewer should feel at the hook:**

  | The viewer should feel | Ask for |
  |---|---|
  | curious about a secret | a low filtered pulse, muted keys, 88 to 94 bpm |
  | playful, flirty, light | plucks, soft claps, warm bass, 100 to 108 bpm |
  | tense, "who wins?" | a ticking pulse, low drone, sparse impacts, 96 to 100 bpm |
  | impressed, excited | a pumping arpeggio, octave bass, 104 to 110 bpm |
  | thoughtful, honest | soft piano, pad, slow pulse, 80 to 88 bpm |

- **Length:** 30 to 45 seconds is enough. `Music` loops it, so ask for a bed that is steady
  from its first second: "no intro, starts at full groove, ends as it started".
- A format needs one bed. Make a second only when the first is wrong, and then delete the
  first from the `audio/` folder.

## Sound effects

Make them with `make_sound`, a few per format, and reuse them. A sound lasts 0.5 to 10
seconds.

- **Hits only on real payoffs:** the verdict, the number that lands, the choice revealed,
  the end card. A typical video has two to four sounds besides the music.
- **No movement noise.** No whoosh on every entrance, no click on every card. Viewers hear
  it as clutter after the second time.
- **Describe short, dry sounds:**
  - "soft low thud, like a book set down on a wooden desk, dry, no reverb" (0.6 s)
  - "short bright notification ding, single note, clean" (0.8 s)
  - "soft woody pop, single, dry" (0.5 s)
  - "deep cinematic impact, short tail" (1.5 s) for the one big payoff
  - "rising airy swell ending abruptly" (2 s), ending on the reveal
  - "soft phone keyboard tapping, steady" (1.5 s) under a message being typed
- Sounds from the format's world sell the scene: a message arriving sounds like a message.
- A sound that describes a failure or a win should be gentle. Comedy stings and meme sounds
  date a video quickly.

## In the template

```tsx
import bed_audio from "./audio/bed.mp3";
import ding_audio from "./audio/ding.mp3";
import { Music, Sfx, wordTime } from "@vmp/video-kit";

<Voiceover props={props} />
<Music src={bed_audio} props={props} />
<Sfx src={ding_audio} at={wordTime(props.words, "nine") ?? props.durationSeconds * 0.7} volume={0.5} />
```

- `Music` keeps the bed low under the voice, lifts it in pauses, and fades it in and out.
  Its default level is right for most beds. If the bed still crowds the voice, lower it:
  `mix={{ volume: 0.11 }}`. Never raise it above 0.22.
- `Sfx` volume: 0.35 to 0.6. A hit should be felt, not jump out.
- Time every hit from the voice with `wordTime`, with a fallback, never from a fixed second.
- An impact lands on its word. A riser ends on its word, so start it its own length earlier.
- Leave the last second quiet: the bed fades by itself.

## You cannot hear

You cannot listen to what you made. So:

- Keep to the rules above; they exist because the wrong choices sound bad every time.
- Say in one line which bed you asked for and why, and where each hit lands, so the owner
  can ask for a change after listening.
- When the owner says the music is wrong, ask what it should feel like, then make a new bed
  with a different description. Do not tweak the volume to fix a wrong track.
