"""Claude Wrapped: read local Claude Code transcripts and print a JSON summary of the year.

Usage: python -I -X utf8 wrapped_stats.py [--year 2026] [--root ~/.claude/projects] [--out stats.json]

Reads every *.jsonl under the projects folder (read-only), keeps entries whose local
timestamp falls in the chosen year, and writes the stats the Wrapped page needs.
"""
import argparse, glob, json, os, re, sys
from collections import Counter
from datetime import datetime, timedelta

# $ per million tokens: (input, output, cache read). Cache writes: 5m = 1.25x input, 1h = 2x input.
# List API prices as of December 2026. Update when models or prices change.
PRICES = {
    "claude-fable-5-2": (8, 40, 0.20), "claude-mythos-5-2": (8, 40, 0.20),
    "claude-fable-5-1": (10, 50, 1.0), "claude-mythos-5-1": (10, 50, 1.0), "claude-fable-5": (10, 50, 1.0),
    "claude-opus-5-5": (4, 20, 0.20), "claude-opus-5": (5, 25, 0.5),
    "claude-opus-4-8": (5, 25, 0.5), "claude-opus-4-7": (5, 25, 0.5), "claude-opus-4-6": (5, 25, 0.5),
    "claude-opus-4-5": (5, 25, 0.5), "claude-opus-4-1": (15, 75, 1.5), "claude-opus-4": (15, 75, 1.5),
    "claude-sonnet-5-5": (2, 10, 0.10), "claude-sonnet-5": (2, 10, 0.2),
    "claude-sonnet-4-6": (3, 15, 0.3), "claude-sonnet-4-5": (3, 15, 0.3), "claude-sonnet-4": (3, 15, 0.3),
    "claude-haiku-5-5": (0.10, 0.50, 0.01), "claude-haiku-4-5": (1, 5, 0.1), "claude-3-5-haiku": (0.8, 4, 0.08),
}

TOPICS = {  # family -> (role name, label shown on the page, words in English and French)
    "security": ("Defender", "Security", "cyber security sécurité securite cybersécurité cybersecurity sysmon siem soc vuln vulnerability vulnérabilité exploit pentest malware firewall wazuh splunk threat menace attack attaque ids edr"),
    "frontend": ("Designer", "Design", "css html react design frontend ui ux tailwind animation website layout figma typography component composant"),
    "data": ("Analyst", "Data", "data données donnees sql pandas dataset chart dashboard analyse analysis analytics excel csv graph statistique"),
    "infra": ("Operator", "Servers", "docker kubernetes deploy déployer server serveur ubuntu linux nginx aws azure cloud terraform ansible cluster vm"),
    "writing": ("Wordsmith", "Writing", "write draft email essay rédige redige lettre letter resume cv article post blog rapport report"),
    "ml": ("Tinkerer", "Models", "model modèle llm agent agents prompt training dataset embedding fine-tune neural"),
}
DEFAULT_ROLE = ("Builder", "Code")

KNOWN_CMDS = set("""git grep rg sed awk cat ls find python python3 py node npm npx pnpm yarn bun deno pip pip3 uv docker
docker-compose kubectl curl wget ssh scp make cargo go java mvn gradle gh jq rm mv cp mkdir chmod tar unzip zip
powershell pwsh get-childitem get-content select-string set-content dotnet terraform aws az gcloud psql mysql
sqlite3 ffmpeg code tree du ps kill systemctl journalctl sudo apt brew choco winget ping nmap netstat pytest
tsc vite next ruby bundle php composer rustc gcc clang cmake nvim vim""".split())

STOP = set("""the a an to and of in for on is it this that i you me my with be are can do please make just so what
how if or at as by from not but your have we will was all use it's into about any there then them they its
don't need want like get also one some more now out up should would could here file files show let help using
new see sure check only before when which their each other than these those were been being where after over
such very much still same well thing things https http www com html json yes okay know think give take
pour dans plus aussi avec faire elle sont mais cette tout tous comme être etre fait faut quand quoi leur même
très bien sans vous nous donc alors juste peux veux est les des une que qui sur pas par ont son ses aux encore
après avant peut chaque c'est j'ai donne puis partie fais voir veut cela ceci sont était avoir merci stp
deux trois quatre cinq premier première dernier dernière autre autres downloads documents desktop appdata local temp scratchpad""".split())

