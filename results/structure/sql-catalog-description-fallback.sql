BEGIN READ ONLY;
SET LOCAL statement_timeout='10s';
WITH t AS (SELECT d.name db,s.name sn,t.name tn,t.id tid,t.pk FROM catalog_database d JOIN catalog_schema s ON s.database_id=d.id JOIN catalog_table t ON t.schema_id=s.id),
 c AS (SELECT t.*,c.id cid,c.name cn FROM t JOIN catalog_column c ON c.table_id=t.tid),
 p AS (SELECT t.db,t.sn,t.tn,x.n ord,x.pn FROM t CROSS JOIN LATERAL unnest(t.pk) WITH ORDINALITY AS x(pn,n)),
 f AS (SELECT a.db ad,a.sn asn,a.tn atn,a.cn ac,b.db bd,b.sn bsn,b.tn btn,b.cn bc FROM column__foreign_key l JOIN c a ON a.cid=l.source_column_id JOIN c b ON b.cid=l.target_column_id),
 e AS (SELECT c.id,c.name,c.description,c.format,c.sample_values,CASE
 WHEN nullif(btrim(coalesce(c.description,'')),'') IS NOT NULL THEN 'own'
 WHEN EXISTS(SELECT 1 FROM column__has_attribute b JOIN column_attribute a ON a.id=b.attribute_id WHERE b.column_id=c.id AND nullif(btrim(coalesce(a.description,'')),'') IS NOT NULL) THEN 'has_attribute'
 WHEN EXISTS(SELECT 1 FROM column__semantic_fk b JOIN column_attribute a ON a.id=b.attribute_id WHERE b.column_id=c.id AND nullif(btrim(coalesce(a.description,'')),'') IS NOT NULL) THEN 'semantic_fk'
 ELSE 'absent' END origin FROM catalog_column c)
SELECT jsonb_build_object('oid',(select oid::bigint from pg_database where datname=current_database()),'read_only',current_setting('transaction_read_only'),
 'pk',(select jsonb_agg(jsonb_build_array(db,sn,tn,ord,pn) order by db,sn,tn,ord,pn) from p),
 'fk',(select jsonb_agg(jsonb_build_array(ad,asn,atn,ac,bd,bsn,btn,bc) order by ad,asn,atn,ac,bd,bsn,btn,bc) from f),
 'description_origins',(select jsonb_object_agg(origin,n) from (select origin,count(*) n from e group by origin) origins),
 'nonblank_fmt',(select count(*) from e where nullif(btrim(coalesce(format,'')),'') is not null),
 'nonempty_sample_list',(select count(*) from e where sample_values is not null and jsonb_typeof(sample_values::jsonb)='array' and jsonb_array_length(sample_values::jsonb)>0));
ROLLBACK;
