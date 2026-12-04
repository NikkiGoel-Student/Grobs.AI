"""stored full-text column for jobs (search was re-reading every matching description)

Revision ID: 0003_job_search
Revises: 0002_canonical
"""
from alembic import op

revision = "0003_job_search"
down_revision = "0002_canonical"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE jobs ADD COLUMN search tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title,'') || ' ' || coalesce(company,'') || ' ' || coalesce(description,''))) STORED")
    op.execute("CREATE INDEX ix_jobs_search ON jobs USING gin (search)")
    op.execute("DROP INDEX IF EXISTS ix_jobs_fts")


def downgrade():
    op.execute("CREATE INDEX ix_jobs_fts ON jobs USING gin (to_tsvector('english', coalesce(title,'') || ' ' || coalesce(company,'') || ' ' || coalesce(description,'')))")
    op.execute("DROP INDEX IF EXISTS ix_jobs_search")
    op.execute("ALTER TABLE jobs DROP COLUMN search")
