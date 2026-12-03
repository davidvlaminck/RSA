from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0035(BaseReport):
    def init_report(self) -> None:
        aql_query = """
        LET now   = DATE_NOW()
        LET upper = now + 30 * 24 * 60 * 60 * 1000 /* 30 days in ms */
        
        // Filter eerst bestekkoppelingen waar er een einddatum binnen de 30 dagen valt.
        // return the asset._id
        LET asset_candidates = (
          FOR bk IN bestekkoppelingen
            FILTER bk.status IN ["actief", "toekomstig"]
            LET eind_ts = bk.DtcBestekkoppeling_actiefTot ? DATE_TIMESTAMP(bk.DtcBestekkoppeling_actiefTot) : null
            FILTER eind_ts != null AND eind_ts > now AND eind_ts < upper
            
            LET asset_doc = DOCUMENT(bk._from)
            FILTER asset_doc.AIMDBStatus_isActief == true
            
            RETURN DISTINCT bk._from
        )
        
        // Loop over de kanidaat assets en haal alle bestekken en bestekkoppelingen op
        FOR a in asset_candidates
          LET asset_doc = DOCUMENT(a)
          FOR bestek_doc, rel_bk IN 1..1 OUTBOUND asset_doc bestekkoppelingen
            LET start_ts = rel_bk.DtcBestekkoppeling_actiefVan ? DATE_TIMESTAMP(rel_bk.DtcBestekkoppeling_actiefVan) : null
            LET eind_ts  = rel_bk.DtcBestekkoppeling_actiefTot  ? DATE_TIMESTAMP(rel_bk.DtcBestekkoppeling_actiefTot)  : null
        
            // Groupeer per asset (only the fields we actually need are carried)
            COLLECT bk_from = rel_bk._from INTO group
        
            // Null-first, then ascending; keep only the first element
            LET chosen = FIRST(FOR g IN group SORT g.eind_ts ASC RETURN g)
        
            // Post-aggregation filter
            FILTER chosen.eind_ts != null AND chosen.eind_ts > now AND chosen.eind_ts < upper
        
            LET start_ts_formatted = chosen.start_ts ? DATE_FORMAT(chosen.start_ts, "%d-%m-%y") : null
            LET eind_ts_formatted  = chosen.eind_ts  ? DATE_FORMAT(chosen.eind_ts,  "%d-%m-%y") : null
        
            SORT chosen.bestek_doc.eDeltaDossiernummer asc, eind_ts_formatted desc
        
            RETURN {
              uuid: chosen.asset_doc._key,
              naam: chosen.asset_doc.AIMNaamObject_naam,
              naampad: chosen.asset_doc.NaampadObject_naampad,
              actief: chosen.asset_doc.AIMDBStatus_isActief,
              toestand: chosen.asset_doc.toestand,
              bestekkoppeling_start_datum: start_ts_formatted,
              bestekkoppeling_eind_datum: eind_ts_formatted,
              bestekkoppeling_status: chosen.rel_bk.status,
              bestek_eDeltaBesteknummer: chosen.bestek_doc ? chosen.bestek_doc.eDeltaBesteknummer : null,
              bestek_eDeltaDossiernummer: chosen.bestek_doc ? chosen.bestek_doc.eDeltaDossiernummer : null
            }
          """

        self.report = DQReport(name='Report0035',
                               title="Bestekkoppelingen die bijna vervallen (komende 30 dagen)",
                               datasource='ArangoDB',
                               persistent_column='K',
                               excel_filename='[RSA] Bestekkoppelingen die bijna vervallen (komende 30 dagen).xlsx',)

        self.report.result_query = aql_query

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)