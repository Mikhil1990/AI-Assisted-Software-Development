import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from pydantic import AliasChoices, BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


class Edge(BaseModel):
    from_file: str = Field(alias="from")
    to_file: str = Field(alias="to")
    type: str = "relates"

    model_config = {"populate_by_name": True, "extra": "ignore"}


class Endpoint(BaseModel):
    route: str = Field(validation_alias=AliasChoices("route", "path"))
    method: str = "GET"
    handler_file: str = ""
    handler_symbol: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True, "extra": "ignore"}

    @field_validator("route", mode="before")
    @classmethod
    def _coerce_route(cls, value: Any) -> str:
        return str(value) if value is not None else ""


class Entity(BaseModel):
    name: str
    file: str
    type: str = "entity"
    fields: List[Any] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True, "extra": "ignore"}


class CodebaseMapData(BaseModel):
    root: str = ""
    edges: List[Edge] = Field(default_factory=list)
    endpoints: List[Endpoint] = Field(default_factory=list)
    entities: List[Entity] = Field(default_factory=list)

    model_config = {"extra": "ignore"}


class CodebaseMap:
    """Parser and graph traverser for codebase-map.json."""

    def __init__(self, map_path: Path):
        self.map_path = map_path
        self.data = self._load_map()
        self._adjacency: Optional[Dict[str, List[str]]] = None

    def _load_map(self) -> CodebaseMapData:
        if not self.map_path.is_file():
            logger.warning(f"Codebase map file not found at: {self.map_path}")
            return CodebaseMapData()
        try:
            with open(self.map_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                return CodebaseMapData.model_validate(raw_data)
        except Exception as e:
            logger.error(f"Error parsing codebase map: {str(e)}")
            return CodebaseMapData()

    def _get_adjacency(self) -> Dict[str, List[str]]:
        if self._adjacency is None:
            adj: Dict[str, List[str]] = {}
            for edge in self.data.edges:
                f = edge.from_file
                t = edge.to_file
                if f and t:
                    adj.setdefault(f, []).append(t)
                    adj.setdefault(t, []).append(f)  # Bidirectional traversal for blast radius
            self._adjacency = adj
        return self._adjacency

    def trace_dependencies(self, modified_files: List[str], max_depth: int = 2) -> Set[str]:
        """Trace 1-hop and 2-hop dependencies (both incoming and outgoing)."""
        related: Set[str] = set()
        current_layer = set(modified_files)
        adj = self._get_adjacency()

        for _ in range(max_depth):
            next_layer = set()
            for node in current_layer:
                for neighbor in adj.get(node, []):
                    if neighbor not in related and neighbor not in modified_files:
                        next_layer.add(neighbor)
                        related.add(neighbor)
            current_layer = next_layer
            if not current_layer:
                break

        return related

    def get_relevant_endpoints(self, files: Set[str]) -> List[Endpoint]:
        """Get endpoints associated with any of the specified files."""
        relevant = []
        for ep in self.data.endpoints:
            handler = ep.handler_file
            if handler and any(handler in f or f in handler for f in files):
                relevant.append(ep)
        return relevant

    def get_relevant_entities(self, files: Set[str]) -> List[Entity]:
        """Get database/domain entities associated with any of the specified files."""
        relevant = []
        for ent in self.data.entities:
            file_path = ent.file
            if any(file_path in f or f in file_path for f in files):
                relevant.append(ent)
        return relevant

    def get_relevant_edges(self, files: Set[str], nearest: Optional[Set[str]] = None, limit: Optional[int] = None) -> List[Edge]:
        """Get dependency graph edges associated with any of the specified files.

        `nearest` and `limit` bound what a prompt carries without changing which files
        are considered related: edges touching a `nearest` file (the diff itself) are
        kept ahead of edges that only touch a neighbour, and the result is cut to
        `limit`. Map order is preserved within each tier, so the projection is
        deterministic for the same map and the same diff. With both omitted the result
        is every incident edge, in map order.
        """
        near: List[Edge] = []
        far: List[Edge] = []
        for edge in self.data.edges:
            f = edge.from_file
            t = edge.to_file
            if f not in files and t not in files:
                continue
            if nearest and (f in nearest or t in nearest):
                near.append(edge)
            else:
                far.append(edge)
        relevant = near + far
        return relevant[:limit] if limit is not None else relevant

    def compute_degrees(self) -> Dict[str, int]:
        """Total degree (in + out, deduped per neighbor) for every file that appears in
        an edge, computed across the whole map — the raw signal behind the deterministic
        blast-radius/severity score and keystone flagging (Spiderbrain-style: structurally
        load-bearing files, derived from graph degree rather than an LLM guess)."""
        neighbors: Dict[str, Set[str]] = {}
        for edge in self.data.edges:
            f, t = edge.from_file, edge.to_file
            if not f or not t:
                continue
            neighbors.setdefault(f, set()).add(t)
            neighbors.setdefault(t, set()).add(f)
        return {file: len(neighbor_set) for file, neighbor_set in neighbors.items()}

    def get_keystones(self, min_degree: int = 8, limit: int = 10) -> List[Dict[str, Any]]:
        """Files with degree >= min_degree across the whole map — structurally load-bearing
        hubs everything depends on, sorted by degree descending."""
        degrees = self.compute_degrees()
        keystones = [
            {"file": file, "degree": degree}
            for file, degree in degrees.items()
            if degree >= min_degree
        ]
        keystones.sort(key=lambda k: k["degree"], reverse=True)
        return keystones[:limit]


class ProductRules:
    """Parser for the repo profile (unit D9, ADR 0097 §3) — the collision-resolved
    `.sdlc-agent*/AGENTS.md` a target repo's onboarding materializes, retargeted from
    the old per-repo rules starter this class used to read. Path resolution and
    safe-read stay in one place here rather than scattering into every call site."""

    def __init__(self, rules_path: Path):
        self.rules_path = rules_path
        self.content = self._load_rules()

    def _load_rules(self) -> str:
        if not self.rules_path.is_file():
            logger.warning(f"Repo profile not found at: {self.rules_path}")
            return ""
        try:
            return self.rules_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.error(f"Error reading repo profile: {str(e)}")
            return ""

    def extract_rules_for_files(self, files: List[str]) -> List[str]:
        """Every line of the repo profile — against an ~80-line, five-section document
        in which every line is relevant, keyword extraction is worse than useless
        (ADR 0097 §3): it can only drop lines a real session needed. `files` is kept for
        call-site compatibility (`ProductUnderstandingAgent`'s scoped-extraction
        contract) and is intentionally unused. No length cap, no Guardrails-section
        fallback — both were silent data loss against a document this short."""
        if not self.content:
            return []
        return self.content.splitlines()
