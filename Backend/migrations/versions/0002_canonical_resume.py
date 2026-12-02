"""canonical resume document, vectors, practice mode, billing state (additive; nothing is dropped)

Revision ID: 0002_canonical
Revises: 0001_baseline
"""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0002_canonical"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

COLUMNS = {
    "resumes": [
        sa.Column("document", sa.Text()), sa.Column("stage", sa.String(), server_default="completed", nullable=False),
        sa.Column("stage_error", sa.Text()), sa.Column("warning", sa.Text()), sa.Column("parser_version", sa.String()),
        sa.Column("processing_ms", sa.Integer()), sa.Column("confirmed_at", sa.DateTime()),
    ],
    "resume_versions": [sa.Column("document", sa.Text())],
    "resume_embeddings": [sa.Column("vector", Vector(384))],
    "jobs": [
        sa.Column("dedupe_key", sa.String()), sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime()), sa.Column("vector", Vector(384)),
    ],
    "interview_questions": [sa.Column("outline", sa.JSON()), sa.Column("bank_id", sa.String()), sa.Column("why", sa.String())],
    "interview_answers": [sa.Column("coverage", sa.JSON()), sa.Column("review", sa.JSON())],
    "users": [sa.Column("email_verified_at", sa.DateTime()), sa.Column("tokens_valid_after", sa.DateTime())],
    "subscription_plans": [sa.Column("code", sa.String()), sa.Column("limits", sa.JSON())],
    "user_subscriptions": [sa.Column("cancel_at_period_end", sa.Boolean(), server_default=sa.false(), nullable=False)],
}
INDEXES = [("ix_resumes_stage", "resumes", "stage"), ("ix_jobs_dedupe_key", "jobs", "dedupe_key"), ("ix_jobs_is_active", "jobs", "is_active"),
           ("ix_jobs_last_seen_at", "jobs", "last_seen_at")]
# (table, column, referred table, on delete): the database cleans up after deletions, also in retired tables
FKS = [("education", "resume_id", "resumes", "CASCADE"), ("experience", "resume_id", "resumes", "CASCADE"), ("projects", "resume_id", "resumes", "CASCADE"),
       ("skills", "resume_id", "resumes", "CASCADE"), ("resume_contents", "resume_id", "resumes", "CASCADE"), ("resume_analyses", "resume_id", "resumes", "CASCADE"),
       ("job_skills", "job_id", "jobs", "CASCADE"), ("job_embeddings", "job_id", "jobs", "CASCADE"), ("job_skills", "skill_id", "skills", "CASCADE"),
       ("job_applications", "resume_id", "resumes", "SET NULL"), ("interview_sessions", "resume_id", "resumes", "SET NULL")]


def upgrade():
    pg = op.get_bind().dialect.name == "postgresql"
    if pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for table, cols in COLUMNS.items():
        for col in cols:
            op.add_column(table, col.copy())
    for name, table, col in INDEXES:
        op.create_index(name, table, [col])
    with op.batch_alter_table("subscription_plans") as batch:
        batch.create_unique_constraint("uq_subscription_plans_code", ["code"])
    op.create_table("resume_corrections",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("resume_id", sa.Integer(), sa.ForeignKey("resumes.id"), nullable=False),
        sa.Column("parsed", sa.Text(), nullable=False), sa.Column("confirmed", sa.Text(), nullable=False),
        sa.Column("share_consent", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime()))
    op.create_index("ix_resume_corrections_resume_id", "resume_corrections", ["resume_id"])
    op.create_table("job_source_runs",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("source", sa.String(), nullable=False), sa.Column("status", sa.String(), nullable=False),
        sa.Column("error", sa.Text()), sa.Column("found", sa.Integer()), sa.Column("added", sa.Integer()), sa.Column("finished_at", sa.DateTime()))
    op.create_index("ix_job_source_runs_source", "job_source_runs", ["source"])
    op.create_index("ix_job_source_runs_finished_at", "job_source_runs", ["finished_at"])
    op.create_table("usage_events",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False), sa.Column("created_at", sa.DateTime()))
    for col in ("user_id", "kind", "created_at"):
        op.create_index(f"ix_usage_events_{col}", "usage_events", [col])
    op.create_table("stripe_events", sa.Column("id", sa.String(), primary_key=True), sa.Column("type", sa.String(), nullable=False),
                    sa.Column("created_at", sa.DateTime()))
    if pg:
        for table, col, ref, rule in FKS:
            op.drop_constraint(f"{table}_{col}_fkey", table, type_="foreignkey")
            op.create_foreign_key(f"{table}_{col}_fkey", table, ref, [col], ["id"], ondelete=rule)
        op.execute("CREATE INDEX ix_jobs_fts ON jobs USING gin (to_tsvector('english', "
                   "coalesce(title,'') || ' ' || coalesce(company,'') || ' ' || coalesce(description,'')))")
        op.execute("CREATE INDEX ix_jobs_vector ON jobs USING hnsw (vector vector_cosine_ops)")


def downgrade():
    pg = op.get_bind().dialect.name == "postgresql"
    if pg:
        op.execute("DROP INDEX IF EXISTS ix_jobs_fts")
        op.execute("DROP INDEX IF EXISTS ix_jobs_vector")
        for table, col, ref, _ in FKS:
            op.drop_constraint(f"{table}_{col}_fkey", table, type_="foreignkey")
            op.create_foreign_key(f"{table}_{col}_fkey", table, ref, [col], ["id"])
    for t in ("stripe_events", "usage_events", "job_source_runs", "resume_corrections"):
        op.drop_table(t)
    for name, table, _ in INDEXES:
        op.drop_index(name, table_name=table)
    with op.batch_alter_table("subscription_plans") as batch:
        batch.drop_constraint("uq_subscription_plans_code", type_="unique")
    for table, cols in COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for col in cols:
                batch.drop_column(col.name)
