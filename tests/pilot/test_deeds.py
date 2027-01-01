"""Triggered and activated abilities read whole (``cards/clauses_deeds.py``): each real sentence with a near one that must not be taken for
it, and what the model then does."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.clauses_deeds import deeds_line
from commander_lab.pilot.cards.words_deeds import Adapt, AttachIt, CommanderToHand, DoubleCounters, DrawForMana, MillThem, ShrinkThem, ThatPlayerLoses, WinIf
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.choices import Asker, set_off
from commander_lab.pilot.model.effects import resolve
from commander_lab.pilot.model.enter import enter
from commander_lab.pilot.model.events import counters_put, life_changed
from commander_lab.pilot.model.rules import holds
from commander_lab.pilot.model.scene import Scene
from commander_lab.pilot.model.state import Action, Item, Kind, Ref, Side, State, Thing, replace

PAIRS = [
    ('whenever an equipment you control enters, you may attach it to target creature you control',
     "whenever an equipment you don't control enters, you may attach it to target creature you control"),
    ('whenever {this} or another equipment you control enters, you may attach that equipment to target creature you control',
     "whenever {this} or another equipment you don't control enters, you may attach that equipment to target creature you control"),
    ('whenever an enchantment you control enters and whenever you fully unlock a room, draw a card',
     "whenever an enchantment you don't control enters and whenever you fully unlock a room, draw a card"),
    ('whenever an enchantment you control enters, create a 2/2 white cat creature token. if that enchantment is an aura, you may attach it to the token',
     "whenever an enchantment you don't control enters, create a 2/2 white cat creature token. if that enchantment is an aura, you may attach it to the token"),
    ('whenever a creature an opponent controls enters, you gain 1 life',
     'whenever a creature a player controls enters, you gain 1 life'),
    ('whenever a creature an opponent controls enters, you may have that player lose 1 life',
     'whenever a creature a player controls enters, you may have that player lose 1 life'),
    ('whenever a creature an opponent controls dies, that player loses 2 life',
     'whenever a creature a player controls dies, that player loses 2 life'),
    ('whenever a creature an opponent controls dies, you gain 1 life',
     'whenever a creature a player controls dies, you gain 1 life'),
    ('whenever a creature dies, put a +1/+1 counter on equipped creature. if equipped creature is a vampire, put two +1/+1 counters on it instead',
     'whenever a enchantment dies, put a +1/+1 counter on equipped creature. if equipped creature is a vampire, put two +1/+1 counters on it instead'),
    ('whenever another artifact or creature is put into a graveyard from the battlefield, put a +1/+1 counter on equipped creature',
     'whenever another artifact or enchantment is put into a graveyard from the battlefield, put a +1/+1 counter on equipped creature'),
    ('whenever an opponent loses life, that player mills that many cards',
     'whenever a player loses life, that player mills that many cards'),
    ("whenever a card is put into an opponent's graveyard from anywhere, if {this} has three or more quest counters on it, you may have that player lose 2 life. if you do, you gain 2 life",
     "whenever a card is put into a player's graveyard from anywhere, if {this} has three or more quest counters on it, you may have that player lose 2 life. if you do, you gain 2 life"),
    ('at the beginning of each end step, if an opponent lost 2 or more life this turn, you may put a quest counter on {this}',
     'at the beginning of each end step, if a player lost 2 or more life this turn, you may put a quest counter on {this}'),
    ("when {this} dies, if it was a creature, return it to the battlefield under its owner's control. it's an enchantment",
     "when {this} dies, if it was a enchantment, return it to the battlefield under its owner's control. it's an enchantment"),
    ('when {this} dies, create a 3/3 colorless phyrexian wurm artifact creature token with deathtouch and a 3/3 colorless phyrexian wurm artifact creature token with lifelink',
     'when {this} dies, create a 3/3 colorless phyrexian wurm artifact enchantment token with deathtouch and a 3/3 colorless phyrexian wurm artifact creature token with lifelink'),
    ('when {this} dies, search your library for any number of creature cards with total mana value 6 or less, put them onto the battlefield, then shuffle',
     'when {this} dies, search your graveyard for any number of creature cards with total mana value 6 or less, put them onto the battlefield, then shuffle'),
    ('when {this} dies, you may exile it. when you do, return target creature card from your graveyard to your hand',
     'when {this} dies, you may exile it. when you do, return target enchantment card from your graveyard to your hand'),
    ("when {this} leaves the battlefield, the exiled card's owner creates an x/x blue illusion creature token, where x is the mana value of the exiled card",
     "when {this} leaves the battlefield, the exiled card's owner creates an x/x blue illusion enchantment token, where x is the mana value of the exiled card"),
    ('whenever a creature you control with flying enters, it gains haste until end of turn',
     "whenever a creature you don't control with flying enters, it gains haste until end of turn"),
    ("whenever {this} or another creature you control with toughness greater than its power enters, look at the top card of your library. if it's a land card, you may put it onto the battlefield tapped. otherwise, put it into your hand",
     "whenever {this} or another creature you don't control with toughness greater than its power enters, look at the top card of your library. if it's a land card, you may put it onto the battlefield tapped. otherwise, put it into your hand"),
    ("whenever {this} or another elemental you control enters, look at the top card of your library. if it's a land card, you may put it onto the battlefield tapped. if you don't put the card onto the battlefield, put it into your hand",
     "whenever {this} or another elemental you don't control enters, look at the top card of your library. if it's a land card, you may put it onto the battlefield tapped. if you don't put the card onto the battlefield, put it into your hand"),
    ("whenever {this} or another artifact you control enters, put a +1/+1 counter on {this}. it can't be blocked this turn",
     "whenever {this} or another artifact you don't control enters, put a +1/+1 counter on {this}. it can't be blocked this turn"),
    ('when {this} enters untapped, create a 1/1 red dwarf creature token',
     'when {this} enters untapped, create a 1/1 red dwarf enchantment token'),
    ('when {this} enters, if an opponent controls more lands than you, you may search your library for a plains card, put it onto the battlefield, then shuffle',
     'when {this} enters, if a player controls more lands than you, you may search your library for a plains card, put it onto the battlefield, then shuffle'),
    ('whenever a land an opponent controls enters, if that player controls more lands than you, you may put a land card from your hand onto the battlefield',
     'whenever a land a player controls enters, if that player controls more lands than you, you may put a land card from your hand onto the battlefield'),
    ('whenever a land you control enters, you may return target nonland permanent card from your graveyard to your hand. if that land is a plains, you may return that nonland permanent card to the battlefield instead',
     "whenever a land you don't control enters, you may return target nonland permanent card from your graveyard to your hand. if that land is a plains, you may return that nonland permanent card to the battlefield instead"),
    ('whenever a land you control enters, double the number of +1/+1 counters on {this}',
     "whenever a land you don't control enters, double the number of +1/+1 counters on {this}"),
    ('whenever a land you control enters, exile the top card of your library. you may play that card for as long as it remains exiled',
     "whenever a land you don't control enters, exile the top card of your library. you may play that card for as long as it remains exiled"),
    ('whenever a mountain you control enters, if you control at least five other mountains, you may have {this} deal 3 damage to any target',
     "whenever a mountain you don't control enters, if you control at least five other mountains, you may have {this} deal 3 damage to any target"),
    ('when {this} enters, destroy all artifacts and enchantments. put a +1/+1 counter on {this} for each permanent destroyed this way',
     'when {this} leaves, destroy all artifacts and enchantments. put a +1/+1 counter on {this} for each permanent destroyed this way'),
    ('when {this} enters, exile target spell. it becomes plotted',
     'when {this} leaves, exile target spell. it becomes plotted'),
    ('when {this} enters, search your library for a card, exile it face down, then shuffle. for as long as that card remains exiled, you may play it',
     'when {this} enters, search your graveyard for a card, exile it face down, then shuffle. for as long as that card remains exiled, you may play it'),
    ('when {this} enters, you may destroy another target creature. if a creature is destroyed this way, you gain life equal to its toughness',
     'when {this} enters, you may destroy another target enchantment. if a creature is destroyed this way, you gain life equal to its toughness'),
    ("when {this} enters, exile another target permanent you control. return it to the battlefield under its owner's control at the beginning of the next end step",
     "when {this} enters, exile another target permanent you don't control. return it to the battlefield under its owner's control at the beginning of the next end step"),
    ("whenever {this} attacks, exile up to one other target nonland permanent. at the beginning of the next end step, return that card to the battlefield under its owner's control. if it entered under your control, put a +1/+1 counter on {this}",
     "whenever {this} attacks, exile up to one other target nonland permanent. at the beginning of the next end step, return that card to the hand under its owner's control. if it entered under your control, put a +1/+1 counter on {this}"),
    ("when {this} enters, for each opponent, you may put up to one target creature card from that player's graveyard onto the battlefield under your control",
     "when {this} enters, for each player, you may put up to one target creature card from that player's graveyard onto the battlefield under your control"),
    ('when {this} enters, you may put a land card from your hand onto the battlefield tapped. if you do, draw a card and repeat this process',
     'when {this} enters, you may put a nonland card from your hand onto the battlefield tapped. if you do, draw a card and repeat this process'),
    ('when {this} enters, put any number of creature cards from your hand onto the battlefield',
     'when {this} enters, put any number of enchantment cards from your hand onto the battlefield'),
    ('when {this} enters, it deals 4 damage divided as you choose among any number of target creatures and/or planeswalkers',
     'when {this} enters, it deals 4 damage divided as you choose among any number of target enchantments and/or planeswalkers'),
    ('when {this} enters, until end of turn, each noncreature artifact you control becomes an artifact creature with base power and toughness 4/4',
     "when {this} enters, until end of turn, each noncreature artifact you don't control becomes an artifact creature with base power and toughness 4/4"),
    ('when {this} enters, double the number of each kind of counter on any number of target permanents',
     'when {this} leaves, double the number of each kind of counter on any number of target permanents'),
    ('when {this} enters, put a -1/-1 counter on each creature target player controls',
     'when {this} enters, put a -1/-1 counter on each enchantment target player controls'),
    ('when {this} enters, mill a card. you may play that card this turn',
     'when {this} leaves, mill a card. you may play that card this turn'),
    ('when {this} enters, search your library for a basic plains card or a creature card with mana value 1 or less, reveal it, put it into your hand, then shuffle',
     'when {this} enters, search your graveyard for a basic plains card or a creature card with mana value 1 or less, reveal it, put it into your hand, then shuffle'),
    ('when {this} enters, counter up to one target activated or triggered ability. if an ability of an artifact, creature, or planeswalker is countered this way, that permanent loses all abilities for as long as {this} remains on the battlefield',
     'when {this} enters, counter up to one target activated or triggered ability. if an ability of an artifact, enchantment, or planeswalker is countered this way, that permanent loses all abilities for as long as {this} remains on the battlefield'),
    ('when {this} enters, create a 1/1 black and green pest creature token with "whenever this token attacks, you gain 1 life."',
     'when {this} enters, create a 1/1 black and green pest enchantment token with "whenever this token attacks, you gain 1 life."'),
    ('whenever {this} attacks, mill three cards. you may put a land card from among them into your hand',
     'whenever {this} attacks, mill three cards. you may put a nonland card from among them into your hand'),
    ('whenever {this} attacks or becomes the target of a spell, create a treasure token',
     'whenever {this} attacks or becomes the each of a spell, create a treasure token'),
    ('whenever {this} attacks, double the number of +1/+1 counters on each creature you control',
     "whenever {this} attacks, double the number of +1/+1 counters on each creature you don't control"),
    ("whenever {this} attacks, put a +1/+1 counter on it, then create a number of 1/1 red goblin creature tokens equal to {this}'s power",
     "whenever {this} attacks, put a +1/+1 counter on it, then create a number of 1/1 red goblin enchantment tokens equal to {this}'s power"),
    ('whenever {this} enters or attacks, create a number of 1/1 colorless gnome artifact creature tokens equal to its power',
     'whenever {this} enters or attacks, create a number of 1/1 colorless gnome artifact enchantment tokens equal to its power'),
    ('whenever {this} attacks, defending player exiles the top twenty cards of their library',
     'when {this} attacks, defending player exiles the top twenty cards of their library'),
    ('whenever you attack with one or more non-gnome creatures, put a +1/+1 counter on {this}, then create x 1/1 colorless gnome artifact creature tokens that are tapped and attacking, where x is the number of +1/+1 counters on {this}',
     'whenever you attack with one or more non-gnome enchantments, put a +1/+1 counter on {this}, then create x 1/1 colorless gnome artifact creature tokens that are tapped and attacking, where x is the number of +1/+1 counters on {this}'),
    ("whenever you attack with this creature and/or your commander, for each opponent, create a 1/1 red goblin creature token that's tapped and attacking that player",
     "whenever you attack with this creature and/or your commander, for each player, create a 1/1 red goblin creature token that's tapped and attacking that player"),
    ('whenever {this} deals combat damage to a player, you may draw that many cards',
     'whenever {this} deals combat damage to a player, you may discard that many cards'),
    ('whenever {this} deals combat damage to a player, roll a d20. you create a number of treasure tokens equal to the result',
     'when {this} deals combat damage to a player, roll a d20. you create a number of treasure tokens equal to the result'),
    ('whenever {this} deals combat damage to a player, it deals that much damage to each creature that player controls',
     'whenever {this} deals combat damage to a player, it deals that much damage to each enchantment that player controls'),
    ('whenever {this} deals combat damage to a player, put a +1/+1 counter on each attacking creature you control',
     "whenever {this} deals combat damage to a player, put a +1/+1 counter on each attacking creature you don't control"),
    ('whenever {this} deals combat damage to a player, choose any number - &bull each player discards a card. &bull each player loses 1 life and draws a card. &bull each player sacrifices a creature of their choice',
     'whenever {this} deals combat damage to a player, choose any number - &bull each player discards a card. &bull each player loses 1 life and draws a card. &bull each player sacrifices a enchantment of their choice'),
    ('whenever {this} deals combat damage to a player, you and that player each draw that many cards',
     'whenever {this} deals combat damage to a player, you and that player each discard that many cards'),
    ('whenever a creature you control deals combat damage to a player, create that many treasure tokens',
     "whenever a creature you don't control deals combat damage to a player, create that many treasure tokens"),
    ('whenever equipped creature deals combat damage to a player, that player discards a card and you untap all lands you control',
     "whenever equipped creature deals combat damage to a player, that player discards a card and you untap all lands you don't control"),
    ('whenever equipped creature deals combat damage to a player, draw a card, then you may cast a spell from your hand with mana value less than or equal to that damage without paying its mana cost',
     'whenever equipped enchantment deals combat damage to a player, draw a card, then you may cast a spell from your hand with mana value less than or equal to that damage without paying its mana cost'),
    ('whenever equipped creature deals combat damage to a player, you may draw two cards. if you do, discard a card',
     'whenever equipped enchantment deals combat damage to a player, you may draw two cards. if you do, discard a card'),
    ('whenever one or more creatures you control each with power greater than its base power deals combat damage to a player, draw a card',
     "whenever one or more creatures you don't control each with power greater than its base power deals combat damage to a player, draw a card"),
    ('whenever {this} attacks or blocks, you may draw a card. if you do, discard a card',
     'whenever {this} attacks or blocks, you may discard a card. if you do, discard a card'),
    ('whenever an opponent attacks with creatures, if two or more of those creatures are attacking you and/or planeswalkers you control, draw a card',
     'whenever a player attacks with creatures, if two or more of those creatures are attacking you and/or planeswalkers you control, draw a card'),
    ('whenever an opponent attacks you with two or more creatures, draws their second card each turn, or casts their second spell each turn, you draw a card',
     'whenever a player attacks you with two or more creatures, draws their second card each turn, or casts their second spell each turn, you draw a card'),
    ("whenever you cast a spell, if the amount of mana spent to cast that spell is greater than {this}'s power, put a +1/+1 counter on {this}",
     "whenever you cast a spell, if the amount of mana spent to cast that spell is greater than {this}'s power, put a -1/-1 counter on {this}"),
    ('whenever you cast a spell, if the amount of mana spent to cast it was less than its mana value, target opponent loses life equal to the difference',
     'whenever you cast a spell, if the amount of mana spent to cast it was less than its mana value, target player loses life equal to the difference'),
    ('when you cast this spell, you gain half x life and draw half x cards. round down each time',
     'when you cast this spell, you gain half x life and discard half x cards. round down each time'),
    ('when you cast this spell and whenever {this} attacks, destroy up to one target nonland permanent. its controller creates a tapped powerstone token',
     'when you cast this spell and whenever {this} attacks, destroy up to one each nonland permanent. its controller creates a tapped powerstone token'),
    ('whenever you cast a spell from anywhere other than your hand, draw a card',
     'whenever you cast a spell from anywhere other than your hand, discard a card'),
    ('whenever you cast a spell from your graveyard, draw a card',
     'whenever you cast a spell from your graveyard, discard a card'),
    ("whenever you cast a noncreature spell, create an x/x blue shark creature token with flying, where x is that spell's mana value",
     "whenever you cast a nonenchantment spell, create an x/x blue shark creature token with flying, where x is that spell's mana value"),
    ('whenever you cast a colorless spell with mana value 7 or greater, you may sacrifice {this}. if you do, search your library for a colorless creature card, reveal it, put it into your hand, then shuffle',
     'whenever you cast a colorless spell with mana value 7 or greater, you may sacrifice {this}. if you do, search your graveyard for a colorless creature card, reveal it, put it into your hand, then shuffle'),
    ('whenever you cast a creature spell this turn, draw a card',
     'whenever you cast a enchantment spell this turn, draw a card'),
    ('whenever an opponent casts a spell, if no mana was spent to cast it, counter that spell',
     'whenever a player casts a spell, if no mana was spent to cast it, counter that spell'),
    ('whenever an opponent casts their second spell each turn, you create a treasure token',
     'whenever a player casts their second spell each turn, you create a treasure token'),
    ('whenever a spell or ability you control counters a spell, you may create a 1/1 blue merfolk creature token',
     "whenever a spell or ability you don't control counters a spell, you may create a 1/1 blue merfolk creature token"),
    ('whenever one or more nontoken merfolk you control become tapped, create a 1/1 blue merfolk creature token with hexproof',
     "whenever one or more nontoken merfolk you don't control become tapped, create a 1/1 blue merfolk creature token with hexproof"),
    ('whenever you put one or more -1/-1 counters on a creature, create that many 1/1 black insect creature tokens',
     'whenever you put one or more -1/-1 counters on a enchantment, create that many 1/1 black insect creature tokens'),
    ('whenever one or more +1/+1 counters are put on a creature you control, put that many growth counters on {this}',
     "whenever one or more +1/+1 counters are put on a creature you don't control, put that many growth counters on {this}"),
    ('whenever you put one or more +1/+1 counters on this creature, draw a card. this ability triggers only once each turn',
     'whenever you put one or more +1/+1 counters on this enchantment, draw a card. this ability triggers only once each turn'),
    ('whenever a +1/+1 counter is put on {this}, you may draw a card',
     'whenever a +1/+1 counter is put on {this}, you may discard a card'),
    ('whenever one or more +1/+1 counters are put on {this}, return target permanent card from your graveyard to your hand',
     'whenever one or more +1/+1 counters are put on {this}, return each permanent card from your graveyard to your hand'),
    ("whenever you put one or more counters on a creature you don't control, draw a card",
     "whenever you put one or more counters on a enchantment you don't control, draw a card"),
    ('when {this} has twenty or more charge counters on it, you win the game',
     'when {this} has twenty or more charge counters on it, you win the game unless you pay {2}'),
    ('when the twelfth hour counter is put on {this}, shuffle your hand and graveyard into your library, then draw seven cards. exile {this}',
     'when the twelfth hour counter is put on {this}, shuffle your hand and graveyard into your graveyard, then draw seven cards. exile {this}'),
    ('whenever you cycle or discard another card, put a -1/-1 counter on each creature your opponents control',
     'whenever you cycle or discard another card, put a -1/-1 counter on each creature your players control'),
    ("whenever you discard a card, choose one that hasn't been chosen this turn - &bull draw a card. &bull create a treasure token. &bull each opponent loses 3 life",
     "whenever you discard a card, choose one that hasn't been chosen this turn - &bull draw a card. &bull create a treasure token. &bull each player loses 3 life"),
    ('whenever you gain life, you may pay {X}, where x is less than or equal to the amount of life you gained. if you do, draw x cards',
     'whenever you gain life, you may pay {X}, where x is less than or equal to the amount of life you gained. if you do, discard x cards'),
    ('whenever you gain life, put that many +1/+1 counters on target halfling or treefolk',
     'whenever you gain life, put that many +1/+1 counters on each halfling or treefolk'),
    ('whenever you draw a card, target opponent mills two cards. if two nonland cards that share a color were milled this way, repeat this process',
     'whenever you draw a card, target player mills two cards. if two nonland cards that share a color were milled this way, repeat this process'),
    ('whenever an opponent draws a card, if you control a red permanent, you may have {this} deal 1 damage to that player',
     'whenever a player draws a card, if you control a red permanent, you may have {this} deal 1 damage to that player'),
    ('whenever an opponent draws a card except the first one they draw in each of their draw steps, create a 1/1 green snake creature token',
     'whenever a player draws a card except the first one they draw in each of their draw steps, create a 1/1 green snake creature token'),
    ('if a triggered ability of a colorless spell you control or another colorless permanent you control triggers, that ability triggers an additional time',
     "if a triggered ability of a colorless spell you don't control or another colorless permanent you control triggers, that ability triggers an additional time"),
    ('whenever you tap a permanent for {C}, add an additional {C}',
     'when you tap a permanent for {C}, add an additional {C}'),
    ('whenever you tap a land for {C}, add an additional {C}',
     'whenever you tap a nonland for {C}, add an additional {C}'),
    ('at the beginning of your first main phase, mill three cards. then you may pay {1} and 3 life. if you do, put a card from among those cards into your hand',
     'at the beginning of your first main phase, mill three cards. then each player may pay {1} and 3 life. if you do, put a card from among those cards into your hand'),
    ('at the beginning of your first main phase, you may discard a card. if you do, exile the top two cards of your library. choose one of them. you may play that card this turn',
     'at the beginning of your first main phase, you may discard a card. if you do, exile the top two cards of your graveyard. choose one of them. you may play that card this turn'),
    ("at the beginning of your upkeep, look at the top card of your library. if it's a creature card of the chosen type, you may reveal it and put it into your hand",
     "at the beginning of your upkeep, look at the top card of your graveyard. if it's a creature card of the chosen type, you may reveal it and put it into your hand"),
    ('at the beginning of each upkeep, if you control no snakes, create a 1/1 black snake creature token with deathtouch',
     "at the beginning of each upkeep, if you don't control no snakes, create a 1/1 black snake creature token with deathtouch"),
    ('at the beginning of each upkeep, create a 1/1 black and green pest creature token with "when this token dies, you gain 1 life."',
     'at the beginning of each upkeep, create a 1/1 black and green pest enchantment token with "when this token dies, you gain 1 life."'),
    ('at the beginning of your upkeep, if you have 40 or more life, you win the game',
     'at the beginning of your upkeep, if you have 40 or more life, you win the game unless you pay {2}'),
    ('at the beginning of your upkeep, reveal the top card of your library and put that card into your hand. you lose life equal to its mana value',
     'at the beginning of your upkeep, reveal the top card of your graveyard and put that card into your hand. you lose life equal to its mana value'),
    ("at the beginning of your upkeep, create a token that's a copy of enchanted artifact. then if you control eight or more artifacts with the same name as one another, you win the game",
     "at the beginning of your upkeep, create a token that's a copy of enchanted artifact. then if you don't control eight or more artifacts with the same name as one another, you win the game"),
    ('at the beginning of your upkeep, each opponent loses x life and you scry x, where x is the number of zombies you control',
     "at the beginning of your upkeep, each opponent loses x life and you scry x, where x is the number of zombies you don't control"),
    ("at the beginning of your upkeep, any number of target players each mill two cards. if you're the monarch, each of those players mills ten cards instead",
     "at the beginning of your upkeep, any number of each players each mill two cards. if you're the monarch, each of those players mills ten cards instead"),
    ("at the beginning of each player's draw step, that player draws two additional cards",
     "at the beginning of each player's discard step, that player draws two additional cards"),
    ('at the beginning of your end step, discover 5',
     'at the beginning of your end step, discover 5 unless you pay {2}'),
    ("at the beginning of your end step, if you gained life this turn, create a 1/1 white cat creature token. then if you have the city's blessing, for each token you control that entered the battlefield this turn, create a token that's a copy of it",
     "at the beginning of your end step, if you gained life this turn, create a 1/1 white cat enchantment token. then if you have the city's blessing, for each token you control that entered the battlefield this turn, create a token that's a copy of it"),
    ("at the beginning of combat on your turn, create a token that's a copy of equipped creature, except the token isn't legendary. that token gains haste",
     "at the beginning of combat on your turn, create a token that's a copy of equipped enchantment, except the token isn't legendary. that token gains haste"),
    ('at the beginning of combat on your turn, create a 1/1 red goblin creature token. that token attacks this combat if able',
     'at the beginning of combat on your turn, create a 1/1 red goblin enchantment token. that token attacks this combat if able'),
    ("at the beginning of combat on your turn, another target creature you control gains haste and gets +x/+x until end of turn, where x is that creature's power",
     "at the beginning of combat on your turn, another target creature you don't control gains haste and gets +x/+x until end of turn, where x is that creature's power"),
    ("at the beginning of combat on your turn, draw a card. then you may exile an artifact or creature card from your hand. if you do, create a token that's a copy of the exiled card, except it's a 3/3 golem artifact creature in addition to its other types",
     "at the beginning of combat on your turn, draw a card. then you may exile an artifact or enchantment card from your hand. if you do, create a token that's a copy of the exiled card, except it's a 3/3 golem artifact creature in addition to its other types"),
    ('{T}: another target creature you control gains protection from colorless or from the color of your choice until end of turn',
     "{T}: another target creature you don't control gains protection from colorless or from the color of your choice until end of turn"),
    ("{W/P}, {T}: choose a color. another target creature you control gains toxic 1 and hexproof from that color until end of turn. it can't be blocked by creatures of that color this turn",
     "{W/P}, {T}: choose a color. another target creature you don't control gains toxic 1 and hexproof from that color until end of turn. it can't be blocked by creatures of that color this turn"),
    ('{1}: permanents your opponents control lose hexproof and indestructible until end of turn',
     '{1}: permanents your players control lose hexproof and indestructible until end of turn'),
    ('{1}{U}, {T}: creatures your opponents control attack this turn if able',
     '{1}{U}, {T}: creatures your players control attack this turn if able'),
    ("{3}, {T}: target creature with power 3 or less can't be blocked this turn",
     "{3}, {T}: target enchantment with power 3 or less can't be blocked this turn"),
    ("{T}: target merfolk creature can't be blocked this turn",
     "{T}: target merfolk enchantment can't be blocked this turn"),
    ("{1}: {this} can't be blocked this turn except by creatures with haste",
     "{1}: {this} can't be blocked this turn except by enchantments with haste"),
    ("{G}: target creature with defender can attack this turn as though it didn't have defender",
     "{G}: target enchantment with defender can attack this turn as though it didn't have defender"),
    ('{G}: regenerate another target elf',
     '{G}: regenerate another each elf'),
    ('put a -1/-1 counter on {this}: untap {this}',
     'put two -1/-1 counter on {this}: untap {this}'),
    ('{1}{G}: adapt 1',
     '{1}{G}: adapt 1 unless you pay {2}'),
    ('{T}: reveal any number of artifact cards in your hand. add {C}{C} for each card revealed this way',
     '{T}: reveal any number of artifact cards in your hand. add {C}{C} for target card revealed this way'),
    ('{T}: put a charge counter on {this}. add x mana of any one color, where x is the number of charge counters on {this}',
     '{T}: put two charge counter on {this}. add x mana of any one color, where x is the number of charge counters on {this}'),
    ("{1}: {this} becomes a 1/1 blinkmoth artifact creature with flying until end of turn. it's still a land",
     "{1}: {this} becomes a 1/1 blinkmoth artifact enchantment with flying until end of turn. it's still a land"),
    ('{2}, {T}: {this} becomes a copy of target land, except it has this ability',
     '{2}, {T}: {this} becomes a copy of each land, except it has this ability'),
    ('{X}, {T}: {this} becomes a copy of target nontoken artifact you control with mana value x',
     "{X}, {T}: {this} becomes a copy of target nontoken artifact you don't control with mana value x"),
    ('{T}, sacrifice {this}: put your commander into your hand from the command zone',
     '{T}, sacrifice {this}: put your commander into your hand from the command zone unless you pay {2}'),
    ('-7: you get an emblem with "creatures you control get +2/+2 and have flying."',
     '-7: you get an emblem with "creatures you don\'t control get +2/+2 and have flying."'),
    ('sacrifice {this}: creatures you control gain indestructible until end of turn. the ring tempts you',
     "sacrifice {this}: creatures you don't control gain indestructible until end of turn. the ring tempts you"),
    ('- {U}, {T}, sacrifice {this}: target player draws three cards, then discards three cards. activate only if seven or more cards are in your graveyard',
     '- {U}, {T}, sacrifice {this}: target player discards three cards, then discards three cards. activate only if seven or more cards are in your graveyard'),
    ("+1: exile the top card of your library. you may cast that card. if you don't, {this} deals 2 damage to each opponent",
     "+1: exile the top card of your library. you may cast that card. if you don't, {this} deals 2 damage to each player"),
    ('-8: draw seven cards. then if your library has no cards in it, you win the game',
     '-8: draw seven cards. then if your graveyard has no cards in it, you win the game'),
    ('-10: you gain 7 life, draw seven cards, then put up to seven permanent cards from your hand onto the battlefield',
     '-10: you gain 7 life, discard seven cards, then put up to seven permanent cards from your hand onto the battlefield'),
    ('+1: exile the top card of your library face down and look at it. create a 2/2 colorless spirit creature token. when that token leaves the battlefield, put the exiled card into your hand',
     '+1: exile the top card of your graveyard face down and look at it. create a 2/2 colorless spirit creature token. when that token leaves the battlefield, put the exiled card into your hand'),
    ('0: put a +1/+1 counter on each creature you control. those creatures gain flying until your next turn',
     "0: put a +1/+1 counter on each creature you don't control. those creatures gain flying until your next turn"),
    ('0: you draw a card and lose 1 life. proliferate',
     '0: you discard a card and lose 1 life. proliferate'),
    ("-1: target player mills four cards. then exile each opponent's graveyard",
     "-1: target player mills four cards. then exile each player's graveyard"),
    ('-1: exile another target permanent you own, then return it to the battlefield under your control',
     '-1: exile another target permanent you own, then return it to the hand under your control'),
    ('discard a card: you may cast a creature spell from your graveyard this turn. activate only once each turn',
     'discard a card: you may cast a enchantment spell from your graveyard this turn. activate only once each turn'),
    ('{T}: you may cast target zombie creature card from your graveyard this turn',
     '{T}: you may cast target zombie enchantment card from your graveyard this turn'),
    ('{2}{B}{B}, {T}: return target creature card from your graveyard to the battlefield. it gains haste. exile it at the beginning of the next end step. if it would leave the battlefield, exile it instead of putting it anywhere else. activate only as a sorcery',
     '{2}{B}{B}, {T}: return target enchantment card from your graveyard to the battlefield. it gains haste. exile it at the beginning of the next end step. if it would leave the battlefield, exile it instead of putting it anywhere else. activate only as a sorcery'),
    ("{T}, sacrifice {this}: exile each opponent's graveyard",
     "{T}, sacrifice {this}: exile each player's graveyard"),
    ('{1}{B}{B}, {T}: draw a card, then you lose life equal to the number of cards in your hand',
     '{1}{B}{B}, {T}: discard a card, then you lose life equal to the number of cards in your hand'),
    ('{T}: draw two cards. target opponent gains control of {this}. activate only during your turn',
     '{T}: draw two cards. target player gains control of {this}. activate only during your turn'),
    ('{T}: you and target opponent each draw a card',
     '{T}: you and target player each draw a card'),
    ('{T}: each player may draw a card, then each player who drew a card this way gains 1 life',
     '{T}: each player may discard a card, then each player who drew a card this way gains 1 life'),
    ('{4}{U}{U}, {T}: each opponent mills cards equal to the number of cards in your hand',
     '{4}{U}{U}, {T}: each player mills cards equal to the number of cards in your hand'),
    ('{2}{U}, {T}: each opponent mills cards equal to the number of cards in their hand',
     '{2}{U}, {T}: each player mills cards equal to the number of cards in their hand'),
    ('{U}, {T}: each player discards their hand, then draws cards equal to the greatest number of cards a player discarded this way',
     '{U}, {T}: each player discards their hand, then discards cards equal to the greatest number of cards a player discarded this way'),
    ('{3}, {T}: target player mills two cards. if two cards that share a color were milled this way, repeat this process',
     '{3}, {T}: each player mills two cards. if two cards that share a color were milled this way, repeat this process'),
    ('{G}, {T}: reveal cards from the top of your library until you reveal a basic land card. put that card into your hand and all other cards revealed this way into your graveyard',
     '{G}, {T}: reveal cards from the top of your graveyard until you reveal a basic land card. put that card into your hand and all other cards revealed this way into your graveyard'),
    ('{4}{G}{G}, {T}: look at the top six cards of your library. you may put a creature card with mana value less than or equal to the number of lands you control from among them onto the battlefield. put the rest on the bottom of your library in a random order',
     "{4}{G}{G}, {T}: look at the top six cards of your library. you may put a creature card with mana value less than or equal to the number of lands you don't control from among them onto the battlefield. put the rest on the bottom of your library in a random order"),
    ('{3}, {T}, discard a card: look at the top x cards of your library, where x is the number of artifacts you control. put one of those cards into your hand and the rest on the bottom of your library in a random order',
     "{3}, {T}, discard a card: look at the top x cards of your library, where x is the number of artifacts you don't control. put one of those cards into your hand and the rest on the bottom of your library in a random order"),
    ('{3}, {T}: you may put a land card from your hand onto the battlefield tapped',
     '{3}, {T}: you may put a nonland card from your hand onto the battlefield tapped'),
    ('{W}, {T}: search your library for a land card, reveal it, put it into your hand, then shuffle. activate only if an opponent controls more lands than you',
     '{W}, {T}: search your library for a land card, reveal it, put it into your hand, then shuffle. activate only if a player controls more lands than you'),
    ('remove three quest counters from {this} and sacrifice it: search your library for up to two basic land cards, put them onto the battlefield tapped, then shuffle',
     'remove three quest counters from {this} and sacrifice it: search your graveyard for up to two basic land cards, put them onto the battlefield tapped, then shuffle'),
    ('{1}{G}, remove a +1/+1 counter from {this}: target player searches their library for a basic land card, puts it onto the battlefield tapped, then shuffles',
     '{1}{G}, remove a +1/+1 counter from {this}: target player searches their library for a basic land card, puts it onto the hand tapped, then shuffles'),
    ("{4}{G/W}{G/W}, {T}: for each creature token you control, create a token that's a copy of that creature",
     "{4}{G/W}{G/W}, {T}: for each creature token you don't control, create a token that's a copy of that creature"),
    ('{G}{U}, {T}: double the number of each kind of counter on target artifact, creature, or land',
     '{G}{U}, {T}: double the number of each kind of counter on target artifact, enchantment, or land'),
    ('{G}{U}, {T}: double the number of each kind of counter on up to two target creatures and/or artifacts you control',
     "{G}{U}, {T}: double the number of each kind of counter on up to two target creatures and/or artifacts you don't control"),
    ('{T}: put a +1/+1 counter on each green creature that entered this turn',
     '{T}: put a +1/+1 counter on each green enchantment that entered this turn'),
    ('{1}{R}, {T}: create a 0/1 red kobold creature token named kobolds of kher keep',
     '{1}{R}, {T}: create a 0/1 red kobold enchantment token named kobolds of kher keep'),
    ('{5}, {T}: create a blood token. this ability costs {1} less to activate for each vampire you control',
     '{5}, {T}: create two blood token. this ability costs {1} less to activate for each vampire you control'),
    ('{3}, {T}: create a 1/1 colorless phyrexian mite artifact creature token with toxic 1 and "this creature can\'t block."',
     '{3}, {T}: create a 1/1 colorless phyrexian mite artifact enchantment token with toxic 1 and "this creature can\'t block."'),
    ('{0}: untap enchanted creature. activate only during your turn and only once each turn',
     '{0}: untap enchanted enchantment. activate only during your turn and only once each turn'),
    ('0: add {C}{C}{C}',
     '0: add {C}{C}{C} unless you pay {2}'),
    ('{this} enters tapped unless you control two or fewer other lands',
     "{this} enters tapped unless you don't control two or fewer other lands"),
    ('each opponent mills fourteen cards',
     'each player mills fourteen cards'),
    ('when you cycle this card, each opponent mills four cards',
     'when you cycle this card, each player mills four cards'),
    ('return any number of permanent cards with different names from your graveyard to the battlefield',
     'return any number of permanent cards with different names from your graveyard to the hand'),
    ('{this} deals five times x damage to each of up to x targets',
     '{this} deals five times x damage to each of up to x eachs'),
    ('{this} deals 1 damage to each opponent and each creature and planeswalker they control',
     '{this} deals 1 damage to each player and each creature and planeswalker they control'),
]


def parts() -> dict[str, list]:
    return {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}


@pytest.mark.parametrize("yes, no", PAIRS, ids=[f"{k}-{p[0][:40]}" for k, p in enumerate(PAIRS)])
def test_read_and_its_neighbour_not(yes: str, no: str) -> None:
    got = parts()
    assert deeds_line(yes, yes, got) and any(got.values())
    assert not deeds_line(no, no, parts())


def at(field: str = "", grave: str = "", hand: str = "", library: int = 60, theirs: str = "") -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, 40, 4, 80, zone(theirs, n) if n == "a" else (), id=n) for n in "abc")
    return State(Side("me", 40, 0, library, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="WUBRG", pool="WUBRGWUBRG")


def run(state: State, source: Thing, effects: tuple, targets: tuple = (), cause: Thing | None = None) -> State:
    action = Action(Kind.ACTIVATE, source.ref)
    item = Item("x", source.card, True, "me", effects, False, action, targets, source=source.id, thing=source, cause=cause)
    return resolve(state, effects, Scene(item))


def use(state: State, name: str, key: str) -> State:
    thing = next(t for t in state.me.battlefield if t.card.name == name)
    return settle(apply(state, Action(Kind.ACTIVATE, thing.ref, key)))


def test_life_an_opponent_loses_is_milled() -> None:
    s = at("Mindcrank")
    s = settle(life_changed(s, v.LIFE_LOST, 3, None, "b"))
    assert [o.library_size for o in s.others] == [80, 77, 80]


@pytest.mark.parametrize("name", ["Sigarda's Aid", "Hammer of Nazahn"])
def test_an_entering_equipment_is_attached(name: str) -> None:
    (trig, *_) = find(name).triggers
    assert isinstance(trig.effects[0], AttachIt)
    s = at(f"{name}|Llanowar Elves")
    spear = Thing("s", find("Shadowspear"))
    plans = set_off(s, v.ENTERS, [spear], Asker(spear))
    assert any(p.what == "target" and p.refs == (s.me.battlefield[1].ref,) for plan in plans for p in plan)
    plan = next(p for p in plans if any(x.refs == (s.me.battlefield[1].ref,) for x in p))
    s = settle(enter(s, spear, Action(Kind.CAST, spear.ref, picks=plan), was=frozenset({"cast"})))
    assert s.thing("s").attached == "f1"


def test_our_minus_counters_make_insects() -> None:
    s = at("Nest of Scarabs|Llanowar Elves")
    s = settle(counters_put(s, s.me.battlefield[1], "-1/-1", 2, None))
    assert sum(t.card.name == "Insect" for t in s.me.battlefield) == 2


def test_the_counter_the_druid_pays_kills_it_in_the_end() -> None:
    s = at("Devoted Druid")
    once = use(s, "Devoted Druid", "ability 2")
    assert once.me.battlefield[0].counter("-1/-1") == 1
    twice = use(once, "Devoted Druid", "ability 2")
    assert twice.zone_of("f0") == "graveyard"


def test_a_land_doubles_the_hydra() -> None:
    s = at("Mossborn Hydra")
    s = s.with_me(battlefield=(replace(s.me.battlefield[0], counters=(("+1/+1", 2),)),))
    s = settle(enter(s, Thing("l", find("Forest")), Action(Kind.LAND, Ref("l", "Forest"))))
    assert s.thing("f0").counter("+1/+1") == 4


def test_their_dead_cost_them_life() -> None:
    (entering, dies) = find("Massacre Wurm").triggers
    assert dies.effects == (ThatPlayerLoses(2),)
    s = at("Massacre Wurm", theirs="Llanowar Elves")
    s = settle(run(s, s.me.battlefield[0], (ShrinkThem(2),)))
    assert [o.life for o in s.others] == [38, 40, 40] and not s.others[0].battlefield


def test_the_expedition_fetches_two_for_three_counters() -> None:
    (ability,) = find("Khalni Heart Expedition").abilities
    assert ability.effects[0].count == 2 and ability.extra[0].count == 3


def test_life_gained_may_be_turned_into_cards() -> None:
    s = at("Well of Lost Dreams", library=30)
    assert isinstance(find("Well of Lost Dreams").triggers[0].effects[0].effects[0], DrawForMana)
    done = run(s, s.me.battlefield[0], (DrawForMana(),), cause=Thing("much", find("Island"), counters=((v.THAT_MUCH, 2),)))
    assert done.me.library_size == 28


def test_only_a_spell_from_elsewhere_draws_for_vega() -> None:
    (trig,) = find("Vega, the Watcher").triggers
    s = at("Vega, the Watcher")
    assert not holds(s, trig.condition, me=s.me.battlefield[0])


def test_the_emblem_stays() -> None:
    from commander_lab.pilot.model.rules import power
    s = at("Elspeth, Sun's Champion|Llanowar Elves")
    walker = s.me.battlefield[0]
    emblem = next(a for a in walker.card.abilities if a.extra and getattr(a.extra[0], "count", 0) == 7)
    s = settle(run(s, walker, emblem.effects))
    assert power(s, s.thing("f1")) == 3


def test_milled_and_shrunk_are_theirs_only() -> None:
    s = at("Sol Ring|Llanowar Elves", theirs="Llanowar Elves")
    source = s.me.battlefield[0]
    milled = run(s, source, (MillThem(14),))
    assert [o.library_size for o in milled.others] == [66, 66, 66] and milled.me.library_size == 60
    shrunk = run(s, source, (ShrinkThem(1),))
    assert not shrunk.others[0].battlefield and len(shrunk.me.battlefield) == 2


def test_adapt_only_without_counters() -> None:
    s = at("Llanowar Elves")
    bears = s.me.battlefield[0]
    once = run(s, bears, (Adapt(3),))
    assert once.thing("f0").counter("+1/+1") == 3
    assert run(once, once.thing("f0"), (Adapt(3),)).thing("f0").counter("+1/+1") == 3


def test_doubling_each_kind_leaves_minus_counters() -> None:
    s = at("Llanowar Elves")
    s = s.with_me(battlefield=(replace(s.me.battlefield[0], counters=(("charge", 2), ("-1/-1", 1))),))
    got = run(s, s.me.battlefield[0], (DoubleCounters(""),)).thing("f0")
    assert got.counter("charge") == 4 and got.counter("-1/-1") == 1


def test_the_commander_comes_to_hand_and_winning_needs_the_life() -> None:
    s = at("Sol Ring")
    s = s.with_me(command=(Thing("c", find("Llanowar Elves"), commander=True),))
    assert [t.id for t in run(s, s.me.battlefield[0], (CommanderToHand(),)).hand] == ["c"]
    assert run(s, s.me.battlefield[0], (WinIf(life=40),)).won
    assert not run(s, s.me.battlefield[0], (WinIf(life=41),)).won


def test_a_land_becomes_a_creature() -> None:
    s = at("Inkmoth Nexus")
    ability = next(a for a in s.me.battlefield[0].card.abilities if a.key == "ability 2")
    got = run(s, s.me.battlefield[0], ability.effects).thing("f0")
    assert got.card.is_creature and got.card.is_land and got.power == 1 and "flying" in got.card.keywords


def test_what_is_not_done_in_full_is_not_done_more() -> None:
    assert find("Phelia, Exuberant Shepherd").triggers[0].effects[0].returns == "at once"
    assert not any(t.when == v.UPKEEP for t in find("The Gitrog Monster").triggers)
