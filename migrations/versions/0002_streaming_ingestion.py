"""Streaming ingestion checkpoints, diagnostics, health, and metrics.

Revision ID: 0002_streaming_ingestion
"""

from alembic import op

from shadow_fang.models import (
    CaptureInterface,
    IngestionAdapterState,
    IngestionMetric,
    ParserDiagnostic,
    RecordCorrelation,
    SensorHealth,
)

revision = "0002_streaming_ingestion"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TABLES = (
    IngestionAdapterState.__table__, ParserDiagnostic.__table__,
    CaptureInterface.__table__, SensorHealth.__table__,
    RecordCorrelation.__table__, IngestionMetric.__table__,
)


def upgrade() -> None:
    bind = op.get_bind()
    for table in TABLES:
        table.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(TABLES):
        table.drop(bind=bind, checkfirst=True)
