import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.domain_split import split_domain

BASE = "stresserbse.de"
GAME = "game.stresserbse.de"


class SplitDomainTest(unittest.TestCase):
    def test_old_game_prefix_is_stripped(self):
        self.assertEqual(split_domain(BASE, "/game/projectdocu/aufgaben.html"), (GAME, "/projectdocu/aufgaben.html"))

    def test_game_root_and_query(self):
        self.assertEqual(split_domain(BASE, "/game"), (GAME, "/"))
        self.assertEqual(split_domain(BASE, "/game/"), (GAME, "/"))
        self.assertEqual(split_domain(BASE, "/game?x=1"), (GAME, "/?x=1"))
        self.assertEqual(split_domain(BASE, "/game/projectdocu/?a=1"), (GAME, "/projectdocu/?a=1"))

    def test_new_docroot_paths_keep_their_path(self):
        self.assertEqual(split_domain(BASE, "/projectdocu/"), (GAME, "/projectdocu/"))
        self.assertEqual(split_domain(BASE, "/nachtsichtung/x.html"), (GAME, "/nachtsichtung/x.html"))
        self.assertEqual(split_domain(BASE, "/tagesbericht-2026-10-10-3490b87977.html"),
                         (GAME, "/tagesbericht-2026-10-10-3490b87977.html"))

    def test_shared_names_stay_with_base_domain(self):
        for path in ("/", "/assets/js/x.js", "/media/a.png", "/tooliversum", "/posts/a.html", "/gamedev.html", "/category/game-dev.html"):
            self.assertEqual(split_domain(BASE, path), (BASE, path))

    def test_game_prefix_needs_a_segment_boundary(self):
        self.assertEqual(split_domain(BASE, "/gameover.html"), (BASE, "/gameover.html"))

    def test_other_domains_are_untouched(self):
        self.assertEqual(split_domain("yads-security.de", "/game/x"), ("yads-security.de", "/game/x"))
        self.assertEqual(split_domain(GAME, "/projectdocu/"), (GAME, "/projectdocu/"))
        self.assertEqual(split_domain(BASE, ""), (BASE, ""))


if __name__ == "__main__":
    unittest.main()
