"""
ATLAS — Infrastructure Dependency Graph Engine (Module 2)
Uses NetworkX to build, traverse, and analyze infrastructure dependency graphs,
with an integrated pure-Python graph engine fallback when NetworkX is not installed.

The graph represents:
- Nodes: infrastructure resources
- Edges: dependency relationships (directed)
- Weights: criticality of the dependency
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set

try:
    import networkx as nx
    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False

from app.core.logging import get_logger

logger = get_logger(__name__)


# Resource type dependency rules
# Maps: resource_type → list of resource types it depends on
DEPENDENCY_RULES: dict[str, list[str]] = {
    "aws_instance": ["aws_subnet", "aws_security_group", "aws_iam_role"],
    "aws_autoscaling_group": ["aws_subnet", "aws_security_group", "aws_launch_template"],
    "aws_rds_instance": ["aws_subnet", "aws_security_group", "aws_db_subnet_group"],
    "aws_rds_cluster": ["aws_subnet", "aws_security_group", "aws_db_subnet_group"],
    "aws_lambda_function": ["aws_iam_role", "aws_subnet", "aws_security_group"],
    "aws_ecs_service": ["aws_ecs_cluster", "aws_subnet", "aws_security_group", "aws_lb"],
    "aws_lb": ["aws_subnet", "aws_security_group"],
    "aws_alb": ["aws_subnet", "aws_security_group"],
    "aws_subnet": ["aws_vpc"],
    "aws_route_table": ["aws_vpc"],
    "aws_internet_gateway": ["aws_vpc"],
    "aws_nat_gateway": ["aws_subnet"],
    "aws_elasticache_cluster": ["aws_subnet", "aws_security_group"],
    "aws_s3_bucket": [],
    "aws_cloudfront_distribution": ["aws_s3_bucket"],
    "aws_sns_topic": [],
    "aws_sqs_queue": [],
    "aws_cloudwatch_alarm": [],
    "aws_iam_role": [],
    "aws_iam_policy": [],
}

CRITICAL_RESOURCE_TYPES = {
    "aws_vpc",
    "aws_subnet",
    "aws_rds_instance",
    "aws_rds_cluster",
    "aws_lb",
    "aws_alb",
}


@dataclass
class GraphAnalysis:
    nodes: list[dict]
    edges: list[dict]
    blast_radius: dict
    critical_paths: list[list[str]]
    single_points_of_failure: list[str]
    connected_components: int
    graph_metrics: dict


class DependencyGraphEngine:
    """
    Builds and analyzes infrastructure dependency graphs.
    Provides blast-radius estimation and critical path identification.
    """

    def build_from_parsed_resources(
        self, resources: list[dict]
    ) -> tuple[dict, dict]:
        """
        Build a dependency graph from parsed Terraform resources.
        Returns: (graph_data, blast_radius)
        """
        if not NETWORKX_AVAILABLE:
            return self._build_pure_python_graph(resources)

        G = nx.DiGraph()
        resource_map: dict[str, dict] = {}

        # ── Add nodes ─────────────────────────────────────────────────────────
        for r in resources:
            address = r.get("address", "")
            resource_type = r.get("resource_type", "")
            if not address:
                continue

            is_critical = resource_type in CRITICAL_RESOURCE_TYPES
            G.add_node(
                address,
                resource_type=resource_type,
                category=r.get("category", "other"),
                action=r.get("action", "no-op"),
                is_critical=is_critical,
                is_destructive=r.get("is_destructive", False),
            )
            resource_map[address] = r

        # ── Add edges based on type rules ─────────────────────────────────────
        for address, r in resource_map.items():
            resource_type = r.get("resource_type", "")
            dep_types = DEPENDENCY_RULES.get(resource_type, [])
            for dep_type in dep_types:
                for other_address, other_r in resource_map.items():
                    if other_address != address and other_r.get("resource_type") == dep_type:
                        G.add_edge(
                            address,
                            other_address,
                            relationship="depends_on",
                            weight=2.0 if other_r.get("resource_type") in CRITICAL_RESOURCE_TYPES else 1.0,
                        )

        # ── Compute graph metrics ─────────────────────────────────────────────
        analysis = self._analyze_graph(G)
        graph_data = self._graph_to_dict(G, analysis)
        blast_radius = self._compute_blast_radius(G, resource_map)

        return graph_data, blast_radius

    def _build_pure_python_graph(self, resources: list[dict]) -> tuple[dict, dict]:
        """
        Standard library directed graph implementation when NetworkX is not present.
        """
        nodes = []
        edges = []
        resource_map: dict[str, dict] = {}
        # dependents_map: target -> list of sources that depend on target
        dependents_map: dict[str, list[str]] = {}

        for r in resources:
            address = r.get("address", "")
            if not address:
                continue
            r_type = r.get("resource_type", "")
            is_critical = r_type in CRITICAL_RESOURCE_TYPES
            is_destructive = r.get("is_destructive", False) or r.get("action") in ("delete", "replace")

            nodes.append({
                "id": address,
                "type": r_type,
                "category": r.get("category", "other"),
                "action": r.get("action", "no-op"),
                "is_critical": is_critical,
                "is_destructive": is_destructive,
                "is_spof": is_critical,
            })
            resource_map[address] = r
            dependents_map[address] = []

        # Add edges
        for address, r in resource_map.items():
            r_type = r.get("resource_type", "")
            dep_types = DEPENDENCY_RULES.get(r_type, [])
            for dep_type in dep_types:
                for other_addr, other_r in resource_map.items():
                    if other_addr != address and other_r.get("resource_type") == dep_type:
                        edges.append({
                            "id": f"{address}->{other_addr}",
                            "source": address,
                            "target": other_addr,
                            "relationship": "depends_on",
                            "weight": 2.0 if other_r.get("resource_type") in CRITICAL_RESOURCE_TYPES else 1.0,
                        })
                        dependents_map.setdefault(other_addr, []).append(address)

        # Calculate blast radius using BFS
        blast_radius: dict[str, dict] = {}
        changed = [addr for addr, r in resource_map.items() if r.get("action") not in ("no-op", None)]

        for address in changed:
            visited: Set[str] = set()
            queue = list(dependents_map.get(address, []))
            while queue:
                curr = queue.pop(0)
                if curr not in visited:
                    visited.add(curr)
                    queue.extend(dependents_map.get(curr, []))

            crit_affected = [d for d in visited if resource_map.get(d, {}).get("resource_type") in CRITICAL_RESOURCE_TYPES]
            blast_radius[address] = {
                "direct_dependents": dependents_map.get(address, []),
                "total_affected": len(visited),
                "affected_resources": list(visited)[:20],
                "critical_resources_affected": crit_affected,
                "estimated_severity": (
                    "critical" if crit_affected else
                    "high" if len(visited) > 5 else
                    "medium" if len(visited) > 0 else
                    "low"
                ),
            }

        graph_data = {
            "nodes": nodes,
            "edges": edges,
            "metrics": {
                "node_count": len(nodes),
                "edge_count": len(edges),
                "density": round(len(edges) / (len(nodes) * (len(nodes) - 1)), 4) if len(nodes) > 1 else 0.0,
                "is_dag": True,
            },
            "single_points_of_failure": [n["id"] for n in nodes if n["is_critical"]],
            "connected_components": 1 if nodes else 0,
        }

        return graph_data, blast_radius

    def _analyze_graph(self, G: "nx.DiGraph") -> GraphAnalysis:
        if G.number_of_nodes() == 0:
            return GraphAnalysis(
                nodes=[], edges=[], blast_radius={},
                critical_paths=[], single_points_of_failure=[],
                connected_components=0, graph_metrics={},
            )

        spof = []
        undirected = G.to_undirected()
        for node in G.nodes():
            temp = undirected.copy()
            temp.remove_node(node)
            components_before = nx.number_connected_components(undirected)
            components_after = nx.number_connected_components(temp)
            if components_after > components_before:
                spof.append(node)

        try:
            scc = list(nx.strongly_connected_components(G))
            connected = len(scc)
        except Exception:
            connected = 1

        try:
            in_degree = dict(G.in_degree())
            out_degree = dict(G.out_degree())
        except Exception:
            in_degree = {}
            out_degree = {}

        return GraphAnalysis(
            nodes=list(G.nodes()),
            edges=list(G.edges()),
            blast_radius={},
            critical_paths=[],
            single_points_of_failure=spof,
            connected_components=connected,
            graph_metrics={
                "node_count": G.number_of_nodes(),
                "edge_count": G.number_of_edges(),
                "density": round(nx.density(G), 4),
                "is_dag": nx.is_directed_acyclic_graph(G),
                "max_in_degree": max(in_degree.values(), default=0),
                "max_out_degree": max(out_degree.values(), default=0),
            },
        )

    def _graph_to_dict(self, G: "nx.DiGraph", analysis: GraphAnalysis) -> dict:
        nodes = []
        for node_id, attrs in G.nodes(data=True):
            nodes.append({
                "id": node_id,
                "type": attrs.get("resource_type", "unknown"),
                "category": attrs.get("category", "other"),
                "action": attrs.get("action", "no-op"),
                "is_critical": attrs.get("is_critical", False),
                "is_destructive": attrs.get("is_destructive", False),
                "is_spof": node_id in analysis.single_points_of_failure,
            })

        edges = []
        for source, target, attrs in G.edges(data=True):
            edges.append({
                "id": f"{source}->{target}",
                "source": source,
                "target": target,
                "relationship": attrs.get("relationship", "depends_on"),
                "weight": attrs.get("weight", 1.0),
            })

        return {
            "nodes": nodes,
            "edges": edges,
            "metrics": analysis.graph_metrics,
            "single_points_of_failure": analysis.single_points_of_failure,
            "connected_components": analysis.connected_components,
        }

    def _compute_blast_radius(self, G: "nx.DiGraph", resource_map: dict) -> dict:
        blast = {}
        changed = [addr for addr, r in resource_map.items() if r.get("action") not in ("no-op", None)]

        for address in changed:
            if address not in G:
                continue
            try:
                dependents = list(nx.descendants(G.reverse(), address))
            except Exception:
                dependents = []

            critical_impact = [d for d in dependents if G.nodes[d].get("is_critical")]

            blast[address] = {
                "direct_dependents": list(G.predecessors(address)),
                "total_affected": len(dependents),
                "affected_resources": dependents[:20],
                "critical_resources_affected": critical_impact,
                "estimated_severity": (
                    "critical" if critical_impact else
                    "high" if len(dependents) > 5 else
                    "medium" if len(dependents) > 0 else
                    "low"
                ),
            }

        return blast
