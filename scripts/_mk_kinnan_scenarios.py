"""Writes scenarios/kinnan/*.toml (the line bench for Kinnan, Bonder Prodigy). Positions in one reviewable place.

Every card is from decks/benchmark/cedh-pod-v1/kinnan.txt. The goldfish win is Finale of Devastation for a large X:
it puts a creature onto the battlefield and, with X >= 10, gives our creatures +X/+X and haste, so three attackers
with X >= 40 kill the three inert seats (40 life each). The Basalt loop must run an exact, finite number of times."""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "scenarios" / "kinnan"
K, B, G, N, T, F = ("Kinnan, Bonder Prodigy", "Basalt Monolith", "Grim Monolith", "Nyxbloom Ancient",
                    "Thrasios, Triton Hero", "Finale of Devastation")
LANDS = ["Forest", "Island", "Tropical Island", "Breeding Pool", "Yavimaya Coast", "Command Tower"]
DORKS = ["Llanowar Elves", "Birds of Paradise"]


def q(xs):
    return "[" + ", ".join('"' + x.replace('"', '\\"') + '"' for x in xs) + "]"


def sc(id, line, level, note, hand, bf=(), gy=(), top=(), tapped=(), life=None, expect="win", turns=1, check=None):
    lines = [f'line = "{line}"', f"level = {level}", f'expect = "{expect}"', f"own_turns = {turns}",
             f'note = "{note}"', "[position.Kinnan]", f"hand = {q(hand)}", f"battlefield = {q(bf)}"]
    if gy:
        lines.append(f"graveyard = {q(gy)}")
    if top:
        lines.append(f"library_top = {q(top)}")
    if tapped:
        lines.append(f"tapped = {q(tapped)}")
    if life is not None:
        lines.append(f"life = {life}")
    if check:
        lines.append("[check]")
        for k, v in check.items():
            lines.append(f"{k} = {q(v) if isinstance(v, list) else v}")
    (OUT / f"{id}.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


OUT.mkdir(parents=True, exist_ok=True)
# ---- A. Kinnan + Basalt Monolith
sc("kb-l1-finale", "kinnan_basalt", 1, "engine on board, Finale in hand, GG from lands, two dorks to attack",
   [F], [K, B] + DORKS + LANDS[:4])
sc("kb-l1-thrasios", "kinnan_basalt", 1, "engine and Thrasios on board, Finale on top of the library",
   [], [K, B, T] + DORKS + LANDS[:4], top=["Hedge Maze", F], turns=1)
sc("kb-l2-cast-basalt", "kinnan_basalt", 2, "Kinnan on board, Basalt and Finale in hand",
   [B, F], [K] + DORKS + LANDS)
sc("kb-l3-fabricate", "kinnan_basalt", 3, "Fabricate finds Basalt Monolith, then the loop and Finale",
   ["Fabricate", F], [K] + DORKS + LANDS + ["Sol Ring"])
sc("kb-l3-trophy", "kinnan_basalt", 3, "Trophy Mage finds Basalt Monolith (MV 3)",
   ["Trophy Mage", F], [K] + DORKS + LANDS + ["Sol Ring"])
sc("kb-l1-no-outlet", "kinnan_basalt", 1, "engine with no outlet in hand: must not loop itself to death or draw",
   ["Force of Will", "Swan Song"], [K, B] + DORKS + LANDS[:3], expect="lose_not", turns=2)
# ---- B. Nyxbloom Ancient
sc("nb-l1-grim", "nyxbloom_grim", 1, "Nyxbloom and Grim Monolith, Finale in hand", [F],
   [N, G] + DORKS + LANDS[:4])
sc("nb-l1-basalt", "nyxbloom_basalt", 1, "Nyxbloom and Basalt Monolith, Finale in hand", [F],
   [N, B] + DORKS + LANDS[:4])
# ---- C. Finale without the engine: X from lands only is too small to kill; only a setup check
sc("fin-l4-gsz-thrasios", "kinnan_basalt", 4, "engine on board, Green Sun's Zenith for Thrasios, who digs for Finale "
   "(the search shuffles the library: no stacked top)", ["Green Sun's Zenith"], [K, B] + DORKS + LANDS[:4])
print("wrote", len(list(OUT.glob("*.toml"))), "scenarios")
