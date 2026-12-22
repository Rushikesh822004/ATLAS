"""
Regression tests for AWS Live Snapshot Discovery & Dependency Graph Topology.
Covers cases A-H:
- A: Mumbai 19-node, 4-explicit-edge, 15-connected-components snapshot
- B: EC2 instance explicit scalar & list references (without sibling subnet hallucination)
- C: ELBv2 Load Balancer, Target Group, and Listener relationships
- D: RDS DBSubnetGroup multi-subnet preservation (all subnets retained)
- E: Unattached IAM roles create zero artificial network dependencies
- F: Duplicate relationship prevention across persisted & config sources
- G: Strict dependency direction (`source -> target` means source depends on target) & DAG cycle detection
- H: Inferred relationships labeled as inferred and never disguised as explicit AWS references
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.api.routes.infrastructure import _serialize_snapshot_summary, build_snapshot_graph
from app.models import (
    HealthStatus,
    InfrastructureResource,
    InfrastructureSnapshot,
    ResourceRelationship,
)
from app.services.aws.discovery_service import AWSDiscoveryService


def _make_resource(
    rtype: str,
    rid: str,
    rname: str,
    config: dict,
    *,
    region: str = "ap-south-1",
) -> InfrastructureResource:
    return InfrastructureResource(
        id=uuid.uuid4(),
        snapshot_id=uuid.uuid4(),
        resource_type=rtype,
        resource_id=rid,
        resource_name=rname,
        provider="aws",
        region=region,
        configuration=config,
        tags={},
        health_status=HealthStatus.HEALTHY,
    )


def test_case_a_mumbai_snapshot_19_nodes_4_edges_15_components():
    vpc = _make_resource(
        "aws_vpc",
        "vpc-00649fcc350ad703d",
        "vpc-00649fcc350ad703d",
        {"id": "vpc-00649fcc350ad703d", "cidr_block": "172.31.0.0/16", "is_default": True},
    )
    sub1 = _make_resource(
        "aws_subnet",
        "subnet-08a61d6bbb86961b8",
        "subnet-08a61d6bbb86961b8",
        {"id": "subnet-08a61d6bbb86961b8", "vpc_id": "vpc-00649fcc350ad703d"},
    )
    sub2 = _make_resource(
        "aws_subnet",
        "subnet-0b10b7667013e9ff1",
        "subnet-0b10b7667013e9ff1",
        {"id": "subnet-0b10b7667013e9ff1", "vpc_id": "vpc-00649fcc350ad703d"},
    )
    sub3 = _make_resource(
        "aws_subnet",
        "subnet-06e8bc7918bec71b9",
        "subnet-06e8bc7918bec71b9",
        {"id": "subnet-06e8bc7918bec71b9", "vpc_id": "vpc-00649fcc350ad703d"},
    )
    sg = _make_resource(
        "aws_security_group",
        "sg-01e9fca9fabd58d2b",
        "default",
        {"id": "sg-01e9fca9fabd58d2b", "vpc_id": "vpc-00649fcc350ad703d", "ingress": []},
    )
    roles = [
        _make_resource(
            "aws_iam_role",
            f"AROA_ROLE_{i:02d}",
            f"Role{i:02d}",
            {"id": f"AROA_ROLE_{i:02d}", "role_name": f"Role{i:02d}", "arn": f"arn:aws:iam::596540794996:role/Role{i:02d}"},
            region="global",
        )
        for i in range(14)
    ]

    topo = build_snapshot_graph([vpc, sub1, sub2, sub3, sg, *roles])

    assert topo["metrics"]["node_count"] == 19
    assert topo["metrics"]["edge_count"] == 4
    assert topo["explicit_relationships_count"] == 4
    assert topo["inferred_relationships_count"] == 0
    assert topo["connected_components"] == 15
    assert topo["metrics"]["is_dag"] is True
    assert topo["topological_chokepoints"] == ["aws_vpc.vpc-00649fcc350ad703d"]
    assert all(e["target"] == "aws_vpc.vpc-00649fcc350ad703d" for e in topo["edges"])


def test_case_b_ec2_instance_links_without_sibling_subnet_hallucination():
    vpc = _make_resource("aws_vpc", "vpc-1", "main-vpc", {"id": "vpc-1"})
    sub1 = _make_resource("aws_subnet", "subnet-1", "sub-a", {"id": "subnet-1", "vpc_id": "vpc-1"})
    sub2 = _make_resource("aws_subnet", "subnet-2", "sub-b", {"id": "subnet-2", "vpc_id": "vpc-1"})
    sg1 = _make_resource("aws_security_group", "sg-1", "web-sg", {"id": "sg-1", "vpc_id": "vpc-1"})
    sg2 = _make_resource("aws_security_group", "sg-2", "ops-sg", {"id": "sg-2", "vpc_id": "vpc-1"})
    ec2 = _make_resource(
        "aws_instance",
        "i-app1",
        "app-node",
        {
            "id": "i-app1",
            "vpc_id": "vpc-1",
            "subnet_id": "subnet-1",
            "security_group_ids": ["sg-1", "sg-2"],
        },
    )

    topo = build_snapshot_graph([vpc, sub1, sub2, sg1, sg2, ec2])
    ec2_edges = [e for e in topo["edges"] if e["source"] == "aws_instance.app-node"]
    targets = {e["target"] for e in ec2_edges}

    assert targets == {
        "aws_vpc.main-vpc",
        "aws_subnet.sub-a",
        "aws_security_group.web-sg",
        "aws_security_group.ops-sg",
    }
    assert "aws_subnet.sub-b" not in targets
    assert all(not e["is_inferred"] for e in ec2_edges)


def test_case_c_load_balancer_target_group_and_listener_links():
    vpc = _make_resource("aws_vpc", "vpc-lb", "vpc-lb", {"id": "vpc-lb"})
    sub1 = _make_resource("aws_subnet", "subnet-lb-1", "sub-1", {"id": "subnet-lb-1", "vpc_id": "vpc-lb"})
    sub2 = _make_resource("aws_subnet", "subnet-lb-2", "sub-2", {"id": "subnet-lb-2", "vpc_id": "vpc-lb"})
    sg = _make_resource("aws_security_group", "sg-lb", "alb-sg", {"id": "sg-lb", "vpc_id": "vpc-lb"})
    lb = _make_resource(
        "aws_lb",
        "arn:aws:elasticloadbalancing:ap-south-1:123456789012:loadbalancer/app/web/1",
        "web-alb",
        {
            "id": "arn:aws:elasticloadbalancing:ap-south-1:123456789012:loadbalancer/app/web/1",
            "vpc_id": "vpc-lb",
            "subnet_ids": ["subnet-lb-1", "subnet-lb-2"],
            "security_group_ids": ["sg-lb"],
        },
    )
    tg = _make_resource(
        "aws_lb_target_group",
        "arn:aws:elasticloadbalancing:ap-south-1:123456789012:targetgroup/app/1",
        "app-tg",
        {
            "id": "arn:aws:elasticloadbalancing:ap-south-1:123456789012:targetgroup/app/1",
            "vpc_id": "vpc-lb",
            "load_balancer_arns": ["arn:aws:elasticloadbalancing:ap-south-1:123456789012:loadbalancer/app/web/1"],
        },
    )
    listener = _make_resource(
        "aws_lb_listener",
        "arn:aws:elasticloadbalancing:ap-south-1:123456789012:listener/app/web/1/abc",
        "web-alb:443",
        {
            "id": "arn:aws:elasticloadbalancing:ap-south-1:123456789012:listener/app/web/1/abc",
            "load_balancer_arn": "arn:aws:elasticloadbalancing:ap-south-1:123456789012:loadbalancer/app/web/1",
            "target_group_arns": ["arn:aws:elasticloadbalancing:ap-south-1:123456789012:targetgroup/app/1"],
        },
    )

    topo = build_snapshot_graph([vpc, sub1, sub2, sg, lb, tg, listener])
    lb_targets = {e["target"] for e in topo["edges"] if e["source"] == "aws_lb.web-alb"}
    assert lb_targets == {
        "aws_vpc.vpc-lb",
        "aws_subnet.sub-1",
        "aws_subnet.sub-2",
        "aws_security_group.alb-sg",
    }
    listener_targets = {e["target"] for e in topo["edges"] if e["source"] == "aws_lb_listener.web-alb:443"}
    assert listener_targets == {"aws_lb.web-alb", "aws_lb_target_group.app-tg"}
    assert topo["connected_components"] == 1


def test_case_d_rds_multi_subnet_discovery_and_graph_preservation():
    class FakePag:
        def __init__(self, page):
            self.page = page

        def paginate(self, **_kw):
            return [self.page]

    class FakeAWSClient:
        def __init__(self, svc):
            self.svc = svc

        def describe_availability_zones(self, **_kw):
            return {"AvailabilityZones": [{"ZoneName": "ap-south-1a"}, {"ZoneName": "ap-south-1b"}]}

        def get_paginator(self, op):
            if op == "describe_vpcs":
                return FakePag({"Vpcs": [{"VpcId": "vpc-rds", "CidrBlock": "10.1.0.0/16"}]})
            if op == "describe_subnets":
                return FakePag({
                    "Subnets": [
                        {"SubnetId": "subnet-rds-a", "VpcId": "vpc-rds", "AvailabilityZone": "ap-south-1a"},
                        {"SubnetId": "subnet-rds-b", "VpcId": "vpc-rds", "AvailabilityZone": "ap-south-1b"},
                    ]
                })
            if op == "describe_security_groups":
                return FakePag({"SecurityGroups": [{"GroupId": "sg-rds", "GroupName": "db-sg", "VpcId": "vpc-rds"}]})
            if op == "describe_instances":
                return FakePag({"Reservations": []})
            if op == "describe_db_instances":
                return FakePag({
                    "DBInstances": [
                        {
                            "DBInstanceIdentifier": "prod-pg",
                            "DBInstanceClass": "db.m5.large",
                            "Engine": "postgres",
                            "MultiAZ": True,
                            "StorageEncrypted": True,
                            "DBSubnetGroup": {
                                "VpcId": "vpc-rds",
                                "Subnets": [
                                    {"SubnetIdentifier": "subnet-rds-a"},
                                    {"SubnetIdentifier": "subnet-rds-b"},
                                ],
                            },
                            "VpcSecurityGroups": [{"VpcSecurityGroupId": "sg-rds"}],
                        }
                    ]
                })
            if op in (
                "describe_route_tables",
                "describe_internet_gateways",
                "describe_nat_gateways",
                "describe_network_interfaces",
                "describe_network_acls",
                "describe_load_balancers",
                "describe_target_groups",
                "describe_listeners",
                "list_roles",
            ):
                return FakePag({})
            raise KeyError(op)

        def list_buckets(self):
            return {"Buckets": []}

    class FakeSession:
        def client(self, svc, region_name=None):
            return FakeAWSClient(svc)

    outcome = AWSDiscoveryService().collect_into_memory(
        aws_session=FakeSession(),
        account_id="596540794996",
        region="ap-south-1",
    )
    rds_res = next(r for r in outcome.resources if r["resource_type"] == "aws_rds_instance")
    assert rds_res["configuration"]["subnet_ids"] == ["subnet-rds-a", "subnet-rds-b"]
    assert rds_res["configuration"]["vpc_id"] == "vpc-rds"

    models = [
        _make_resource(r["resource_type"], r["resource_id"], r["resource_name"], r["configuration"])
        for r in outcome.resources
    ]
    topo = build_snapshot_graph(models)
    rds_targets = {e["target"] for e in topo["edges"] if e["source"] == "aws_rds_instance.prod-pg"}
    assert rds_targets == {
        "aws_vpc.vpc-rds",
        "aws_subnet.subnet-rds-a",
        "aws_subnet.subnet-rds-b",
        "aws_security_group.db-sg",
    }


def test_case_e_iam_roles_do_not_create_artificial_network_dependencies():
    vpc = _make_resource("aws_vpc", "vpc-1", "vpc-1", {"id": "vpc-1"})
    ec2 = _make_resource("aws_instance", "i-1", "web-1", {"id": "i-1", "vpc_id": "vpc-1"})
    role = _make_resource(
        "aws_iam_role",
        "AROA1",
        "AccountFullAccessRole",
        {"id": "AROA1", "arn": "arn:aws:iam::596540794996:role/AccountFullAccessRole"},
        region="global",
    )

    topo = build_snapshot_graph([vpc, ec2, role])
    role_edges = [e for e in topo["edges"] if "AccountFullAccessRole" in e["source"] or "AccountFullAccessRole" in e["target"]]
    assert role_edges == []
    assert topo["connected_components"] == 2


def test_case_f_and_g_deduplication_direction_and_cycle_detection():
    vpc = _make_resource("aws_vpc", "vpc-1", "vpc-1", {"id": "vpc-1"})
    sub = _make_resource(
        "aws_subnet",
        "subnet-1",
        "subnet-1",
        {"id": "subnet-1", "vpc_id": "vpc-1", "vpc_ids": ["vpc-1"]},
    )
    persisted_rel = ResourceRelationship(
        id=uuid.uuid4(),
        source_resource_id=sub.id,
        target_resource_id=vpc.id,
        relationship_type="explicit_vpc_id",
        weight=1.5,
    )

    topo = build_snapshot_graph([vpc, sub], relationships=[persisted_rel])
    assert topo["metrics"]["edge_count"] == 1
    edge = topo["edges"][0]
    assert edge["source"] == "aws_subnet.subnet-1"
    assert edge["target"] == "aws_vpc.vpc-1"
    assert edge["is_inferred"] is False

    node_by_id = {n["id"]: n for n in topo["nodes"]}
    assert node_by_id["aws_subnet.subnet-1"]["upstream"] == ["aws_vpc.vpc-1"]
    assert node_by_id["aws_vpc.vpc-1"]["downstream"] == ["aws_subnet.subnet-1"]
    assert topo["metrics"]["is_dag"] is True

    # Non-DAG cycle verification
    a = _make_resource("aws_security_group", "sg-a", "sg-a", {"id": "sg-a", "ref": "sg-b"})
    b = _make_resource("aws_security_group", "sg-b", "sg-b", {"id": "sg-b", "ref": "sg-a"})
    cyclic_topo = build_snapshot_graph([a, b])
    assert cyclic_topo["metrics"]["is_dag"] is False


def test_case_h_inferred_relationships_are_clearly_labeled_not_explicit():
    sub = _make_resource("aws_subnet", "subnet-only", "sub-only", {"id": "subnet-only"})
    rds = _make_resource("aws_rds_instance", "db-unlinked", "db-unlinked", {"id": "db-unlinked"})

    topo = build_snapshot_graph([sub, rds])
    assert topo["metrics"]["edge_count"] == 1
    assert topo["explicit_relationships_count"] == 0
    assert topo["inferred_relationships_count"] == 1
    edge = topo["edges"][0]
    assert edge["is_inferred"] is True
    assert edge["relationship"] == "inferred_architectural_dependency"
    assert "Inferred" in edge["label"]


def test_snapshot_source_and_status_serialization():
    live_complete = InfrastructureSnapshot(
        id=uuid.uuid4(),
        name="AWS ap-south-1 (596540794996)",
        version="aws-202612211555",
        description="Live read-only AWS discovery (Account 596540794996, ap-south-1) · Status: completed",
        checksum="a" * 64,
        captured_at=datetime.now(UTC),
        resource_data={"source": "aws_live_discovery", "account_id": "596540794996", "region": "ap-south-1"},
    )
    live_partial = InfrastructureSnapshot(
        id=uuid.uuid4(),
        name="AWS us-east-1 (596540794996)",
        version="aws-202612211537",
        description="Live read-only AWS discovery (Account 596540794996, us-east-1) · Status: partial",
        checksum="b" * 64,
        captured_at=datetime.now(UTC),
        resource_data={"source": "aws_live_discovery", "account_id": "596540794996", "region": "us-east-1"},
    )
    demo = InfrastructureSnapshot(
        id=uuid.uuid4(),
        name="AWS US-East-1 Production Topology",
        version="2026.10",
        description="Demo seeded topology",
        checksum="c" * 64,
        captured_at=datetime.now(UTC),
        resource_data={"environment": "production", "region": "us-east-1"},
    )

    c_dto = _serialize_snapshot_summary(live_complete, 22)
    p_dto = _serialize_snapshot_summary(live_partial, 14)
    d_dto = _serialize_snapshot_summary(demo, 5)

    assert c_dto.source_type == "aws_live_discovery" and c_dto.discovery_status == "completed"
    assert c_dto.account_id == "596540794996" and c_dto.region == "ap-south-1"
    assert p_dto.source_type == "aws_live_discovery" and p_dto.discovery_status == "partial"
    assert d_dto.source_type == "seeded_demo" and d_dto.discovery_status == "demo"

