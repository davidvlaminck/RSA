from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0169(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0169',
                               title='Seinbruggen zijn 90 graden geöriënteerd',
                               spreadsheet_id='1nJCGkb1-RbNkU6B7vNMM2p26pbIeToCBVkaD9LSP71Y',
                               datasource='PostGIS',
                               persistent_column='H',
                               excel_filename='[RSA] Seinbruggen zijn 90 graden geöriënteerd.xlsx',
                               )

        self.report.result_query = """
        with cte_asset_seinbrug as (
            select
                a.uuid
                , a.toestand
                , a.naam
                , g.geom
                , case 
                    when st_geometrytype(geom) = 'ST_LineString'
                    then degrees(ST_Azimuth(ST_PointN(geom, 1), ST_PointN(geom, -1)))
                    when st_geometrytype(geom) = 'ST_Polygon'
                    then degrees(ST_Azimuth(ST_PointN(ST_ExteriorRing(geom), 1), ST_PointN(ST_ExteriorRing(geom), 2)))
                end AS orientatie
            from assets a
            left join geometrie g on a.uuid = g.asset_uuid
            where
                a.actief = true
                and 
                a.assettype = '40b2e487-f4b8-48a2-be9d-e68263bab75a'  -- Seinbrug
        )
        -- hoofd query
        -- Filter op de oriëntatie van de eerste twee punten (veelvoud van 90).
        select
            *
            , st_geometrytype(geom) as geometrie_type
            , st_npoints(geom) as n_punten
        from cte_asset_seinbrug
        where
            orientatie::numeric % 90 = 0
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
