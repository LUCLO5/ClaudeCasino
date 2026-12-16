import json, os, random, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "server"))
os.environ["CASINO_DATA"] = tempfile.mkdtemp()
from casino import cards as C, core, hook, mcp, store          # noqa: E402
from casino.games import simple as S, craps as K                # noqa: E402
from casino.games.blackjack import total                        # noqa: E402
from casino.util import BadMove                                 # noqa: E402


def h(s):
    return s.split()


def table(game, levels=(), **kw):
    p = store.fresh()
    core.sit(p, game, [{"level": x, "name": f"Bot{i}"} for i, x in enumerate(levels, 1)], **kw)
    return p


def ticket(p, sid):
    return next(k for k, v in p["table"]["tickets"].items() if v == sid)


class Base(unittest.TestCase):
    def setUp(self):
        self._rng = C.rng

    def tearDown(self):
        C.rng = self._rng

    def rig_deck(self, *cards):
        """Force the next cards dealt, in order."""
        real = C.deck

        def fake(n=1):
            d = real(n)
            for c in cards:
                d.remove(c)
            return d + list(cards)[::-1]
        C.deck = fake
        self.addCleanup(setattr, C, "deck", real)

    def rig_dice(self, *rolls):
        seq = iter(x for r in rolls for x in r)

        class Dice(random.Random):
            def randint(self, a, b):
                return next(seq)
        C.rng = Dice()


class Cards(Base):
    def test_ranks_in_order(self):
        hands = ["2s 7h 9d Jc Ks", "2s 2h 9d Jc Ks", "2s 2h 9d 9c Ks", "2s 2h 2d 9c Ks", "As 2h 3d 4c 5s", "2s 3h 4d 5c 6s",
                 "2s 7s 9s Js Ks", "2s 2h 2d 9c 9s", "2s 2h 2d 2c 9s", "As 2s 3s 4s 5s", "Ts Js Qs Ks As"]
        ranks = [C.rank(h(x)) for x in hands]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual([r[0] for r in ranks], [0, 1, 2, 3, 4, 4, 5, 6, 7, 8, 8])

    def test_seven_cards_matches_brute_force(self):
        from itertools import combinations
        r = random.Random(1)
        full = C.deck()
        for _ in range(1500):
            x = r.sample(full, 7)
            self.assertEqual(C.rank(x), max(C.rank(list(c)) for c in combinations(x, 5)), x)

    def test_three_card(self):
        order = ["2s 7h 9d", "2s 2h 9d", "2s 7s 9s", "As 2h 3d", "2s 3h 4d", "2s 2h 2d", "2s 3s 4s"]
        ranks = [C.rank3(h(x)) for x in order]
        self.assertEqual(ranks, sorted(ranks))

    def test_three_card_frequencies(self):
        # Known counts for three-card hands, checked over every one of the 22,100.
        from itertools import combinations
        from collections import Counter
        c = Counter(C.rank3(x)[0] for x in combinations(C.deck(), 3))
        self.assertEqual([c[i] for i in range(6)], [16440, 3744, 1096, 720, 52, 48])


