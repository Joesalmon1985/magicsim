"""CSI-001 observable state: the model state (model.AState) built from what this seat may see (brief step 9.1).

Only public information and our own hand are read: our battlefield, graveyard, exile and hand; opponents'
battlefields; the stack. Our library is the *set* of decklist cards seen nowhere else; its order is never
assumed, except cards we ourselves put on top (Vampiric Tutor, Imperial Seal, Enlightened Tutor), which the
agent remembers until they are drawn.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .knowledge import knowledge
from .model import ANY, AState, Src, blue_pips, card_types, source_for_permanent


def opponent_colours(view) -> str:
    cols = set()
    for o in view.opponents:
        for p in o.battlefield:
            if p.is_land:
                prod = (p.card or {}).get("produces") or []
                if "any" in prod:
                    cols |= set(ANY)
                cols |= {c for c in prod if c in ANY}
    return "".join(c for c in ANY if c in cols)


def build_state(ctx, deck_cards: list[str], commanders: list[str], top: tuple[str, ...] = (),
                pool: dict[str, int] | None = None) -> AState:
    view = ctx.view
    me = view.me
    opp = opponent_colours(view)
    hand = tuple(h.name for h in view.hand)
    sources: list[Src] = []
    tapped: list[Src] = []
    bf: set[str] = set()
    creatures = artifacts = 0
    devotion = 0
    fetches: list[str] = []
    for p in me.battlefield:
        bf.add(p.name)
        k = knowledge(p.name)
        if k is not None and k.fx == "fetch" and not p.tapped:
            fetches.append(p.name)
        types = set((p.card or {}).get("types") or [])
        if p.is_creature:
            creatures += 1
        if "Artifact" in types:
            artifacts += 1
        if not p.is_land:
            devotion += blue_pips(p.name, ctx.catalogue)
        card = dict(p.card or {})
        # the observed rules carry what the printed card does not ('[Imprinted card - X]' on Chrome Mox); csi-dev40a
        # g36: the catalogue's rules hid a white imprint and Chrome Mox made nothing in the model
        card["rules"] = list(p.rules or []) + list(card.get("rules") or [])
        src = source_for_permanent(p.name, card, opp, ctx.catalogue)
        if src is None:
            continue
        if p.is_creature and p.summoning_sick:
            continue
        if p.name == "Mana Vault" and p.tapped:
            continue                          # it does not untap
        (tapped if p.tapped else sources).append(src)
    if artifacts < 3:
        # Mox Opal makes mana only with metalcraft (three artifacts, itself included)
        sources = [x for x in sources if x.name != "Mox Opal"]
        tapped = [x for x in tapped if x.name != "Mox Opal"]
    gy = frozenset(str(c.get("name")) for c in me.graveyard if isinstance(c, dict))
    exile = frozenset(str(c.get("name")) for c in (getattr(view, "my_exile", None) or []) if isinstance(c, dict))
    command = {c for c in commanders if c not in bf}
    # our spells on the stack are not in the library; a permanent spell is planned as resolving (csi-dev40a g09:
    # with Underworld Breach on the stack CSI tutored for Underworld Breach twice)
    on_stack = {str(it.get("name")) for it in (view.stack or []) if _ours(ctx, it) and not it.get("ability_text")}
    for n in on_stack:
        if n == "Thassa's Oracle":
            continue          # its trigger is still to come: see oracle_trigger below
        if n in deck_cards and card_types(n, ctx.catalogue) & {"Artifact", "Enchantment", "Creature", "Planeswalker"}:
            bf.add(n)
            if "Creature" in card_types(n, ctx.catalogue):
                creatures += 1
            if "Artifact" in card_types(n, ctx.catalogue):
                artifacts += 1
            # a mana permanent resolving is a source (csi-dev40a g35: with Mox Diamond on the stack the verified
            # line looked lost, and Intuition was cast in response with its mana)
            k = knowledge(n)
            if k is not None and k.fx == "mox_diamond":
                pend = ctx.memory.__dict__.get("csi_pending", {}).get(n)
                lands = [h for h in hand if "Land" in card_types(h, ctx.catalogue)]
                drop = pend[1] if pend and pend[1] in lands else (lands[0] if lands else None)
                if drop is not None:
                    h = list(hand)
                    h.remove(drop)
                    hand = tuple(h)
                    sources.append(Src(n, ANY))
            elif k is not None and k.fx in ("rock", "petal"):
                src = source_for_permanent(n, None, opp, ctx.catalogue)
                if src is not None:
                    sources.append(src)
    seen = set(hand) | bf | gy | exile | command | on_stack
    library = frozenset(n for n in deck_cards if n not in seen and n not in commanders)
    stack = list(view.stack or [])
    # the bridge's stack item for a triggered ability carries its ability_text, not a type (csi-dev40a g09: the
    # trigger went unseen and CSI valued Tainted Pact in response at -500)
    oracle_trigger = any(str(it.get("name") or "") == "Thassa's Oracle" and _ours(ctx, it) and
                         (it.get("ability_text") or "Thassa's Oracle" in bf or
                          "trigger" in str(it.get("type") or it.get("kind") or it.get("rules") or "").lower())
                         for it in stack) or "Thassa's Oracle" in on_stack
    sorcery = view.my_turn and view.is_main_phase and not stack
    flash = "Valley Floodcaller" in bf
    pool_t = tuple(sorted((k, int(v)) for k, v in (pool or {}).items() if k in ANY + "C" and v))
    known_top = tuple(t for t in top if t in library)
    return AState(hand=hand, sources=tuple(sources), tapped=tuple(tapped), pool=pool_t, graveyard=gy, exile=exile,
                  library=library, library_size=int(me.library_size), battlefield=frozenset(bf),
                  creatures=creatures, artifacts=artifacts, land_drop=view.land_drops_used == 0 and view.my_turn,
                  life=int(me.life), sorcery=sorcery, my_turn=view.my_turn, breach="Underworld Breach" in bf,
                  flash=flash, oracle_trigger=oracle_trigger, library_gone=int(me.library_size) == 0,
                  devotion=devotion, top=known_top, opp_colours=opp, fetches=tuple(fetches))


def _ours(ctx, item: dict[str, Any]) -> bool:
    who = item.get("controller") or item.get("owner")
    return who in (None, ctx.view.me.name)


def fingerprint(ctx, extra: str = "") -> str:
    """A state fingerprint for caching evaluations: everything an evaluation reads (brief section 13)."""
    v = ctx.view
    me = v.me
    parts = [str(v.turn), str(v.step), str(v.my_turn), str(v.land_drops_used), str(me.life), str(me.library_size),
             ",".join(sorted(h.name for h in v.hand)),
             ",".join(sorted(f"{p.name}:{int(p.tapped)}" for p in me.battlefield)),
             ",".join(sorted(str(c.get("name")) for c in me.graveyard if isinstance(c, dict))),
             ",".join(sorted(str(c.get("name")) for c in (getattr(v, "my_exile", None) or []) if isinstance(c, dict))),
             ",".join(str(it.get("name")) for it in (v.stack or [])),
             ",".join(sorted(f"{o.name}:{p.name}" for o in v.opponents for p in o.battlefield)), extra]
    return hashlib.blake2s("|".join(parts).encode("utf-8"), digest_size=8).hexdigest()


def in_deck(name: str) -> bool:
    k = knowledge(name)
    return bool(k and k.in_deck)