PRETTY = {}
def pretty(model):
    if model in PRETTY: return PRETTY[model]
    m = re.match(r"claude-(?:(\d)-(\d)-)?([a-z]+)(?:-(\d+))?(?:-(\d+))?", model)
    if not m: return model
    if m.group(1):  # claude-3-5-haiku style
        name = f"{m.group(3).title()} {m.group(1)}.{m.group(2)}"
    else:
        v = m.group(4) or ""
        if m.group(5) and len(m.group(5)) < 3: v += "." + m.group(5)
        name = f"{m.group(3).title()} {v}".strip()
    PRETTY[model] = name
    return name

def price_for(model):
    if model in PRICES: return PRICES[model]
    for k in sorted(PRICES, key=len, reverse=True):
        if model.startswith(k + "-") or model == k: return PRICES[k]
    return None

def project_name(cwd):
    if not cwd: return None
    if "scratch-workspaces" in cwd: return "Scratch sessions"
    parts = [p for p in re.split(r"[\\/]", cwd) if p]
    return parts[-1] if parts else None

def hour_label(h):
    return "Midnight" if h == 0 else "Noon" if h == 12 else f"{h % 12} {'AM' if h < 12 else 'PM'}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=datetime.now().year)
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--out")
    a = ap.parse_args()

    me = set()
    for part in re.split(r"[\\/]", os.path.expanduser("~")):
        if part: me.add(part.lower())
    stop = STOP | me | {"claude", "user", "users"}

    files = glob.glob(os.path.join(a.root, "**", "*.jsonl"), recursive=True)
    log_bytes = sum(os.path.getsize(f) for f in files)
    seen = set()
    models = {}
    tools, cmds, days, hours, wdays, projects, words = (Counter() for _ in range(7))
    sessions = {}
    prompts = interrupts = thanks = please = sorry = lines_written = 0
    files_touched = set()

    for fp in files:
        try:
            fh = open(fp, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"timestamp"' not in line: continue
                try:
                    d = json.loads(line)
                    lt = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
                except Exception:
                    continue
                if lt.year != a.year: continue
                sid, typ, side = d.get("sessionId"), d.get("type"), d.get("isSidechain")
                if sid:
                    s = sessions.setdefault(sid, {"ts": [], "turns": 0, "cwd": None})
                    s["ts"].append(lt)
                    s["cwd"] = s["cwd"] or d.get("cwd")
                msg = d.get("message") if isinstance(d.get("message"), dict) else {}

                if typ == "assistant":
                    content = msg.get("content") if isinstance(msg.get("content"), list) else []
                    for c in content:
                        if not isinstance(c, dict) or c.get("type") != "tool_use": continue
                        name = c.get("name", "?")
                        inp = c.get("input") if isinstance(c.get("input"), dict) else {}
                        if name in ("Bash", "PowerShell"):
                            tools["Shell commands"] += 1
                            for seg in re.split(r"&&|\|\||[;|\n]", inp.get("command") or ""):
                                w = seg.strip().split()
                                if w:
                                    b = w[0].strip("\"'(").split("/")[-1].split("\\")[-1].lower().removesuffix(".exe")
                                    if b in KNOWN_CMDS: cmds[b] += 1
                        elif name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
                            tools["Edits + writes"] += 1
                            files_touched.add(inp.get("file_path") or inp.get("notebook_path") or "")
                            txt = inp.get("content") or inp.get("new_string") or ""
                            lines_written += txt.count("\n") + (1 if txt else 0)
                        elif name in ("Read", "Grep", "Glob"):
                            tools["Reads + searches"] += 1
                        elif name in ("WebSearch", "WebFetch"):
                            tools["Web search + fetch"] += 1
                        elif name in ("Agent", "Task"):
                            tools["Subagents"] += 1
                        elif re.search(r"browser|chrome|playwright|computer-use|computer_use", name, re.I):
                            tools["Browser + screen"] += 1
                        elif name.startswith("mcp__"):
                            tools["Other connectors"] += 1
                    mid = msg.get("id") or d.get("requestId")
                    model = msg.get("model") or ""
                    if not mid or mid in seen or not model.startswith("claude"): continue
                    seen.add(mid)
                    u = msg.get("usage") or {}
                    cc = u.get("cache_creation") or {}
                    cw5 = cc.get("ephemeral_5m_input_tokens", 0) or (0 if cc else u.get("cache_creation_input_tokens", 0) or 0)
                    cw1 = cc.get("ephemeral_1h_input_tokens", 0) or 0
                    m = models.setdefault(model, Counter())
                    m["calls"] += 1
                    m["inp"] += u.get("input_tokens", 0) or 0
                    m["out"] += u.get("output_tokens", 0) or 0
                    m["cr"] += u.get("cache_read_input_tokens", 0) or 0
                    m["cw"] += cw5 + cw1
                    p = price_for(model)
                    if p:
                        m["cost"] += ((u.get("input_tokens", 0) or 0) * p[0] + (u.get("output_tokens", 0) or 0) * p[1]
                                      + (u.get("cache_read_input_tokens", 0) or 0) * p[2] + cw5 * p[0] * 1.25 + cw1 * p[0] * 2) / 1e6
                    if not side and sid: sessions[sid]["turns"] += 1

                elif typ == "user" and not side and not d.get("isMeta") and not d.get("isCompactSummary"):
                    c = msg.get("content")
                    if isinstance(c, list):
                        if any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c): continue
                        c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                    if not isinstance(c, str) or not c.strip(): continue
                    if "[Request interrupted" in c:
                        interrupts += 1
                        continue
                    if c.startswith("This session is being continued"): continue
                    if c.lstrip().startswith("<") and not c.startswith("<command-name>"): continue
                    prompts += 1
                    days[lt.date().isoformat()] += 1
                    hours[lt.hour] += 1
                    wdays[lt.strftime("%A")] += 1
                    pn = project_name(d.get("cwd"))
                    if pn: projects[pn] += 1
                    low = c.lower()
                    thanks += len(re.findall(r"\b(thanks|thank you|thx|merci)\b", low))
                    please += len(re.findall(r"\b(please|plz|stp|s'il te pla[iî]t|s'il vous pla[iî]t)\b", low))
                    sorry += len(re.findall(r"\b(sorry|my bad|oops|désolée?|desolee?)\b", low))
                    for w in re.findall(r"[a-zà-ÿ][a-zà-ÿ'-]{2,}[a-zà-ÿ]", low):
                        if w not in stop: words[w] += 1

    if not prompts:
        sys.exit(f"No prompts found for {a.year} under {a.root}.")

    # streaks and sessions
    ds = sorted(datetime.fromisoformat(x).date() for x in days)
    best = cur = 0; prev = best_end = None
    for x in ds:
        cur = cur + 1 if prev and (x - prev).days == 1 else 1
        if cur > best: best, best_end = cur, x
        prev = x
    def active(s):
        ts = sorted(s["ts"])
        return sum(g for g in ((b - c).total_seconds() for c, b in zip(ts, ts[1:])) if g < 1800) / 3600
    for s in sessions.values(): s["active"] = active(s)
    longest = max(sessions.values(), key=lambda s: s["active"])
    first, last = ds[0], ds[-1]

    # topic family -> personality role
    fam = {k: sum(words[w] for w in v[2].split()) for k, v in TOPICS.items()}
    topk = max(fam, key=fam.get)
    role, label, wl = TOPICS[topk] if fam[topk] >= 20 else (*DEFAULT_ROLE, "")
    fam_words = [w for w, _ in sorted(((w, words[w]) for w in wl.split()), key=lambda kv: -kv[1]) if words[w]][:5]
    topic = {"label": label, "count": fam[topk] if wl else 0, "words": fam_words}

    tot = sum(hours.values())
    night = sum(hours[h] for h in range(0, 4)) / tot
    morning = sum(hours[h] for h in range(5, 10)) / tot
    weekend = (wdays["Saturday"] + wdays["Sunday"]) / tot
    if night >= .15: when = ("Night-Shift", "You work when the house is quiet", f"{round(night*100)}% of your prompts came between midnight and 4 AM.")
    elif morning >= .25: when = ("Early-Bird", "You do the hard thinking before most people's coffee", f"{round(morning*100)}% of your prompts came between 5 and 10 AM.")
    elif weekend >= .4: when = ("Weekend", "You save the big builds for the weekend", f"{round(weekend*100)}% of your prompts came on Saturdays and Sundays.")
    else: when = ("Nine-to-Five", "You keep honest hours", "Most of your prompts landed in working hours.")
    role_blurb = {"Defender": "you think in threat models", "Designer": "you care how it looks", "Analyst": "you want the numbers",
                  "Operator": "you live on servers", "Wordsmith": "you sweat the wording", "Tinkerer": "you build with models",
                  "Builder": "you ship things"}[role]
    shell, edits = tools["Shell commands"], tools["Edits + writes"]
    reads, browser = tools["Reads + searches"], tools["Browser + screen"]
    if browser > max(shell, edits): how = ("Web driver", "you let Claude drive the browser", f"{browser:,} browser and screen actions, more than any other kind of tool call.")
    elif shell >= edits + reads: how = ("Shell first", "you would rather let the shell do it", f"{shell:,} shell commands: more than Claude's edits, reads and searches put together.")
    elif edits >= shell: how = ("Hands on the code", "you let Claude write the code", f"{edits:,} edits and writes, ahead of every other kind of tool call.")
    else: how = ("Terminal regular", "you keep a terminal open", f"{shell:,} shell commands over the year.")
    proj_top = projects.most_common(1)[0][0] if projects else None
    topic_ev = (f"{label}, in one form or another, was what you talked about most ({topic['count']:,} mentions)"
                + (f", and {proj_top} was your top project." if proj_top else ".")) if wl else \
               (f"No single topic took over: you built across the board" + (f", mostly in {proj_top}." if proj_top else "."))

    peak = max(range(24), key=lambda h: hours[h])
    out = {
        "year": a.year, "generated": datetime.now().date().isoformat(),
        "first": first.isoformat(), "last": last.isoformat(), "spanDays": (last - first).days + 1,
        "files": len(files), "logBytes": log_bytes,
        "sessions": len(sessions), "prompts": prompts,
        "activeHours": round(sum(s["active"] for s in sessions.values()), 1), "activeDays": len(days),
        "streak": best, "streakStart": (best_end - timedelta(days=best - 1)).isoformat(), "streakEnd": best_end.isoformat(),
        "busiest": max(days.items(), key=lambda kv: kv[1]),
        "busiestWeekday": wdays.most_common(1)[0][0],
        "longestSession": round(longest["active"], 1), "longestDate": min(longest["ts"]).date().isoformat(),
        "longestProj": project_name(longest["cwd"]), "mostTurns": max(s["turns"] for s in sessions.values()),
        "days": dict(sorted(days.items())), "hours": [hours[h] for h in range(24)],
        "peakHour": peak, "peakLabel": hour_label(peak),
        "nightPct": round(night * 100),
        "models": [{"n": pretty(k), "id": k, "calls": v["calls"], "inp": v["inp"], "out": v["out"], "cr": v["cr"], "cw": v["cw"],
                    "cost": round(v["cost"], 2), "p": list(price_for(k)) if price_for(k) else None}
                   for k, v in sorted(models.items(), key=lambda kv: -kv[1]["calls"])],
        "tools": [[k, v] for k, v in tools.most_common(6)],
        "toolCalls": sum(tools.values()),
        "topCommand": cmds.most_common(1)[0][0] if cmds else None,
        "linesWritten": lines_written, "filesTouched": len(files_touched - {""}),
        "projects": projects.most_common(6),
        "topic": topic,
        "words": [[w, n] for w, n in words.most_common(60) if w not in set(wl.split())][:14],
        "thanks": thanks, "please": please, "sorry": sorry, "interrupts": interrupts,
        "personality": {"name": f"The {when[0]} {role}",
                        "blurb": f"{when[1]}, {role_blurb}, and {how[1]}.",
                        "chips": [[when[0].replace("-", " ").capitalize(), when[2]], [role, topic_ev], [how[0], how[2]]]},
    }
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f: f.write(txt)
        print(f"Wrote {a.out}: {prompts} prompts, {len(sessions)} sessions, {first} to {last}")
    else:
        print(txt)

if __name__ == "__main__":
    main()
