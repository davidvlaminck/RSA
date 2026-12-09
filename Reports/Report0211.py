from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0211(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0211',
                               title='Dubbele niet-gerichte relatie tussen assets',
                               spreadsheet_id='1AztJXPe2irCDmu3dJuRB9TMvCXOrU-y9qnrnFR4vnhg',
                               datasource='PostGIS',
                               persistent_column='F',
                               link_type='eminfra',
                               excel_filename='[RSA] Dubbele niet-gerichte relatie tussen assets.xlsx',)

        self.report.result_query = """
            with rel as (
                select
                    rel.*
                    , case
                        when rel.relatietype_uuid = '3ff9bf1c-d852-442e-a044-6200fe064b20' then 'Bevestiging'
                        when rel.relatietype_uuid = '93c88f93-6e8c-4af3-a723-7e7a6d6956ac' then 'Sturing'
                    end as "relatie"
                from assetrelaties rel
                where rel.relatietype_uuid in (
                    '3ff9bf1c-d852-442e-a044-6200fe064b20'  -- Bevestiging
                    , '93c88f93-6e8c-4af3-a723-7e7a6d6956ac'  -- Sturing
                )
            )
            -- main query
            select
                -- bron asset
                rel1.bron_asset_uuid
                , a1.naam
                -- doel asset
                , rel1.doel_asset_uuid
                , a2.naam
                , rel1.relatie 
            from rel rel1
            inner join rel rel2 on rel1.bron_asset_uuid = rel2.doel_asset_uuid and rel1.doel_asset_uuid = rel2.bron_asset_uuid and rel1.relatietype_uuid = rel2.relatietype_uuid 
            -- koppel info van de assets aan de relatie
            inner join assets a1 on rel1.bron_asset_uuid = a1."uuid" and a1.actief is true 
            inner join assets a2 on rel1.doel_asset_uuid = a2."uuid" and a2.actief is true
            order by rel1.relatie, rel1."bron_asset_uuid";
            """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
