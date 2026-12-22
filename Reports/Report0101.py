import time
from functools import cmp_to_key

from datasources.base import QueryResult
from lib.reports.arango_chunking import chunked_arango_execute
from lib.reports.BaseReport import BaseReport
from lib.reports.DQReport import DQReport

CHUNK_SIZE = 1000

RESULT_COLUMNS = [
    "uuid", "installatie", "naampad", "actief", "toestand",
    "adres_gemeente", "adres_provincie", "indienstdatum", "uitdienstdatum",
    "vplan_nr", "vplan_nr_kort", "commentaar", "edeltadossiernummer",
    "aannemernaam", "tien_jaar_oud", "dataconflicten",
]

FALLBACK_AQL_QUERY = """
/* Report0101 - Vplan koppelingen (migrated to new datamodel) */
LET vr1_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#Verkeersregelaar" LIMIT 1 RETURN at._key)
LET vr2_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#ITSapp" LIMIT 1 RETURN at._key)
LET hv_key = FIRST(FOR rt IN relatietypes FILTER rt.short == "HeeftVPlan" LIMIT 1 RETURN rt._key)

FOR a IN assets
  FILTER a.assettype_key == vr1_key OR a.assettype_key == vr2_key

  LET hv_rels = (
    FOR rel IN assetrelaties
      FILTER rel.relatietype_key == hv_key AND rel._from == a._id
      RETURN rel
  )

  FILTER (LENGTH(hv_rels) > 0 AND a.AIMDBStatus_isActief == false) OR a.AIMDBStatus_isActief == true

  LET active_bestekken = (
    FOR bk IN bestekkoppelingen
      FILTER bk._from == a._id
        AND CONTAINS(bk.DtcBestekkoppeling_status, "/actief")
      LET b = DOCUMENT(bk._to)
      FILTER b != null
      RETURN {
          dossiernummer: b.eDeltaDossiernummer,
          besteknummer: b.eDeltaBesteknummer,
          aannemer: b.aannemerNaam
      }
  )

  LET adres_json = (a.loc && a.loc.Locatie_puntlocatie && a.loc.Locatie_puntlocatie.DtcPuntlocatie_adres) ? a.loc.Locatie_puntlocatie.DtcPuntlocatie_adres : null
  LET provincie = adres_json && adres_json.DtcAdres_provincie ? adres_json.DtcAdres_provincie : null
  LET gemeente = adres_json && adres_json.DtcAdres_gemeente ? adres_json.DtcAdres_gemeente : null

  FOR rel IN (LENGTH(hv_rels) > 0 ? hv_rels : [null])
    FILTER rel != null OR a.AIMDBStatus_isActief == true

    LET vplan = rel != null ? DOCUMENT(rel._to) : null

    FOR ds IN (rel != null && rel['HeeftVPlan_dienstdatum'] != null && LENGTH(rel['HeeftVPlan_dienstdatum']) > 0 ? rel['HeeftVPlan_dienstdatum'] : [null])
      FOR bk IN (LENGTH(active_bestekken) > 0 ? active_bestekken : [null])
        LET indienst = ds != null ? ds.DtcDienstdatum_indienstname : null
        LET uitdienst = ds != null ? ds.DtcDienstdatum_uitdienstname : null

        LET uitdienstdatum_formatted =
          (indienst != null && uitdienst == null && LEFT(indienst, 10) <= DATE_NOW()) ? "in dienst" :
          (indienst != null && uitdienst != null && DATE_NOW() >= LEFT(indienst, 10) && DATE_NOW() <= LEFT(uitdienst, 10)) ? "in dienst" :
          (uitdienst != null ? LEFT(uitdienst, 10) : null)

        LET tien_jaar_oud = (uitdienst == null && indienst != null && DATE_DIFF(LEFT(indienst, 10), DATE_NOW(), "years") >= 10)

        LET dataconflicten = (
          (vplan == null && a.AIMDBStatus_isActief == true && a.toestand == "in-gebruik") OR
          (uitdienst == null && vplan != null && a.AIMDBStatus_isActief == true && a.toestand NOT IN ["in-gebruik", "overgedragen"]) OR
          ((provincie == null || a.geometry == null) && a.AIMDBStatus_isActief == true)
        )

        SORT a.AIMDBStatus_isActief DESC, a.NaampadObject_naampad ASC, indienst DESC

        RETURN {
          uuid: a._key,
          installatie: REGEX_MATCHES(a.NaampadObject_naampad, '^[^/]{1,10}', false)[0],
          naampad: a.NaampadObject_naampad,
          actief: a.AIMDBStatus_isActief,
          toestand: a.toestand,
          adres_gemeente: gemeente,
          adres_provincie: provincie,
          indienstdatum: LEFT(indienst, 10),
          uitdienstdatum: uitdienstdatum_formatted,
          vplan_nr: vplan != null ? vplan.VPlan_plannummer : null,
          vplan_nr_kort: vplan != null ? LEFT(vplan.VPlan_plannummer, 7) : null,
          commentaar: ds != null ? ds.DtcDienstdatum_commentaar : null,
          edeltadossiernummer: bk.dossiernummer,
          aannemernaam: bk.aannemer,
          tien_jaar_oud: tien_jaar_oud,
          dataconflicten: dataconflicten
        }
"""