class Blackjack(Base):
    def test_natural_pays_three_to_two(self):
        self.rig_deck("As", "Kh", "9d", "7c")
        p = table("blackjack")
        out = core.play(p, "bet 1,000")
        self.assertIn("ROUND OVER", out)
        self.assertEqual(p["bankroll"], 11500)

    def test_hole_card_hidden_until_dealer_plays(self):
        self.rig_deck("Ts", "8h", "9d", "7c", "2c")
        p = table("blackjack")
        out = core.play(p, "500")
        self.assertIn("hidden card", out)
        self.assertNotIn("7♣", out)
        out = core.play(p, "stand")           # dealer 16 draws a 2 for 18: push
        self.assertIn("(18)", out)
        self.assertEqual(p["bankroll"], 10000)

    def test_split_and_double(self):
        self.rig_deck("8s", "8h", "6d", "Tc", "3c", "Td", "Kc", "Kd")
        p = table("blackjack")
        core.play(p, "1000")
        core.play(p, "split")                 # 8+3 and 8+10
        core.play(p, "double")                # 21 for 2,000
        core.play(p, "stand")                 # 18 for 1,000; dealer 16 draws K and busts
        self.assertEqual(p["bankroll"], 13000)

    def test_double_needs_chips(self):
        self.rig_deck("5s", "6h", "6d", "Tc")
        p = table("blackjack")
        self.assertNotIn("double", core.play(p, "6000"))
        with self.assertRaises(BadMove):
            core.play(p, "double")

    def test_soft_totals(self):
        self.assertEqual(total(h("As 6h")), (17, True))
        self.assertEqual(total(h("As 6h Tc")), (17, False))
        self.assertEqual(total(h("As Ah 9c")), (21, True))


class SidePot(Base):
    def duel(self, *deck, tokens=100, level="beginner"):
        self.rig_deck(*deck)
        p = table("blackjack", [level])
        core.play(p, "500")
        core.play(p, "stand")
        tk = ticket(p, "b1")
        core.look(p, tk)
        store.claim("a1", tk)
        core.act(p, tk, "stand", "ugh")
        if tokens is not None:
            store.record("a1", tokens)
        return p, core.carry_on(p)

    def test_win_collects_bet_minus_burn(self):
        p, out = self.duel("Ts", "Kh", "Td", "5h", "9c", "8c")   # 20 beats 17, bot's 15 loses
        self.assertIn("+900", out)
        self.assertEqual(p["bankroll"], 10000 + 500 + 900)

    def test_burn_never_costs_more_than_the_bet(self):
        p, _ = self.duel("Ts", "Kh", "Td", "5h", "9c", "8c", tokens=99999)
        self.assertEqual(p["bankroll"], 10500)

    def test_loss_pays_the_bot(self):
        p, _ = self.duel("Ts", "5h", "Td", "Kh", "9c", "8c")
        self.assertEqual(p["bankroll"], 10000 - 500 - 1000)

    def test_unmeasured_burn_is_labelled(self):
        _, out = self.duel("Ts", "Kh", "Td", "5h", "9c", "8c", tokens=None)
        self.assertIn("(estimated)", out)

    def test_side_pots_shrink_to_fit_bankroll(self):
        p = table("roulette", ["expert"] * 5)
        core.play(p, "8000 red")
        self.assertLessEqual(sum(p["table"]["round"]["side"].values()), 1000)


class Roulette(Base):
    def spin(self, n, bets):
        p = table("roulette")

        class Wheel(random.Random):
            def randrange(self, *_):
                return n
        C.rng = Wheel()
        core.play(p, bets)
        return p["bankroll"] - 10000

    def test_payouts(self):
        self.assertEqual(self.spin(17, "100 17"), 3500)
        self.assertEqual(self.spin(17, "100 17-18"), 1700)
        self.assertEqual(self.spin(17, "100 16-17-18"), 1100)
        self.assertEqual(self.spin(17, "100 16-17-19-20"), 800)
        self.assertEqual(self.spin(17, "100 black, 50 red"), 50)
        self.assertEqual(self.spin(17, "100 2nd dozen"), 200)
        self.assertEqual(self.spin(0, "100 even and 100 low"), -200)

    def test_rejects_impossible_bets(self):
        for bad in ("100 37", "100 3-4", "100 1-5", "100 purple", "red", "0 red", "20000 red"):
            with self.assertRaises(BadMove, msg=bad):
                core.play(table("roulette"), bad)


