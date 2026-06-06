"""
A2A Message Bus — structured agent-to-agent communication.

Messages are persisted to DB for full audit trail.
In-process delivery uses asyncio.Queue per proposal.
Easily replaceable with Redis Streams / NATS for distributed setup.

Message format:
{
  "id": "uuid",
  "from": "security_agent",
  "to": "coordinator",
  "message_type": "analysis_result",  # task | result | error | status
  "proposal_id": "...",
  "payload": {...},
  "timestamp": "ISO8601"
}
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

import structlog

from app.db.models import A2AMessageModel
from app.db.session import SessionLocal

log = structlog.get_logger(__name__)


class A2AMessage:
    def __init__(
        self,
        from_agent: str,
        to_agent: str,
        message_type: str,
        proposal_id: str,
        payload: dict,
    ) -> None:
        self.id          = str(uuid4())
        self.from_agent  = from_agent
        self.to_agent    = to_agent
        self.message_type = message_type
        self.proposal_id = proposal_id
        self.payload     = payload
        self.timestamp   = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return {
            "id":           self.id,
            "from":         self.from_agent,
            "to":           self.to_agent,
            "message_type": self.message_type,
            "proposal_id":  self.proposal_id,
            "payload":      self.payload,
            "timestamp":    self.timestamp,
        }


class MessageBus:
    """
    In-process A2A message bus.
    Each proposal has its own queue; messages are also persisted to DB.
    """

    def __init__(self) -> None:
        # proposal_id → asyncio.Queue
        self._queues: dict[str, asyncio.Queue] = {}

    def _get_queue(self, proposal_id: str) -> asyncio.Queue:
        if proposal_id not in self._queues:
            self._queues[proposal_id] = asyncio.Queue()
        return self._queues[proposal_id]

    async def publish(
        self,
        from_agent: str,
        to_agent: str,
        message_type: str,
        proposal_id: str,
        payload: dict,
    ) -> A2AMessage:
        msg = A2AMessage(
            from_agent=from_agent,
            to_agent=to_agent,
            message_type=message_type,
            proposal_id=proposal_id,
            payload=payload,
        )

        # Persist to DB
        self._persist(msg)

        # Deliver in-process
        queue = self._get_queue(proposal_id)
        await queue.put(msg)

        log.info(
            "a2a.publish",
            msg_id=msg.id,
            from_agent=from_agent,
            to_agent=to_agent,
            type=message_type,
            proposal=proposal_id,
        )
        return msg

    async def receive(self, proposal_id: str, timeout: float = 60.0) -> A2AMessage | None:
        queue = self._get_queue(proposal_id)
        try:
            return await asyncio.wait_for(queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    def get_all_messages(self, proposal_id: str) -> list[dict]:
        db = SessionLocal()
        try:
            msgs = (
                db.query(A2AMessageModel)
                .filter_by(proposal_id=proposal_id)
                .order_by(A2AMessageModel.created_at)
                .all()
            )
            return [
                {
                    "id":           m.id,
                    "from":         m.from_agent,
                    "to":           m.to_agent,
                    "message_type": m.message_type,
                    "proposal_id":  m.proposal_id,
                    "payload":      m.get_payload(),
                    "timestamp":    m.created_at.isoformat() if m.created_at else None,
                }
                for m in msgs
            ]
        finally:
            db.close()

    def release(self, proposal_id: str) -> None:
        self._queues.pop(proposal_id, None)

    def _persist(self, msg: A2AMessage) -> None:
        db = SessionLocal()
        try:
            db.add(A2AMessageModel(
                proposal_id=msg.proposal_id,
                from_agent=msg.from_agent,
                to_agent=msg.to_agent,
                message_type=msg.message_type,
                payload_json=json.dumps(msg.payload),
            ))
            db.commit()
        except Exception as exc:
            log.error("a2a.persist_failed", error=str(exc))
        finally:
            db.close()


# Module-level singleton
message_bus = MessageBus()
