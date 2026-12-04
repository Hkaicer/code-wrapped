---
name: wrapped
description: Make a Spotify-Wrapped-style story deck of the user's year in Claude Code, built from the transcripts Claude Code keeps on this machine (~/.claude/projects). It covers prompts, sessions, active days and streaks, top model, tokens, "the receipts" (the year priced at list API rates, with the caching discount), peak hour, tool calls, top projects, most-used words, manners, and a Claude personality. Use whenever the user types /wrapped or /claude-wrapped, or asks for their Claude Wrapped, their year (or month) in Claude Code, a recap or year-in-review of their Claude usage, "how much would my Claude Code use cost at API prices", or something "like Spotify Wrapped but for Claude".
---

# Claude Wrapped

Turns the local Claude Code transcripts into a 12-card, swipeable story page: poster-coloured cards, a printed till receipt for the cost, and a personality at the end. Every number comes from the logs. Nothing is invented and nothing leaves the machine until the user's page is published privately.

## Steps

The commands below use `SKILL_DIR`. Replace it with this skill's base directory, the path shown when the skill loads. It differs between a personal skill (`~/.claude/skills/wrapped`), a project skill and a plugin install, so never hard-code it. The scripts need Python 3.9 or newer and nothing else. Use `python3` where `python` is missing (common on macOS and Linux).

1. **Pick the year.** Default to the current year. Use another year only if the user names one (`--year 2025`).

2. **Compute the stats.** This reads every `*.jsonl` under `~/.claude/projects` (read-only, usually 10–60 s for about 1 GB). Write the output to the scratchpad or the working folder, not into the skill folder:

   ```bash
   python -I -X utf8 "SKILL_DIR/scripts/wrapped_stats.py" --year 2026 --out <dir>/wrapped-stats.json
   ```

   Keep `-X utf8`. On Windows, without it accented words break the JSON. If it reports no prompts, tell the user which year and folder were empty and stop.

3. **Sanity-check before building.** Read the JSON and look for anything odd:
   - a project name that is a private folder the user might not want on a card (mention it, don't silently drop it)
   - `words` containing the user's name, a path fragment or junk (edit the JSON to remove it)
   - models priced at `null`: a model missing from `PRICES` in the script. Add its price if you know it (load the `claude-api` skill for current prices) and rerun, or leave it: the receipt marks it "not priced" and says so.

4. **Build the page:**

   ```bash
   python -I -X utf8 "SKILL_DIR/scripts/build_page.py" <dir>/wrapped-stats.json <working folder>/claude-wrapped.html
   ```

5. **Look once.** Open the HTML in the browser pane, step through a few cards (the arrow keys work), check the console for errors, and fix any real problem. Without network access the Archivo font falls back to a system font. That is expected.

6. **Publish it.** If the claude-artifacts tools exist, publish the HTML with `publish_files` (`as: "index.html"`, title `My Claude Wrapped <year>`, icon `gift`). If the user already has a Wrapped artifact for that year and wants it refreshed, republish to that slug instead. Otherwise, give them the file. The page is private to them until they share it.

7. **Report.** Give the link and 4–6 headline numbers: top model, prompts, the receipt total, peak hour, and the personality. Then add two caveats: the logs only go back as far as the transcripts on disk (say the first date), and the cost is an estimate at list API prices, not what they paid.

## What the stats mean

- **Prompts**: messages the user typed. Tool results, hook or system injections, compaction summaries and interruptions are excluded.
- **Active hours**: the sum of gaps under 30 minutes between events in each session, so an idle session left open overnight doesn't count.
- **Replies / calls**: unique assistant messages (deduplicated by message id), subagents included.
- **Cost**: tokens × list price per model. Cache writes are billed at 1.25× input for 5 minutes and 2× for 1 hour. The "caching discount" is what cache reads would have cost at the full input price.
- **Personality**: three parts, each with its evidence on the card.
  - *when*: Night-Shift if 15% or more of prompts fall between midnight and 4 AM, then Early-Bird, Weekend, Nine-to-Five
  - *what*: the topic family with the most mentions in English or French, from `TOPICS`, giving Defender, Designer, Analyst, Operator, Wordsmith, Tinkerer, or Builder if none passes 20 mentions
  - *how*: Shell first, Hands on the code, Web driver or Terminal regular, from the tool mix

## Changing it

All paths here are relative to `SKILL_DIR`.

- Prices: `PRICES` at the top of `scripts/wrapped_stats.py`.
- Topics, personality names and blurbs: `TOPICS` and the `personality` block in the same file.
- Look and copy: `assets/template.html`. All text is rendered from the data object `D`, so a new card is a new `<section class="s …">` plus a few lines of script. Values that come from the logs go through `esc()` or `textContent`, never raw HTML.
