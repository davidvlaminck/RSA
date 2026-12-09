from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0197(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0197',
                               title='Asset (Legacy) heeft een inactieve toezichter',
                               spreadsheet_id='1fyJRTZc_yDiC5h1BRzJvW0AxWJxaSVL5CK5ETbGdXc0',
                               datasource='PostGIS',
                               persistent_column='J',
                               link_type='eminfra',
                               excel_filename='[RSA] Asset (Legacy) heeft een inactieve toezichter.xlsx',)

        self.report.result_query = """
            -- Legacy: identiteiten
            with cte_identiteit_inactief as (
                -- alle inactieve records uit tabel identiteit
                select i.*
                from identiteiten i
                where i.actief is false
            )
            -- main query
            -- test select query
            --select * from cte_identiteit;
            select
                a."uuid" 
                , at.uri
                , a.toestand 
                , a.actief
                , a.naampad 
                , a.naam 
                , a.notitie AS commentaar 
                , i.gebruikersnaam 
                , i.naam || ' ' || i.voornaam as "gebruikersnaam voluit"
            from assets a 
            inner join cte_identiteit_inactief i on a.tz->'Toezicht_toezichter'->>'DtcToezichter_id' = i."uuid"::text
            left join assettypes at on a.assettype = at."uuid" 
            where a.actief is true
            """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
