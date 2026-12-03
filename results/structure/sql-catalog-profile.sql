
BEGIN READ ONLY;
WITH tables AS (
  SELECT d.name AS db, s.name AS schema_name, t.name AS table_name, t.id AS table_id,
         md5(t.description) AS table_description, t.is_junction_table
  FROM catalog_database d
  JOIN catalog_schema s ON s.database_id=d.id
  JOIN catalog_table t ON t.schema_id=s.id
), fields AS (
  SELECT t.db, t.schema_name, t.table_name, t.table_id, c.id AS column_id,
         c.name AS field_name, c.data_type, c.is_unique, c.distinct_ratio, c.is_nullable,
         c.ordinal_position, c.pii_processed, md5(c.description) AS physical_description,
         md5(c.sample_values) AS sample_values, md5(c.distinct_values) AS distinct_values,
         md5(c.format) AS format, length(c.description) AS physical_description_length
  FROM tables t JOIN catalog_column c ON c.table_id=t.table_id
), terms AS (
  SELECT t.db, t.schema_name, t.table_name, m.name AS term_name, length(m.description) AS term_description_length
  FROM tables t JOIN table__term r ON r.table_id=t.table_id JOIN term m ON m.id=r.term_id
), direct AS (
  SELECT f.db, f.schema_name, f.table_name, f.field_name, a.name AS column_label,
         length(a.description) AS attribute_description_length, md5(a.description) AS attribute_description
  FROM fields f
  JOIN column__has_attribute p ON p.column_id=f.column_id
  JOIN column_attribute a ON a.id=p.attribute_id AND a.table_id=f.table_id
  JOIN column_attribute__term at ON at.attribute_id=a.id
  JOIN table__term tt ON tt.term_id=at.term_id AND tt.table_id=f.table_id
)
SELECT jsonb_build_object(
  'read_only', current_setting('transaction_read_only'),
  'catalog_oid', (SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
  'tables', (SELECT jsonb_agg(to_jsonb(t)-'table_id' ORDER BY db,schema_name,table_name) FROM tables t),
  'fields', (SELECT jsonb_agg(to_jsonb(f)-'table_id'-'column_id' ORDER BY db,schema_name,table_name,field_name) FROM fields f),
  'terms', (SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY db,schema_name,table_name,term_name),'[]') FROM terms t),
  'direct', (SELECT coalesce(jsonb_agg(to_jsonb(d) ORDER BY db,schema_name,table_name,field_name,column_label),'[]') FROM direct d)
);
ROLLBACK;
