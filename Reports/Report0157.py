from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0157(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0157',
                               title='Assets zonder geometrie gelinkt aan TV-Proximus Trafiroad (dossier: HVV.089; bestek: 2017-R3-043)',
                               spreadsheet_id='1CZFtjX0ANRfmEXc-6-ElJ-hgRuwY3FdHZBxeiJVKtxE',
                               datasource='PostGIS',
                               persistent_column='D',
                               excel_filename='[RSA] Assets zonder geometrie gelinkt aan TV-Proximus Trafiroad (dossier_ HVV.089_ bestek_ 2017-R3-043).xlsx',
                               )

        self.report.result_query = """
        with cte_bestekkoppeling as (
            select
                bko.asset_uuid
                , bes.e_delta_dossiernummer
            from bestekken bes
            left join bestekkoppelingen bko on bes.uuid = bko.bestek_uuid
            where bes.e_delta_dossiernummer = 'HVV.089'
              and bes.actief = true
        ), cte_assets_no_geom as (
            -- actieve assets zonder geometrie
            select
                a.*
                , at.label as at_label
            from assets a
            left join assettypes at on a.assettype = at.uuid
            left join geometrie g on a.uuid = g.asset_uuid
            left join public.assets_geometry ag on a.uuid = ag.asset_uuid
            where
                a.actief = true 
                and 
                g.geom is null
                and ag.geom is null
        )
        -- hoofd query alle assets
        select
            a.uuid
            , a.at_label
            , b.e_delta_dossiernummer
        from cte_bestekkoppeling b
        inner join cte_assets_no_geom a on b.asset_uuid = a.uuid
        order by a.at_label
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