class Craps(Base):
    def go(self, rolls, *moves, bots=()):
        p = table("craps", bots)
        self.rig_dice(*rolls)
        for m in moves:
            core.play(p, m)
        self.assertIsNone(p["table"]["round"])
        return p["bankroll"] - 10000

    def test_come_out(self):
        self.assertEqual(self.go([(3, 4)], "100 pass"), 100)
        self.assertEqual(self.go([(1, 1)], "100 pass"), -100)
        self.assertEqual(self.go([(1, 1)], "100 dont pass"), 100)
        self.assertEqual(self.go([(6, 6)], "100 don't pass"), 0)
        self.assertEqual(self.go([(6, 6)], "100 field"), 200)

    def test_point_with_odds(self):
        self.assertEqual(self.go([(2, 2), (1, 2), (3, 1)], "100 pass", "300 odds", "roll"), 700)
        self.assertEqual(self.go([(2, 2), (3, 4)], "100 pass", "300 odds"), -400)
        self.assertEqual(self.go([(2, 2), (3, 4)], "100 dont pass", "300 odds"), 250)

    def test_place_and_hardways(self):
        self.assertEqual(self.go([(4, 5), (3, 3), (4, 5)], "100 pass", "120 place 6, 10 hard 8", "roll"), 240)
        self.assertEqual(self.go([(4, 5), (4, 4), (4, 5)], "100 pass", "10 hard 8", "roll"), 190)

    def test_limits(self):
        p = table("craps")
        self.rig_dice((2, 2))
        core.play(p, "100 pass")
        for bad in ("400 odds", "100 pass", "9950 place 6"):
            with self.assertRaises(BadMove):
                core.play(p, bad)
        self.assertEqual(p["table"]["round"]["risk"]["you"], 100)


class Baccarat(Base):
    def test_third_card_rules(self):
        def run(pl, bk, *draws):
            pl, bk, d = h(pl), h(bk), list(draws)[::-1]
            S.Baccarat.third(pl, bk, d.pop)
            return len(pl), len(bk)
        self.assertEqual(run("4s 4h", "2s Th"), (2, 2))              # natural
        self.assertEqual(run("3s 3h", "5s Th", "2c"), (2, 3))        # player stands, banker draws on 5
        self.assertEqual(run("2s 3h", "3s Th", "8c", "2c"), (3, 2))  # banker 3 stands only against an 8
        self.assertEqual(run("2s 3h", "6s Th", "6c", "2c"), (3, 3))
        self.assertEqual(run("2s 3h", "6s Th", "5c", "2c"), (3, 2))

    def test_long_run_odds(self):
        r, n, tally = random.Random(5), 60000, {"player": 0, "banker": 0, "tie": 0}
        full = C.deck(8)
        for _ in range(n):
            d = r.sample(full, 6)
            a, b = [d.pop(), d.pop()], [d.pop(), d.pop()]
            S.Baccarat.third(a, b, d.pop)
            x, y = S.bacc(a), S.bacc(b)
            tally["player" if x > y else "banker" if y > x else "tie"] += 1
        self.assertAlmostEqual(tally["banker"] / n, .4586, delta=.01)
        self.assertAlmostEqual(tally["tie"] / n, .0952, delta=.006)


class Machines(Base):
    def test_slots_return_about_95_percent(self):
        for m in S.MACHINES:
            self.assertTrue(.93 < S.slot_return(m) < .97, (m, S.slot_return(m)))

    def test_video_poker(self):
        self.assertEqual([S.vp_pay(h(x)) for x in ("Ts Js Qs Ks As", "Js Jh 2d 3c 4s", "Ts Th 2d 3c 4s", "2s 2h 2d 3c 3s")],
                         [800, 1, 0, 9])
        self.rig_deck(*h("Js Jh 2d 3c 4s Jd 9c 9d"))
        p = table("video-poker")
        self.assertIn("[1]", core.play(p, "100"))
        core.play(p, "hold 1 2")
        self.assertEqual(p["bankroll"], 10800)

    def test_three_card_poker(self):
        self.rig_deck(*h("Ks Kh 2d Qs 7h 3d"))
        p = table("three-card-poker")
        core.play(p, "ante 100 pairplus 50")
        core.play(p, "play")
        self.assertEqual(p["bankroll"], 10250)
        self.rig_deck(*h("As 9h 2d Js 7h 3d"))
        p = table("three-card-poker")
        core.play(p, "100")
        core.play(p, "play")                  # dealer doesn't qualify: ante pays, play pushes
        self.assertEqual(p["bankroll"], 10100)


