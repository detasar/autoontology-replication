-- Compare stored BEAM precedence with the strict-date replay in beam-temporal-chain.json.
-- Run against the verified frozen BEAM catalog. This query returns counts only.
WITH RECURSIVE
dated_events AS (
  SELECT id, conversation_id, occurred_on
  FROM conversation_node
  WHERE occurred_on IS NOT NULL AND 'event' = ANY(kinds)
),
date_pairs AS (
  SELECT a.conversation_id, a.id AS earlier, b.id AS later
  FROM dated_events a
  JOIN dated_events b USING (conversation_id)
  WHERE a.occurred_on < b.occurred_on
),
chain_histories AS (
  SELECT conversation_id
  FROM date_pairs
  GROUP BY conversation_id
  HAVING count(*) > 600
),
adjacent_dates AS (
  SELECT conversation_id, occurred_on,
         lead(occurred_on) OVER (PARTITION BY conversation_id ORDER BY occurred_on) AS next_date
  FROM (SELECT DISTINCT conversation_id, occurred_on FROM dated_events) dates
),
stored_arrows AS (
  SELECT a.conversation_id, e.source_id, e.target_id, e.derived
  FROM conversation_edge e
  JOIN conversation_node a ON a.id = e.source_id
  JOIN conversation_node b ON b.id = e.target_id AND b.conversation_id = a.conversation_id
  WHERE e.type = 'semantic' AND e.role = 'precedes'
),
replayed_rules AS (
  SELECT a.conversation_id, a.id AS source_id, b.id AS target_id
  FROM adjacent_dates d
  JOIN chain_histories h USING (conversation_id)
  JOIN dated_events a ON a.conversation_id = d.conversation_id AND a.occurred_on = d.occurred_on
  JOIN dated_events b ON b.conversation_id = d.conversation_id AND b.occurred_on = d.next_date
  UNION ALL
  SELECT s.conversation_id, s.source_id, s.target_id
  FROM stored_arrows s
  WHERE s.derived AND NOT EXISTS (
    SELECT 1 FROM chain_histories h WHERE h.conversation_id = s.conversation_id
  )
),
networks AS (
  SELECT 'stored' AS variant, conversation_id, source_id, target_id FROM stored_arrows
  UNION ALL
  SELECT 'rules', conversation_id, source_id, target_id FROM stored_arrows WHERE derived
  UNION ALL
  SELECT 'replay', conversation_id, source_id, target_id FROM replayed_rules
),
walks(variant, conversation_id, source_id, target_id) AS (
  SELECT variant, conversation_id, source_id, target_id FROM networks
  UNION
  SELECT w.variant, w.conversation_id, w.source_id, next_arrow.target_id
  FROM walks w
  JOIN networks next_arrow USING (variant, conversation_id)
  WHERE next_arrow.source_id = w.target_id
),
coverage AS (
  SELECT variant, count(*) AS reachable
  FROM walks
  JOIN date_pairs d USING (conversation_id)
  WHERE source_id = d.earlier AND target_id = d.later
  GROUP BY variant
),
additional_rules AS (
  SELECT conversation_id, source_id, target_id FROM replayed_rules
  EXCEPT
  SELECT conversation_id, source_id, target_id FROM stored_arrows WHERE derived
)
SELECT jsonb_build_object(
  'candidate_strict_date_pairs', (SELECT count(*) FROM date_pairs),
  'native_chain_histories', (SELECT count(*) FROM chain_histories),
  'native_rule_arrows', (SELECT count(*) FROM stored_arrows WHERE derived),
  'rule_only_reachable_pairs', (SELECT reachable FROM coverage WHERE variant = 'rules'),
  'native_graph_reachable_pairs', (SELECT reachable FROM coverage WHERE variant = 'stored'),
  'adjacent_dates_alternative_rule_arrows', (SELECT count(*) FROM replayed_rules),
  'additional_alternative_rule_arrows', (SELECT count(*) FROM additional_rules),
  'new_rule_arrows_already_present_as_nonderived', (
    SELECT count(*)
    FROM additional_rules r
    JOIN stored_arrows s USING (conversation_id, source_id, target_id)
    WHERE NOT s.derived
  ),
  'alternative_rule_reachable_pairs', (SELECT reachable FROM coverage WHERE variant = 'replay')
);
