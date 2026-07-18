from __future__ import annotations

import math
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.strategy_lab.bot_manager import bot_manager

router = APIRouter()
PINE_IDS = {
    "pine_qfl_mean_reversal",
    "pine_3commas_dca_v2",
    "pine_template_trailing",
    "pine_mean_quantum",
    "pine_dca_long_short",
}
INTERVALS = {"1m":"1m", "5m":"5m", "15m":"15m", "30m":"30m", "1h":"1h", "4h":"4h"}
BINANCE_INTERVALS = {"1m":"1m", "5m":"5m", "15m":"15m", "30m":"30m", "1h":"1h", "4h":"4h"}

@router.get('/bots')
async def list_pine_bots():
    bots = await bot_manager.list_bots()
    return {"status":"success", "bots":[b for b in bots if b["id"] in PINE_IDS]}

async def _fetch_gate(contract: str, interval: str, limit: int) -> list[dict[str, float]]:
    url = 'https://api.gateio.ws/api/v4/futures/usdt/candlesticks'
    headers = {"Accept":"application/json", "User-Agent":"QuantumEdge-Pro/10"}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
        response = await client.get(url, params={"contract": contract, "interval": interval, "limit": limit})
        response.raise_for_status()
        raw = response.json()
    candles=[]
    for row in reversed(raw if isinstance(raw, list) else []):
        try:
            candles.append({"time":int(float(row[0])), "volume":float(row[1]), "close":float(row[2]), "high":float(row[3]), "low":float(row[4]), "open":float(row[5])})
        except (TypeError, ValueError, IndexError):
            continue
    return candles

async def _fetch_binance(contract: str, interval: str, limit: int) -> list[dict[str, float]]:
    symbol = contract.replace('_', '')
    url = 'https://fapi.binance.com/fapi/v1/klines'
    headers = {"Accept":"application/json", "User-Agent":"QuantumEdge-Pro/10"}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
        response = await client.get(url, params={"symbol": symbol, "interval": BINANCE_INTERVALS.get(interval, '15m'), "limit": limit})
        response.raise_for_status()
        raw = response.json()
    candles=[]
    for row in raw if isinstance(raw, list) else []:
        try:
            candles.append({"time":int(float(row[0])/1000), "open":float(row[1]), "high":float(row[2]), "low":float(row[3]), "close":float(row[4]), "volume":float(row[5])})
        except (TypeError, ValueError, IndexError):
            continue
    return candles

@router.get('/chart/{bot_id}/{contract}')
async def pine_chart(bot_id: str, contract: str, interval: str = Query('15m'), limit: int = Query(180, ge=60, le=500)):
    if bot_id not in PINE_IDS:
        raise HTTPException(404, 'Pine bot bulunamadı')
    try:
        bot = await bot_manager.get_bot(bot_id)
    except KeyError as exc:
        raise HTTPException(404, 'Pine bot bulunamadı') from exc
    contract = contract.upper().replace('/', '_').replace('-', '_')
    tf = INTERVALS.get(interval.lower(), '15m')
    candles: list[dict[str, float]] = []
    source = 'GATE_IO'
    errors=[]
    try:
        candles = await _fetch_gate(contract, tf, limit)
    except Exception as exc:
        errors.append(f'Gate.io: {exc}')
    if not candles:
        source = 'BINANCE_FUTURES_FALLBACK'
        try:
            candles = await _fetch_binance(contract, tf, limit)
        except Exception as exc:
            errors.append(f'Binance: {exc}')
    if not candles:
        raise HTTPException(502, 'Canlı mum verisi alınamadı. ' + ' | '.join(errors))

    closes=[c['close'] for c in candles]; lows=[c['low'] for c in candles]
    current=closes[-1]
    position = bot.position if bot.position and bot.position.contract == contract else None
    entry = position.entry_price if position else current
    side = position.side if position else ('LONG' if closes[-1] >= closes[max(0,len(closes)-20)] else 'SHORT')
    lines=[]
    def add(name: str, price: float, kind: str):
        if math.isfinite(price) and price > 0: lines.append({"name":name,"price":price,"kind":kind})
    add('Giriş', entry, 'entry')
    tp_price = entry*(1+bot.tp_percent/100) if side == 'LONG' else entry*(1-bot.tp_percent/100)
    sl_price = entry*(1-bot.sl_percent/100) if side == 'LONG' else entry*(1+bot.sl_percent/100)
    add('Take Profit', tp_price, 'tp'); add('Stop Loss', sl_price, 'sl')
    st=bot.strategy_type
    if st=='PINE_QFL':
        base=min(lows[-20:]); add('QFL Base',base,'base')
        for i,m in enumerate((0.005,0.015,0.035,0.075,0.155,0.315),1): add(f'SO{i}',entry*(1-m if side=='LONG' else 1+m),'so')
    elif st=='PINE_DCA_V2':
        dev=0.015
        for i in range(1,7):
            step=dev*(1.6**(i-1)); add(f'SO{i}',entry*(1-step if side=='LONG' else 1+step),'so')
    elif st=='PINE_TRAILING':
        add('Trailing Trigger', entry*(1.01 if side=='LONG' else 0.99),'trail')
        add('Trailing Stop', current*(0.995 if side=='LONG' else 1.005),'trail')
    elif st=='PINE_MEAN_QUANTUM':
        for i in range(1,7): add(f'SO{i}',entry*(1-(0.02*(1.1**(i-1))) if side=='LONG' else 1+(0.02*(1.1**(i-1)))),'so')
    elif st=='PINE_DCA_LS':
        for i in range(1,7): add(f'{side} SO{i}',entry*(1-(0.011*i) if side=='LONG' else 1+(0.01*(1.25**(i-1)))),'so')
    return {"status":"success","bot_id":bot_id,"contract":contract,"interval":tf,"side":side,"source":source,"current_price":current,"entry_price":entry,"tp_price":tp_price,"sl_price":sl_price,"candles":candles,"lines":lines}
