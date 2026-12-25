"""Find characters and stages announced in Rivals of Aether II's Steam news that roa2.py lacks.

Every run rescans the whole news history, so there is no "last seen post" to keep track of.
Run by .github/workflows/new-content.yml. To try it by hand (this edits roa2.py):

    python .github/scripts/find_new_content.py
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import urllib.request
from pathlib import Path
from typing import NamedTuple

NEWS_URL = (
    "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
    "?appid=2217000&count=1000&maxlength=0&feeds=steam_community_announcements"
)
POST_URL = "https://store.steampowered.com/news/app/2217000/view/{gid}"
ROSTER = Path(__file__).resolve().parents[2] / "roa2.py"

# Only patch notes count. Reveal trailers and "coming soon" posts have no version in the title.
VERSION = re.compile(r"\d+\.\d+\.\d+")

# Names end up in Python source that can be merged unattended, so be strict about their shape.
VALID_NAME = re.compile(r"[^\W\d_][\w'. -]{1,39}")
PROPER = r"[A-Z][\w']*(?: [A-Z][\w']*){0,3}"

SEPARATOR = re.compile(r"\s+[-–—]\s+|:\s+")
NEW_CHARACTER = re.compile(r"(?:brand )?new (?:rival|character)", re.I)
CHARACTER_RELEASE = re.compile(r"(.+?) character release", re.I)
CHARACTER_BODY = re.compile(
    rf"\b({PROPER})(?: is available\b.*\bnew Rival release\b|(?:, [^,.]+,)? joins the (?:roster|cast) as\b)")
NEW_STAGE = re.compile(r"(?:brand )?new (?:\w+ )?stage(?: skin)?", re.I)
STAGE_RELEASE = re.compile(r"(?:new )?(.+?)(?: (?:ranked|casual|doubles))? stage(?: skin)?", re.I)
NOT_A_NAME = {"new", "brand new", "casual", "ranked", "doubles", "home"}

MARKER = re.compile(r"<!-- new-content: (\[.*?\]) -->")


class Find(NamedTuple):
    kind: str  # "characters" or "stages", the list it belongs to in roa2.py
    name: str
    evidence: str
    post: dict
    skin_of: str | None = None


def key(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def sections(contents: str):
    """Split a post's BBCode into (heading, body lines) pairs."""
    text = contents.replace("’", "'")
    parts = re.split(r"\[h\d\](.*?)\[/h\d\]", text, flags=re.S)
    for heading, body in zip([""] + parts[1::2], parts[0::2]):
        body = re.sub(r"\[/(?:p|\*|list)\]|\[\*\]", "\n", body)
        lines = (_plain(line) for line in body.split("\n"))
        yield _plain(heading), [line for line in lines if line]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"\[[^\]]*\]", "", text).split())


def _character_in_heading(heading: str) -> str | None:
    parts = SEPARATOR.split(heading)
    if len(parts) > 1 and NEW_CHARACTER.fullmatch(parts[0]):
        return parts[1].split(",")[0]
    match = CHARACTER_RELEASE.fullmatch(heading)
    return match[1] if match else None


def _stage_in_heading(heading: str) -> str | None:
    parts = SEPARATOR.split(heading)
    if len(parts) > 1 and NEW_STAGE.fullmatch(parts[0]):
        return parts[1]
    match = STAGE_RELEASE.fullmatch(parts[-1])
    return match[1] if match and match[1].lower() not in NOT_A_NAME else None


def _base_stage(name: str, body: str, stages: list[str]) -> str | None:
    """The existing stage a skin is for, e.g. "a brand new stage skin for Merchant Port"."""
    others = [s for s in stages if key(s) != key(name)]
    for template in ("stage skin for {}", "{}"):
        for stage in others:
            if template.format(stage).lower() in body.lower():
                return stage
    return None


