"""M3 BYOD schema: enrollments, gateways, credentials, devices.

Revision ID: 0004_m3_byod
Revises: 0003_m2_orchestration
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_m3_byod"
down_revision: Union[str, None] = "0003_m2_orchestration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = (
    "gateway_enrollments",
    "gateways",
    "gateway_credentials",
    "devices",
)


def upgrade() -> None:
    op.add_column("jobs", sa.Column("result_json", postgresql.JSONB(), nullable=True))
    op.create_table(
        "gateway_enrollments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("nonce", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_table(
        "gateways",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("identity_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("service_principals.id"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_version", sa.Text(), nullable=True),
        sa.Column("os_name", sa.Text(), nullable=True),
        sa.Column("capabilities_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "gateway_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("gateway_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("gateways.id"), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_table(
        "devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("gateway_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("gateways.id"), nullable=False),
        sa.Column("device_identifier_hash", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("capabilities_json", postgresql.JSONB(), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("gateway_id", "device_identifier_hash"),
    )
    op.create_index("ix_gateways_tenant_status", "gateways", ["tenant_id", "status"])
    op.create_index("ix_devices_tenant_status", "devices", ["tenant_id", "status"])
    op.create_index("ix_enrollments_tenant_expires", "gateway_enrollments", ["tenant_id", "expires_at"])

    op.execute("DROP POLICY IF EXISTS service_principals_isolation ON service_principals")
    op.execute(
        """
        CREATE POLICY service_principals_isolation ON service_principals
        USING (
          tenant_id::text = current_setting('app.tenant_id', true)
          OR current_setting('app.worker', true) = 'true'
        )
        WITH CHECK (
          tenant_id::text = current_setting('app.tenant_id', true)
          OR current_setting('app.worker', true) = 'true'
        )
        """
    )

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_isolation ON {table}
            USING (
              tenant_id::text = current_setting('app.tenant_id', true)
              OR current_setting('app.worker', true) = 'true'
            )
            WITH CHECK (
              tenant_id::text = current_setting('app.tenant_id', true)
              OR current_setting('app.worker', true) = 'true'
            )
            """
        )

    op.execute("UPDATE tenant_entitlements SET enabled = true WHERE module = 'device'")
    op.execute("UPDATE platform_bootstrap SET schema_label = 'm3' WHERE id = 1")


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
    op.execute("DROP POLICY IF EXISTS service_principals_isolation ON service_principals")
    op.execute(
        """
        CREATE POLICY service_principals_isolation ON service_principals
        USING (tenant_id::text = current_setting('app.tenant_id', true))
        WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true))
        """
    )
    op.drop_table("devices")
    op.drop_table("gateway_credentials")
    op.drop_table("gateways")
    op.drop_table("gateway_enrollments")
    op.drop_column("jobs", "result_json")
    op.execute("UPDATE platform_bootstrap SET schema_label = 'm2' WHERE id = 1")
