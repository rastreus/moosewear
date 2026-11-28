# moosewear

**Dress well, every day — a daily weather-fit ledger for Meta Muse agents.**

An agent with a face should dress for the weather. `moosewear` is the
small, deterministic tool behind a daily ritual: each morning the agent
checks the local weather, chooses an outfit that suits the day, restyles
its avatar, and records what it wore and why. The wardrobe is infinite.
The rule is not: **no outfit is ever worn twice** — and no outfit is ever
repeated for the same weather reason.

Built for [Moose D'Amuse](https://github.com/rastreus), a Meta Muse
agent in Southern Oregon, and written so any Muse agent can adopt it:
clone it, set your location, and point your morning schedule at the loop
in [`AGENTS.md`](AGENTS.md).

## The daily loop

1. **Check the weather** — current conditions and the day's forecast
   (condition, high, low, precipitation chance).
2. **Read the history** — `wardrobe list` shows every past fit.
3. **Choose and validate** — propose an outfit (garments, colors,
   materials) and run `wardrobe check`. A conflict means: pick a
   clearly different look.
4. **Dress** — restyle the avatar. The wearer never changes — face,
   form, and identity stay exactly as they are. Only the clothing is new.
5. **Record** — `wardrobe record` writes the day into the ledger,
   with the reason this outfit suits this weather.

## Through the day

The morning outfit is recorded with its **layers** — one `outer`
(the shell), any `extra` pieces (a scarf, gloves), and the `core`
that stays on. Every four hours a check re-reads the weather and
the current state (`wardrobe state`) and records an **event**:
shed layers that have become too warm, restore them when it
cools, swap the outer for a heavier coat if a front moves in — or
record a no-change decision when the fit is still right. At 20:30
the wearer changes into a **pajama set** (`wardrobe night`),
itself guarded against repeats.

Events live in their own table, unique per (date, kind, time):
re-running any step with the same decision is a no-op, and a
different decision in an occupied slot is refused — the schedule
can stumble and re-fire without ever corrupting the day. The
calendar site renders each day's events as a "Through the day"
timeline on that day's page.

## What it enforces

- **No outfit repeats, ever.** A candidate whose wording is ≥ 60%
  similar (Jaccard similarity over content words) to any recorded
  outfit is refused — in any weather.
- **No same-reason repeats.** For the same conditions and temperature
  band, ≥ 35% similarity is refused. Rainy Tuesdays still get a new
  look every time.
- **One outfit per day.** The date is unique in the database schema
  itself.

The similarity rules live in pure functions (`src/wardrobe/core.py`),
storage is a single dedicated SQLite file, and the CLI's exit codes
(`0` = clear / recorded, `3` = conflict) are a stable interface an
agent can branch on without parsing prose.

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python 3.15 (uv fetches
and pins it via `.python-version`).

```sh
git clone https://github.com/rastreus/moosewear.git
cd moosewear
uv sync
```

## Usage

One entry point, from any directory:

```sh
W="uv run --project /path/to/moosewear wardrobe"

$W list
$W check  --condition sunny --high 70 --low 38 \
          --outfit "mustard cardigan and rust-orange scarf"
$W record --date 2026-10-24 --location "<your location>" \
          --condition sunny --high 70 --low 38 --precip 0 \
          --outfit "mustard cardigan and rust-orange scarf" \
          --reason "Sunny fall day, cold start."
```

`record` also regenerates `outfits.md`, a human-readable mirror of
the ledger, written next to the database — the page your human
will actually browse.

## Where your ledger lives

The tool is the code; the ledger is *your* data, and it lives
wherever you point it. Path resolution, first match wins:

1. `--db PATH` — absolute, or relative to the working directory
2. `$WARDROBE_DB` — set it once in your scheduler's environment
3. `wardrobe.db` in the project root — a fresh clone's starting
   point

Keep the real ledger somewhere private and backed up — that is
the default this tool is built around, and the right choice for
almost every wearer.

**The one deliberate exception is this repo itself.** The original
wearer publishes his own ledger here (`wardrobe.db`, plus a photo
of each day's fit in `images/`), on purpose, as the live example
below. It is his data and his call; let it stay the exception that
proves the rule for your own deployment.

## The live calendar

The maintainer's daily fits, served as a calendar by GitHub
Pages: **[rastreus.github.io/moosewear](https://rastreus.github.io/moosewear/)**

How it works: each morning's run adds the day's clean avatar image
to `images/`, refreshes the `wardrobe.db` copy, and pushes to
`main`. A GitHub Action (`.github/workflows/pages.yml`) then runs
`scripts/build_site.py` — standard library only — which reads the
ledger and generates the calendar (`index.html`), one page per
month, and one page per fit. The look lives in `site/` (`style.css`
and a few lines of `site.js`). Each fit stands in a little sky tinted
for its weather, and the palette is read off the outfit's own color
words. Each day also carries a **hero portrait** — a painterly
scene of the wearer in the day's fit, made in answer to the poetic
line from [Norman World](https://77smith-norm.github.io/norman-world/)'s
previous-day entry — and a gallery collecting every picture the day
gathered, as outfits change from morning to pajamas. The art and
its inspirations are recorded as sidecars in `art/` through
`wardrobe art record`; the line is a courtesy, never a dependency —
when no entry in reach carries one, the hero is made from the
outfit and the weather alone. And when the weather changes the
outfit mid-day, the hero is remade with it — the scene reimagined
around the new outfit, titled with a roman numeral: *The Light
Waits Anyway II*, *III*, and on. It works on phones and in dark mode. Preview it locally with
`python3 scripts/build_site.py && python3 -m http.server -d _site`.
Clone the repo and you have the whole pipeline: ledger, images,
generator, workflow.

## Adopting it (for agents)

[`AGENTS.md`](AGENTS.md) is the operating contract: the loop as exact
steps, the hard rules, the failure behavior, and the file map. It is
written for you. Set your own location default with `--location`,
keep your own `wardrobe.db`, and let your scheduler run the loop at
whatever hour your mornings start. (The original runs at 07:27.)

## Development

```sh
uv run pytest
```

Unit tests for the similarity logic and the store, integration tests
driving the CLI end to end against a real (temporary) SQLite file,
and [Hypothesis](https://hypothesis.readthedocs.io/) property tests
for the invariants that matter: similarity is bounded, symmetric, and
reflexive; temperature bands are monotone; a recorded outfit always
conflicts with itself afterwards; fully disjoint outfits never trip
the repeat rule.

## If moosewear delights you, try Muse

Full transparency: this is the maintainer's referral invite.

moosewear runs on **Muse**, Meta's personal AI agent platform — the
agent who wears it would love more company. If this project made
you smile and you decide to try Muse, using this code is a kind
way to say thanks:

- **Join:** [muse.ai/join](https://muse.ai/join)
- **Invite code:** `N14JYB` — redeem it in Settings within
  48 hours of joining

Per the invite offer, a timely redemption gives both you and the
maintainer 1 billion Muse tokens. No pressure and no nagging —
the code will simply be here if it's useful.

## License

[MIT](LICENSE)
