WITH per_relation AS (
  SELECT e.type AS layer,
         e.derived,
         cardinality(coalesce(e.turn_indexes, ARRAY[]::INTEGER[])) AS direct_count,
         (
           SELECT count(*)
           FROM (
             SELECT packet FROM unnest(e.turn_indexes) AS a(packet)
             EXCEPT
             SELECT packet
             FROM unnest(
               coalesce(s.turn_indexes, ARRAY[]::INTEGER[])
               || coalesce(t.turn_indexes, ARRAY[]::INTEGER[])
             ) AS b(packet)
           ) AS extra
         ) AS edge_only_packet_count
  FROM public.conversation_edge AS e
  JOIN public.conversation_node AS s ON s.id = e.source_id
  JOIN public.conversation_node AS t ON t.id = e.target_id
  WHERE e.role <> 'unrelated' AND s.conversation_id = t.conversation_id
)
SELECT layer, derived, count(*) AS relations,
       count(*) FILTER (WHERE direct_count = 0) AS without_direct_citations,
       count(*) FILTER (WHERE edge_only_packet_count > 0) AS with_edge_only_citations,
       sum(edge_only_packet_count) AS distinct_edge_packet_pairs_exclusive_to_edge
FROM per_relation
GROUP BY layer, derived
ORDER BY layer, derived
