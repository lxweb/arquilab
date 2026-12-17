"""Archivos de infraestructura a partir del diseño. No se aplican ni consultan una nube."""

from __future__ import annotations

import io
import unicodedata
import zipfile

from app.schemas import Design, DesignNode

TABLE = {
    "app": ("aws_ecs_service", "google_cloud_run_v2_service", "azurerm_container_app", "AWS::ECS::Service", "Microsoft.App/containerApps"),
    "worker": ("aws_ecs_service", "google_cloud_run_v2_service", "azurerm_container_app", "AWS::ECS::Service", "Microsoft.App/containerApps"),
    "db": ("aws_db_instance", "google_sql_database_instance", "azurerm_postgresql_flexible_server", "AWS::RDS::DBInstance", "Microsoft.DBforPostgreSQL/flexibleServers"),
    "cache": ("aws_elasticache_cluster", "google_redis_instance", "azurerm_redis_cache", "AWS::ElastiCache::CacheCluster", "Microsoft.Cache/redis"),
    "queue": ("aws_sqs_queue", "google_pubsub_topic", "azurerm_servicebus_queue", "AWS::SQS::Queue", "Microsoft.ServiceBus/namespaces/queues"),
    "cdn": ("aws_cloudfront_distribution", "google_compute_backend_bucket", "azurerm_cdn_frontdoor", "AWS::CloudFront::Distribution", "Microsoft.Cdn/profiles"),
    "lb": ("aws_lb", "google_compute_url_map", "azurerm_application_gateway", "AWS::ElasticLoadBalancingV2::LoadBalancer", "Microsoft.Network/applicationGateways"),
    "gateway": ("aws_apigatewayv2_api", "google_api_gateway_gateway", "azurerm_api_management", "AWS::ApiGatewayV2::Api", "Microsoft.ApiManagement/service"),
    "model": ("aws_ecs_service", "google_cloud_run_v2_service", "azurerm_container_app", "AWS::ECS::Service", "Microsoft.App/containerApps"),
    "index": ("aws_opensearch_domain", "google_vertex_ai_index", "azurerm_search_service", "AWS::OpenSearchService::Domain", "Microsoft.Search/searchServices"),
    "agent": ("aws_ecs_service", "google_cloud_run_v2_service", "azurerm_container_app", "AWS::ECS::Service", "Microsoft.App/containerApps"),
    "router": ("aws_lb", "google_compute_url_map", "azurerm_application_gateway", "AWS::ElasticLoadBalancingV2::LoadBalancer", "Microsoft.Network/applicationGateways"),
    "predictor": ("aws_ecs_service", "google_cloud_run_v2_service", "azurerm_container_app", "AWS::ECS::Service", "Microsoft.App/containerApps"),
}

SKIP = {"traffic", "external"}
AWS_TF = {
    "ec2": "aws_instance",
    "lambda": "aws_lambda_function",
    "fargate": "aws_ecs_service",
    "rds": "aws_db_instance",
    "elasticache": "aws_elasticache_cluster",
    "sqs": "aws_sqs_queue",
    "dynamodb": "aws_dynamodb_table",
    "cloudfront": "aws_cloudfront_distribution",
    "alb": "aws_lb",
    "apigateway": "aws_apigatewayv2_api",
}
AWS_CFN = {
    "ec2": "AWS::EC2::Instance",
    "lambda": "AWS::Lambda::Function",
    "fargate": "AWS::ECS::Service",
    "rds": "AWS::RDS::DBInstance",
    "elasticache": "AWS::ElastiCache::CacheCluster",
    "sqs": "AWS::SQS::Queue",
    "dynamodb": "AWS::DynamoDB::Table",
    "cloudfront": "AWS::CloudFront::Distribution",
    "alb": "AWS::ElasticLoadBalancingV2::LoadBalancer",
    "apigateway": "AWS::ApiGatewayV2::Api",
}


def _safe(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in folded).strip("_")
    parts = [part for part in cleaned.split("_") if part]
    return "_".join(parts) or "box"


def _slugs(design: Design) -> dict[str, str]:
    used: set[str] = set()
    slugs: dict[str, str] = {}
    for node in _boxes(design):
        base = _safe(node.name)
        slug = base
        if slug in used:
            slug = f"{base}_{_safe(node.id)}"
        used.add(slug)
        slugs[node.id] = slug
    return slugs