class Poker(Base):
    def rigged(self, stacks, hands, board=None, bb=100):
        """Seat 0 is the player and has the button."""
        p = table("poker", ["beginner"] * (len(stacks) - 1), big_blind=bb)
        t = p["table"]
        for s, n in zip(t["seats"], stacks):
            s["stack"] = n
        t["button"] = t["seats"][-1]["id"]
        cards = [c for x in hands for c in h(x)] + (h(board) if board else [])
        self.rig_deck(*cards)
        core.play(p, "deal")
        return p, t

    def bot(self, p, sid, move, burn=0):
        core.carry_on(p)
        tk = ticket(p, sid)
        store.claim(tk, tk)
        store.record(tk, burn)
        core.act(p, tk, move)

    def test_side_pots(self):
        p, t = self.rigged([1000, 300, 600], ["2s 7h", "As Ah", "Ks Kh"], "3d 8c 9d Jc 4s")
        core.play(p, "raise 600")
        self.bot(p, "b1", "all in")
        self.bot(p, "b2", "call")
        core.carry_on(p)
        self.assertEqual([s["stack"] for s in t["seats"]], [400, 900, 600])

    def test_burn_comes_out_of_winnings(self):
        p, t = self.rigged([1000, 1000], ["As Ah", "Ks Kh"], "3d 8c 9d Jc 4s")
        # Heads-up the button posts small and acts first.
        core.play(p, "raise 500")
        self.bot(p, "b1", "all in", burn=120)
        out = core.carry_on(p)
        core.play(p, "call")
        self.assertIn("120", str(out) + str(p["stats"]))
        self.assertEqual(t["seats"][0]["stack"], 1880)
        self.assertEqual(t["seats"][1]["stack"], 0)

    def test_hidden_cards_stay_hidden(self):
        p, t = self.rigged([1000, 1000], ["2s 7h", "Ks Kh"])
        out = core.play(p, "call") + core.carry_on(p) + core.show(p)
        for c in ("K♠", "K♥"):
            self.assertNotIn(c, out)
        v = core.look(p, ticket(p, "b1"))
        self.assertIn("K♠ K♥", v)
        self.assertNotIn("7♥", v)
        self.bot(p, "b1", "fold")
        self.assertNotIn("K♠", core.carry_on(p))

    def test_big_blind_gets_option_and_min_raise(self):
        p, t = self.rigged([1000, 1000], ["2s 7h", "Ks Kh"])
        core.play(p, "call")
        with self.assertRaises(BadMove):
            self.bot(p, "b1", "raise 150")
        self.bot(p, "b1", "raise 300")
        self.assertIn("raise to 500", core.carry_on(p))

    def test_short_all_in_does_not_reopen(self):
        p, t = self.rigged([1000, 350, 1000], ["2s 7h", "Ks Kh", "Qs Qh"])
        core.play(p, "raise 300")
        self.bot(p, "b1", "all in")
        self.bot(p, "b2", "call")
        self.assertNotIn("raise", core.carry_on(p).split("YOUR TURN")[1])

    def test_chips_conserved_over_random_hands(self):
        r = random.Random(7)
        for n in (2, 3, 4, 6):
            p = table("poker", ["beginner", "intermediate", "expert", "beginner", "expert"][:n - 1])
            t = p["table"]
            for _ in range(120):
                you = t["seats"][0]
                if you["stack"] < t["bb"]:
                    p["bankroll"] += 5000
                before = sum(s["stack"] for s in t["seats"]) + p["bankroll"]
                buys = sum(s.get("buyins", 0) for s in t["seats"])
                out = core.play(p, "deal" if you["stack"] >= t["bb"] else "buyin 5000")
                steps = 0
                while t["round"]:
                    steps += 1
                    self.assertLess(steps, 200)
                    g = core.GAMES["poker"]
                    sid = g.pending(t)[0]
                    lim = g.limits(t, sid)
                    moves = ["check"] if not g.call_cost(t, sid) else ["fold", "call", "call"]
                    if lim:
                        moves += [f"raise {lim[0]}", f"raise {r.randint(*lim)}"] + (["all in"] if r.random() < .3 else [])
                    mv = r.choice(moves)
                    if sid == "you":
                        out = core.play(p, mv)
                    else:
                        tk = ticket(p, sid)
                        store.claim(tk, tk)
                        store.record(tk, 0)
                        core.act(p, tk, mv)
                        out = core.carry_on(p)
                added = sum(s.get("buyins", 0) for s in t["seats"]) - buys
                self.assertEqual(sum(s["stack"] for s in t["seats"]) + p["bankroll"], before + added, out)
                self.assertTrue(all(s["stack"] >= 0 for s in t["seats"]))


