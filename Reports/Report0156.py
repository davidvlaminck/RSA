from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0156(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0156',
                               title='Assets met dubbele Betrokkene-relatie naar dezelfe rol',
                               spreadsheet_id='19CqxgnN3XzlVv6yIAi7Dh5JEykr0k-YBYNH4q4tcNu0',
                               datasource='PostGIS',
                               persistent_column='G',
                               excel_filename='[RSA] Assets met dubbele Betrokkene-relatie naar dezelfe rol.xlsx',
                               )

        self.report.result_query = """
        -- Assets met meerdere identieke betrokkenerelaties met dezelfe rol
        with cte_asset_met_assettype as (
            select
                a.uuid
                , aty.naam as assettype_naam
            from assets a
            left join assettypes aty on a.assettype = aty.uuid
        )
        -- main query
        select
            b.bron_asset_uuid
            , a.assettype_naam
            , string_agg(b.doel_agent_uuid::text, ';' order by b.doel_agent_uuid) as doeluuid_agent_agg
            , string_agg(agn.naam, ';' order by agn.naam) as agents
            , b.rol
            , count(b.rol) as aantal_rollen
        from betrokkenerelaties b
        left join cte_asset_met_assettype a on b.bron_asset_uuid = a.uuid
        left join agents agn on b.doel_agent_uuid = agn.uuid
        where b.actief = true and b.bron_asset_uuid is not null
        group by b.bron_asset_uuid, b.rol, a.assettype_naam
        having count(b.rol) >= 2
        order by aantal_rollen desc
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
