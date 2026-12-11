from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0235(BaseReport):
    def init_report(self) -> None:
        aql_query = """
        /*
        Rapporteer de assets waarbij 1 van beide leeg is: toezichter of toezichtsgroep
        */
        LET at_bron_key = (FOR at IN assettypes FILTER at.short_uri == 'lgc:installatie#AB' LIMIT 1 RETURN at._key)[0]
        
        LET at_key_hscabine = FIRST(for at in assettypes FILTER at.short_uri == 'onderdeel#HSCabine' LIMIT 1 RETURN at._key)
        LET at_key_lsbord = FIRST(for at in assettypes FILTER at.short_uri == 'onderdeel#Laagspanningsbord'LIMIT 1 RETURN at._key)
        LET at_key_alsb = FIRST(for at in assettypes FILTER at.short_uri == 'onderdeel#ALSB' LIMIT 1 RETURN at._key)
        LET at_key_forfaitaire_aansluiting = FIRST(for at in assettypes FILTER at.short_uri == 'onderdeel#ForfaitaireAansluiting' LIMIT 1 RETURN at._key)
        
        FOR a IN assets
          // filter actieve assets
          FILTER a.AIMDBStatus_isActief == true
          
          // filter op assettypes
          FILTER a.assettype_key in [at_key_hscabine, at_key_lsbord, at_key_alsb, at_key_forfaitaire_aansluiting]
          //LET assettype = DOCUMENT(CONCAT("assettypes/", a.assettype_key))
        
        
          /* ---- Agents: ONE traversal, only 2 roles (toezichter en toezichtsgroep), name resolved inline ---- */
          LET agenten = MERGE(
            FOR v, e IN 1..1 OUTBOUND a betrokkenerelaties
              FILTER e.rol IN ['toezichter', 'toezichtsgroep', 'schadebeheerder']
              LET naam = (v.purl.Agent_naam != null ? v.purl.Agent_naam : v.naam)
              LET key = v._key
              RETURN MERGE(
                (e.rol == 'toezichter' ? {'toezichter': {naam}}: {}),
                (e.rol == 'toezichtsgroep' ? {'toezichtsgroep': {naam}}: {})
              )
          )
          
          // Filter waar de toezichter OF de toezichtsgroep leeg is
          FILTER agenten.toezichter == null OR agenten.toezichtsgroep == null
        
          LET aantal_toezichters = LENGTH(agenten.toezichter)
          LET aantal_toezichtsgroepen = LENGTH(agenten.toezichtsgroep)
        
          RETURN {
            "uuid": a._key,
            "typeURI": a.AIMObject_typeURI,
            "naam": a.AIMNaamObject_naam,
            "naampad": a.NaampadObject_naampad,
            "status": a.AIMDBStatus_isActief,
            "toestand": a.toestand,
            "aantal_toezichters": aantal_toezichters,
            "aantal_toezichtsgroepen": aantal_toezichtsgroepen,
            "toezichter": concat_separator(", ", agenten.toezichter.naam),
            "toezichtsgroep": concat_separator(", ", agenten.toezichtsgroep.naam),
          }
        """

        self.report = DQReport(name='Report0235',
                               title='Combinatie toezichter en toezichtsgroep waarbij minstens een van beide leeg is',
                               datasource='ArangoDB',
                               persistent_column='K',
                               link_type='eminfra',
                               excel_filename='[RSA] Combinatie toezichter en toezichtsgroep waarbij minstens een van beide leeg is.xlsx')

        self.report.result_query = aql_query

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