class Turns(Base):
    def test_every_house_game_with_bots_to_the_end(self):
        opening = {"roulette": "100 red", "craps": "100 pass", "baccarat": "100 player", "slots": "100 lucky",
                   "blackjack": "100", "video-poker": "100", "three-card-poker": "ante 100"}
        for game, bet in opening.items():
            g = core.GAMES[game]
            p = table(game, ["beginner", "intermediate", "expert"])
            for _ in range(60):
                p["bankroll"] = 10000
                core.play(p, bet)
                for _ in range(300):
                    if not p["table"]["round"]:
                        break
                    t = p["table"]
                    pend = g.pending(t)
                    if "you" in pend:
                        core.play(p, g.default(t, "you"))
                        continue
                    for sid in pend:
                        tk = ticket(p, sid)
                        self.assertIn("Your moves", core.look(p, tk))
                        core.act(p, tk, g.default(t, sid))
                    core.carry_on(p)
                self.assertIsNone(p["table"]["round"], game)
                self.assertGreaterEqual(p["bankroll"], 0)

    def test_skip_waiting_and_used_tickets(self):
        p = table("baccarat", ["beginner"])
        core.play(p, "100 banker")
        tk = ticket(p, "b1")
        self.assertIn(tk, core.carry_on(p))           # still waiting, same ticket
        self.assertIn("ROUND OVER", core.carry_on(p, skip=True))
        with self.assertRaises(BadMove):
            core.act(p, tk, "100 tie")

    def test_cannot_dodge_a_loss(self):
        p = table("blackjack")
        self.rig_deck("5s", "6h", "Td", "9c")
        core.play(p, "1000")
        with self.assertRaises(BadMove):
            core.sit(p, "roulette")
        core.leave(p)
        self.assertEqual(p["bankroll"], 9000)

    def test_rebuy_only_when_bust(self):
        p = store.fresh()
        with self.assertRaises(BadMove):
            core.rebuy(p)
        p["bankroll"] = 50
        core.rebuy(p)
        self.assertEqual(p["bankroll"], 10050)