_START_IDS_Q = """
RETURN {ids: (
  LET vr1 = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#Verkeersregelaar" LIMIT 1 RETURN at._key)
  LET vr2 = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#ITSapp" LIMIT 1 RETURN at._key)
  FOR a IN assets
    FILTER a.assettype_key == vr1 OR a.assettype_key == vr2
    RETURN a._id
)}
"""

_TRAVERSAL_TPL = """
LET vr1_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#Verkeersregelaar" LIMIT 1 RETURN at._key)
LET vr2_key = FIRST(FOR at IN assettypes FILTER at.short_uri == "onderdeel#ITSapp" LIMIT 1 RETURN at._key)
LET hv_key = FIRST(FOR rt IN relatietypes FILTER rt.short == "HeeftVPlan" LIMIT 1 RETURN rt._key)

FOR a IN assets
  FILTER a._id IN [{ids}]
  FILTER a.assettype_key == vr1_key OR a.assettype_key == vr2_key

  LET hv_rels = (
    FOR rel IN assetrelaties
      FILTER rel.relatietype_key == hv_key AND rel._from == a._id
      RETURN rel
  )

  FILTER (LENGTH(hv_rels) > 0 AND a.AIMDBStatus_isActief == false) OR a.AIMDBStatus_isActief == true

  LET active_bestekken = (
    FOR bk IN bestekkoppelingen
      FILTER bk._from == a._id
        AND CONTAINS(bk.DtcBestekkoppeling_status, "/actief")
      LET b = DOCUMENT(bk._to)
      FILTER b != null
      RETURN {
          dossiernummer: b.eDeltaDossiernummer,
          besteknummer: b.eDeltaBesteknummer,
          aannemer: b.aannemerNaam
      }
  )

  LET adres_json = (a.loc && a.loc.Locatie_puntlocatie && a.loc.Locatie_puntlocatie.DtcPuntlocatie_adres) ? a.loc.Locatie_puntlocatie.DtcPuntlocatie_adres : null
  LET provincie = adres_json && adres_json.DtcAdres_provincie ? adres_json.DtcAdres_provincie : null
  LET gemeente = adres_json && adres_json.DtcAdres_gemeente ? adres_json.DtcAdres_gemeente : null

  FOR rel IN (LENGTH(hv_rels) > 0 ? hv_rels : [null])
    FILTER rel != null OR a.AIMDBStatus_isActief == true

    LET vplan = rel != null ? DOCUMENT(rel._to) : null

    FOR ds IN (rel != null && rel['HeeftVPlan_dienstdatum'] != null && LENGTH(rel['HeeftVPlan_dienstdatum']) > 0 ? rel['HeeftVPlan_dienstdatum'] : [null])
      FOR bk IN (LENGTH(active_bestekken) > 0 ? active_bestekken : [null])
        LET indienst = ds != null ? ds.DtcDienstdatum_indienstname : null
        LET uitdienst = ds != null ? ds.DtcDienstdatum_uitdienstname : null

        LET uitdienstdatum_formatted =
          (indienst != null && uitdienst == null && LEFT(indienst, 10) <= DATE_NOW()) ? "in dienst" :
          (indienst != null && uitdienst != null && DATE_NOW() >= LEFT(indienst, 10) && DATE_NOW() <= LEFT(uitdienst, 10)) ? "in dienst" :
          (uitdienst != null ? LEFT(uitdienst, 10) : null)

        LET tien_jaar_oud = (uitdienst == null && indienst != null && DATE_DIFF(LEFT(indienst, 10), DATE_NOW(), "years") >= 10)

        LET dataconflicten = (
          (vplan == null && a.AIMDBStatus_isActief == true && a.toestand == "in-gebruik") OR
          (uitdienst == null && vplan != null && a.AIMDBStatus_isActief == true && a.toestand NOT IN ["in-gebruik", "overgedragen"]) OR
          ((provincie == null || a.geometry == null) && a.AIMDBStatus_isActief == true)
        )

        RETURN {
          uuid: a._key,
          installatie: REGEX_MATCHES(a.NaampadObject_naampad, '^[^/]{1,10}', false)[0],
          naampad: a.NaampadObject_naampad,
          actief: a.AIMDBStatus_isActief,
          toestand: a.toestand,
          adres_gemeente: gemeente,
          adres_provincie: provincie,
          indienstdatum: LEFT(indienst, 10),
          uitdienstdatum: uitdienstdatum_formatted,
          vplan_nr: vplan != null ? vplan.VPlan_plannummer : null,
          vplan_nr_kort: vplan != null ? LEFT(vplan.VPlan_plannummer, 7) : null,
          commentaar: ds != null ? ds.DtcDienstdatum_commentaar : null,
          edeltadossiernummer: bk.dossiernummer,
          aannemernaam: bk.aannemer,
          tien_jaar_oud: tien_jaar_oud,
          dataconflicten: dataconflicten
        }
"""


