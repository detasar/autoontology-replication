BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
WITH linked AS (
    SELECT t.id, t.description, c.name AS table_name
    FROM term t
    JOIN table__term r ON r.term_id = t.id
    JOIN catalog_table c ON c.id = r.table_id
),
unlinked AS (
    SELECT d.name AS database, c.name AS table_name
    FROM catalog_table c
    JOIN catalog_schema s ON s.id = c.schema_id
    JOIN catalog_database d ON d.id = s.database_id
    WHERE NOT EXISTS (SELECT 1 FROM table__term r WHERE r.table_id = c.id)
)
SELECT json_build_object(
    'catalog_oid', (SELECT oid::int FROM pg_database WHERE datname=current_database()),
    'read_only', current_setting('transaction_read_only'),
    'terms', (SELECT count(*) FROM term),
    'distinct_terms_with_direct_table_link', (SELECT count(DISTINCT id) FROM linked),
    'distinct_terms_with_exact_placeholder_for_linked_table', (
        SELECT count(DISTINCT id) FROM linked
        WHERE description = 'Business entity represented by table ' || table_name
    ),
    'all_term_descriptions_starting_with_placeholder_text', (
        SELECT count(*) FROM term WHERE description LIKE 'Business entity represented by table %'
    ),
    'tables_without_direct_term_links', (
        SELECT json_agg(unlinked ORDER BY database, table_name) FROM unlinked
    )
)::text;
ROLLBACK;
