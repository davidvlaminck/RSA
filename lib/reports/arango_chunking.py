"""Chunked execution for heavy ArangoDB AQL traversals batched by start-node.

Use when a single traversal from all start-nodes is superlinear on a
memory-constrained server (see docs/heavy-arango-query-patterns.md). Fetch the
start-node ids, run the traversal in bounded batches, merge and optionally
dedupe the rows.

Wire it into a report via the DQReport ``result_query_executor`` hook::

    from lib.reports.arango_chunking import chunked_arango_execute
    self.report.result_query_executor = lambda ds: chunked_arango_execute(
        ds,
        start_ids_q="RETURN {ids: (FOR ... RETURN a._id)}",
        traversal_tpl="FOR x IN assets FILTER x._id IN [{ids}] ...",
        chunk_size=2000,
        key=lambda r: (r["uuid"], tuple(map(tuple, r["path_loop"]))),
    )
"""

import json

from datasources.base import QueryResult


def chunked_arango_execute(ds, start_ids_q, traversal_tpl, chunk_size=2000,
                           key=None, keys=None) -> QueryResult:
    """Execute a per-start-node AQL traversal in batches and merge the rows.

    Args:
        ds: ArangoDB datasource (has .execute).
        start_ids_q: AQL returning a single row with the start ids under "ids"
            (e.g. ``RETURN {ids: (FOR e IN edges COLLECT f=e._from FOR a IN assets
            FILTER a._id==f AND <filters> RETURN a._id)}``).
        traversal_tpl: AQL containing a ``{ids}`` placeholder; replaced per chunk
            with a JSON-quoted list of that chunk's start ids.
        chunk_size: max start ids per batch (default 2000). Lower it if a batch
            still spikes memory/CPU; raise it if batches are fast.
        key: optional callable(row) -> hashable used to dedupe merged rows.
            None keeps all rows (batches are disjoint by start node, so duplicates
            are rare). For cycle reports use the (uuid, path_loop) pair.
        keys: result column names; derived from the first dict row if omitted.

    Returns:
        QueryResult with merged rows and the summed server-side query time.
    """
    start_ids = _extract_ids(ds.execute(start_ids_q))
    if not start_ids:
        return QueryResult(keys=keys or [], rows=[])

    rows, total = [], 0.0
    for i in range(0, len(start_ids), chunk_size):
        chunk = start_ids[i:i + chunk_size]
        ids_lit = ",".join(json.dumps(x) for x in chunk)
        qr = ds.execute(traversal_tpl.replace("{ids}", ids_lit))
        total += qr.query_time_seconds or 0
        rows.extend(qr.rows)

    if key is not None:
        seen, uniq = set(), []
        for r in rows:
            k = key(r)
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        rows = uniq

    if keys is None:
        keys = list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
    return QueryResult(keys=keys, rows=rows, query_time_seconds=round(total, 2))


def _extract_ids(qr) -> list:
    if not qr.rows:
        return []
    r0 = qr.rows[0]
    if isinstance(r0, dict):
        return r0.get("ids") or []
    return list(r0)