def find_in_post(post: dict, stages: list[str]) -> list[Find]:
    if not VERSION.search(post["title"]):
        return []
    finds = []
    for heading, lines in sections(post["contents"]):
        if name := _character_in_heading(heading):
            finds.append(Find("characters", name, heading, post))
        if name := _stage_in_heading(heading):
            base = _base_stage(name, " ".join(lines), stages) if "skin" in heading.lower() else None
            finds.append(Find("stages", name, heading, post, base))
        for line in lines:
            if match := CHARACTER_BODY.search(line):
                finds.append(Find("characters", match[1], line, post))
    return [f for f in finds if VALID_NAME.fullmatch(f.name)]


def find_missing(posts: list[dict], roster: dict[str, list[str]], skip: set[str]) -> list[Find]:
    """Everything announced, oldest first, that is neither in the roster nor in `skip`."""
    seen = {kind: {key(n) for n in names} | skip for kind, names in roster.items()}
    stages = list(roster["stages"])
    missing = []
    for post in sorted(posts, key=lambda p: p["date"]):
        for find in find_in_post(post, stages):
            if key(find.name) not in seen[find.kind]:
                seen[find.kind].add(key(find.name))
                missing.append(find)
                if find.kind == "stages":
                    stages.append(find.name)
    return missing


def read_roster(source: str) -> dict[str, list[str]]:
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign) and node.targets[0].id in ("characters", "stages")
    }


def add_to_roster(source: str, find: Find) -> str:
    """Insert one name: a skin goes below its base stage, anything else at the end of its list."""
    lines = source.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{find.kind} = ["))
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("]"))
    entry = f"  {json.dumps(find.name, ensure_ascii=False)},"
    if find.skin_of:
        entry += f" # {find.skin_of} skin"
        at = 1 + next(i for i in range(start, end) if lines[i].strip().startswith(f'"{find.skin_of}"'))
    else:
        at = end
    if not lines[at - 1].rstrip().endswith("[") and re.fullmatch(r'\s*"[^"]*"\s*', lines[at - 1]):
        lines[at - 1] = lines[at - 1].rstrip() + ","  # the last entry may lack its comma
    lines.insert(at, entry)
    result = "\n".join(lines)

    before, after = read_roster(source), read_roster(result)
    if sorted(after[find.kind]) != sorted(before[find.kind] + [find.name]):
        raise RuntimeError(f"Adding {find.name!r} would corrupt {ROSTER.name}")
    return result


def describe(finds: list[Find]) -> str:
    """A pull request body. The marker records what was proposed, so it is only proposed once."""
    rows = []
    for f in finds:
        what = "character" if f.kind == "characters" else f"stage, {f.skin_of} skin" if f.skin_of else "stage"
        evidence = f.evidence if len(f.evidence) <= 200 else f.evidence[:200] + "…"
        rows.append(f"- **{f.name}** ({what}): [{f.post['title']}]({POST_URL.format(gid=f.post['gid'])})\n  > {evidence}")
    names = json.dumps([f.name for f in finds], ensure_ascii=False)
    return "\n".join(rows) + f"\n\n<!-- new-content: {names} -->\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--previous", type=Path, help="bodies of earlier pull requests, whose names are skipped")
    parser.add_argument("--body", type=Path, help="write a pull request body here if anything is found")
    parser.add_argument("--title", type=Path, help="write a pull request title here if anything is found")
    args = parser.parse_args()

    request = urllib.request.Request(NEWS_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        posts = json.load(response)["appnews"]["newsitems"]
    if not posts:
        raise SystemExit("Steam returned no news posts")

    previous = args.previous.read_text(encoding="utf-8") if args.previous else ""
    skip = {key(name) for names in MARKER.findall(previous) for name in json.loads(names)}
    source = ROSTER.read_text(encoding="utf-8")
    missing = find_missing(posts, read_roster(source), skip)
    print(f"Checked {len(posts)} posts, found {len(missing)} new name(s)")
    if not missing:
        return
    for find in missing:
        print(f"  {find.kind}: {find.name}")
        source = add_to_roster(source, find)
    ROSTER.write_text(source, encoding="utf-8", newline="\n")
    if args.body:
        args.body.write_text(describe(missing), encoding="utf-8")
    if args.title:
        args.title.write_text("Add " + ", ".join(f.name for f in missing), encoding="utf-8")


if __name__ == "__main__":
    main()
