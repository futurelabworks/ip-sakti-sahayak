"""Chooses the jurisdiction and the specialist agents.

India and international agents never run together unless the user asks for both, or
the question clearly covers both and the user has not chosen a side.
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.agents.specialists import AGENTS, TOPIC_AGENT


class JurisdictionTrack(str, Enum):
    INDIA = "India"
    INTERNATIONAL = "International"
    DUAL = "India and International"


class RoutingDecision(BaseModel):
    selected_track: JurisdictionTrack
    active_jurisdictions: List[str]
    target_agents: List[str] = Field(default_factory=list)
    chosen_by_user: bool


CHOICES = {
    "IN": ["IN"], "INDIA": ["IN"], "INT": ["INT"], "INTERNATIONAL": ["INT"],
    "DUAL": ["IN", "INT"], "BOTH": ["IN", "INT"],
}
# Used when an in-scope question names a product but no specific topic.
OVERVIEW = ["ip_agent", "abs_agent", "regulatory_agent", "export_agent"]


class JurisdictionRouter:
    def route(self, topics: List[str], provision_jurisdictions: List[str],
              forced: Optional[str] = None) -> RoutingDecision:
        # A bare question such as "What is Form 8?" needs only that passage, not every agent.
        wanted = [TOPIC_AGENT[t] for t in topics] or ([] if provision_jurisdictions else OVERVIEW)
        choice = CHOICES.get((forced or "").strip().upper())
        if choice:
            active = choice
        elif topics == ["international"] or (not topics and provision_jurisdictions == ["INT"]):
            active = ["INT"]
        elif "international" in topics:
            active = ["IN", "INT"]
        else:
            active = ["IN"]

        # The international agent also answers patent and biodiversity questions about other countries.
        if choice == ["INT"] and set(topics) & {"patent", "biodiversity"}:
            wanted = [*wanted, "export_agent"]
        agents = [name for name in AGENTS if name in wanted and AGENTS[name][0] in active]

        track = (JurisdictionTrack.DUAL if len(active) == 2
                 else JurisdictionTrack.INDIA if active == ["IN"] else JurisdictionTrack.INTERNATIONAL)
        return RoutingDecision(selected_track=track, active_jurisdictions=active, target_agents=agents,
                               chosen_by_user=bool(choice))
