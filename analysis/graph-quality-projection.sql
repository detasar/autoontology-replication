\if :{?scopes_json}
\else
\set scopes_json '[]'
\endif
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
WITH allowed_scopes AS (
    SELECT value AS scope FROM jsonb_array_elements_text(:'scopes_json'::jsonb)
), selected_nodes AS (
    SELECT id, conversation_id AS scope, kinds, occurred_on AS date
    FROM public.conversation_node
    WHERE NOT EXISTS (SELECT 1 FROM allowed_scopes)
       OR conversation_id IN (SELECT scope FROM allowed_scopes)
), selected_edges AS (
    SELECT e.source_id, e.target_id, e.type, e.role, e.derived, e.turn_indexes AS citations
    FROM public.conversation_edge e
    WHERE e.role <> 'unrelated'
      AND (NOT EXISTS (SELECT 1 FROM allowed_scopes)
           OR EXISTS (SELECT 1 FROM selected_nodes n WHERE n.id = e.source_id OR n.id = e.target_id))
), selected_passages AS (
    SELECT conversation_id AS scope, turn_index AS position
    FROM public.conversation
    WHERE NOT EXISTS (SELECT 1 FROM allowed_scopes)
       OR conversation_id IN (SELECT scope FROM allowed_scopes)
)
SELECT json_build_object(
    'nodes', COALESCE((SELECT json_agg(row_to_json(n) ORDER BY n.id) FROM selected_nodes n), '[]'::json),
    'edges', COALESCE((SELECT json_agg(row_to_json(e) ORDER BY e.source_id, e.target_id, e.type, e.role) FROM selected_edges e), '[]'::json),
    'source_coordinates', COALESCE((SELECT json_agg(row_to_json(p) ORDER BY p.scope, p.position) FROM selected_passages p), '[]'::json)
);
COMMIT;
