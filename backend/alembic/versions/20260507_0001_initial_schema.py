"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-07

Mirrors the legacy Prisma schema (with renamed snake_case columns) so existing
data can be migrated. Uses Postgres-native JSONB for analysis blobs.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("email_verified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("image", sa.String(), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "accounts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("provider_account_id", sa.String(), nullable=False),
        sa.Column("refresh_token", sa.String(), nullable=True),
        sa.Column("access_token", sa.String(), nullable=True),
        sa.Column("expires_at", sa.Integer(), nullable=True),
        sa.Column("token_type", sa.String(), nullable=True),
        sa.Column("scope", sa.String(), nullable=True),
        sa.Column("id_token", sa.String(), nullable=True),
        sa.Column("session_state", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE",
                                name="fk_accounts_user_id_users"),
        sa.UniqueConstraint("provider", "provider_account_id",
                            name="uq_accounts_provider"),
    )
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])

    op.create_table(
        "sessions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("session_token", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE",
                                name="fk_sessions_user_id_users"),
        sa.UniqueConstraint("session_token", name="uq_sessions_session_token"),
    )
    op.create_index("ix_sessions_session_token", "sessions", ["session_token"], unique=True)
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    op.create_table(
        "verification_tokens",
        sa.Column("identifier", sa.String(), primary_key=True),
        sa.Column("token", sa.String(), primary_key=True),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("identifier", "token", name="uq_verification_tokens_identifier"),
    )

    op.create_table(
        "interviews",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=False),
        sa.Column("role_title", sa.String(length=200), nullable=True),
        sa.Column("job_description", sa.Text(), nullable=False),
        sa.Column("room_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("overall_score", sa.Integer(), nullable=True),
        sa.Column("scores", postgresql.JSONB(), nullable=True),
        sa.Column("feedback_summary", sa.Text(), nullable=True),
        sa.Column("feedback", postgresql.JSONB(), nullable=True),
        sa.Column("analysis_error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE",
                                name="fk_interviews_user_id_users"),
        sa.UniqueConstraint("room_name", name="uq_interviews_room_name"),
    )
    op.create_index("ix_interviews_room_name", "interviews", ["room_name"], unique=True)
    op.create_index("ix_interviews_user_id_created_at",
                    "interviews", ["user_id", "created_at"])
    op.create_index("ix_interviews_status", "interviews", ["status"])

    op.create_table(
        "interview_messages",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("interview_id", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(length=200), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["interview_id"], ["interviews.id"], ondelete="CASCADE",
                                name="fk_interview_messages_interview_id_interviews"),
        sa.UniqueConstraint("interview_id", "external_id",
                            name="uq_interview_messages_interview_id"),
    )
    op.create_index("ix_interview_messages_interview_id_timestamp",
                    "interview_messages", ["interview_id", "timestamp"])

    op.create_table(
        "interview_artifacts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("interview_id", sa.String(), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("mime_type", sa.String(length=64), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("egress_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["interview_id"], ["interviews.id"], ondelete="CASCADE",
                                name="fk_interview_artifacts_interview_id_interviews"),
        sa.UniqueConstraint("egress_id", name="uq_interview_artifacts_egress_id"),
    )
    op.create_index("ix_interview_artifacts_interview_id",
                    "interview_artifacts", ["interview_id"])
    op.create_index("ix_interview_artifacts_egress_id",
                    "interview_artifacts", ["egress_id"], unique=True)


def downgrade() -> None:
    op.drop_table("interview_artifacts")
    op.drop_table("interview_messages")
    op.drop_table("interviews")
    op.drop_table("verification_tokens")
    op.drop_table("sessions")
    op.drop_table("accounts")
    op.drop_table("users")
