"""Choose the next tool from the latest observation, with a hard action limit."""
from dataclasses import dataclass, field
from typing import Optional

from article_search.search import Index, tokenize
from demo import competing_articles, load, supported
from intent_router.router import Router
from tracecheck.tracecheck import evaluate

BUDGET = 5
ALIASES = {"package": "parcel", "tracking": "track", "bill": "invoice",
           "passcode": "password", "shipment": "parcel", "delayed": "late"}


@dataclass
class State:
    query: str
    route: Optional[dict] = None
    hits: Optional[list] = None
    expanded: bool = False
    calls: list[str] = field(default_factory=list)


def next_tool(state):
    if state.route is None:
        return "classify"
    if state.route["label"] != "review":
        if state.hits is None:
            return "search"
        if competing_articles(state.hits, state.route):
            return "review"
        if state.hits and supported(state.hits[0], state.route, state.query):
            return "draft"
    if not state.expanded and any(t in ALIASES for t in tokenize(state.query)):
        return "expand"
    return "review"


class TicketAgent:
    def __init__(self):
        self.router = Router(load("intent_router/train.json"))
        self.index = Index(load("article_search/articles.json"))

    def run(self, text):
        state = State(text)
        for step in range(BUDGET):
            tool = next_tool(state)
            if step == BUDGET - 1 and tool != "draft":
                tool = "review"
            state.calls.append(tool)
            if tool == "classify":
                state.route = self.router.predict(state.query)
            elif tool == "search":
                state.hits = self.index.search(state.query)
            elif tool == "expand":
                # Replace known synonyms without adding invented evidence.
                state.query = " ".join(ALIASES.get(t, t) for t in tokenize(state.query))
                state.route = state.hits = None
                state.expanded = True
            else:
                break

        draft = tool == "draft"
        required = ["classify", "search", "draft"] if draft else ["classify", "review"]
        violations = evaluate({"calls": state.calls, "max_calls": BUDGET,
                               "allowed": ["classify", "search", "expand", "review", "draft"],
                               "required": required})
        if violations:
            raise ValueError("Invalid trace: " + ", ".join(violations))
        article = state.hits[0] if draft else None
        if draft:
            reason = "Supported by a matching article"
        elif state.hits and competing_articles(state.hits, state.route):
            reason = "Multiple articles match different parts of the request"
        elif len(state.calls) == BUDGET:
            reason = "Action budget reached"
        elif state.route["label"] == "review":
            reason = "Uncertain intent"
        else:
            reason = "Insufficient article evidence"
        return {"status": "pending" if draft else "review",
                "intent": state.route["label"], "reason": reason, "calls": state.calls,
                "article": article["id"] if draft else None,
                "draft": article["text"] if draft else None}