def _boxes(design: Design) -> list[DesignNode]:
    return [node for node in design.nodes if node.type not in SKIP and node.type in TABLE]


def _deps(design: Design, node_id: str, slugs: dict[str, str]) -> list[str]:
    return sorted({slugs[edge.target] for edge in design.edges if edge.source == node_id and edge.target in slugs})


def _comment(node: DesignNode) -> str:
    service = f" service={node.service}" if node.service else ""
    return (
        f"replicas={node.config.replicas} capacity_rps={node.config.capacity_rps} "
        f"latency_ms={node.config.latency_ms}{service}"
    )


def _tf_type(node: DesignNode, index: int) -> str:
    if index == 0 and node.service in AWS_TF:
        return AWS_TF[node.service]
    return TABLE[node.type][index]


def terraform(design: Design) -> str:
    lines = [
        "# Punto de partida. No describe red ni identidad.",
        "# AWS, Google Cloud y Azure conviven en este archivo para comparar el mapeo.",
        "",
    ]
    providers = {
        0: ("aws", "hashicorp/aws"),
        1: ("google", "hashicorp/google"),
        2: ("azurerm", "hashicorp/azurerm"),
    }
    for index, (name, source) in providers.items():
        lines.append(f'provider "{name}" {{}}' if index != 2 else 'provider "azurerm" {\n  features {}\n}')
        lines.append("")
    slugs = _slugs(design)
    for node in _boxes(design):
        slug = slugs[node.id]
        deps = _deps(design, node.id, slugs)
        for index, provider in ((0, "aws"), (1, "google"), (2, "azurerm")):
            kind = _tf_type(node, index)
            lines.append(f"# {_comment(node)}")
            lines.append(f'resource "{kind}" "{provider}_{slug}" {{')
            lines.append(f'  name = "{slug}"')
            if node.service == "fargate" or (not node.service and node.type in ("app", "worker", "model", "agent", "predictor")):
                lines.append(f"  desired_count = {max(1, int(node.config.replicas))}")
            if deps:
                targets = []
                for item in deps:
                    target = next(box for box in design.nodes if box.id == item or slugs.get(box.id) == item)
                    targets.append(f"{_tf_type(target, index)}.{provider}_{item}")
                lines.append(f"  depends_on = [{', '.join(targets)}]")
            lines.append("}")
            lines.append("")
    return "\n".join(lines)


def cloudformation(design: Design) -> str:
    lines = ["AWSTemplateFormatVersion: '2010-09-09'", "Description: Punto de partida. Capacidad y latencia van en comentarios.", "Resources:"]
    slugs = _slugs(design)
    for node in _boxes(design):
        slug = slugs[node.id]
        lines.append(f"  {slug}:")
        lines.append(f"    Type: {AWS_CFN.get(node.service, TABLE[node.type][3])}")
        lines.append(f"    # {_comment(node)}")
        deps = _deps(design, node.id, slugs)
        if deps:
            lines.append("    DependsOn:")
            for item in deps:
                lines.append(f"      - {item}")
        lines.append("    Properties:")
        lines.append(f"      Name: {slug}")
        if node.type in ("app", "worker", "model", "agent", "predictor"):
            lines.append(f"      DesiredCount: {max(1, int(node.config.replicas))}")
    if len(lines) == 3:
        lines.append("  {}")
    return "\n".join(lines) + "\n"


def bicep(design: Design) -> str:
    lines = ["// Punto de partida. No crea red ni identidad."]
    slugs = _slugs(design)
    for node in _boxes(design):
        slug = slugs[node.id]
        lines.append(f"// {_comment(node)}")
        lines.append(f"resource {slug} '{TABLE[node.type][4]}@2024-01-01' = {{")
        lines.append(f"  name: '{slug}'")
        deps = _deps(design, node.id, slugs)
        if deps:
            lines.append(f"  dependsOn: [{', '.join(deps)}]")
        if node.type in ("app", "worker", "model", "agent", "predictor"):
            lines.append("  properties: {")
            lines.append(f"    scale: {{ minReplicas: {max(1, int(node.config.replicas))}, maxReplicas: {max(1, int(node.config.replicas))} }}")
            lines.append("  }")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def bundle(design: Design) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("terraform/main.tf", terraform(design))
        archive.writestr("aws/template.yaml", cloudformation(design))
        archive.writestr("azure/main.bicep", bicep(design))
    return buffer.getvalue()
