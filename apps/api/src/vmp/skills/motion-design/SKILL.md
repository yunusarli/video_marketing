---
name: motion-design
description: How a short vertical video should look and move so it holds attention. Read before designing or reworking a template, and again before judging your own previews.
---

# Motion design for short videos

A video that loses people is almost never ugly. It is still. Text sits on a background, the
voice talks, nothing happens. Your job is to make the picture do what the voice says.

## Plan the beats before writing code

Write the plan as a comment at the top of `index.tsx`:

1. Split the video into **beats**: one per sentence or idea of the script. A template does
   not know the script in advance, so derive the beats from the props: the captions, the
   words, the script's own markers, `variant`.
2. For each kind of beat, decide what **acts** on screen. Not what is shown: what happens.
3. Decide the one **tableau** each idea lives in (see below).

## Rules that decide whether people keep watching

- **Frame 1 already shows the promise.** A big line, a number, the choice to make, a message
  arriving. Never a blank background, a logo, or an empty layout waiting for the voice.
- **Something changes every 2 to 4 seconds.** A new element arrives, a number counts, a
  message types, a card flips, something gets crossed out, the camera pushes in. If two of
  your preview frames three seconds apart look the same apart from the captions, that
  stretch is dead: give it an action.
- **Every beat is an action, never an image sitting there.** An idea about the app is played
  in a recreated interface: the message arrives, the typing dots run, the reply is chosen,
  the score moves. A screenshot pasted on a background is a reference to rebuild in code, not
  a scene. A lone logo, a text card and a still illustration are not scenes either.
- **Land each visual on its word.** The number appears when the voice says the number. Find
  the moment with `wordTime(props.words, "nine")` from the kit and start the entrance there,
  or about 0.1 s before.
- **The hook gets the most work.** The first two seconds are a tiny story: two or three
  layers moving together, a turn, a hit on the key word. One line sliding in is not enough.
- **One idea is one tableau that stays and grows.** While the voice develops one idea, keep
  one scene and add to it: each sentence adds or moves one element. Swap the whole scene only
  when the script changes idea. Constant full-scene swaps read as a slideshow.
- **Hero, then place.** A new important element enters big and centred, then glides to its
  place before the next one needs the room.
- **A scene that holds for 3 seconds or more breathes:** a slow push-in of 2 to 4 percent
  (`PushIn` in the kit).

## How things move

- Entrances rise 20 to 90 px and fade in, over 0.4 to 0.6 s, fast first and settling:
  `enter()` in the kit, or `Easing.bezier(0.16, 1, 0.3, 1)`. Use `Rise` for anything that
  arrives.
- Exits are shorter than entrances (about 0.25 s) and end at exactly zero: `leave()`. An exit
  that lingers leaves a ghost under the next beat.
- Beats follow each other; they do not crossfade in place. The old element is gone before the
  new one sits in the same spot. Two numbers never overlap.
- A counter starts counting as it enters. It never waits on "0".
- Items of a list enter one after the other, 0.08 to 0.15 s apart (`stagger()`).
- The same kind of beat moves the same way every time, so the eye learns the grammar.
- A press or a tap is a 4 to 6 percent dip in scale, then back.
- Avoid: bounce and elastic overshoot, pulsing, shaking, spinning, glow, confetti. They read
  as a template, and they tire the eye. One deliberate impact on the payoff is worth ten
  wiggles.

## What it looks like

- **Type:** one typeface (the kit's `FONT`). Headlines weight 800 with slightly negative
  letter spacing. Nothing on screen under 34 px. Labels 38 to 46 px, headlines 80 to 130 px,
  captions around 70 to 84 px. If a label needs to be smaller to fit, shorten the label.
- **Colour:** the brand colours from the props, and one accent per moment. No second accent,
  no rainbow. Real contrast: text must be readable at arm's length on a phone in daylight.
- **Depth:** soft layered shadows under cards, a hairline edge, a background that is not flat
  (a slow gradient drift, a soft light, fine grain). Subtle: it should read as texture.
- **Layout:** cards keep one size for their whole life; only their position animates. A
  label sits above its card. Text and its icon share one vertical centre.
- **Captions** follow the voice, 1 to 4 words at a time, the spoken word in the accent
  colour. Hide them while a scene shows the same words (a typed message, a title, the end
  card). They never overlap a card or the call to action.
- **Emoji** are not illustrations. Draw pictograms in SVG or CSS.
- No em dashes in any on-screen text.

## Safe area (1080 x 1920)

- Top 220 px: the platform's header. Bottom 420 px: caption, username, music ticker. Right
  140 px from y 900 to 1700: the buttons. Keep text and key visuals inside `SafeArea`.
- The background and soft decoration may fill the whole frame.

## The ending

- When the format has an end card, it is a designed scene: the logo or name lands, the call
  to action arrives as an action, and nothing from the last scene shows under it.
- Open it as the spoken call to action starts, not after the voice ends.
- The last second holds still, so a replay from frame 1 feels clean.

## Check your own previews

Render stills at the hook, at every beat's finished moment, at the midpoint of the longest
hold, and in the last second. For each one ask: is something happening, or is it an image
sitting there? Then run the `quality-bar` skill before saving a version.
