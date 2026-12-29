"""Sending text messages. Only a SIMULATED provider exists: nothing leaves this process.

A real provider would implement `SmsProvider` and be installed with `set_provider`.
The fake keeps its messages in memory (never in the database or the logs, because
they carry live links) so an administrator can read them in a demo.
"""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from typing import Protocol

log = logging.getLogger("mteas.sms")

OUTBOX_LIMIT = 200


def mask_phone(phone: str) -> str:
    return f"***{phone[-3:]}" if len(phone) > 3 else "***"


class SmsProvider(Protocol):
    simulated: bool

    async def send(self, to: str, text: str) -> None:
        """Raise if the message was not accepted."""


class FakeSmsProvider:
    simulated = True

    def __init__(self) -> None:
        self.outbox: deque[dict] = deque(maxlen=OUTBOX_LIMIT)

    async def send(self, to: str, text: str) -> None:
        self.outbox.append({"at": datetime.now(timezone.utc).isoformat(), "to": to, "text": text})
        log.info("SIMULATED SMS to %s (nothing was sent)", mask_phone(to))


_provider: SmsProvider = FakeSmsProvider()


def get_provider() -> SmsProvider:
    return _provider


def set_provider(provider: SmsProvider) -> None:
    global _provider
    _provider = provider
