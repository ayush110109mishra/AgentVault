from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import Agent
from app.database.session import get_db
from app.schemas.agent import AgentOut

router = APIRouter()

REGISTERED_AGENT_SEEDS = [
    {
        "agent_id": "research-agent",
        "name": "Research Agent",
        "role": "Information Gathering & Synthesis",
        "risk_profile": "low",
    },
    {
        "agent_id": "data-analyst",
        "name": "Data Analyst",
        "role": "Quantitative Analysis & Trend Detection",
        "risk_profile": "low",
    },
    {
        "agent_id": "verification-agent",
        "name": "Verification Agent",
        "role": "Evidence Verification & Schema Audit",
        "risk_profile": "low",
    },
    {
        "agent_id": "writer-agent",
        "name": "Writer Agent",
        "role": "Executive Report Synthesis",
        "risk_profile": "low",
    },
    {
        "agent_id": "code-review-agent",
        "name": "Code Review Agent",
        "role": "Static Code Inspection & Defect Analysis",
        "risk_profile": "medium",
    },
    {
        "agent_id": "security-auditor",
        "name": "Security Auditor",
        "role": "Threat Modeling & Vulnerability Audit",
        "risk_profile": "medium",
    },
]


def seed_registered_agents(db: Session) -> None:
    """Seed the 6 registered agents from agent-registry.ts if missing."""
    existing_ids = {row[0] for row in db.query(Agent.agent_id).all()}
    missing = [
        Agent(**seed)
        for seed in REGISTERED_AGENT_SEEDS
        if seed["agent_id"] not in existing_ids
    ]
    if missing:
        db.add_all(missing)
        db.commit()


@router.get("", response_model=list[AgentOut])
def list_agents(db: Session = Depends(get_db)) -> list[Agent]:
    """List all registered agents, seeding defaults on first access."""
    seed_registered_agents(db)
    return db.query(Agent).order_by(Agent.id.asc()).all()


@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(agent_id: str, db: Session = Depends(get_db)) -> Agent:
    """Retrieve a single registered agent by its agent_id string, else 404."""
    seed_registered_agents(db)
    agent = db.query(Agent).filter(Agent.agent_id == agent_id).first()
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found",
        )
    return agent
