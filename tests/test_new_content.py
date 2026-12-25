from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))

import find_new_content as news  # noqa: E402

ROSTER = '''characters = [
  "Fleet",
  "Gouie"
]

stages = [
  "Merchant Port",
  "Rock Wall",
  #Doubles
  "Stormswept Pillar",
]
'''


def post(title, contents, date=1):
    return {"gid": "1", "title": title, "contents": contents, "date": date}


def names(*posts, skip=()):
    missing = news.find_missing(list(posts), news.read_roster(ROSTER), {news.key(n) for n in skip})
    return [(f.kind, f.name, f.skin_of) for f in missing]


class NewContentTests(unittest.TestCase):
    def test_character_wordings(self):
        for contents, name in (
            ("[h2]New Rival - Burnette[/h2]", "Burnette"),
            ("[h1]New Rival - Olympia, The Amethyst Fist[/h1]", "Olympia"),
            ("[h2]Absa Character Release[/h2]", "Absa"),
            ("[p]La Reina is available right now for free with all of the standard content "
             "included in a new Rival release.[/p]", "La Reina"),
            ("Etalus joins the cast as our 11th playable Rival.", "Etalus"),
            ("[p][b]Burnette, The Scorched Shield[/b], joins the roster as our 8th new character[/p]", "Burnette"),
        ):
            with self.subTest(contents=contents):
                self.assertEqual(names(post("Patch 1.8.0", contents)), [("characters", name, None)])

    def test_stage_wordings(self):
        for contents, name, skin_of in (
            ("[h2]New Casual Stage - Volcanic Throne Room[/h2]", "Volcanic Throne Room", None),
            ("[h2]New Metal Refinery Ranked Stage[/h2]", "Metal Refinery", None),
            ("[h2]New Stage Skin - Eternal Throne Room[/h2][p]a brand new stage skin for Merchant Port![/p]",
             "Eternal Throne Room", "Merchant Port"),
            ("[h1]A New Look for an Old Battlefield - Crystal Oasis Stage Skin[/h1]\nthis one turns the "
             "Rock Wall into Crystal Oasis", "Crystal Oasis", "Rock Wall"),
        ):
            with self.subTest(contents=contents):
                self.assertEqual(names(post("Patch 1.8.0", contents)), [("stages", name, skin_of)])

    def test_unreleased_and_unrelated_content_is_ignored(self):
        for title, contents in (
            ("The Fun-For-All Update is On the Way", "[h2]New Rival: Slade[/h2]"),
            ("Next Rival Revealed: Slade", "Slade joins the roster on April 7th in our sixth free update."),
            ("The Fun for All Update - Patch 1.6.0", "[h1]Casual Stages[/h1][h2]New Casual Stage[/h2]"),
            ("Patch 1.7.0", "[h2]New Rival - Gouie[/h2]"),
            ("Patch 1.7.0", '[h2]New Rival - X", evil(), "[/h2]'),
        ):
            with self.subTest(title=title):
                self.assertEqual(names(post(title, contents)), [])

    def test_a_name_is_only_proposed_once(self):
        patch = post("Patch 1.8.0", "[h2]New Rival - Burnette[/h2]")
        self.assertEqual(len(names(patch, patch)), 1)
        self.assertEqual(names(patch, skip=["Burnette"]), [])

    def test_stage_skins_are_described(self):
        find = news.Find("stages", "Eternal Throne Room", post("Patch 1.8.2", ""), "Merchant Port")
        self.assertIn("- **Eternal Throne Room** (stage, Merchant Port skin): [Patch 1.8.2]", news.describe(find))

    def test_names_are_inserted_in_place(self):
        source = ROSTER
        for find in news.find_missing([post(
                "Patch 1.8.0", "[h2]New Rival - Burnette[/h2][h2]New Casual Stage - Volcanic Throne Room[/h2]"
                "[h2]New Stage Skin - Eternal Throne Room[/h2]for Merchant Port")], news.read_roster(ROSTER), set()):
            source = news.add_to_roster(source, find)
        self.assertEqual(news.read_roster(source), {
            "characters": ["Fleet", "Gouie", "Burnette"],
            "stages": ["Merchant Port", "Eternal Throne Room", "Rock Wall", "Stormswept Pillar",
                       "Volcanic Throne Room"],
        })
        self.assertIn('"Eternal Throne Room", # Merchant Port skin', source)
