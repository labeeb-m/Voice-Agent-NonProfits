"""create nonprofits, calls, verification_results; drop interview tables

Revision ID: ccd707346da6
Revises:
Create Date: 2026-12-23 19:44:41.328071

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "ccd707346da6"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- New schema ---------------------------------------------------------
    op.create_table(
        "nonprofits",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("contact_name", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("operational_status", sa.Boolean(), nullable=True),
        sa.Column("needs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("storage_capacity", sa.Text(), nullable=True),
        sa.Column("receiving_hours", sa.Text(), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_nonprofits_last_attempted_at"), "nonprofits", ["last_attempted_at"], unique=False
    )
    op.create_index(
        op.f("ix_nonprofits_last_verified_at"), "nonprofits", ["last_verified_at"], unique=False
    )

    op.create_table(
        "calls",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nonprofit_id", sa.UUID(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum("queued", "in_progress", "ended", "failed", name="call_status"),
            nullable=False,
        ),
        sa.Column(
            "outcome",
            sa.Enum(
                "completed",
                "wrong_person",
                "callback_requested",
                "voicemail",
                "refused",
                "failed",
                name="call_outcome",
            ),
            nullable=True,
        ),
        sa.Column("transcript", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["nonprofit_id"], ["nonprofits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_calls_nonprofit_id"), "calls", ["nonprofit_id"], unique=False)
    op.create_index(op.f("ix_calls_started_at"), "calls", ["started_at"], unique=False)

    op.create_table(
        "verification_results",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("call_id", sa.UUID(), nullable=False),
        sa.Column("collected_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("field_evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("confidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["call_id"], ["calls.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("call_id"),
    )

    # --- Drop the old interview / coding sandbox tables ---------------------
    # The auth trigger writes into public.users. Drop it first, or new
    # sign-ups will fail after users is gone.
    op.execute("DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users")
    op.execute("DROP FUNCTION IF EXISTS public.handle_new_user()")

    # Drop children before parents so foreign keys do not block the drop.
    op.drop_table("technical_submissions")
    op.drop_table("technical_problems")
    op.drop_table("messages")
    op.drop_table("profiles")
    op.drop_table("sessions")
    op.drop_table("scenarios")
    op.drop_table("users")

    # Old enum types stay behind after their tables are dropped.
    op.execute("DROP TYPE IF EXISTS messagerole")
    op.execute("DROP TYPE IF EXISTS sessionstatus")


def downgrade() -> None:
    # The old interview tables are gone on purpose. Downgrade only removes
    # the new schema.
    op.drop_table("verification_results")
    op.drop_index(op.f("ix_calls_started_at"), table_name="calls")
    op.drop_index(op.f("ix_calls_nonprofit_id"), table_name="calls")
    op.drop_table("calls")
    op.drop_index(op.f("ix_nonprofits_last_verified_at"), table_name="nonprofits")
    op.drop_index(op.f("ix_nonprofits_last_attempted_at"), table_name="nonprofits")
    op.drop_table("nonprofits")

    op.execute("DROP TYPE IF EXISTS call_outcome")
    op.execute("DROP TYPE IF EXISTS call_status")
