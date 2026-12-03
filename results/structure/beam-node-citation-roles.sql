BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';

WITH packet_roles AS (
    SELECT conversation_id, turn_index,
           CASE
               WHEN length(question) > 0 AND length(answer) = 0 THEN 'user'
               WHEN length(answer) > 0 AND length(question) = 0 THEN 'assistant'
               ELSE 'mixed_or_unspecified'
           END AS source_role
    FROM public.conversation
),
node_roles AS (
    SELECT node.id, node.kinds, count(quoted.idx) AS citations,
           count(packet.turn_index) AS matched_citations,
           coalesce(bool_or(packet.source_role = 'user'), false) AS cites_user,
           coalesce(bool_or(packet.source_role = 'assistant'), false) AS cites_assistant,
           coalesce(bool_or(packet.source_role = 'mixed_or_unspecified'), false) AS cites_other
    FROM conversation_node AS node
    LEFT JOIN LATERAL (
        SELECT DISTINCT idx FROM unnest(node.turn_indexes) AS source(idx)
    ) AS quoted ON true
    LEFT JOIN packet_roles AS packet
        ON packet.conversation_id = node.conversation_id AND packet.turn_index = quoted.idx
    GROUP BY node.id, node.kinds
),
by_kind AS (
    SELECT kind,
           count(*) AS tagged_nodes,
           count(*) FILTER (WHERE cites_user AND NOT cites_assistant AND NOT cites_other) AS user_only,
           count(*) FILTER (WHERE cites_assistant AND NOT cites_user AND NOT cites_other) AS assistant_only,
           count(*) FILTER (WHERE cites_user AND cites_assistant AND NOT cites_other) AS both_roles,
           count(*) FILTER (WHERE cites_other) AS includes_other_role,
           count(*) FILTER (WHERE citations = 0) AS no_citations,
           count(*) FILTER (WHERE citations > matched_citations) AS unmatched_citation_nodes
    FROM node_roles
    CROSS JOIN LATERAL (SELECT DISTINCT kind FROM unnest(kinds) AS kinds(kind)) AS tagged
    GROUP BY kind
)
SELECT jsonb_build_object(
    'nodes', (SELECT count(*) FROM node_roles),
    'histories', (SELECT count(DISTINCT conversation_id) FROM packet_roles),
    'source_packet_roles', (
        SELECT jsonb_object_agg(source_role, n) FROM (
            SELECT source_role, count(*) AS n FROM packet_roles GROUP BY source_role
        ) AS count_by_role
    ),
    'unmatched_node_citations', (SELECT sum(citations - matched_citations) FROM node_roles),
    'database_oid', (SELECT oid::int FROM pg_database WHERE datname=current_database()),
    'read_only', current_setting('transaction_read_only'),
    'by_kind', (SELECT jsonb_agg(to_jsonb(by_kind) ORDER BY kind) FROM by_kind)
)::text;
ROLLBACK;

