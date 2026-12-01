from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0234(BaseReport):
    def init_report(self) -> None:
        aql_query = """
        /*
        Elektrische Keuring zonder een HeeftKeuring-relatie
        */
        LET at_elektrische_keuring_key = FIRST(FOR at IN assettypes FILTER at.short_uri == 'onderdeel#ElektrischeKeuring' LIMIT 1 RETURN at._key)
        
        FOR ek IN assets
          FILTER ek.assettype_key == at_elektrische_keuring_key
          FILTER ek.AIMDBStatus_isActief == true
          // FILTER a.toestand in ['in-ontwerp', 'in-gebruik', 'in-opbouw', 'gepland'] // 'overgedragen'
        
          /* ---- Elektrische Keuringen: single traversal, sorted ---- */
          LET bron_assets = (
            FOR v IN 1..1 INBOUND ek heeftkeuring_relaties
              FILTER v.AIMDBStatus_isActief == true
              FILTER v.toestand IN ['in-ontwerp', 'in-gebruik', 'in-opbouw', 'overgedragen', 'gepland']
              SORT v.KeuringObject_keuringsdatum DESC
              RETURN v
          )
          LET bron_assets_aantal = LENGTH(bron_assets)
          FILTER bron_assets_aantal == 0
        
          LET eig_resultaat = ek.ElektrischeKeuring_resultaat != null ? LAST(SPLIT(ek.ElektrischeKeuring_resultaat, '/')) : null
          LET eig_keuringsdatum = ek.KeuringObject_keuringsdatum
          LET eig_bijlage = ek.AbstracteAanvullendeGeometrie_bijlage.DtcDocument_bestandsnaam
        
          SORT ek.AbstracteAanvullendeGeometrie_naam asc
        
          RETURN {
            "assetId.identificator": ek._key,
            "type": ek["@type"],
            "naam": ek.AbstracteAanvullendeGeometrie_naam,
            "isActief": ek.AIMDBStatus_isActief,
            "toestand": ek.toestand,
            "bijlage": eig_bijlage,
            "eig_resultaat": eig_resultaat,
            "eig_keuringsdatum": eig_keuringsdatum,
          }
        """

        self.report = DQReport(name='Report0234',
                               title='Elektrische Keuring zonder HeeftKeuring relatie',
                               datasource='ArangoDB',
                               persistent_column='I',
                               link_type='eminfra',
                               excel_filename='[RSA] Elektrische Keuring zonder HeeftKeuring relatie.xlsx')

        self.report.result_query = aql_query

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
