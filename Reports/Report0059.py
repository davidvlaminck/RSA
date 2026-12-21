import time
from collections import deque

from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport
from datasources.base import QueryResult

UPS_SHORT_URI = "onderdeel#UPS"


def _client_side_cycle_execute(ds) -> QueryResult:
    """Find all voeding cycles client-side with unbounded depth.

    Loads the edge list and the UPS asset ids, builds the adjacency graph with UPS
    nodes removed, peels acyclic nodes and enumerates the remaining elementary
    cycles (any length), then emits one row per active start node. Because there is
    no traversal depth cap this matches (and is not limited by) the unbounded Cypher
    ``-[:Voedt*]->`` pattern, unlike the capped AQL depth.
    """
    t0 = time.time()
    edges = ds.execute("FOR e IN voedt_relaties RETURN {f: e._from, t: e._to}").rows
    if not edges:
        return QueryResult(keys=["uuid", "naampad", "typeURI", "toestand", "path_loop"], rows=[])

    ups_key = ds.execute(
        f'FOR at IN assettypes FILTER at.short_uri == "{UPS_SHORT_URI}" LIMIT 1 RETURN at._key'
    ).rows[0]
    ups_ids = set(ds.execute(
        f'FOR a IN assets FILTER a.assettype_key == "{ups_key}" RETURN a._id'
    ).rows)

    adj = {}
    rev = {}
    for e in edges:
        f, t = e["f"], e["t"]
        if f in ups_ids or t in ups_ids:
            continue
        adj.setdefault(f, set()).add(t)
        rev.setdefault(t, set()).add(f)
    del edges

    all_nodes = set(adj) | {t for ns in adj.values() for t in ns}
    indeg = {n: 0 for n in all_nodes}
    outdeg = {n: 0 for n in all_nodes}
    for f, ns in adj.items():
        outdeg[f] = len(ns)
        for t in ns:
            indeg[t] += 1

    peeled = set()
    q = deque(n for n in adj if indeg[n] == 0 or outdeg[n] == 0)
    while q:
        n = q.popleft()
        if n in peeled:
            continue
        peeled.add(n)
        for m in adj.get(n, ()):
            indeg[m] -= 1
            if indeg[m] == 0 or outdeg[m] == 0:
                q.append(m)
        for p in rev.get(n, ()):
            outdeg[p] -= 1
            if indeg[p] == 0 or outdeg[p] == 0:
                q.append(p)
    core = {n for n in adj if n not in peeled and indeg[n] > 0 and outdeg[n] > 0}
    adj2 = {n: [m for m in adj.get(n, ()) if m in core] for n in core}
    del adj, rev, indeg, outdeg, peeled

    def canon(c):
        best = c
        for i in range(len(c)):
            rot = c[i:] + c[:i]
            if tuple(rot) < tuple(best):
                best = rot
        return tuple(best)

    cycles = set()
    for s in core:
        stack = [(s, [s], {s})]
        while stack:
            node, path, onpath = stack.pop()
            for m in adj2.get(node, ()):
                if m == s and len(path) >= 2:
                    cycles.add(canon(path))
                elif m not in onpath:
                    stack.append((m, path + [m], onpath | {m}))
    del adj2

    cycle_nodes = [n for c in cycles for n in c]
    fields = {}
    for i in range(0, len(cycle_nodes), 1000):
        ch = cycle_nodes[i:i + 1000]
        lit = ",".join(f"'{x}'" for x in ch)
        q = (f"FOR a IN assets FILTER a._id IN [{lit}] RETURN "
             f"{{id:a._id,key:a._key,naampad:a.AIMNaamObject_naampad,t:a['@type'],"
             f"toestand:a.toestand,active:a.AIMDBStatus_isActief}}")
        for r in ds.execute(q).rows:
            fields[r["id"]] = r

    rows = []
    for c in cycles:
        cl = list(c)
        for x in cl:
            f = fields.get(x)
            if not f or not f["active"]:
                continue
            idx = cl.index(x)
            rot = cl[idx:] + cl[:idx]
            rows.append({
                "uuid": f["key"],
                "naampad": f["naampad"],
                "typeURI": f["t"],
                "toestand": f["toestand"],
                "path_loop": [[fields[n]["key"], fields[n]["t"]] for n in (rot + [rot[0]])],
            })
    return QueryResult(keys=["uuid", "naampad", "typeURI", "toestand", "path_loop"],
                       rows=rows, query_time_seconds=round(time.time() - t0, 2))


class Report0059(BaseReport):
    def init_report(self) -> None:
        aql_query = """
LET ups_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#UPS" LIMIT 1 RETURN at._key)
LET maxDepth = 10

FOR x IN (
  FOR e IN voedt_relaties
    COLLECT from_id = e._from
    FOR a IN assets
      FILTER a._id == from_id
      FILTER a.AIMDBStatus_isActief == true
      FILTER a.assettype_key != ups_key
      FILTER LENGTH(FOR e2 IN voedt_relaties FILTER e2._to == a._id LIMIT 1 RETURN 1) > 0
      RETURN a
)
  FOR v, e, p IN 1..maxDepth OUTBOUND x voedt_relaties
    PRUNE LENGTH(p.edges) > 0 AND (v._id == x._id OR v.assettype_key == ups_key)
    OPTIONS { order: "bfs", uniqueVertices: "none", uniqueEdges: "path" }

    FILTER v._id == x._id
    FILTER LENGTH(p.edges) > 1

    LET path_loop = (FOR n IN p.vertices RETURN [n._key, n["@type"]])

    RETURN DISTINCT {
      uuid: x._key,
      naampad: x.AIMNaamObject_naampad,
      typeURI: x["@type"],
      toestand: x.toestand,
      path_loop: path_loop
    }
        """
        self.report = DQReport(name='report0059',
                               title='Er zijn geen assets die zichzelf direct of indirect voeden (geen lussen in voeding).',
                               spreadsheet_id='15z-3mTVmjg63EepO1uaN5R5dgFARcfiyrRBbXa3TzUQ',
                               datasource='ArangoDB',
                               persistent_column='F',
                               excel_filename='[RSA] Assets met lussen in voeding.xlsx',)

        self.report.result_query = aql_query
        # Primary execution: unbounded client-side cycle detection (see
        # _client_side_cycle_execute) - no depth cap and fast even on the 8GB
        # remote box. The AQL result_query above is the fallback only.
        self.report.result_query_executor = _client_side_cycle_execute

        self.report.cypher_query = """
            MATCH p=(x:Asset {isActief: True})-[:Voedt*]->(x)
            WHERE all(n in nodes(p) WHERE NOT (n:UPSLegacy))
            WITH x, reduce(path_loop = [], n IN nodes(p) | path_loop + [[n.uuid, n.typeURI]]) as path_loop
            RETURN DISTINCT x.uuid AS uuid, x.naampad AS naampad, x.typeURI AS typeURI, x.toestand as toestand, path_loop
        """
    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