class Plumbing(Base):
    def test_failed_move_changes_nothing(self):
        mcp.call("sit", {"game": "roulette"})
        before = (store.home() / "casino.json").read_text()
        self.assertTrue(mcp.call("play", {"move": "100 nonsense"})[1])
        self.assertTrue(mcp.call("play", {})[1])
        self.assertEqual((store.home() / "casino.json").read_text(), before)

    def test_dealer_cannot_use_bot_tools(self):
        e = {"hook_event_name": "PreToolUse", "tool_input": {"ticket": "ab"}}
        verdict = lambda x: hook.run(x)["hookSpecificOutput"]["permissionDecision"]
        self.assertEqual(verdict(e), "deny")
        self.assertEqual(verdict({**e, "agent_id": "1", "agent_type": "general-purpose"}), "deny")
        self.assertEqual(verdict({**e, "agent_id": "1", "agent_type": "casino:expert"}), "allow")

    def test_token_count_ignores_repeated_lines(self):
        f = Path(tempfile.mkdtemp()) / "t.jsonl"
        row = lambda i, n: json.dumps({"message": {"role": "assistant", "id": i, "usage": {"output_tokens": n}}})
        f.write_text("\n".join([row("a", 1), row("a", 60), row("b", 40), json.dumps({"message": {"role": "user"}}), "junk"]))
        self.assertEqual(hook.count(f), 100)


class Standalone(unittest.TestCase):
    """The Claude app gives a skill only its own folder, so each must work alone."""
    ROOT = Path(__file__).resolve().parents[1]
    OPEN = {"blackjack": "100", "poker": "deal", "roulette": "100 on red", "craps": "100 on pass", "baccarat": "100 on banker",
            "slots": None, "video-poker": "100", "three-card-poker": "100"}

    def test_bundles_match_the_engine(self):
        sys.path.insert(0, str(self.ROOT / "tools"))
        import bundle
        want = bundle.files()
        for d in bundle.skills():
            got = {f.relative_to(d / "scripts").as_posix(): f.read_bytes()
                   for f in (d / "scripts").rglob("*") if f.is_file() and "__pycache__" not in f.parts}
            self.assertEqual(got, want, f"{d.name}: run python3 tools/bundle.py")

    def test_menu_names_real_games(self):
        text = (self.ROOT / "skills/casino/SKILL.md").read_text()
        names = re.search(r"Names for `sit`: (.*)\.", text)[1].split(", ")
        self.assertEqual(sorted(names), sorted(core.GAMES))

    def test_every_skill_plays_a_round_alone(self):
        for skill in self.OPEN:
            with self.subTest(skill), tempfile.TemporaryDirectory() as tmp:
                alone = Path(tmp) / "my skill"
                shutil.copytree(self.ROOT / "skills" / skill, alone)
                env = {**os.environ, "CASINO_DATA": str(Path(tmp) / "data")}
                env.pop("PYTHONPATH", None)

                def run(*a, ok=True):
                    r = subprocess.run([sys.executable, str(alone / "scripts/play.py"), *a], env=env, cwd=tmp,
                                       capture_output=True, text=True)
                    self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
                    return r.stdout
                text = (alone / "SKILL.md").read_text()
                game = re.search(r'scripts/play.py" sit (\S+)', text)[1]
                out = run("sit", game, "beginner:500:Ruby", "expert")
                self.assertIn("HOW TO DEAL", out)
                self.assertIn(str(alone / "scripts/play.py"), out)
                self.assertNotIn("{cmd}", out)
                opening = self.OPEN[skill] or "100 on " + re.search(r"(?i)cherry|classic|diamond|\w+(?= machine)", out + text)[0]
                out = run("play", opening)
                looked = 0
                for _ in range(60):
                    if "ROUND OVER" in out:
                        break
                    tickets = re.findall(r"(beginner|expert), model (?:haiku|opus), ticket (\w+)", out)
                    if tickets:
                        for level, t in tickets:
                            seen = run("look", t)
                            self.assertIn("first time" if level == "beginner" else "for a living", seen)
                            looked += 1
                        out = run("next", "--skip")
                    else:
                        self.assertIn("YOUR TURN", out)
                        moves = {"blackjack": "stand", "poker": "fold", "video-poker": "hold none", "craps": "roll"}
                        out = run("play", moves.get(skill, "fold"))
                self.assertIn("ROUND OVER", out)
                self.assertTrue(looked)
                self.assertIn("NOT ALLOWED", run("look", "deadbeef", ok=False))
                run("cashier")


if __name__ == "__main__":
    unittest.main()
