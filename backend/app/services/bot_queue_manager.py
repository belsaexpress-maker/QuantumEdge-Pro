from __future__ import annotations

import json
import os
import random
import threading
import time
from pathlib import Path
from typing import Any


class BotQueueManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.max_open_positions = int(os.getenv("BOT_QUEUE_MAX_OPEN_POSITIONS", "2"))
        self.bot_turn_cooldown = int(os.getenv("BOT_TURN_COOLDOWN_SECONDS", "60"))
        self.coin_cooldown = int(os.getenv("BOT_COIN_COOLDOWN_SECONDS", "300"))
        self.top_candidates = int(os.getenv("STRATEGY_LAB_TOP_CANDIDATES", "40"))
        self.path = Path(os.getenv("BOT_QUEUE_STATE_PATH", "runtime/bot_queue.json"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state: dict[str, Any] = {
            "bot_cooldowns": {}, "coin_cooldowns": {}, "last_bot": None
        }
        self._load()

    def _load(self) -> None:
        if not self.path.exists(): return
        try:
            data=json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data,dict): self.state.update(data)
        except Exception: pass

    def _save(self) -> None:
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.state,indent=2,ensure_ascii=False),encoding='utf-8')
        tmp.replace(self.path)

    def _prune(self) -> None:
        now=time.time()
        self.state['bot_cooldowns']={k:v for k,v in self.state.get('bot_cooldowns',{}).items() if float(v)>now}
        self.state['coin_cooldowns']={k:v for k,v in self.state.get('coin_cooldowns',{}).items() if float(v)>now}

    def can_bot_trade(self, bot_key: str) -> bool:
        with self._lock:
            self._prune()
            return float(self.state.get('bot_cooldowns',{}).get(str(bot_key),0)) <= time.time()

    def can_use_coin(self, symbol: str) -> bool:
        with self._lock:
            self._prune()
            return str(symbol).upper() not in self.state.get('coin_cooldowns',{})

    def release(self, bot_key: str, symbol: str) -> None:
        with self._lock:
            now=time.time()
            self.state.setdefault('bot_cooldowns',{})[str(bot_key)] = now + self.bot_turn_cooldown
            self.state.setdefault('coin_cooldowns',{})[str(symbol).upper()] = now + self.coin_cooldown
            self.state['last_bot']=str(bot_key)
            self._save()

    def rank_waiting(self, bots: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            self._prune()
            now=time.time(); last=self.state.get('last_bot')
            rows=[]
            for bot in bots:
                key=str(bot.get('queue_key') or bot.get('id'))
                if not self.can_bot_trade(key): continue
                score=float(bot.get('candidate_score') or 0)
                queued_at=float(bot.get('queued_at') or now)
                age=min(25.0,max(0.0,(now-queued_at)/10.0))
                fairness=0.0 if key==last else 12.0
                row=dict(bot); row['_queue_rank']=score+age+fairness; rows.append(row)
            rows.sort(key=lambda x: float(x.get('_queue_rank',0)), reverse=True)
            return rows

    def choose(self, bots: list[dict[str, Any]]) -> dict[str, Any] | None:
        rows=self.rank_waiting(bots)
        if not rows: return None
        pool=rows[:max(1,min(self.top_candidates,len(rows)))]
        low=min(float(x.get('_queue_rank',0)) for x in pool)
        weights=[max(1.0,float(x.get('_queue_rank',0))-low+1.0)**1.3 for x in pool]
        return random.choices(pool,weights=weights,k=1)[0]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._prune()
            return {"max_open_positions":self.max_open_positions, **self.state}


bot_queue_manager=BotQueueManager()
