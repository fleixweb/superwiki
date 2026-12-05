from __future__ import annotations

from enum import StrEnum


class FieldGroup(StrEnum):
    IDENTITY = "identity"
    ATTRIBUTES = "attributes"
    SPECS_PERFORMANCE = "specs_performance"
    COMMERCIAL = "commercial"
    COMPLIANCE_MARKET = "compliance_market"
    PACKAGING_LOGISTICS = "packaging_logistics"
    SALES_KNOWLEDGE = "sales_knowledge"


class FieldValueType(StrEnum):
    TEXT = "text"
    LONG_TEXT = "long_text"
    NUMBER = "number"
    RANGE = "range"
    BOOLEAN = "boolean"
    SINGLE_SELECT = "single_select"
    MULTI_SELECT = "multi_select"
    DATE = "date"
    STRUCTURED_RECORD = "structured_record"
    IMAGE = "image"
    FILE = "file"
    URL = "url"
    PARAMETER_TABLE = "parameter_table"


class LifecycleStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


class ProductVersionStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class RelationStatus(StrEnum):
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class ProposalStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CONFLICTED = "conflicted"


class AssetScopeType(StrEnum):
    INSTANCE = "instance"
    WEBSITE = "website"
    CHANNEL = "channel"


class CredentialType(StrEnum):
    ADMIN_ACCOUNT = "admin_account"
    WIDGET_KEY = "widget_key"
    AGENT_API_KEY = "agent_api_key"


class TaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ImportJobStatus(StrEnum):
    PROCESSING = "processing"
    REVIEW_REQUIRED = "review_required"
    PUBLISHED = "published"
    FAILED = "failed"
    DELETED = "deleted"


class CandidateReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"
