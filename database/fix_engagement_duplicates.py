from database.connection import get_connection


DELETE_DUPLICATE_METRICS_SQL = """
DELETE FROM engagement_metrics old_metric
USING engagement_metrics new_metric
WHERE old_metric.post_id = new_metric.post_id
  AND old_metric.metric_id < new_metric.metric_id;
"""


ADD_UNIQUE_CONSTRAINT_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_engagement_metrics_post'
    ) THEN
        ALTER TABLE engagement_metrics
        ADD CONSTRAINT uq_engagement_metrics_post UNIQUE (post_id);
    END IF;
END $$;
"""


def main() -> None:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(DELETE_DUPLICATE_METRICS_SQL)
            cursor.execute(ADD_UNIQUE_CONSTRAINT_SQL)

    print("Duplicate engagement metrics cleaned and constraint added.")


if __name__ == "__main__":
    main()