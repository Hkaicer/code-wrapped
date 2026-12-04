# Claude Wrapped

Your year in Claude Code, Wrapped style. Ask Claude Code for your Wrapped and it builds a 12-card story deck from the transcripts Claude Code already keeps on your machine:

- **You showed up**: active days, a calendar heat grid, your longest streak and biggest day
- **Top model**: which Claude model answered you most, and the full lineup
- **Tokens**: how much went through, and how much of it was cache
- **The receipts**: your year priced at list API rates, printed as a till receipt, with the discount prompt caching earned you
- **Your loudest hour**: a 24-hour chart of when you prompt
- **Tool calls**: shell commands, edits, reads, browser actions, and lines of code written
- **Top projects** and **what you kept saying**
- **Manners check**: pleases, thank-yous and interruptions
- **Your Claude personality**, such as *The Night-Shift Defender* or *The Early-Bird Designer*, with the stats that earned it
- A summary card with a Copy button

## Install

In Claude Code:

```
/plugin marketplace add Hkaicer/code-wrapped
/plugin install code-wrapped@hkaicer
```

Or from a terminal:

```
claude plugin marketplace add Hkaicer/code-wrapped
claude plugin install code-wrapped@hkaicer
```

Restart Claude Code afterwards.

**Without the plugin system:** copy `skills/wrapped/` into `~/.claude/skills/` (on Windows, `%USERPROFILE%\.claude\skills\`).

### Requirements

- Claude Code. The skill reads Claude Code's local transcripts, so it does nothing on claude.ai or in the Claude apps.
- Python 3.9 or newer. No packages are needed.

## Use

Ask for it in plain words, or run `/code-wrapped:wrapped`:

> Make my Claude Wrapped

> My year in Claude Code, for 2027

Claude runs two small scripts, checks the page, and gives you the result. If your Claude Code session can publish artifacts, you get a private claude.ai page that you can share. Otherwise you get an HTML file that opens in any browser.

## Privacy

- The scripts only **read** `~/.claude/projects/**/*.jsonl`. They write nothing there and make no network calls.
- The page holds totals only: counts, dates, model names, project folder names and your most-used words. No prompt text is included.
- Claude reviews the stats before building the page, and will point out a project name or word you might not want on a card.
- A published artifact starts private to you. Nobody sees it until you share it.

## Accuracy notes

- It covers only what is still on disk. If your transcripts start in July, so does your Wrapped.
- **The receipts are an estimate**: tokens × list API prices, with cache writes at 1.25× (5 min) or 2× (1 h) the input price. If you're on a subscription, that's not what you paid. Prices live in `PRICES` at the top of `skills/wrapped/scripts/wrapped_stats.py`, current as of December 2026.
- "Hands-on time" adds up the gaps of under 30 minutes inside each session, so a session left open overnight doesn't count.

## Customise

- **Personality rules and topics**: `TOPICS` and the `personality` block in `scripts/wrapped_stats.py`. Topic words are in English and French.
- **Look and copy**: `assets/template.html`. All text renders from one data object, so a new card is one `<section>` plus a few lines of script.

## Licence

MIT. Claude Wrapped is an unofficial fan project, not affiliated with Anthropic or Spotify.
