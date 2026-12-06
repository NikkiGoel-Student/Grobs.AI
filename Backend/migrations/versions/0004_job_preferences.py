"""job countries and job preferences (Q7.3)

Revision ID: 0004_job_prefs
Revises: 0003_job_search
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0004_job_prefs"
down_revision = "0003_job_search"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("jobs", sa.Column("countries", ARRAY(sa.String(2)), nullable=True))
    op.create_index("ix_jobs_countries", "jobs", ["countries"], postgresql_using="gin")
    op.add_column("user_settings", sa.Column("job_country", sa.String(2), nullable=True))
    op.add_column("user_settings", sa.Column("job_city", sa.String(100), nullable=True))
    op.add_column("user_settings", sa.Column("include_remote", sa.Boolean(), server_default="true", nullable=False))
    # existing listings: countries from their location text (the same function ingestion uses)
    from app.modules.jobs.geo import countries_of
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, location, remote FROM jobs")).fetchall()
    for job_id, location, remote in rows:
        conn.execute(sa.text("UPDATE jobs SET countries = :c WHERE id = :i"), {"c": sorted(countries_of(location or "", bool(remote))), "i": job_id})


def downgrade():
    op.drop_column("user_settings", "include_remote")
    op.drop_column("user_settings", "job_city")
    op.drop_column("user_settings", "job_country")
    op.drop_index("ix_jobs_countries", table_name="jobs")
    op.drop_column("jobs", "countries")
