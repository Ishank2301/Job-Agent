"""Keep original creation times and expose the ORM scrape timestamp."""
from alembic import op

revision = "0005_job_scrape_time"
down_revision = "0004_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS scraped_at timestamp")
    op.execute("UPDATE jobs SET scraped_at = created_at WHERE scraped_at IS NULL")
    op.execute("ALTER TABLE jobs ALTER COLUMN scraped_at SET DEFAULT now()")
    op.execute("ALTER TABLE jobs ALTER COLUMN scraped_at SET NOT NULL")
    op.execute("CREATE INDEX IF NOT EXISTS ix_jobs_scraped_at ON jobs (scraped_at)")


def downgrade() -> None:
    # Leave the timestamp in place so a rolling rollback never drops data.
    pass
