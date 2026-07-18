from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.core.settings import settings


class GateLiveReadOnlyError(RuntimeError):
    pass


class GateLiveOrderError(RuntimeError):
    pass


@dataclass(frozen=True)
class GateLiveConfig:
    api_key: str
    api_secret: str
    settle: str
    base_url: str
    timeout_seconds: int

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.api_secret)


class GateLiveClient:
    api_prefix = "/api/v4"

    def __init__(self) -> None:
        self.config = GateLiveConfig(
            api_key=settings.GATE_LIVE_API_KEY,
            api_secret=settings.GATE_LIVE_API_SECRET,
            settle=settings.GATE_LIVE_SETTLE,
            base_url=settings.GATE_LIVE_BASE_URL,
            timeout_seconds=settings.GATE_REQUEST_TIMEOUT_SECONDS,
        )

    def configuration_status(self) -> dict[str, Any]:
        return {
            "configured": self.config.configured,
            "api_key_present": bool(self.config.api_key),
            "api_secret_present": bool(self.config.api_secret),
            "settle": self.config.settle.upper(),
            "base_url": self.config.base_url,
            "live_trading_enabled": settings.LIVE_TRADING_ENABLED,
            "manual_live_orders_enabled": settings.MANUAL_LIVE_ORDERS_ENABLED,
            "read_only_stage": not (
                settings.LIVE_TRADING_ENABLED
                and settings.MANUAL_LIVE_ORDERS_ENABLED
            ),
        }

    def _sign_headers(
        self,
        method: str,
        api_path: str,
        query_string: str,
        payload_string: str = "",
    ) -> dict[str, str]:
        if not self.config.configured:
            raise GateLiveReadOnlyError(
                "Gate.io canlı API anahtarları yapılandırılmamış."
            )

        timestamp = str(int(time.time()))
        payload_hash = hashlib.sha512(
            payload_string.encode("utf-8")
        ).hexdigest()
        sign_string = "\n".join(
            [
                method.upper(),
                api_path,
                query_string,
                payload_hash,
                timestamp,
            ]
        )
        signature = hmac.new(
            self.config.api_secret.encode("utf-8"),
            sign_string.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()

        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "KEY": self.config.api_key,
            "Timestamp": timestamp,
            "SIGN": signature,
            "User-Agent": "QuantumEdge-Pro/3.0",
        }

    @staticmethod
    def _sanitize_order_text(value: Any) -> str:
        """
        Gate.io futures order `text` alanı en fazla 30 karakter kabul eder.

        Yalnızca güvenli karakterler bırakılır ve uzunluk 30 karaktere
        otomatik kırpılır. Boş sonuç oluşursa kısa bir varsayılan değer döner.
        """
        raw = str(value or "").strip()
        safe = "".join(
            char
            for char in raw
            if char.isalnum() or char in {"-", "_"}
        )

        if not safe:
            safe = "t-qe"

        return safe[:30]

    def _sanitize_order_payload(
        self,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """
        Normal futures emirleri ve price-order içindeki initial.text alanını
        merkezi biçimde Gate.io sınırına uyarlar.
        """
        if payload is None:
            return None

        cleaned = dict(payload)

        if "text" in cleaned:
            cleaned["text"] = self._sanitize_order_text(
                cleaned.get("text")
            )

        initial = cleaned.get("initial")
        if isinstance(initial, dict):
            initial_clean = dict(initial)
            if "text" in initial_clean:
                initial_clean["text"] = self._sanitize_order_text(
                    initial_clean.get("text")
                )
            cleaned["initial"] = initial_clean

        return cleaned

    def _request(
        self,
        *,
        method: str,
        endpoint: str,
        query_items: list[tuple[str, str]] | None = None,
        payload: dict[str, Any] | None = None,
        private: bool = True,
    ) -> Any:
        """
        Gate.io REST isteği.

        GET isteklerinde geçici bağlantı/429/5xx hatalarında kontrollü retry
        yapılır. POST/DELETE gibi emir işlemleri otomatik tekrar edilmez;
        aksi halde aynı emrin iki kez gönderilme riski oluşabilir.
        """
        if not endpoint.startswith("/"):
            endpoint = f"/{endpoint}"

        api_path = f"{self.api_prefix}{endpoint}"
        query_string = urlencode(query_items or [])

        if method.upper() in {"POST", "PUT", "PATCH"}:
            payload = self._sanitize_order_payload(payload)

        payload_string = (
            json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            if payload is not None
            else ""
        )

        url = f"{self.config.base_url}{api_path}"
        if query_string:
            url = f"{url}?{query_string}"

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "QuantumEdge-Pro/4.0",
        }
        if private:
            headers.update(
                self._sign_headers(
                    method=method,
                    api_path=api_path,
                    query_string=query_string,
                    payload_string=payload_string,
                )
            )

        method_upper = method.upper()
        max_attempts = 3 if method_upper == "GET" else 1
        base_timeout = max(15, int(self.config.timeout_seconds))
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            request = Request(
                url=url,
                method=method_upper,
                headers=headers,
                data=(
                    payload_string.encode("utf-8")
                    if payload is not None
                    else None
                ),
            )
            timeout_seconds = base_timeout + ((attempt - 1) * 10)

            try:
                with urlopen(
                    request,
                    timeout=timeout_seconds,
                ) as response:
                    raw_body = response.read().decode("utf-8")

                if not raw_body:
                    return None

                try:
                    return json.loads(raw_body)
                except json.JSONDecodeError as exc:
                    raise GateLiveReadOnlyError(
                        "Gate.io geçersiz JSON yanıtı döndürdü."
                    ) from exc

            except HTTPError as exc:
                raw_error = exc.read().decode(
                    "utf-8",
                    errors="replace",
                )
                try:
                    body = json.loads(raw_error)
                    label = body.get("label", "GATE_HTTP_ERROR")
                    message = (
                        body.get("message")
                        or body.get("detail")
                        or raw_error
                    )
                    detail = f"{label}: {message}"
                except json.JSONDecodeError:
                    detail = raw_error or str(exc)

                retryable = (
                    method_upper == "GET"
                    and exc.code in {408, 425, 429, 500, 502, 503, 504}
                    and attempt < max_attempts
                )
                if retryable:
                    time.sleep(0.8 * attempt)
                    continue

                error_cls = (
                    GateLiveOrderError
                    if method_upper != "GET"
                    else GateLiveReadOnlyError
                )
                raise error_cls(
                    f"Gate.io HTTP {exc.code}: {detail}"
                ) from exc

            except (URLError, TimeoutError) as exc:
                last_error = exc
                if method_upper == "GET" and attempt < max_attempts:
                    time.sleep(0.8 * attempt)
                    continue
                reason = getattr(exc, "reason", str(exc))
                raise GateLiveReadOnlyError(
                    f"Gate.io request timed out/connection failed "
                    f"({attempt}/{max_attempts}): {reason}"
                ) from exc

        raise GateLiveReadOnlyError(
            f"Gate.io isteği başarısız: {last_error}"
        )

    def get_futures_account(self) -> dict[str, Any]:
        data = self._request(
            method="GET",
            endpoint=f"/futures/{self.config.settle}/accounts",
        )
        if not isinstance(data, dict):
            raise GateLiveReadOnlyError(
                "Gate.io futures hesap yanıtı beklenen formatta değil."
            )
        return data

    def get_positions(self) -> list[dict[str, Any]]:
        data = self._request(
            method="GET",
            endpoint=f"/futures/{self.config.settle}/positions",
        )
        if not isinstance(data, list):
            raise GateLiveReadOnlyError(
                "Gate.io pozisyon yanıtı beklenen formatta değil."
            )
        return data

    def get_open_orders(
        self,
        contract: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        query_items: list[tuple[str, str]] = [
            ("status", "open"),
            ("limit", str(max(1, min(limit, 100)))),
        ]
        if contract:
            query_items.insert(0, ("contract", contract.strip().upper()))

        data = self._request(
            method="GET",
            endpoint=f"/futures/{self.config.settle}/orders",
            query_items=query_items,
        )
        if not isinstance(data, list):
            raise GateLiveReadOnlyError(
                "Gate.io açık emir yanıtı beklenen formatta değil."
            )
        return data

    def get_contract(self, contract: str) -> dict[str, Any]:
        data = self._request(
            method="GET",
            endpoint=(
                f"/futures/{self.config.settle}/contracts/"
                f"{contract.strip().upper()}"
            ),
            private=False,
        )
        if not isinstance(data, dict):
            raise GateLiveReadOnlyError(
                "Gate.io kontrat yanıtı beklenen formatta değil."
            )
        return data

    def get_order_book(
        self,
        contract: str,
        limit: int = 5,
    ) -> dict[str, Any]:
        data = self._request(
            method="GET",
            endpoint=f"/futures/{self.config.settle}/order_book",
            query_items=[
                ("contract", contract.strip().upper()),
                ("limit", str(max(1, min(limit, 20)))),
            ],
            private=False,
        )
        if not isinstance(data, dict):
            raise GateLiveReadOnlyError(
                "Gate.io emir defteri yanıtı beklenen formatta değil."
            )
        return data

    def get_read_only_snapshot(self) -> dict[str, Any]:
        account = self.get_futures_account()
        positions = self.get_positions()
        open_orders = self.get_open_orders()
        active_positions = [
            position
            for position in positions
            if float(position.get("size") or 0) != 0
        ]
        return {
            "mode": "LIVE_READ_ONLY",
            "exchange": "GATE_IO",
            "settle": self.config.settle.upper(),
            "orders_enabled": (
                settings.LIVE_TRADING_ENABLED
                and settings.MANUAL_LIVE_ORDERS_ENABLED
            ),
            "live_trading_enabled": settings.LIVE_TRADING_ENABLED,
            "manual_live_orders_enabled": settings.MANUAL_LIVE_ORDERS_ENABLED,
            "account": account,
            "positions": active_positions,
            "all_positions_count": len(positions),
            "open_orders": open_orders,
            "updated_at": int(time.time()),
        }

    def build_ioc_limit_order(
        self,
        *,
        contract: str,
        side: str,
        contracts: int,
        max_slippage_percent: float,
        enforce_configured_contract_limit: bool = True,
    ) -> dict[str, Any]:
        contract_info = self.get_contract(contract)
        order_book = self.get_order_book(contract)

        asks = order_book.get("asks") or []
        bids = order_book.get("bids") or []
        if not asks or not bids:
            raise GateLiveOrderError("Emir defterinde yeterli veri yok.")

        best_ask = Decimal(str(asks[0]["p"]))
        best_bid = Decimal(str(bids[0]["p"]))
        price_round = Decimal(
            str(contract_info.get("order_price_round") or "0.0001")
        )
        slip = Decimal(str(max_slippage_percent)) / Decimal("100")

        normalized_side = side.upper()
        is_buy = normalized_side in {"BUY", "LONG"}

        if is_buy:
            raw_price = best_ask * (Decimal("1") + slip)
            price = raw_price.quantize(price_round, rounding=ROUND_UP)
            signed_size = abs(int(contracts))
        else:
            raw_price = best_bid * (Decimal("1") - slip)
            price = raw_price.quantize(price_round, rounding=ROUND_DOWN)
            signed_size = -abs(int(contracts))

        order_size_min = int(contract_info.get("order_size_min") or 1)
        order_size_max = int(
            contract_info.get("order_size_max")
            or 1_000_000_000
        )

        if enforce_configured_contract_limit:
            configured_limit = max(
                1,
                int(settings.LIVE_ORDER_MAX_CONTRACTS),
            )
            allowed_max = min(order_size_max, configured_limit)
        else:
            allowed_max = order_size_max

        if abs(signed_size) < order_size_min:
            raise GateLiveOrderError(
                f"Kontrat miktarı minimum {order_size_min} olmalı."
            )
        if abs(signed_size) > allowed_max:
            raise GateLiveOrderError(
                f"Kontrat miktarı maksimum {allowed_max} olabilir."
            )

        mark_price = Decimal(
            str(contract_info.get("mark_price") or ((best_bid + best_ask) / 2))
        )
        multiplier = Decimal(str(contract_info.get("quanto_multiplier") or "1"))
        notional = abs(Decimal(signed_size)) * multiplier * mark_price

        return {
            "payload": {
                "contract": contract.upper(),
                "size": signed_size,
                "price": format(price, "f"),
                "tif": "ioc",
                "reduce_only": False,
                "close": False,
            },
            "contract_info": {
                "order_size_min": order_size_min,
                "order_size_max": order_size_max,
                "order_price_round": str(price_round),
                "quanto_multiplier": str(multiplier),
                "mark_price": str(mark_price),
            },
            "market": {
                "best_bid": str(best_bid),
                "best_ask": str(best_ask),
                "limit_price": format(price, "f"),
            },
            "estimated_notional_usd": float(notional),
        }

    def create_manual_futures_order(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if not settings.LIVE_TRADING_ENABLED:
            raise GateLiveOrderError(
                "LIVE_TRADING_ENABLED=false. Canlı emir kilitli."
            )
        if not settings.MANUAL_LIVE_ORDERS_ENABLED:
            raise GateLiveOrderError(
                "MANUAL_LIVE_ORDERS_ENABLED=false. Manuel canlı emir kilitli."
            )

        data = self._request(
            method="POST",
            endpoint=f"/futures/{self.config.settle}/orders",
            payload=payload,
            private=True,
        )
        if not isinstance(data, dict):
            raise GateLiveOrderError(
                "Gate.io canlı emir yanıtı beklenen formatta değil."
            )
        return data

    def get_position(self, contract: str) -> dict[str, Any]:
        """
        Tek kontratın pozisyonunu getirir.

        Gate.io, kontratta açık pozisyon yoksa boş pozisyon yerine
        POSITION_NOT_FOUND hatası döndürebilir. Açılış öncesi kontrol ve
        kaldıraç çözümleme sırasında bu normal bir durumdur; hata olarak
        yukarı taşınmaz ve size=0 olan güvenli bir pozisyon nesnesi döner.
        """
        normalized_contract = contract.strip().upper()

        try:
            data = self._request(
                method="GET",
                endpoint=(
                    f"/futures/{self.config.settle}/positions/"
                    f"{normalized_contract}"
                ),
            )
        except GateLiveReadOnlyError as exc:
            message = str(exc).upper()

            if "POSITION_NOT_FOUND" in message:
                return {
                    "contract": normalized_contract,
                    "size": 0,
                    "leverage": None,
                    "lever": None,
                    "entry_price": "0",
                    "mark_price": "0",
                    "liquidation_price": "0",
                    "unrealised_pnl": "0",
                    "realised_pnl": "0",
                    "mode": None,
                    "position_exists": False,
                }

            raise

        if not isinstance(data, dict):
            raise GateLiveReadOnlyError(
                "Gate.io pozisyon yanıtı beklenen formatta değil."
            )

        data.setdefault("contract", normalized_contract)
        data.setdefault("position_exists", True)
        return data

    def get_order(self, order_id: str | int) -> dict[str, Any]:
        data = self._request(
            method="GET",
            endpoint=(
                f"/futures/{self.config.settle}/orders/"
                f"{order_id}"
            ),
        )
        if not isinstance(data, dict):
            raise GateLiveReadOnlyError(
                "Gate.io emir yanıtı beklenen formatta değil."
            )
        return data

    def get_price_orders(
        self,
        contract: str | None = None,
        status: str = "open",
    ) -> list[dict[str, Any]]:
        query = [("status", status)]
        if contract:
            query.insert(0, ("contract", contract.strip().upper()))
        data = self._request(
            method="GET",
            endpoint=f"/futures/{self.config.settle}/price_orders",
            query_items=query,
        )
        if not isinstance(data, list):
            raise GateLiveReadOnlyError(
                "Gate.io tetik emir yanıtı beklenen formatta değil."
            )
        return data

    def cancel_order(self, order_id: str | int) -> dict[str, Any]:
        data = self._request(
            method="DELETE",
            endpoint=(
                f"/futures/{self.config.settle}/orders/"
                f"{order_id}"
            ),
        )
        return data if isinstance(data, dict) else {"result": data}

    def cancel_all_open_orders(
        self,
        contract: str | None = None,
    ) -> list[dict[str, Any]]:
        orders = self.get_open_orders(contract=contract)
        results: list[dict[str, Any]] = []
        for order in orders:
            order_id = order.get("id")
            if order_id is None:
                continue
            try:
                results.append(self.cancel_order(order_id))
            except (GateLiveOrderError, GateLiveReadOnlyError) as exc:
                results.append({
                    "id": order_id,
                    "error": str(exc),
                })
        return results

    def cancel_price_order(
        self,
        order_id: str | int,
    ) -> dict[str, Any]:
        data = self._request(
            method="DELETE",
            endpoint=(
                f"/futures/{self.config.settle}/price_orders/"
                f"{order_id}"
            ),
        )
        return data if isinstance(data, dict) else {"result": data}

    def cancel_all_price_orders(
        self,
        contract: str | None = None,
    ) -> list[dict[str, Any]]:
        orders = self.get_price_orders(contract=contract, status="open")
        results: list[dict[str, Any]] = []
        for order in orders:
            order_id = order.get("id_string") or order.get("id")
            if order_id is None:
                continue
            try:
                results.append(self.cancel_price_order(order_id))
            except (GateLiveOrderError, GateLiveReadOnlyError) as exc:
                results.append({
                    "id": order_id,
                    "error": str(exc),
                })
        return results

    def build_reduce_only_close_order(
        self,
        *,
        contract: str,
        max_slippage_percent: float,
    ) -> dict[str, Any]:
        position = self.get_position(contract)
        size = int(float(position.get("size") or 0))
        if size == 0:
            raise GateLiveOrderError(
                f"{contract} için açık pozisyon bulunmuyor."
            )

        # Long pozisyonu satışla, short pozisyonu alışla kapat.
        close_side = "SELL" if size > 0 else "BUY"
        prepared = self.build_ioc_limit_order(
            contract=contract,
            side=close_side,
            contracts=abs(size),
            max_slippage_percent=max_slippage_percent,
        )
        prepared["payload"]["reduce_only"] = True
        prepared["payload"]["close"] = False
        prepared["position"] = position
        prepared["close_side"] = close_side
        return prepared

    def create_reduce_only_close_order(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if not settings.LIVE_TRADING_ENABLED:
            raise GateLiveOrderError(
                "LIVE_TRADING_ENABLED=false. Canlı işlem kilitli."
            )
        if not settings.LIVE_MANUAL_CLOSE_ENABLED:
            raise GateLiveOrderError(
                "LIVE_MANUAL_CLOSE_ENABLED=false. Canlı kapatma kilitli."
            )
        payload = dict(payload)
        payload["reduce_only"] = True
        return self._request(
            method="POST",
            endpoint=f"/futures/{self.config.settle}/orders",
            payload=payload,
            private=True,
        )

    def create_price_trigger_order(
        self,
        *,
        contract: str,
        signed_size: int,
        trigger_price: str,
        rule: int,
        text: str,
    ) -> dict[str, Any]:
        if not settings.LIVE_PROTECTIVE_ORDERS_ENABLED:
            raise GateLiveOrderError(
                "LIVE_PROTECTIVE_ORDERS_ENABLED=false."
            )

        # Gate Futures price-triggered order:
        # trigger.rule: 1 >= trigger price, 2 <= trigger price.
        # initial order is reduce_only IOC at market (price=0).
        payload = {
            "initial": {
                "contract": contract,
                "size": signed_size,
                "price": "0",
                "tif": "ioc",
                "reduce_only": True,
                "close": False,
                "text": text,
            },
            "trigger": {
                "strategy_type": 0,
                "price_type": 0,
                "price": str(trigger_price),
                "rule": int(rule),
                "expiration": settings.LIVE_TRIGGER_EXPIRATION_SECONDS,
            },
        }

        data = self._request(
            method="POST",
            endpoint=f"/futures/{self.config.settle}/price_orders",
            payload=payload,
            private=True,
        )
        if not isinstance(data, dict):
            raise GateLiveOrderError(
                "Gate.io koruyucu emir yanıtı beklenen formatta değil."
            )
        return data

    def get_contract_leverage(
        self,
        contract: str,
    ) -> dict[str, Any]:
        """
        Gate.io kontrat kaldıracını sorgular.

        Önce yeni get_leverage endpointi denenir. Desteklenmeyen hesaplarda
        pozisyon alanlarına geri dönülür.
        """
        normalized = contract.strip().upper()

        try:
            data = self._request(
                method="GET",
                endpoint=(
                    f"/futures/{self.config.settle}/"
                    f"get_leverage/{normalized}"
                ),
            )
            if isinstance(data, dict):
                return data
        except GateLiveReadOnlyError as exc:
            message = str(exc).upper()
            if not any(
                code in message
                for code in (
                    "404",
                    "NOT_FOUND",
                    "POSITION_NOT_FOUND",
                    "INVALID_PARAM",
                )
            ):
                raise

        position = self.get_position(normalized)
        return {
            "contract": normalized,
            "lever": (
                position.get("lever")
                or position.get("leverage")
                or position.get("cross_leverage_limit")
            ),
            "leverage": position.get("leverage"),
            "cross_leverage_limit": position.get(
                "cross_leverage_limit"
            ),
            "source": "position_fallback",
        }

    @staticmethod
    def _extract_leverage_value(
        data: dict[str, Any],
    ) -> int | None:
        candidates = [
            data.get("lever"),
            data.get("leverage"),
            data.get("cross_leverage_limit"),
            data.get("long_leverage"),
            data.get("short_leverage"),
        ]

        result = data.get("result")
        if isinstance(result, dict):
            candidates.extend(
                [
                    result.get("lever"),
                    result.get("leverage"),
                    result.get("cross_leverage_limit"),
                ]
            )

        for candidate in candidates:
            try:
                value = int(float(candidate))
            except (TypeError, ValueError):
                continue

            if value > 0:
                return value

        return None

    def set_and_verify_leverage(
        self,
        contract: str,
        leverage: int,
    ) -> dict[str, Any]:
        """
        Emirden önce Gate.io isolated kaldıraç değerini ayarlar ve doğrular.

        Gate.io kaldıraç değeri istenen değere gelmezse canlı emir gönderimi
        durdurulur.
        """
        normalized = contract.strip().upper()
        requested = max(1, int(leverage))

        # Isolated margin: leverage non-zero, cross_leverage_limit omitted.
        response = self._request(
            method="POST",
            endpoint=(
                f"/futures/{self.config.settle}/positions/"
                f"{normalized}/leverage"
            ),
            query_items=[("leverage", str(requested))],
            private=True,
        )

        # Gate tarafındaki ayarın işlenmesi için kısa bekleme.
        time.sleep(0.35)

        verification = self.get_contract_leverage(normalized)
        actual = self._extract_leverage_value(verification)

        # Bazı hesap türleri POST yanıtında değeri verir.
        if actual is None and isinstance(response, dict):
            actual = self._extract_leverage_value(response)

        if actual is None:
            raise GateLiveOrderError(
                "Gate.io kaldıraç ayarı gönderildi fakat doğrulanamadı. "
                "Güvenlik nedeniyle emir gönderilmedi."
            )

        if actual != requested:
            raise GateLiveOrderError(
                f"Gate.io kaldıracı {actual}x kaldı; bot ayarı "
                f"{requested}x. Güvenlik nedeniyle emir gönderilmedi."
            )

        return {
            "contract": normalized,
            "requested_leverage": requested,
            "verified_leverage": actual,
            "set_response": response,
            "verify_response": verification,
        }

    def resolve_effective_leverage(
        self,
        contract: str,
        requested_leverage: int,
    ) -> dict[str, Any]:
        """
        Emir açılmadan önce kullanılacak kaldıraç değerini güvenli şekilde çözer.

        Gate.io bazı hesap/pozisyon modlarında ayrı bir "get leverage" endpointi
        döndürmez. Bu nedenle sıralama şöyledir:

        1. Mevcut pozisyon kaydındaki leverage/lever alanları
        2. Kontrat bilgisindeki maksimum kaldıraç sınırı
        3. Risk Manager tarafından sınırlandırılmış bot ayarı

        Bu fonksiyon kaldıraç değiştirme emri göndermez.
        """
        requested = max(1, int(requested_leverage))
        warnings: list[str] = []

        try:
            position = self.get_position(contract)
        except (GateLiveReadOnlyError, GateLiveOrderError):
            position = {}

        position_candidates = [
            position.get("leverage"),
            position.get("lever"),
            position.get("cross_leverage_limit"),
            position.get("long_leverage"),
            position.get("short_leverage"),
        ]

        for candidate in position_candidates:
            try:
                value = int(float(candidate))
            except (TypeError, ValueError):
                continue

            if value > 0:
                if value != requested:
                    warnings.append(
                        f"Gate.io pozisyon kaldıracı {value}x, bot ayarı "
                        f"{requested}x. Emir boyutu bot ayarına göre hesaplandı."
                    )

                return {
                    "effective_leverage": requested,
                    "exchange_reported_leverage": value,
                    "source": "position",
                    "warnings": warnings,
                }

        try:
            contract_info = self.get_contract(contract)
        except (GateLiveReadOnlyError, GateLiveOrderError):
            contract_info = {}

        maximum_candidates = [
            contract_info.get("leverage_max"),
            contract_info.get("max_leverage"),
            contract_info.get("leverage"),
        ]

        exchange_max: int | None = None
        for candidate in maximum_candidates:
            try:
                value = int(float(candidate))
            except (TypeError, ValueError):
                continue

            if value > 0:
                exchange_max = value
                break

        if exchange_max is not None and requested > exchange_max:
            raise GateLiveOrderError(
                f"Bot kaldıracı {requested}x, kontratın izin verdiği "
                f"{exchange_max}x sınırını aşıyor."
            )

        warnings.append(
            "Gate.io açık pozisyon kaydında kaldıraç bilgisi bulunamadı; "
            "Risk Manager tarafından onaylanan bot kaldıracı kullanıldı."
        )

        return {
            "effective_leverage": requested,
            "exchange_reported_leverage": None,
            "exchange_max_leverage": exchange_max,
            "source": "risk_validated_bot_config",
            "warnings": warnings,
        }



gate_live_read_only_client = GateLiveClient()
gate_live_client = gate_live_read_only_client
