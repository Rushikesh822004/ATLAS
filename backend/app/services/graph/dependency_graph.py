"""
ATLAS — Infrastructure Dependency Graph Engine (Module 2)
Uses NetworkX to build, traverse, and analyze infrastructure dependency graphs,
with an integrated pure-Python graph engine fallback providing parity
including Hopcroft-Tarjan DFS articulation point analysis.

Edge Direction Semantics (STRICT):
- Directed edge `source -> target` means `source` DEPENDS ON `target`.
- Upstream dependencies of X: successors(X) — what X needs in order to function.
- Downstream blast radius of X: descendants(G.reverse(), X) — what breaks if X fails/changes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

try:
    import networkx as nx
    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False

from app.core.logging import get_logger

logger = get_logger(__name__)


# Fallback architectural rules used ONLY when explicit Terraform references are missing.
# Inferred edges are always labeled `is_inferred: True`.
DEPENDENCY_RULES: dict[str, list[str]] = {
    "aws_instance": ["aws_subnet", "aws_security_group", "aws_iam_role"],
    "aws_autoscaling_group": ["aws_subnet", "aws_security_group", "aws_launch_template"],
    "aws_rds_instance": ["aws_subnet", "aws_security_group", "aws_db_subnet_group"],
    "aws_rds_cluster": ["aws_subnet", "aws_security_group", "aws_db_subnet_group"],
    "aws_lambda_function": ["aws_iam_role", "aws_subnet", "aws_security_group"],
    "aws_ecs_service": ["aws_ecs_cluster", "aws_subnet", "aws_security_group", "aws_lb"],
    "aws_lb": ["aws_subnet", "aws_security_group"],
    "aws_alb": ["aws_subnet", "aws_security_group"],
    "aws_lb_listener": ["aws_lb", "aws_alb", "aws_lb_target_group"],
    "aws_lb_target_group": ["aws_vpc"],
    "aws_subnet": ["aws_vpc"],
    "aws_route_table": ["aws_vpc"],
    "aws_route": ["aws_route_table", "aws_internet_gateway", "aws_nat_gateway"],
    "aws_route_table_association": ["aws_subnet", "aws_route_table"],
    "aws_internet_gateway": ["aws_vpc"],
    "aws_nat_gateway": ["aws_subnet"],
    "aws_network_interface": ["aws_subnet", "aws_security_group"],
    "aws_network_acl": ["aws_vpc"],
    "aws_security_group": [],
    "aws_elasticache_cluster": ["aws_subnet", "aws_security_group"],
    "aws_s3_bucket": [],
    "aws_s3_bucket_public_access_block": ["aws_s3_bucket"],
    "aws_s3_bucket_server_side_encryption_configuration": ["aws_s3_bucket"],
    "aws_cloudfront_distribution": ["aws_s3_bucket"],
    "aws_iam_role_policy": ["aws_iam_role"],
    "aws_iam_role_policy_attachment": ["aws_iam_role", "aws_iam_policy"],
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
    "aws_internet_gateway",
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


def find_articulation_points_hopcroft_tarjan(adj: dict[str, set[str]]) -> list[str]:
    """
    Pure Python Hopcroft-Tarjan DFS articulation point algorithm.
    Guarantees parity with networkx.articulation_points.
    """
    discovery_time: dict[str, int] = {}
    low: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    articulation_points: set[str] = set()
    timer = [0]

    def dfs(u: str) -> None:
        children = 0
        discovery_time[u] = low[u] = timer[0]
        timer[0] += 1

        for v in sorted(adj.get(u, set())):
            if v not in discovery_time:
                children += 1
                parent[v] = u
                dfs(v)
                low[u] = min(low[u], low[v])

                if parent[u] is None and children > 1:
                    articulation_points.add(u)
                elif parent[u] is not None and low[v] >= discovery_time[u]:
                    articulation_points.add(u)
            elif v != parent.get(u):
                low[u] = min(low[u], discovery_time[v])

    for node in sorted(adj.keys()):
        if node not in discovery_time:
            parent[node] = None
            dfs(node)

    return sorted(list(articulation_points))


class DependencyGraphEngine:
    """
    Builds and analyzes infrastructure dependency graphs.
    Prefers explicit Terraform references; falls back to labeled inferred relationships
    only when explicit references for a resource type do not exist.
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

        graph = nx.DiGraph()
        resource_map: dict[str, dict] = {}

        # ── 1. Add Nodes ──────────────────────────────────────────────────────
        for r in resources:
            address = r.get("address", "")
            resource_type = r.get("resource_type", "")
            if not address:
                continue

            is_critical = resource_type in CRITICAL_RESOURCE_TYPES
            graph.add_node(
                address,
                resource_type=resource_type,
                category=r.get("category", "other"),
                action=r.get("action", "no-op"),
                is_critical=is_critical,
                is_destructive=bool(r.get("is_destructive", False) or r.get("action") in ("delete", "replace")),
            )
            resource_map[address] = r

        by_type: dict[str, list[str]] = {}
        for addr, r in resource_map.items():
            by_type.setdefault(r.get("resource_type", ""), []).append(addr)

        # ── 2. Add Explicit Edges First (Terraform references & attributes) ────
        explicit_dep_types_by_source: dict[str, set[str]] = {addr: set() for addr in resource_map}

        for address, r in resource_map.items():
            for dep in r.get("dependencies", []) or []:
                tgt = dep.get("target")
                if tgt and tgt in resource_map and tgt != address:
                    tgt_type = resource_map[tgt].get("resource_type", "")
                    explicit_dep_types_by_source[address].add(tgt_type)
                    graph.add_edge(
                        address,
                        tgt,
                        relationship="explicit_reference",
                        is_inferred=False,
                        label=f"Explicit ({dep.get('attribute', 'ref')})",
                        reason=f"Explicit {dep.get('source', 'reference')} on '{dep.get('attribute', 'ref')}'",
                        weight=2.0 if tgt_type in CRITICAL_RESOURCE_TYPES else 1.0,
                    )

        # ── 3. Inferred Architectural Edges (ONLY if no explicit ref for dep_type) ──
        for address, r in resource_map.items():
            resource_type = r.get("resource_type", "")
            dep_types = DEPENDENCY_RULES.get(resource_type, [])
            for dep_type in dep_types:
                if dep_type in explicit_dep_types_by_source.get(address, set()):
                    continue
                candidates = [c for c in by_type.get(dep_type, []) if c != address]
                if not candidates:
                    continue
                targets_to_link = candidates if len(candidates) == 1 else self._narrow_candidates(r, candidates)
                for other_address in targets_to_link:
                    if not graph.has_edge(address, other_address):
                        other_r = resource_map[other_address]
                        graph.add_edge(
                            address,
                            other_address,
                            relationship="inferred_dependency",
                            is_inferred=True,
                            label="Inferred Dependency",
                            reason=f"Inferred from AWS architectural pattern ({resource_type} depends on {dep_type})",
                            weight=2.0 if other_r.get("resource_type") in CRITICAL_RESOURCE_TYPES else 1.0,
                        )

        # ── 4. Analyze Graph & Blast Radius ───────────────────────────────────
        analysis = self._analyze_graph(graph)
        graph_data = self._graph_to_dict(graph, analysis)
        blast_radius = self._compute_blast_radius(graph, resource_map)

        return graph_data, blast_radius

    def _narrow_candidates(self, source_res: dict, candidates: list[str]) -> list[str]:
        """Prefer candidates sharing module prefix instead of connecting N*M all-to-all."""
        src_addr = source_res.get("address", "")
        src_prefix = src_addr.rsplit(".", 2)[0] if src_addr.startswith("module.") else ""
        if src_prefix:
            same_module = [c for c in candidates if c.startswith(src_prefix)]
            if same_module:
                return [same_module[0]]
        return [candidates[0]]

    def _build_pure_python_graph(self, resources: list[dict]) -> tuple[dict, dict]:
        """Fallback pure Python graph engine when NetworkX is unavailable."""
        nodes = []
        edges = []
        resource_map: dict[str, dict] = {}
        dependents_map: dict[str, list[str]] = {}
        upstream_map: dict[str, list[str]] = {}
        undirected_adj: dict[str, set[str]] = {}

        for r in resources:
            address = r.get("address", "")
            if not address:
                continue
            resource_map[address] = r
            dependents_map[address] = []
            upstream_map[address] = []
            undirected_adj[address] = set()

        by_type: dict[str, list[str]] = {}
        for addr, r in resource_map.items():
            by_type.setdefault(r.get("resource_type", ""), []).append(addr)

        edge_keys: set[tuple[str, str]] = set()
        explicit_types: dict[str, set[str]] = {addr: set() for addr in resource_map}

        for address, r in resource_map.items():
            for dep in r.get("dependencies", []) or []:
                tgt = dep.get("target")
                if tgt and tgt in resource_map and tgt != address and (address, tgt) not in edge_keys:
                    edge_keys.add((address, tgt))
                    tgt_type = resource_map[tgt].get("resource_type", "")
                    explicit_types[address].add(tgt_type)
                    edges.append({
                        "id": f"{address}->{tgt}",
                        "source": address,
                        "target": tgt,
                        "relationship": "explicit_reference",
                        "is_inferred": False,
                        "label": f"Explicit ({dep.get('attribute', 'ref')})",
                        "reason": f"Explicit {dep.get('source', 'reference')} on '{dep.get('attribute', 'ref')}'",
                        "weight": 2.0 if tgt_type in CRITICAL_RESOURCE_TYPES else 1.0,
                    })
                    dependents_map.setdefault(tgt, []).append(address)
                    upstream_map.setdefault(address, []).append(tgt)
                    undirected_adj[address].add(tgt)
                    undirected_adj[tgt].add(address)

        for address, r in resource_map.items():
            r_type = r.get("resource_type", "")
            for dep_type in DEPENDENCY_RULES.get(r_type, []):
                if dep_type in explicit_types.get(address, set()):
                    continue
                candidates = [c for c in by_type.get(dep_type, []) if c != address]
                if not candidates:
                    continue
                targets = candidates if len(candidates) == 1 else self._narrow_candidates(r, candidates)
                for other_addr in targets:
                    if (address, other_addr) not in edge_keys:
                        edge_keys.add((address, other_addr))
                        edges.append({
                            "id": f"{address}->{other_addr}",
                            "source": address,
                            "target": other_addr,
                            "relationship": "inferred_dependency",
                            "is_inferred": True,
                            "label": "Inferred Dependency",
                            "reason": f"Inferred from AWS architectural pattern ({r_type} depends on {dep_type})",
                            "weight": 2.0 if dep_type in CRITICAL_RESOURCE_TYPES else 1.0,
                        })
                        dependents_map.setdefault(other_addr, []).append(address)
                        upstream_map.setdefault(address, []).append(other_addr)
                        undirected_adj[address].add(other_addr)
                        undirected_adj[other_addr].add(address)

        articulation_points = find_articulation_points_hopcroft_tarjan(undirected_adj)
        is_dag, critical_paths = self._compute_dag_and_critical_paths(
            upstream_map=upstream_map,
            dependents_map=dependents_map,
            node_meta=resource_map,
        )
        max_in_degree = max((len(v) for v in dependents_map.values()), default=0)
        max_out_degree = max((len(v) for v in upstream_map.values()), default=0)

        visited_cc: set[str] = set()
        cc_count = 0
        for addr in undirected_adj:
            if addr not in visited_cc:
                cc_count += 1
                q = [addr]
                while q:
                    curr = q.pop(0)
                    if curr not in visited_cc:
                        visited_cc.add(curr)
                        q.extend(undirected_adj[curr] - visited_cc)

        for address, r in resource_map.items():
            r_type = r.get("resource_type", "")
            is_critical = r_type in CRITICAL_RESOURCE_TYPES
            is_destructive = bool(r.get("is_destructive", False) or r.get("action") in ("delete", "replace"))
            is_art = address in articulation_points
            is_chokepoint = is_art or (is_critical and len(dependents_map.get(address, [])) > 0)

            nodes.append({
                "id": address,
                "type": r_type,
                "category": r.get("category", "other"),
                "action": r.get("action", "no-op"),
                "is_critical": is_critical,
                "is_destructive": is_destructive,
                "is_spof": is_chokepoint,
                "is_topological_chokepoint": is_chokepoint,
                "criticality_reason": self._explain_criticality(r_type, is_art, is_critical, dependents_map.get(address, [])),
                "upstream": sorted(upstream_map.get(address, [])),
                "downstream": sorted(dependents_map.get(address, [])),
            })

        blast_radius: dict[str, dict] = {}
        changed = [addr for addr, r in resource_map.items() if r.get("action") not in ("no-op", None)]

        for address in changed:
            visited: set[str] = set()
            queue = list(dependents_map.get(address, []))
            while queue:
                curr = queue.pop(0)
                if curr not in visited:
                    visited.add(curr)
                    queue.extend(dependents_map.get(curr, []))

            crit_affected = [d for d in visited if resource_map.get(d, {}).get("resource_type") in CRITICAL_RESOURCE_TYPES]
            blast_radius[address] = {
                "direct_dependents": sorted(dependents_map.get(address, [])),
                "total_affected": len(visited),
                "affected_resources": sorted(list(visited)),
                "critical_resources_affected": sorted(crit_affected),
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
            "direction_convention": "source -> target means 'source depends on target'. Blast radius traverses incoming dependents.",
            "metrics": {
                "node_count": len(nodes),
                "edge_count": len(edges),
                "density": round(len(edges) / (len(nodes) * (len(nodes) - 1)), 4) if len(nodes) > 1 else 0.0,
                "is_dag": is_dag,
                "max_in_degree": max_in_degree,
                "max_out_degree": max_out_degree,
                "inferred_edge_count": sum(1 for e in edges if e["is_inferred"]),
                "explicit_edge_count": sum(1 for e in edges if not e["is_inferred"]),
            },
            "single_points_of_failure": articulation_points,
            "critical_paths": critical_paths,
            "connected_components": cc_count,
            "inferred_relationships_count": sum(1 for e in edges if e["is_inferred"]),
            "explicit_relationships_count": sum(1 for e in edges if not e["is_inferred"]),
        }
        return graph_data, blast_radius

    def _compute_dag_and_critical_paths(
        self,
        *,
        upstream_map: dict[str, list[str]],
        dependents_map: dict[str, list[str]],
        node_meta: dict[str, dict[str, Any]],
    ) -> tuple[bool, list[list[str]]]:
        """
        Compute true DAG status via Kahn's topological sort and derive valid directed
        dependency chains (`source -> target`) without alphabetical sorting or cycle crashes.
        """
        all_ids = list(node_meta.keys())
        if not all_ids:
            return True, []

        in_deg: dict[str, int] = {nid: len(dependents_map.get(nid, [])) for nid in all_ids}
        queue = [nid for nid in all_ids if in_deg[nid] == 0]
        topo_order: list[str] = []
        idx = 0
        while idx < len(queue):
            u = queue[idx]
            idx += 1
            topo_order.append(u)
            for v in upstream_map.get(u, []):
                if v in in_deg:
                    in_deg[v] -= 1
                    if in_deg[v] == 0:
                        queue.append(v)

        is_dag = len(topo_order) == len(all_ids)
        if not is_dag:
            return False, []

        # Longest directed path starting from each node u following u -> target dependencies
        out_len: dict[str, int] = {nid: 1 for nid in all_ids}
        next_hop: dict[str, str | None] = {nid: None for nid in all_ids}
        for u in reversed(topo_order):
            best_v: str | None = None
            best_len = 0
            for v in upstream_map.get(u, []):
                if out_len.get(v, 0) > best_len:
                    best_len = out_len[v]
                    best_v = v
            if best_v is not None:
                out_len[u] = 1 + best_len
                next_hop[u] = best_v

        def _trace_from(start: str) -> list[str]:
            path = [start]
            curr = next_hop.get(start)
            while curr is not None:
                path.append(curr)
                curr = next_hop.get(curr)
            return path

        # Longest path ending at each node u following dependent -> ... -> u edges
        in_len: dict[str, int] = {nid: 1 for nid in all_ids}
        prev_hop: dict[str, str | None] = {nid: None for nid in all_ids}
        for v in topo_order:
            best_u: str | None = None
            best_len = 0
            for u in dependents_map.get(v, []):
                if in_len.get(u, 0) > best_len:
                    best_len = in_len[u]
                    best_u = u
            if best_u is not None:
                in_len[v] = 1 + best_len
                prev_hop[v] = best_u

        def _trace_into(target: str) -> list[str]:
            rev = [target]
            curr = prev_hop.get(target)
            while curr is not None:
                rev.append(curr)
                curr = prev_hop.get(curr)
            rev.reverse()
            return rev

        critical_paths: list[list[str]] = []
        best_start = max(all_ids, key=lambda nid: out_len[nid])
        longest = _trace_from(best_start)
        if len(longest) > 1:
            critical_paths.append(longest)

        for nid, meta in node_meta.items():
            if len(critical_paths) >= 5:
                break
            if meta.get("is_destructive") or meta.get("is_critical"):
                into_path = _trace_into(nid)
                if len(into_path) > 1 and into_path not in critical_paths:
                    critical_paths.append(into_path)
                elif len(out_len) > 0:
                    from_path = _trace_from(nid)
                    if len(from_path) > 1 and from_path not in critical_paths:
                        critical_paths.append(from_path)

        return True, critical_paths

    def _explain_criticality(
        self,
        resource_type: str,
        is_articulation: bool,
        is_critical_type: bool,
        direct_dependents: list[str],
    ) -> str:
        reasons = []
        if is_critical_type:
            reasons.append(f"Core infrastructure tier ({resource_type})")
        if is_articulation:
            reasons.append("Graph articulation point (Single Point of Failure connecting independent subgraphs)")
        if direct_dependents:
            reasons.append(f"{len(direct_dependents)} resource(s) directly depend on it")
        return "; ".join(reasons) if reasons else "Standard leaf/workload resource"

    def _analyze_graph(self, graph: nx.DiGraph) -> GraphAnalysis:
        if graph.number_of_nodes() == 0:
            return GraphAnalysis(
                nodes=[], edges=[], blast_radius={},
                critical_paths=[], single_points_of_failure=[],
                connected_components=0, graph_metrics={},
            )

        undirected = graph.to_undirected()
        try:
            spof = sorted(list(nx.articulation_points(undirected)))
        except Exception:
            spof = []

        try:
            connected = nx.number_weakly_connected_components(graph)
        except Exception:
            connected = 1

        try:
            in_degree = dict(graph.in_degree())
            out_degree = dict(graph.out_degree())
        except Exception:
            in_degree = {}
            out_degree = {}

        upstream_map = {n: list(graph.successors(n)) for n in graph.nodes()}
        dependents_map = {n: list(graph.predecessors(n)) for n in graph.nodes()}
        node_meta = {n: dict(attrs) for n, attrs in graph.nodes(data=True)}
        is_dag, critical_paths = self._compute_dag_and_critical_paths(
            upstream_map=upstream_map,
            dependents_map=dependents_map,
            node_meta=node_meta,
        )

        edges_data = list(graph.edges(data=True))
        inferred_count = sum(1 for _, _, a in edges_data if a.get("is_inferred"))
        explicit_count = len(edges_data) - inferred_count

        return GraphAnalysis(
            nodes=list(graph.nodes()),
            edges=list(graph.edges()),
            blast_radius={},
            critical_paths=critical_paths,
            single_points_of_failure=spof,
            connected_components=connected,
            graph_metrics={
                "node_count": graph.number_of_nodes(),
                "edge_count": graph.number_of_edges(),
                "density": round(nx.density(graph), 4),
                "is_dag": is_dag,
                "max_in_degree": max(in_degree.values(), default=0),
                "max_out_degree": max(out_degree.values(), default=0),
                "inferred_edge_count": inferred_count,
                "explicit_edge_count": explicit_count,
            },
        )

    def _graph_to_dict(self, graph: nx.DiGraph, analysis: GraphAnalysis) -> dict:
        nodes = []
        for node_id, attrs in graph.nodes(data=True):
            is_art = node_id in analysis.single_points_of_failure
            is_crit = bool(attrs.get("is_critical", False))
            direct_dependents = sorted(list(graph.predecessors(node_id)))
            upstream_deps = sorted(list(graph.successors(node_id)))
            is_chokepoint = is_art or (is_crit and len(direct_dependents) > 0)

            nodes.append({
                "id": node_id,
                "type": attrs.get("resource_type", "unknown"),
                "category": attrs.get("category", "other"),
                "action": attrs.get("action", "no-op"),
                "is_critical": is_crit,
                "is_destructive": attrs.get("is_destructive", False),
                "is_spof": is_chokepoint,
                "is_topological_chokepoint": is_chokepoint,
                "criticality_reason": self._explain_criticality(
                    attrs.get("resource_type", "unknown"), is_art, is_crit, direct_dependents
                ),
                "upstream": upstream_deps,
                "downstream": direct_dependents,
            })

        edges = []
        for source, target, attrs in graph.edges(data=True):
            edges.append({
                "id": f"{source}->{target}",
                "source": source,
                "target": target,
                "relationship": attrs.get("relationship", "explicit_reference"),
                "is_inferred": bool(attrs.get("is_inferred", False)),
                "label": attrs.get("label", "Depends on"),
                "reason": attrs.get("reason", ""),
                "weight": attrs.get("weight", 1.0),
            })

        return {
            "nodes": nodes,
            "edges": edges,
            "direction_convention": "source -> target means 'source depends on target'. Blast radius traverses incoming dependents.",
            "metrics": analysis.graph_metrics,
            "single_points_of_failure": analysis.single_points_of_failure,
            "critical_paths": analysis.critical_paths,
            "connected_components": analysis.connected_components,
            "inferred_relationships_count": analysis.graph_metrics.get("inferred_edge_count", 0),
            "explicit_relationships_count": analysis.graph_metrics.get("explicit_edge_count", 0),
        }

    def _compute_blast_radius(self, graph: nx.DiGraph, resource_map: dict) -> dict:
        blast = {}
        changed = [addr for addr, r in resource_map.items() if r.get("action") not in ("no-op", None)]

        for address in changed:
            if address not in graph:
                continue
            try:
                dependents = sorted(list(nx.descendants(graph.reverse(), address)))
            except Exception:
                dependents = []

            critical_impact = [d for d in dependents if graph.nodes[d].get("is_critical")]
            direct_deps = sorted(list(graph.predecessors(address)))

            blast[address] = {
                "direct_dependents": direct_deps,
                "total_affected": len(dependents),
                "affected_resources": dependents,
                "critical_resources_affected": critical_impact,
                "estimated_severity": (
                    "critical" if critical_impact else
                    "high" if len(dependents) > 5 else
                    "medium" if len(dependents) > 0 else
                    "low"
                ),
            }

        return blast
