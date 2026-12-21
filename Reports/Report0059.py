from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport
from datasources.base import QueryResult

UPS_SHORT_URI = "onderdeel#UPS"
CHUNK_SIZE = 2000


def _chunked_arango_execute(ds, chunk_size: int = CHUNK_SIZE) -> QueryResult:
    """Execute the cycle-detection AQL in bounded batches of start-nodes.

    A single traversal from all ~14K start-nodes shows superlinear blowup on the
    constrained (8GB) remote server (~>400s vs ~70s batched) while memory stays
    low. Batching start-nodes keeps each query small and fast; results are merged
    and de-duplicated. Each start-node belongs to exactly one batch, so the
    per-node cycle rows are preserved exactly.
    """
    start_q = f"""
LET ups_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "{UPS_SHORT_URI}" LIMIT 1 RETURN at._key)
RETURN {{ids: (FOR e IN voedt_relaties COLLECT from_id = e._from
  FOR a IN assets FILTER a._id == from_id FILTER a.AIMDBStatus_isActief == true
  FILTER a.assettype_key != ups_key
  FILTER LENGTH(FOR e2 IN voedt_relaties FILTER e2._to == a._id LIMIT 1 RETURN 1) > 0
  RETURN a._id)}}
"""
    qr0 = ds.execute(start_q)
    start_ids = qr0.rows[0]["ids"] if qr0.rows else []
    if not start_ids:
        return QueryResult(keys=["uuid", "naampad", "typeURI", "toestand", "path_loop"], rows=[])

    traversal_tpl = """
LET ups_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "{UPS}" LIMIT 1 RETURN at._key)
FOR x IN assets FILTER x._id IN [{ids}]
  FILTER x.AIMDBStatus_isActief == true
  FILTER x.assettype_key != ups_key
  FILTER LENGTH(FOR e2 IN voedt_relaties FILTER e2._to == x._id LIMIT 1 RETURN 1) > 0
  FOR v, e, p IN 1..4 OUTBOUND x voedt_relaties
    PRUNE LENGTH(p.edges) > 0 AND (v._id == x._id OR v.assettype_key == ups_key)
    OPTIONS { order: "bfs", uniqueVertices: "none", uniqueEdges: "path" }
    FILTER v._id == x._id
    FILTER LENGTH(p.edges) > 1
    LET path_loop = (FOR n IN p.vertices RETURN [n._key, n["@type"]])
    RETURN DISTINCT { uuid: x._key, naampad: x.AIMNaamObject_naampad, typeURI: x["@type"], toestand: x.toestand, path_loop: path_loop }
"""
    import json as _json
    rows = []
    total_time = 0.0
    for i in range(0, len(start_ids), chunk_size):
        chunk = start_ids[i:i + chunk_size]
        ids_lit = ",".join(_json.dumps(x) for x in chunk)
        qqr = ds.execute(traversal_tpl.replace("{UPS}", UPS_SHORT_URI).replace("{ids}", ids_lit))
        total_time += qqr.query_time_seconds or 0
        rows.extend(qqr.rows)

    seen = set()
    uniq = []
    for r in rows:
        k = (r.get("uuid"), tuple(tuple(n) for n in (r.get("path_loop") or [])))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return QueryResult(keys=["uuid", "naampad", "typeURI", "toestand", "path_loop"],
                       rows=uniq, query_time_seconds=round(total_time, 2))


class Report0059(BaseReport):
    def init_report(self) -> None:
        aql_query = """
LET ups_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#UPS" LIMIT 1 RETURN at._key)
LET maxDepth = 4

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
        # Execute the heavy traversal in bounded start-node batches (see
        # _chunked_arango_execute) to avoid superlinear blowup on memory-constrained
        # servers; falls back to the single query if the executor is unavailable.
        self.report.result_query_executor = _chunked_arango_execute

        self.report.cypher_query = """
            MATCH p=(x:Asset {isActief: True})-[:Voedt*]->(x)
            WHERE all(n in nodes(p) WHERE NOT (n:UPSLegacy))
            WITH x, reduce(path_loop = [], n IN nodes(p) | path_loop + [[n.uuid, n.typeURI]]) as path_loop
            RETURN DISTINCT x.uuid AS uuid, x.naampad AS naampad, x.typeURI AS typeURI, x.toestand as toestand, path_loop
        """
    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
