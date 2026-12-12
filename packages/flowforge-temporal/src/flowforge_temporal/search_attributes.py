"""Custom Search Attribute keys for Flowforge runs (no secrets/PII)."""

from __future__ import annotations

from temporalio.common import (
    SearchAttributeKey,
    SearchAttributePair,
    TypedSearchAttributes,
)

# Keyword SAs — must be registered on the Temporal Namespace (Cloud console / tcld).
TENANT_ID_KEY = SearchAttributeKey.for_keyword("TenantId")
FLOW_ID_KEY = SearchAttributeKey.for_keyword("FlowId")
FLOW_VERSION_KEY = SearchAttributeKey.for_keyword("FlowVersion")

CUSTOM_SEARCH_ATTRIBUTE_KEYS = (
    TENANT_ID_KEY,
    FLOW_ID_KEY,
    FLOW_VERSION_KEY,
)


def run_search_attributes(
    *,
    tenant_id: str,
    flow_id: str,
    flow_version: str,
) -> TypedSearchAttributes:
    """
    Build typed Search Attributes for a Workflow start.

    Only opaque identifiers — never credentials, tokens, or PII.
    """
    if not tenant_id or not flow_id or not flow_version:
        raise ValueError("tenant_id, flow_id, and flow_version are required Search Attributes")
    return TypedSearchAttributes(
        [
            SearchAttributePair(TENANT_ID_KEY, tenant_id),
            SearchAttributePair(FLOW_ID_KEY, flow_id),
            SearchAttributePair(FLOW_VERSION_KEY, flow_version),
        ]
    )
