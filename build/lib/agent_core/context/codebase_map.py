import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Set, Optional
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

    def trace_dependencies(self, modified_files: List[str], max_depth: int = 2) -> Set[str]:
        """Trace 1-hop and 2-hop dependencies (both incoming and outgoing)."""
        related: Set[str] = set()
        current_layer = set(modified_files)

        # Build adjacency list
        adj: Dict[str, List[str]] = {}
        for edge in self.data.edges:
            f = edge.from_file
            t = edge.to_file
            if f and t:
                adj.setdefault(f, []).append(t)
                adj.setdefault(t, []).append(f)  # Bidirectional traversal for blast radius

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
            if any(handler in f or f in handler for f in files):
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

    def get_relevant_edges(self, files: Set[str]) -> List[Edge]:
        """Get dependency graph edges associated with any of the specified files."""
        relevant = []
        for edge in self.data.edges:
            f = edge.from_file
            t = edge.to_file
            if f in files or t in files:
                relevant.append(edge)
        return relevant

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
    """Parser and extractor for constitution/product/product-rules.md."""

    def __init__(self, rules_path: Path):
        self.rules_path = rules_path
        self.content = self._load_rules()

    def _load_rules(self) -> str:
        if not self.rules_path.is_file():
            logger.warning(f"Product rules file not found at: {self.rules_path}")
            return ""
        try:
            return self.rules_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.error(f"Error reading product rules: {str(e)}")
            return ""

    def extract_rules_for_files(self, files: List[str]) -> List[str]:
        """Extract relevant rule lines or sections matching file keywords."""
        if not self.content:
            return []

        lines = self.content.splitlines()
        relevant_rules = []
        
        # Simple keyword extraction from file names
        keywords = set()
        for f in files:
            name = Path(f).stem.lower()
            # Split by common delimiters
            for part in re.split(r"[._\-]", name):
                if len(part) > 3:
                    keywords.add(part)

        # Extract sections or lines containing keywords
        current_section = []
        section_title = ""
        in_section = False

        for line in lines:
            if line.startswith("#"):
                if current_section and any(kw in "".join(current_section).lower() or kw in section_title.lower() for kw in keywords):
                    relevant_rules.extend(current_section)
                current_section = [line]
                section_title = line
                in_section = True
            elif in_section:
                current_section.append(line)
            else:
                if any(kw in line.lower() for kw in keywords):
                    relevant_rules.append(line)

        if current_section and any(kw in "".join(current_section).lower() or kw in section_title.lower() for kw in keywords):
            relevant_rules.extend(current_section)

        # If no specific rules matched, return the Guardrails section as fallback
        if not relevant_rules:
            guardrails_section = []
            capture = False
            for line in lines:
                if "guardrail" in line.lower() and line.startswith("#"):
                    capture = True
                elif line.startswith("#") and capture:
                    break
                if capture:
                    guardrails_section.append(line)
            return guardrails_section

        return relevant_rules[:100]  # Limit size