def _sort_rows(rows):
    """Re-apply the original global ordering across chunks.

    Matches the AQL ``SORT a.AIMDBStatus_isActief DESC, a.NaampadObject_naampad
    ASC, indienst DESC`` (null indienst sorts last).
    """

    def compare(a, b):
        if a["actief"] != b["actief"]:
            return -1 if a["actief"] else 1
        if a["naampad"] != b["naampad"]:
            return -1 if a["naampad"] < b["naampad"] else 1
        ia, ib = a["indienstdatum"], b["indienstdatum"]
        if ia is None and ib is None:
            return 0
        if ia is None:
            return 1
        if ib is None:
            return -1
        if ia != ib:
            return -1 if ia > ib else 1
        return 0

    return sorted(rows, key=cmp_to_key(compare))


def _chunked_execute(ds) -> QueryResult:
    """Run the Report0101 per-asset traversal in bounded start-node batches."""
    t0 = time.time()
    qr = chunked_arango_execute(
        ds,
        start_ids_q=_START_IDS_Q,
        traversal_tpl=_TRAVERSAL_TPL,
        chunk_size=CHUNK_SIZE,
        keys=RESULT_COLUMNS,
    )
    rows = _sort_rows(qr.rows) if qr.rows else []
    return QueryResult(
        keys=RESULT_COLUMNS,
        rows=rows,
        query_time_seconds=round(time.time() - t0, 2),
        last_data_update=qr.last_data_update,
    )


class Report0101(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='Report0101',
                               title='Vplan koppelingen',
                               spreadsheet_id='17gA1IKf5VSF-HslE-C90l2msSNFzCsiakpcn-IlMDtI',
                               datasource='ArangoDB',
                               link_type='eminfra',
                               persistent_column='R',
                               recalculate_cells=[('Dataconflicten', 'A1'), ('>10 jaar oud', 'A1')],
                               excel_filename='[Vplan] Vplan data EM-Infra.xlsx',)

        self.report.result_query = FALLBACK_AQL_QUERY
        self.report.result_query_executor = _chunked_execute

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
