BEGIN READ ONLY;
SELECT jsonb_pretty(jsonb_build_object(
  'terms', (SELECT count(*) FROM term),
  'column_attributes', (SELECT count(*) FROM column_attribute),
  'column_attribute_term_links', (SELECT count(*) FROM column_attribute__term),
  'sql_attributes', (SELECT count(*) FROM sql_attribute),
  'semantic_foreign_key_links', (SELECT count(*) FROM column__semantic_fk),
  'term_families', (SELECT count(*) FROM term_family),
  'semantic_fk_endpoints', (
    WITH mapped AS (
      SELECT f.column_id AS source_id, a.column_id AS target_id,
             EXISTS (
               SELECT 1 FROM column__foreign_key AS fk
               WHERE fk.source_column_id = f.column_id AND fk.target_column_id = a.column_id
             ) AS declared
      FROM column__semantic_fk AS f
      LEFT JOIN column__has_attribute AS a ON a.attribute_id = f.attribute_id
    )
    SELECT jsonb_build_object(
      'mapped_records', count(*),
      'distinct_endpoints', count(DISTINCT (source_id, target_id)),
      'unmapped', count(*) FILTER (WHERE target_id IS NULL),
      'declared_mappings', count(*) FILTER (WHERE declared),
      'new_mappings', count(*) FILTER (WHERE target_id IS NOT NULL AND NOT declared),
      'physical_distinct', (SELECT count(DISTINCT (source_column_id, target_column_id))
                            FROM column__foreign_key)
    )
    FROM mapped
  ),
  'attribute_examples', (
    SELECT jsonb_agg(to_jsonb(x) ORDER BY x.database, x.physical_table, x.physical_column)
    FROM (
      SELECT d.name AS database, ct.name AS physical_table, c.name AS physical_column,
             t.name AS term, a.name AS attribute, a.datatype AS attribute_type
      FROM catalog_database d
      JOIN catalog_schema s ON s.database_id = d.id
      JOIN catalog_table ct ON ct.schema_id = s.id
      JOIN table__term tt ON tt.table_id = ct.id
      JOIN term t ON t.id = tt.term_id
      JOIN column_attribute__term cat ON cat.term_id = t.id
      JOIN column_attribute a ON a.id = cat.attribute_id
      JOIN column__has_attribute ca ON ca.attribute_id = a.id
      JOIN catalog_column c ON c.id = ca.column_id
      WHERE (d.name = 'card_games' AND ct.name = 'cards'
             AND c.name IN ('isTextless', 'frameVersion', 'uuid'))
         OR (d.name = 'debit_card_specializing' AND ct.name = 'products' AND c.name = 'ProductID')
    ) AS x
  ),
  'bridge_sql_attributes', (
    SELECT jsonb_agg(to_jsonb(x) ORDER BY x.term, x.attribute)
    FROM (
      SELECT t.name AS term, s.name AS attribute, s.expression
      FROM sql_attribute s
      JOIN sql_attribute__term st ON st.attribute_id = s.id
      JOIN term t ON t.id = st.term_id
    ) AS x
  )
));
ROLLBACK;
