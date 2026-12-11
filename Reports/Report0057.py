from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0057(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0057',
                               title='Er zijn geen attributen met de waarde -99999.99 (indicatie voor lege waarde).',
                               spreadsheet_id='1aLox-JNzTrwqNzexO6eygpbsUOyqeyy79T6SLUnsLHw',
                               datasource='PostGIS',
                               persistent_column='F',
                               link_type='em-infra',
                               excel_filename='[RSA] Assets met -99999.99.xlsx',)

        self.report.result_query = """
            SELECT a.uuid AS asset_uuid, a.naam AS asset_naam, at.uri AS asset_type_uri, 
                   '-99999.99' AS attribuut_waarde
            FROM assets a
            LEFT JOIN assettypes at ON a.assettype = at.uuid
            WHERE a.actief = TRUE
              AND a.attributes @? '$.** ? (@ == -99999.99 || @ == "-99999.99")'
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
