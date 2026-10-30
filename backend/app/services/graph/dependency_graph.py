"""
ATLAS — Infrastructure Dependency Graph Engine (Module 2)
Uses NetworkX to build, traverse, and analyze infrastructure dependency graphs.

The graph represents:
- Nodes: infrastructure resources
- Edges: dependency relationships (directed)
- Weights: criticality of the dependency

This engine is PURE Python — no external service calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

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

# Resources that are structural (their failure cascades broadly)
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
    """Results of dependency graph analysis."""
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

        Returns:
            (graph_data, blast_radius) — both as JSON-serializable dicts.
        """
        if not NETWORKX_AVAILABLE:
            logger.warning("networkx_not_available", message="Graph analysis disabled — networkx not installed")
            return self._empty_graph(), {}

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
                # Find nodes matching this dependency type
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

    def _analyze_graph(self, G: "nx.DiGraph") -> GraphAnalysis:
        """Compute structural properties of the dependency graph."""
        if G.number_of_nodes() == 0:
            return GraphAnalysis(
                nodes=[], edges=[], blast_radius={},
                critical_paths=[], single_points_of_failure=[],
                connected_components=0, graph_metrics={},
            )

        # Single points of failure: nodes whose removal disconnects the graph
        spof = []
        undirected = G.to_undirected()
        for node in G.nodes():
            temp = undirected.copy()
            temp.remove_node(node)
            components_before = nx.number_connected_components(undirected)
            components_after = nx.number_connected_components(temp)
            if components_after > components_before:
                spof.append(node)

        # Strongly connected components
        try:
            scc = list(nx.strongly_connected_components(G))
            connected = len(scc)
        except Exception:
            connected = 1

        # Basic centrality for ranking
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
        """Serialize graph to React Flow compatible format."""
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
        """
        Estimate blast radius for each changed resource.
        Blast radius = all resources reachable from the changed resource.
        """
        blast = {}
        changed = [addr for addr, r in resource_map.items() if r.get("action") not in ("no-op", None)]

        for address in changed:
            if address not in G:
                continue
            # Resources that depend on this one (predecessors in reverse graph)
            try:
                dependents = list(nx.descendants(G.reverse(), address))
            except Exception:
                dependents = []

            critical_impact = [d for d in dependents if G.nodes[d].get("is_critical")]

            blast[address] = {
                "direct_dependents": list(G.predecessors(address)),
                "total_affected": len(dependents),
                "affected_resources": dependents[:20],  # Cap for storage
                "critical_resources_affected": critical_impact,
                "estimated_severity": (
                    "critical" if critical_impact else
                    "high" if len(dependents) > 5 else
                    "medium" if len(dependents) > 0 else
                    "low"
                ),
            }

        return blast

    def _empty_graph(self) -> dict:
        return {
            "nodes": [],
            "edges": [],
            "metrics": {},
            "single_points_of_failure": [],
            "connected_components": 0,
            "error": "NetworkX not available",
        }

