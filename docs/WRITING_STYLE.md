# Writing style

How Project Ulysses' player-facing text should read. This covers event titles and bodies, options, focus, idea and decision descriptions, news and tooltips. `tools/Test-WritingStyle.py` enforces the mechanical parts.

## The voice

Ace Combat tells its wars at human scale. A war is something that happens to a mechanic, a radio operator, a reporter, a girl watching contrails from a hillside. The big picture arrives through small, specific things. The tone is melancholy rather than triumphant, and the prose is plain enough to be read aloud over a briefing map.

Aim for that:

- **Open on something concrete:** a voice on the radio, a cold cup of coffee on a plotting table, a stamp on the wrong form. Don't open on an abstraction ("The government must now decide...").
- **One emotional beat per event.** Decide what the player should feel (dread, relief, pride, guilt) and write toward it.
- **People talk.** The mod's own recurring cast should sound like people, with habits, tempers and running arguments. A line of dialogue does more than a paragraph of summary.
- **War costs something.** Victories have funerals in them. Reforms have losers. Let a choice hurt.
- **Radio chatter is welcome** in air, squadron and battle events: short, clipped, call signs in quotes.
  `"Garuda 1, bandits at your six. Break left, break left!"`
- **Fairy-tale framing is allowed** where the series uses it (narrators remembering a war years later), but sparingly.
- **Titles are short.** A title must fit one ACBriefing20 line (`Test-EventStyle.py`). Two to five words is ideal.

## Descriptions are in-world

The engine already shows effects in tooltips. The description is where the world lives.

- Don't restate the mechanics ("must complete ninety uninterrupted days; spent funding is retained"). If a rule is not visible in any tooltip and the player needs it, write **one short plain sentence** at the end ("Requires Erusea's reserves to be mobilized.").
- Don't explain what a choice *isn't*. "It does not create an alliance, a base or a claim" is a lawyer talking. Say what it is.
- **Never put source-layer labels in player text.** "Provisional gameplay.", "Mod provenance.", "This is an original campaign discussion, not an official historical event." and similar notes belong in the package ledger (`docs/usea_depth/*.md`, `docs/CANON_LEDGER.md`, the generator's metadata). They don't belong in the localisation. `seams.event_text()` takes the layer and citation and leaves them out of the body.

## Banned GPT tics

These read as machine-written, and `Test-WritingStyle.py` flags them:

| Pattern | Why |
|---|---|
| `Provisional gameplay`, `Mod provenance` (as a label), `not an official historical`, `original campaign discussion/fiction` | Source-layer meta in player text |
| `does not create / establish / imply / constitute`, `it creates no` | Negative-definition legalese |
| `records present consent`, `present allied consent`, `receiving permission` | Bureaucratic filler |
| `applicable programme fee`, `committed at authorization`, `without completion credit` | Mechanics narrated as prose |
| `#Placeholder#`, empty descriptions | Unfinished text |
| Cast roll-call footers (`Name, role / Name, role / Name, role.`) | Put the people in the scene instead |

Watch for these too. They can't be linted but they flatten prose: stacked "Neither... nor..." sentences, every paragraph ending on an aphorism, "The question is not X. It is Y.", and three people in a row each "asking" something.

## Before and after

**Before** (`ac_camp.2004`):

> The transport offer arrives with a limit written into its first paragraph. Amber has already paid for preparation. The coalition must now decide whether it can use the defined commitment on those terms. [...] Acceptance records a current receiving permission. It does not provide a second payment or a free [...]

**After:**

> The Amber liaison is a small, tired man with a briefcase full of fuel chits. He lays them on the table one at a time, like a card player who knows exactly how weak his hand is.
>
> "Forty trucks," he says. "Drivers for twenty days. After that they go home to bring in the harvest, and nobody in Amber will thank me if they don't."
>
> The coalition's logistics officer wants two hundred trucks and a year. He also knows that forty trucks on the road tomorrow are worth more than two hundred on paper. Outside, the first of Amber's drivers are already asleep in their cabs.

**Before** (world campaigns footer):

> [...] Vey asks whose delivery is allowed to slip when both come due.
>
> Mira Sellen, civilian counsel / Eran Vey, industrial engineer / Daren Halvek, operations officer. This is an original campaign discussion, not an official historical event.

**After:** the footer is gone, and the three advisers argue on the page in their own voices.

## Canon discipline (unchanged)

Style never overrides `docs/CANON_POLICY.md`:

- Official facts (dates, names, Chronicle figures) only where sourced. Chronicle people appear in text only.
- No invented canon history after the sourced chronology, and nothing inferred about Joker 1.
- Invented people, towns and units are the mod's own cast, and the ledger records them as such.
- Straight quotes only, in the Usea Depth packages and everywhere else.

## Where to edit

Most localisation is generated. Change the generator source (`tools/<package>/content.py`, `narrative.py`, `build.py`), re-run the build, then run the package checks. Hand-edit only the archive files that no generator owns (`country_BLK_l_english.yml`, `country_OSE_l_english.yml` and others).
