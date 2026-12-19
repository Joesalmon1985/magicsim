"""All-AI replay of human benchmark 2 game 3's deal on a given play tree (in-process baseline path)."""
import json, os, sys, time
from pathlib import Path
tree = Path(sys.argv[1]).resolve(); out = Path(sys.argv[2]).resolve()
MAIN = Path('C:/Users/joesa/Documents/Cursor/CommanderAILab')
assert os.environ.get('PYTHONHASHSEED') == '0' and os.environ.get('COMMANDER_LAB_DETERMINISTIC') == '1'
assert 'human-goldfish' not in str(out)
sys.path.insert(0, str(tree / 'scripts'))
os.environ['HUMAN_GOLDFISH_ROOT'] = str(MAIN)
os.environ['HUMAN_GOLDFISH_SET'] = 'v2'
import human_goldfish as hg
hg.play_tree = lambda deck: tree
hg.PORT_CHECK = 42600 - 40 * 3
key = json.load(open(MAIN / 'runs/human-goldfish/sisay-v2/key.json', encoding='utf-8'))
kk = key['games']['3']
res = hg.run_ai_game('sisay', 3, kk, out, max_turns=None, runtime=60, stall=20)
rec = hg.baseline_record(res.game_dir, kk, tree)
out.mkdir(parents=True, exist_ok=True)
(out / 'result.json').write_text(json.dumps(rec, indent=1), encoding='utf-8')
print(json.dumps({k: rec[k] for k in ('winner', 'winner_own_turn', 'seat_won', 'seat_own_turns', 'seat_win_own_turn', 'game_turns', 'game_dir', 'build')}))
