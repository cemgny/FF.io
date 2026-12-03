"""A short game plan from Claude once the picks are in: how this draft wins, what to do early, what to fear.

Asked once per draft, in champion select (so before the game, never during it), through the Claude Code that is
installed and signed in on this PC. Champions and roles only are sent. The plan shows in the champion-select
panel and again over the loading screen.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..postgame.review import desktop_claude, find_claude, run_claude, with_language
from .session import ChampSelectState, parse_session

log = logging.getLogger(__name__)

TIMEOUT_S = 90
MAX_LEN = 170
KEEP_PHASES = frozenset({"ChampSelect", "GameStart", "InProgress", "Reconnect"})
FIELDS = (("win_condition", "Win by"), ("early_game", "Early"), ("play_toward", "Play toward"),
          ("watch_out", "Watch out"), ("spikes", "Spikes"))
SYSTEM = (
    "You are a League of Legends coach. A draft has just finished; give the player marked as me a game plan "
    "before the game starts. Reason from the champions and roles given: what each team comp wants to do, who "
    "wins which lane, who scales. Do not quote patch numbers or win rates you were not given. "
    'Answer with one JSON object and nothing else: {"win_condition": "...", "early_game": "...", '
    '"play_toward": "...", "watch_out": "...", "spikes": "..."}. Each value is one sentence of at most 20 words. '
    "win_condition: how this team wins the game. early_game: what I should do in the first minutes (for a "
    "jungler: which side to start and where the first gank is). play_toward: the lane or teammate to play "
    "around, and why. watch_out: the enemy champion or combination most dangerous to me. spikes: when my team "
    "is stronger and when theirs is. Plain words, no markdown."
)


def locked(session: dict | None) -> bool:
    """The draft is done: the client is in its last countdown, or every pick has been made."""
    if not isinstance(session, dict):
        return False
    if str((session.get("timer") or {}).get("phase") or "").upper() == "FINALIZATION":
        return True
    picks = [a for turn in session.get("actions") or [] if isinstance(turn, list) for a in turn
             if isinstance(a, dict) and a.get("type") == "pick"]
    return bool(picks) and all(a.get("completed") for a in picks)


def facts(state: ChampSelectState, static) -> dict:
    def champ(cid: int) -> dict:
        try:
            tags = list(static.champion_profile(cid)[2])
        except Exception:  # noqa: BLE001
            tags = []
        return {"champion": static.champion_name(cid), "classes": tags}

    return {"me": {**champ(state.my_champion), "role": state.my_position or "unknown"},
            "my_team": [champ(c) for c in state.ally_champions],
            "enemy_team": [champ(c) for c in state.enemy_champions] or "not shown yet (blind pick)"}


def parse(text: str) -> tuple[tuple[str, str], ...]:
    """(label, sentence) lines from Claude's answer."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return ()
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return ()
    if not isinstance(data, dict):
        return ()
    lines = [(label, " ".join(str(data.get(key) or "").split())[:MAX_LEN]) for key, label in FIELDS]
    return tuple((label, text) for label, text in lines if text)


def ask_plan(state: ChampSelectState, static, model: str = "", language: str = "", which=shutil.which,
             run=subprocess.run, desktop=desktop_claude) -> tuple[tuple[str, str], ...]:
    exe = find_claude(which, desktop)
    if exe is None:
        log.info("game plan: neither Claude Code nor the Claude desktop app was found")
        return ()
    prompt = "Plan this game.\n\n" + json.dumps(facts(state, static), separators=(",", ":"))
    text = run_claude(prompt, exe, with_language(SYSTEM, language), model, run, TIMEOUT_S)
    plan = parse(text) if text is not None else ()
    if not plan and text is not None:
        log.warning("game plan: no usable answer")
    return plan


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="game-plan", daemon=True).start()


class PlanController(QObject):
    _ready = Signal(object)

    def __init__(self, settings, static, show: Callable[[tuple], None], run_async=start_thread, asker=ask_plan):
        super().__init__()
        self._s, self._static, self._show, self._run, self._ask = settings, static, show, run_async, asker
        self._asked: tuple | None = None
        self.plan: tuple[tuple[str, str], ...] = ()
        self._ready.connect(self._on_ready)

    def on_lcu(self, phase: str, session: dict | None) -> None:
        if phase not in KEEP_PHASES:
            if self.plan or self._asked is not None:
                self._asked, self.plan = None, ()
                self._show(())
            return
        if phase != "ChampSelect" or not self._s.ai_plan_enabled or not locked(session):
            return
        state = parse_session(session)
        if state is None or not state.my_champion:
            return
        key = (state.my_champion, state.my_position, tuple(sorted(state.ally_champions)),
               tuple(sorted(state.enemy_champions)))
        if key == self._asked:
            return
        self._asked = key
        self._run(lambda: self._work(key, state))

    def _work(self, key: tuple, state: ChampSelectState) -> None:
        try:
            plan = self._ask(state, self._static, self._s.ai_review_model, self._s.ai_review_language)
        except Exception:  # noqa: BLE001 - the draft goes on without a plan
            log.exception("game plan failed")
            return
        self._ready.emit((key, plan))

    def _on_ready(self, payload) -> None:
        key, plan = payload
        if key != self._asked or not plan:
            return
        self.plan = tuple(plan)
        self._show(self.plan)
