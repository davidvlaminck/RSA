from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0031(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0031',
                               title="Netwerkelementen met gebruik 'L2-switch' hebben een hoortbij relatie naar installatie L2AccesStructuur",
                               spreadsheet_id='1k5uUwLmf5IFVhftY7klBmylWtuEBwP8URjYPMcAB71w',
                               datasource='PostGIS',
                               persistent_column='D',
                               link_type='eminfra_onderdeel',
                               excel_filename='[RSA] L2 Netwerkelementen hebben een HoortBij relatie met een L2AccesStructuur.xlsx',)

        self.report.result_query = """
            -- Netwerkementen met gebruik 'L2-switch' hebben een hoortbij relatie naar installatie L2AccesStructuur
            WITH elementen AS (
                SELECT a.*, a.attributes->>'Netwerkelement_gebruik' as gebruik 
                FROM assets a
                where
                    a.assettype = 'b6f86b8d-543d-4525-8458-36b498333416' -- Netwerkelement
                    AND a.actief = true 
                    and a.attributes->>'Netwerkelement_gebruik' like '%/l2-switch' -- attribuutwaarde gebruik komt overeen met l2-switch (einde van de URI)
                ), 
            relaties AS (
                SELECT assetrelaties.*
                FROM assetrelaties
                    LEFT JOIN assets ON assets.uuid = assetrelaties.doel_asset_uuid AND assets.actief = TRUE AND assets.assettype = '30b571a9-77ef-4289-a458-139882a5e97a' -- L2AccessStructuur
                    left join relatietypes on assetrelaties.relatietype_uuid = relatietypes.uuid 
                WHERE assetrelaties.relatietype_uuid = '812dd4f3-c34e-43d1-88f1-3bcd0b1e89c2') -- HoortBij
            SELECT elementen.uuid, elementen.naam, elementen.gebruik
            FROM elementen
            LEFT JOIN relaties ON elementen.uuid = relaties.bron_asset_uuid
            WHERE relaties.uuid IS NULL;  -- Hoortbij Relatie ontbreekt
            """
    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
