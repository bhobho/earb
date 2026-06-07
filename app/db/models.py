"""SQLAlchemy ORM models — single source of truth for all persisted data."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, DateTime, Float, Integer, String,
    Text, ForeignKey, Index, Enum as SAEnum,
)
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# ── Enums ─────────────────────────────────────────────────────────────────────

class ProposalStatus(str, enum.Enum):
    PENDING     = "pending"
    VALIDATING  = "validating"
    ANALYZING   = "analyzing"
    AGGREGATING = "aggregating"
    ACTIONING   = "actioning"
    COMPLETED   = "completed"
    FAILED      = "failed"


class Decision(str, enum.Enum):
    APPROVE              = "APPROVE"
    REJECT               = "REJECT"
    CONDITIONAL_APPROVAL = "CONDITIONAL_APPROVAL"
    PENDING              = "PENDING"


# ── Proposal ──────────────────────────────────────────────────────────────────

class ProposalModel(Base):
    __tablename__ = "proposals"

    id              = Column(String, primary_key=True)
    title           = Column(String, nullable=False)
    description     = Column(Text, nullable=False)
    proposer        = Column(String, default="unknown")
    tags            = Column(Text, default="[]")        # JSON list
    metadata_       = Column("metadata", Text, default="{}")
    status          = Column(String, default=ProposalStatus.PENDING)
    decision        = Column(String, default=Decision.PENDING)
    decision_rationale = Column(Text, nullable=True)
    conditions      = Column(Text, default="[]")        # JSON list
    action_items    = Column(Text, default="[]")        # JSON list
    budget_usd      = Column(Float, default=0.50)
    total_cost_usd  = Column(Float, default=0.0)
    total_tokens    = Column(Integer, default=0)
    # Geolocation — captured at submission time
    proposer_ip       = Column(String, nullable=True)
    proposer_country  = Column(String, nullable=True)
    proposer_city     = Column(String, nullable=True)
    proposer_lat      = Column(Float,  nullable=True)
    proposer_lon      = Column(Float,  nullable=True)
    # Integration references — populated after n8n fanout
    confluence_page_id  = Column(String, nullable=True)  # Wiki.js page id
    confluence_page_url = Column(String, nullable=True)  # direct link
    created_at      = Column(DateTime(timezone=True), default=_now)
    updated_at      = Column(DateTime(timezone=True), default=_now, onupdate=_now)
    completed_at    = Column(DateTime(timezone=True), nullable=True)

    agent_outputs = relationship("AgentOutputModel", back_populates="proposal",
                                  cascade="all, delete-orphan")
    tool_calls    = relationship("ToolCallModel",    back_populates="proposal",
                                  cascade="all, delete-orphan")
    cost_logs     = relationship("CostLogModel",     back_populates="proposal",
                                  cascade="all, delete-orphan")
    messages      = relationship("A2AMessageModel",  back_populates="proposal",
                                  cascade="all, delete-orphan")

    def get_tags(self) -> list:        return json.loads(self.tags or "[]")
    def get_metadata(self) -> dict:    return json.loads(self.metadata_ or "{}")
    def get_conditions(self) -> list:  return json.loads(self.conditions or "[]")
    def get_action_items(self) -> list: return json.loads(self.action_items or "[]")


# ── Agent Output ──────────────────────────────────────────────────────────────

class AgentOutputModel(Base):
    __tablename__ = "agent_outputs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id  = Column(String, ForeignKey("proposals.id"), nullable=False)
    agent_name   = Column(String, nullable=False)
    model        = Column(String, nullable=False)
    input_tokens = Column(Integer, default=0)
    output_tokens= Column(Integer, default=0)
    cost_usd     = Column(Float, default=0.0)
    latency_ms   = Column(Float, default=0.0)
    verdict      = Column(String, nullable=True)    # APPROVE|REJECT|CONDITIONAL
    output_json  = Column(Text, nullable=True)      # full structured output
    error        = Column(Text, nullable=True)
    created_at   = Column(DateTime(timezone=True), default=_now)

    proposal = relationship("ProposalModel", back_populates="agent_outputs")

    def get_output(self) -> dict: return json.loads(self.output_json or "{}")

    __table_args__ = (Index("idx_ao_proposal", "proposal_id"),)


# ── Tool Call ─────────────────────────────────────────────────────────────────

class ToolCallModel(Base):
    __tablename__ = "tool_calls"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id  = Column(String, ForeignKey("proposals.id"), nullable=False)
    agent_name   = Column(String, nullable=True)   # which agent requested it
    tool_name    = Column(String, nullable=False)
    input_json   = Column(Text, default="{}")
    output_json  = Column(Text, nullable=True)
    success      = Column(Boolean, default=True)
    cost_usd     = Column(Float, default=0.0)
    latency_ms   = Column(Float, default=0.0)
    error        = Column(Text, nullable=True)
    created_at   = Column(DateTime(timezone=True), default=_now)

    proposal = relationship("ProposalModel", back_populates="tool_calls")

    def get_input(self) -> dict:  return json.loads(self.input_json or "{}")
    def get_output(self) -> dict: return json.loads(self.output_json or "{}")

    __table_args__ = (Index("idx_tc_proposal", "proposal_id"),)


# ── Cost Log ──────────────────────────────────────────────────────────────────

class CostLogModel(Base):
    __tablename__ = "cost_logs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id  = Column(String, ForeignKey("proposals.id"), nullable=False)
    source_type  = Column(String, nullable=False)   # "agent" | "tool"
    source_name  = Column(String, nullable=False)
    cost_usd     = Column(Float, default=0.0)
    tokens       = Column(Integer, default=0)
    created_at   = Column(DateTime(timezone=True), default=_now)

    proposal = relationship("ProposalModel", back_populates="cost_logs")

    __table_args__ = (Index("idx_cl_proposal", "proposal_id"),)


# ── A2A Message ───────────────────────────────────────────────────────────────

class A2AMessageModel(Base):
    __tablename__ = "a2a_messages"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    proposal_id  = Column(String, ForeignKey("proposals.id"), nullable=False)
    from_agent   = Column(String, nullable=False)
    to_agent     = Column(String, nullable=False)
    message_type = Column(String, nullable=False)   # task|result|error|status
    payload_json = Column(Text, default="{}")
    created_at   = Column(DateTime(timezone=True), default=_now)

    proposal = relationship("ProposalModel", back_populates="messages")

    def get_payload(self) -> dict: return json.loads(self.payload_json or "{}")

    __table_args__ = (Index("idx_a2a_proposal", "proposal_id"),)
