from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0203(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0203',
                               title='Kast (Legacy) heeft hoogstens één Laagspanning via de Bevestiging-relatie',
                               spreadsheet_id='1xYdxsueQXhLUm-G6fX8dnKaaltrkApuxeTfjRW_KGJc',
                               datasource='PostGIS',
                               persistent_column='G',
                               link_type='eminfra',
                               excel_filename='[RSA] Kast (Legacy) heeft hoogstens één Laagspanning via de Bevestiging-relatie.xlsx',)

        self.report.result_query = """
        with
        cte_kast as (
            select uuid, naam, naampad from assets where actief is true and assettype = '10377658-776f-4c21-a294-6c740b9f655e'
        ),
        cte_ls as (
            select uuid, naam, naampad from assets where actief is true and assettype = '80fdf1b4-e311-4270-92ba-6367d2a42d47'
        ),
        cte_bevestiging as (
            -- Bevestiging is een bidirectionele relatie,
            -- De tabel dupliceren met omgekeerde bron- en doel-relaties.
            select
                rel1.uuid, rel1.bron_asset_uuid, rel1.doel_asset_uuid
            from assetrelaties rel1
            where rel1.relatietype_uuid = '3ff9bf1c-d852-442e-a044-6200fe064b20'
              and rel1.actief is true
            union
            select
                rel2.uuid, rel2.doel_asset_uuid as bron_asset_uuid, rel2.bron_asset_uuid as doel_asset_uuid
            from assetrelaties rel2
            where rel2.relatietype_uuid = '3ff9bf1c-d852-442e-a044-6200fe064b20'
              and rel2.actief is true
        ),
        cte_kast_ls as (
            select
                k.uuid as k_uuid
                , k.naam as k_naam
                , k.naampad as k_naampad
                , ls.uuid as ls_uuid
                , ls.naam as ls_naam
                , ls.naampad as ls_naampad
            from cte_kast k
            inner join cte_bevestiging rel on k.uuid = rel.bron_asset_uuid
            inner join cte_ls ls on rel.doel_asset_uuid = ls."uuid"  
        ),
        cte_kast_ls_duplicate as (
            select *
            from cte_kast_ls
            where k_uuid in (
                select k_uuid
                from cte_kast_ls
                group by k_uuid
                having count(*) > 1	
            )
        )
        -- main query
        select * from cte_kast_ls_duplicate order by k_uuid
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
