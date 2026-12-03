BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
WITH scoped_tables AS (
    SELECT t.id, t.name, t.is_junction_table
    FROM catalog_table t
    JOIN catalog_schema s ON s.id=t.schema_id
    JOIN catalog_database d ON d.id=s.database_id
    WHERE d.name='network_1'
),
inventory AS (
    SELECT t.name, t.is_junction_table,
           (SELECT count(*) FROM table__term r WHERE r.table_id=t.id) AS term_count,
           (SELECT count(*) FROM catalog_column c WHERE c.table_id=t.id) AS column_count,
           (
               SELECT count(DISTINCT c.id)
               FROM catalog_column c
               JOIN column__has_attribute a ON a.column_id=c.id
               WHERE c.table_id=t.id
           ) AS columns_with_semantic_attributes,
           (
               SELECT coalesce(json_agg(json_build_array(c.name,b.name,tgt.name)
                                        ORDER BY c.name,tgt.name,b.name),'[]')
               FROM catalog_column c
               JOIN column__foreign_key f ON f.source_column_id=c.id
               JOIN catalog_column b ON b.id=f.target_column_id
               JOIN catalog_table tgt ON tgt.id=b.table_id
               WHERE c.table_id=t.id
           ) AS declared_links,
           (
               SELECT coalesce(json_agg(json_build_array(c.name,b.name,tgt.name)
                                        ORDER BY c.name,tgt.name,b.name),'[]')
               FROM catalog_column c
               JOIN column__semantic_fk f ON f.column_id=c.id
               JOIN column__has_attribute r ON r.attribute_id=f.attribute_id
               JOIN catalog_column b ON b.id=r.column_id
               JOIN catalog_table tgt ON tgt.id=b.table_id
               WHERE c.table_id=t.id
           ) AS semantic_links,
           (
               SELECT coalesce(json_agg(DISTINCT a.name), '[]')
               FROM sql_attribute a
               JOIN sql_attribute__sql r ON r.attribute_id=a.id
               JOIN sql_query__table q ON q.sql_query_id=r.sql_query_id
               WHERE q.table_id=t.id AND a.source='bridgeTable'
           ) AS bridge_sql_attributes
    FROM scoped_tables t
)
SELECT json_build_object(
    'catalog_oid', (SELECT oid::int FROM pg_database WHERE datname=current_database()),
    'read_only', current_setting('transaction_read_only'),
    'tables', (SELECT json_agg(inventory ORDER BY name) FROM inventory)
)::text;
ROLLBACK;
