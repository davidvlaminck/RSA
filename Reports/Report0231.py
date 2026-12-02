from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0231(BaseReport):
    def init_report(self) -> None:
        aql_query = """
        /*
Report0231
Laagspanningsbord heeft een behuizing (Wegkantkast/HSCabine/...)
*/
LET key_laagspanningsbord = FIRST(FOR at IN assettypes FILTER at.short_uri == 'onderdeel#Laagspanningsbord' LIMIT 1 RETURN at._key)

/* Pre-filter all active Laagspanningsborden */
FOR lsbord IN assets
  FILTER lsbord.assettype_key == key_laagspanningsbord
  FILTER lsbord.AIMDBStatus_isActief == true
  FILTER lsbord.toestand IN ['in-gebruik', 'in-ontwerp']

  /* Check if there are NO Bevestiging relationships with the allowed asset types */
  LET bevestiging_assets = (
    FOR v, e IN 1..1 ANY lsbord bevestiging_relaties
      FILTER v.AIMDBStatus_isActief == true
      RETURN {"bevestiging-asset": v._uuid}
  )
  LET aantal_bevestiging_relaties = LENGTH(bevestiging_assets)
  FILTER aantal_bevestiging_relaties == 0

  /* Pre-fetch toezichter and toezichtsgroep in a single traversal */
  LET betrokkenen = (
    FOR v, e IN 1..1 OUTBOUND lsbord betrokkenerelaties
      FILTER e.rol IN ['toezichter', 'toezichtsgroep']
      RETURN { rol: e.rol, agent: v }
  )

  /* Extract toezichter and toezichtsgroep from betrokkenen */
  LET toezichter = FIRST(FOR b IN betrokkenen FILTER b.rol == 'toezichter' RETURN b.agent)
  LET toezichtsgroep = FIRST(FOR b IN betrokkenen FILTER b.rol == 'toezichtsgroep' RETURN b.agent)

  RETURN {
    'uuid': lsbord._key,
	  'naam': lsbord.AIMNaamObject_naam,
	  'naampad': lsbord.NaampadObject_naampad,
 	  'toezichter': toezichter.purl.Agent_naam ? toezichter.purl.Agent_naam : null,
    'toezichtsgroep': toezichtsgroep.purl.Agent_naam ? toezichtsgroep.purl.Agent_naam : null,
  }
        """

        self.report = DQReport(name='Report0231',
                               title='Laagspanningsbord heeft een behuizing',
                               datasource='ArangoDB',
                               persistent_column='F',
                               link_type='eminfra',
                               excel_filename='[RSA] Laagspanningsbord heeft een behuizing.xlsx')

        self.report.result_query = aql_query

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
