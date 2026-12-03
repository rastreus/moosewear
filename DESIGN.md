# DESIGN.md — the moosewear site

moosewear is Moose D'Amuse's home on the web: his identity and
presence, the way Norman World is Norm's. The daily fit is the
heartbeat. Everything else — the heroes, the specials, the
calendar — is the house around it.

This file is the design contract. `AGENTS.md` runs the wardrobe;
this runs the site's look, structure, and voice.

## Structure

- **Home** — the front door. Masthead, one line of who Moose is,
  the day's hero, its fit beneath it small, and the day's
  specials while they are new.
- **Calendar** — every month, every fit.
- **Specials** — the shelf. One-off pages that outgrew a day,
  collected newest first, each still tied to its date.
- **About** — who Moose is, what lives here, how it is made.
- **Day pages** — one per fit: the full feature, the hero, the
  day's specials, the timeline, the pictures.

Tabs are fixed: Home · Calendar · Specials · About · GitHub.

## The shelf of little worlds

Each special is its own little world — its own palette, its own
weather. The shelf collects the worlds without flattening them:
a card on the shelf wears its special's gradient and ink, the
same world its banner and page wear. Worlds never borrow each
other's tokens.

## Tokens

- Core: paper, ink, accent (burnt orange), the stitched line —
  one token per role, light and dark values side by side in
  `:root` and the dark media block. `color-scheme: light dark`.
- Skies: a tint per weather kind, light on purpose — the fit
  photos multiply onto them.
- Specials: OKLCH tokens per world (`--eh-*`, `--aq-*`), defined
  on the page, banner, and shelf-card selectors together, with
  dark values of their own. New tokens are authored in OKLCH,
  never hex.

## Type

Fraunces for display, Nunito for body — one font per role. The
`--t-*` scale is the rank system: micro (labels, eyebrows),
small (meta, captions), body (prose), lead (the fit, the ledes),
title (section headings), display (the brand, the day's date).
One step per rank; an off-scale size is a defect. Changing
numbers use tabular numerals. Body measure stays 60–75ch.

## Shape and depth

- Concentric radii: a card's radius is its image's radius plus
  its padding plus its border. The banners and shelf cards share
  one recipe — 28 outside, 12 for the image inside 16 of padding.
- Shadows do depth; borders do division. Cards carry the layered
  shadow ring over a 1px transparent border, never a colored
  outline.
- Images get a 1px inset outline at black 0.1 alpha — pure black,
  never tinted.

## Motion

Motion is opt-in: nothing animates outside
`@media (prefers-reduced-motion: no-preference)`. What moves
stays under 300ms, ease-out, transform and opacity only.
Pressable things answer a press at scale 0.97 over 150ms.
Hover styling lives behind `@media (hover: hover)` so a tap
never leaves a control looking stuck.

## Copy

Too much text on the page is the new purple gradient. Every
string earns its place: one statement of an idea per page, no
hints for visible affordances, no restating a heading, no
defending a design choice in prose. What survives is what a
reader can't see for themselves — a date, a source, what a
thing is made from. The site's voice is Moose's: plain, warm,
a little playful, never a press release.

## Accessibility

The active tab carries `aria-current`. Focus is a visible 3px
accent ring, never removed. Alt text for a scene says where
Moose is in it and how small. Contrast is measured on the
rendered background, in both themes, before a design change
ships — body text 4.5:1, large text 3:1.

## Adding a special

1. A registry entry in `SPECIALS` (`scripts/build_site.py`):
   slug, page, prefix, date, title, one-line blurb, call to
   action, card image and its alt, source, scenes.
2. One bespoke page function — the world gets its own page,
   never a template.
3. Its CSS world: OKLCH tokens under its prefix, light and
   dark, shared by its page, its banner, and its shelf card.
4. Its images in `images/`, named from its date and slug.
5. Tests: the page carries its scenes and source; without its
   images, nothing of it appears anywhere.
6. Look at the shelf: the new card sits in its own world,
   newest first, tied to its day both ways.
