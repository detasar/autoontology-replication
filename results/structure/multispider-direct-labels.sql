BEGIN READ ONLY;
WITH field AS (
  SELECT d.name AS db, s.name AS schema_name, t.name AS table_name,
         c.name AS field_name, c.data_type AS physical_type, t.id AS table_id, c.id AS column_id
  FROM catalog_database d
  JOIN catalog_schema s ON s.database_id=d.id
  JOIN catalog_table t ON t.schema_id=s.id
  JOIN catalog_column c ON c.table_id=t.id
), labels AS (
  SELECT f.column_id, count(*) AS direct_labels,
         count(*) FILTER (WHERE a.datatype IS DISTINCT FROM f.physical_type) AS changed_type_text,
         count(*) FILTER (WHERE a.name IS DISTINCT FROM f.field_name) AS changed_name_text,
         count(*) FILTER (WHERE nullif(btrim(a.description),'') IS NOT NULL) AS described_labels
  FROM field f
  JOIN column__has_attribute p ON p.column_id=f.column_id
  JOIN column_attribute a ON a.id=p.attribute_id AND a.table_id=f.table_id
  JOIN column_attribute__term at ON at.attribute_id=a.id
  JOIN table__term tt ON tt.term_id=at.term_id AND tt.table_id=f.table_id
  GROUP BY f.column_id
)
SELECT jsonb_build_object(
    'read_only', current_setting('transaction_read_only'),
    'catalog_oid', (SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
    'table_term_links', (SELECT count(*) FROM table__term),
    'column_attributes', (SELECT count(*) FROM column_attribute),
    'sql_attributes', (SELECT count(*) FROM sql_attribute),
    'fields', (SELECT jsonb_agg(jsonb_build_object(
          'db', f.db, 'schema', f.schema_name, 'table', f.table_name, 'column', f.field_name,
          'physical_type', f.physical_type,
          'own_term', EXISTS (SELECT 1 FROM table__term tt WHERE tt.table_id=f.table_id),
          'direct_labels', coalesce(l.direct_labels,0),
          'changed_type_text', coalesce(l.changed_type_text,0),
          'changed_name_text', coalesce(l.changed_name_text,0),
          'described_labels', coalesce(l.described_labels,0))
       ORDER BY f.db, f.schema_name, f.table_name, f.field_name)
       FROM field f LEFT JOIN labels l ON l.column_id=f.column_id)
);
ROLLBACK;
