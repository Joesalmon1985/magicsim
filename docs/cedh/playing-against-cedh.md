# Playing against the cEDH decks

The lab ships four cEDH tournament winners (`decks/benchmark/cedh-pod-v1/`, exact lists, no substitutions). All four
are playable in the pinned XMage after engine patch 0007. You can play any deck against any three of them, or
against the Bracket 2 precons. Opponents are piloted by local agents. No Claude, no API and no tokens are used.

| Deck | Commander(s) | Main win lines CCA-001 plays |
|---|---|---|
| `bluefarm` | Kraum, Ludevic's Opus + Tymna the Weaver | Thassa's Oracle with Demonic Consultation or Tainted Pact, protected by Silence, Grand Abolisher or counterspells |
| `kinnan` | Kinnan, Bonder Prodigy | Kinnan + Basalt Monolith (or Nyxbloom Ancient + Basalt/Grim) for a bounded amount of mana, spent on Thrasios draws or Finale of Devastation |
| `sisay` | Sisay, Weatherlight Captain | Assembles legendary engines (Derevi + Emiel with Bloom Tender, Cradle or Selvala; Marvin + Ioreth) through Sisay and legendary tutors |
| `rogthras` | Rograkh + Thrasios | Assembles The Unbeatable Squirrel Girl with Earthcraft, Enduring Vitality or Cryptolith Rite plus Shang-Chi; Eternal Witness + Snap + Gaea's Cradle |

The full list, with Commander Spellbook ids and how far each line is automated, is in
[combination-catalogue.md](combination-catalogue.md).

## The quick way: the launcher

1. Double-click **`Play Commander.exe`** in the repository folder.
2. Type your name. Pick your deck and tick exactly three opponents.
3. Leave **Opponent AI** on *Automatic*: the cEDH decks get CCA-001, the precons get the Generalist (GCA-001).
   *Competitive AI on every opponent* also puts CCA-001 on precons; it then plays them with its generic advisers.
   *Generalist AI on every opponent* is the old behaviour, where the cEDH lists play like midrange decks.
4. **Start game**. A console starts the XMage server and opens the client. In the lobby, join the table it names
   with the deck file it prints.

If the launcher is missing or out of date, rebuild it:

```powershell
launcher\build.cmd
```

## From PowerShell

Run these in the repository folder.

You (Éowyn precon) against three cEDH decks piloted by CCA-001:

```powershell
.\lab.cmd play --deck eowyn --opponents bluefarm,kinnan,rogthras --name Joe
```

A full cEDH pod, with you on Kinnan:

```powershell
.\lab.cmd play --deck kinnan --opponents bluefarm,sisay,rogthras --name Joe
```

The same pod from its config file (your deck's seat becomes yours):

```powershell
.\lab.cmd play --pod configs\cedh\cedh-pod-v1.toml --deck kinnan --name Joe
```

Generalist pilots instead (for comparison):

```powershell
.\lab.cmd play --deck kinnan --opponents bluefarm,sisay,rogthras --opponent-agent generalist --name Joe
```

`--opponent-agent` takes `auto` (the default), `competitive` or `generalist`.

## What to expect from CCA-001

* It mulligans for fast mana, tutors and interaction. A slow seven is shipped.
* It holds Thassa's Oracle, Consultation, Pact and other win pieces until a line is ready, with the exact
  colours paid. It does not cast them just because it has the mana.
* With a line ready and you holding cards and open mana, it looks for protection first: Silence, Grand
  Abolisher, or a counterspell in hand.
* It counters your dangerous spells (tutors, win cons, engines, stax) and lets ordinary spells resolve. In a
  counter war it protects its own win attempt.
* Kinnan runs the Basalt loop a bounded number of times for a planned outlet. It never loops open-ended.
* It only sees what a player in its seat would see: its own hand, public zones, and your hand size.

Known gaps (see the benchmark report for numbers):

* Breach lines (Underworld Breach, Lion's Eye Diamond, Brain Freeze) and Hullbreaker lines are recognised and
  interrupted but not executed.
* Sisay and RogThras lines are assembled and deployed, but some finishing steps rely on ordinary priority play.
  Those decks win less often by combo than Blue Farm and Kinnan.
* In very large board states XMage's available-mana estimate is capped (engine patch 0008). A rare castable spell
  may then not be offered for a priority window.

## Recorded games

Each game goes to `runs\play-<date>-<time>\`. To review one:

```powershell
.\lab.cmd review runs\play-20261214-190000\<game folder>
```
