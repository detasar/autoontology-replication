BEGIN READ ONLY;
WITH fk AS (
 SELECT source_column_id AS id FROM column__foreign_key
 UNION
 SELECT target_column_id FROM column__foreign_key
), mapped AS (
 SELECT db.name AS database, c.id, a.attribute_id IS NOT NULL AS linked,
        coalesce(c.name=ANY(t.pk),false) AS is_pk, fk.id IS NOT NULL AS has_fk_endpoint
 FROM catalog_column c
 JOIN catalog_table t ON t.id = c.table_id
 JOIN catalog_schema s ON s.id = t.schema_id
 JOIN catalog_database db ON db.id = s.database_id
 LEFT JOIN column__has_attribute a ON a.column_id = c.id
 LEFT JOIN fk ON fk.id = c.id
), per_db AS (
 SELECT database, count(*) AS physical_columns,
        count(*) FILTER (WHERE linked) AS mapped_columns,
        count(*) FILTER (WHERE NOT linked AND is_pk) AS unlinked_primary_key_columns,
        count(*) FILTER (WHERE NOT linked AND has_fk_endpoint) AS unlinked_fk_endpoint_columns
 FROM mapped
 GROUP BY database
)
SELECT jsonb_pretty(jsonb_build_object(
 'scope', 'Frozen BIRD compiled catalog',
 'synonym_terms', (SELECT count(*) FROM term WHERE coalesce(cardinality(synonyms),0)>0),
 'physical_columns', (SELECT count(*) FROM catalog_column),
 'column_attribute_mappings', (SELECT count(*) FROM column__has_attribute),
 'distinct_columns_mapped', (SELECT count(DISTINCT column_id) FROM column__has_attribute),
 'distinct_attributes_mapped', (SELECT count(DISTINCT attribute_id) FROM column__has_attribute),
 'column_coverage_by_database', (SELECT jsonb_agg(to_jsonb(per_db) ORDER BY database) FROM per_db)
));
ROLLBACK;
