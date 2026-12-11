from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0195(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0195',
                               title='Kast (Legacy) hebben een locatie',
                               spreadsheet_id='1xFCTQpOty0ur3Tgn-rYmHs4jonZkA5l794Neid1kaCw',
                               datasource='PostGIS',
                               persistent_column='H',
                               link_type='eminfra',
                               excel_filename='[RSA] Kast (Legacy) heeft een locatie.xlsx',)

        self.report.result_query = """
        select
            a.uuid
            , a.toestand
            , a.actief
            , a.naam
            , a.notitie
            , (a.tz -> 'toezichter' ->> 'gebruikersnaam') as toezichter_gebruikersnaam
            , a.loc ->> 'geometrie' as geometry
        from assets a
        where
            a.assettype = '10377658-776f-4c21-a294-6c740b9f655e' -- Kast (Legacy)
            and
            a.actief = true
            and
            a.loc ->> 'geometrie' is null
        order by
            a.toestand, (a.tz -> 'toezichter' ->> 'gebruikersnaam') 
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
