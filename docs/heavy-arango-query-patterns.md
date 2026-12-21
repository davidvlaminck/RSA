# Optimizing heavy ArangoDB report queries

Notes for speeding up reports that run large graph traversals / heavy AQL on the
memory-constrained (8 GB) remote ArangoDB. Two patterns are covered:

1. **Start-node chunking** — for heavy AQL reports that must stay in AQL.
2. **Client-side unbounded graph detection** — for cycle/graph reports where you
   need *no depth cap* and the graph fits in memory (what Report0059 now uses).

## Why the naive query blows up

A single AQL traversal from all ~14K start nodes shows **superlinear** growth on the
remote box (identical data, indexes present — this is time/CPU, not RAM):

| Start nodes | Query time (remote) | Peak memory |
|------------:|--------------------:|------------:|
| 200         | 0.9 s               | 0.95 MB     |
| 2,000       | 10.2 s              | 2.5 MB      |
| 4,000       | 28.1 s              | 5.0 MB      |
| 8,000       | 164.9 s             | 9.7 MB      |
| ~14,147     | > 420 s             | ~20 MB      |

Memory stays tiny (~20 MB projected; the box has ~2.9 GB free, swap already in
use). The bottleneck is **CPU/traversal blowup in one big query**, not memory. So a
temp file to "save memory" does not address the real problem — batching the *input*
does.

Related: the remote server runs several processes already (arangod ~3.6 GB, the
RSA report runner, health uvicorn, postgres) with swap in use, so extra CPU bursts
make wall time worse. Keep per-query memory/CPU bursts small.

---

## Pattern 1 — Start-node chunking (for heavy AQL reports)

**When:** the report logic must stay in AQL (server-side filters/joins you don't
want to reimplement), but one traversal from all start nodes is too slow.

**How:** fetch the start-node keys, run the traversal in batches (e.g. 2000 at a
time), merge + dedupe results. Each start node is in exactly one batch, so per-node
rows are preserved exactly.

Reusable helper — `lib/reports/arango_chunking.py::chunked_arango_execute`
(fetch start ids → run traversal per chunk → merge/dedupe → `QueryResult`):

```python
from lib.reports.arango_chunking import chunked_arango_execute

qr = chunked_arango_execute(
    ds,
    start_ids_q="RETURN {ids: (FOR e IN edges COLLECT f=e._from "
                "FOR a IN assets FILTER a._id==f AND <filters> RETURN a._id)}",
    traversal_tpl="FOR x IN assets FILTER x._id IN [{ids}] "
                "<filters> FOR v,e,p IN 1..N OUTBOUND x edges ... RETURN DISTINCT {...}",
    chunk_size=2000,
    key=lambda r: (r["uuid"], tuple(map(tuple, r["path_loop"]))),  # dedupe key
)
```

`traversal_tpl` must contain a literal `{ids}` placeholder (use a plain string,
not an f-string, so the placeholder survives). `key` is optional dedupe
(uuid+path_loop for cycle reports); omit to concatenate.

Wire it into a report via the (backward-compatible) `DQReport.result_query_executor`
hook — if set, `DQReport.run_report` calls `executor(ds)` instead of a single
`ds.execute(result_query)`; if unset it falls back to the normal single query::

    self.report.result_query_executor = lambda ds: chunked_arango_execute(
        ds, start_ids_q=START_Q, traversal_tpl=TRAVERSAL_TPL, chunk_size=2000, key=...)

Validated locally: chunked == single query (17 rows, 0 UPS, correct keys).

**Evidence (remote):** chunking ~14K starts into 8x2000 batches = **65.9 s total**
(d3) vs >420 s single — ~6.5x faster, with per-chunk memory capped ~3.6 MB.
The d4 variant was ~94 s remote.

**When NOT to use:** if the logic is a graph algorithm (cycle enumeration, SCC,
path reconstruction) that is cheaper client-side over the edge list — see Pattern 2.

---

## Pattern 2 — Client-side unbounded graph detection (Report0059)

**When:** you need to find cycles / do graph logic and the **edge list fits in
memory** (Report0059: ~223K edges — small), and you want **unbounded depth** (no
`maxDepth` cap), matching the unbounded Cypher `-[:Voedt*]->`.

`Report0059._client_side_cycle_execute` does:

1. Fetch all `voedt_relaties` edges (`{f, t}`) and the UPS asset `_id` set.
2. Build adjacency, **excluding UPS nodes** (cycles through UPS are invalid).
3. Peel nodes with in-degree 0 or out-degree 0 (O(V+E) via reverse adjacency) →
   the cyclic core (the few nodes that lie on a cycle).
4. Enumerate elementary cycles in the core via DFS per core node, canonicalized
   (O(V+E) peel + tiny enumeration; core is small).
5. Fetch output fields for just the cycle nodes and emit one row per **active**
   start node (rotating the cycle to start there), `path_loop` including the
   closing start node (matches AQL `p.vertices`).

Because there is no depth cap it cannot miss longer cycles. Validated **exactly
equal to AQL depth-15** on local data (17 rows, same cycles/path_loops), and on
remote: **17 rows, 0 UPS, ~14 s** (mostly the 223K edge fetch over the SSH tunnel;
faster over a direct connection). Memory: adjacency over ~223K edges (~hundreds of
MB transient) — bounded and fine vs the AQL blowup, but it does load the edge list
client-side, so it suits graphs small enough to hold in RAM.

**Note:** an early version had an O(V×E) peel (re-scanning adjacency for each
peeled node) taking ~97 s; using reverse adjacency makes the peel O(V+E) (~1 s).

---

## Depth investigation (Report0059)

- The Cypher equivalent is **unbounded** (`-[:Voedt*]->`).
- AQL history: `maxDepth` went **10 → 6 → 4** (the 4 was the local optimization).
- On the current local data, depths **4 through 15 all return the same 17 rows**
  (no cycles deeper than 4), so depth 4 was not losing cycles *today*.
- But capping at 4 is a latent risk vs the unbounded Cypher and older/higher data.
  Resolution: Report0059 now uses the **unbounded client-side** detector (no cap),
  and its AQL fallback keeps `maxDepth = 10`.

If you must stay in AQL and raise depth: chunk the start nodes (Pattern 1) and
raise `maxDepth`, but be aware deeper AQL depth increases per-chunk cost; the
client-side approach avoids the cap entirely when the graph fits in memory.

---

## Which to use (checklist for a heavy report)

- Logic must stay in AQL (server filters/joins), graph fits? → no, stays AQL → **Pattern 1 chunking**.
- Need unbounded depth / cycle enumeration / path reconstruction, edge list fits in RAM → **Pattern 2 client-side**.
- Single small/medium query that is fast → neither, keep it simple.
- Always: keep per-query memory/CPU bursts small on the 8 GB box; avoid running
  several heavy traversals concurrently.

## Remote validation summary (Report0059, d4-equivalent)

| Approach | Local | Remote |
|----------|------:|-------:|
| Original AQL (pre-fix) | 21.4 s (wrong, includes UPS) | killed (HTTP 410 / ERR 1500) |
| AQL d4 single (optimized) | 10.2 s, 17 rows | > 420 s (superlinear) |
| AQL d4 chunked (2000/batch) | 10.3 s, 17 rows (== single) | ~94 s, 17 rows |
| Client-side unbounded (current) | 1.0 s, 17 rows (== AQL d15) | ~14 s, 17 rows, 0 UPS |
