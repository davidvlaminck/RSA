from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0186(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0186', title='Bevestigingsrelatie bestaat tussen PTVerwerkingseenheid en PTDemodulatoren',
                               spreadsheet_id='1wZ4Z9wNQG95zK_Bj5Z3d5jsHTfJWC9OrlvWJ4ulhVeM', datasource='PostGIS',
                               persistent_column='N', link_type='eminfra',
                               excel_filename='[RSA] Bevestigingsrelatie bestaat tussen PTVerwerkingseenheid en PTDemodulatoren.xlsx',)

        self.report.result_query = """
            with cte_assets_PT as (
                -- PT: Personentransport
                select
                    -- info over assets
                    a.uuid, a.assettype, at.naam as assettype_naam, a.naam, a.notitie as commentaar
s
                    -- info over bestek
                    , bk.startdatum as bestek_startdatum
                    , bk.einddatum as bestek_einddatum
                    , b.edelta_dossiernummer
                    , b.edelta_besteknummer
                    , b.aannemer_naam
                    -- info over geometry
                    , g.geom as geometry
                from assets a
                left join assettypes at on a.assettype = at.uuid
                left join geometrie g on a.uuid = g.asset_uuid
                left join bestekkoppelingen bk on a.uuid = bk.asset_uuid
                left join bestekken b on bk.bestek_uuid = b.uuid
                where
                    a.actief is true
                    and
                    a.assettype in (
                        '0390242b-4462-436b-bcfa-035f2ee72130', -- PT-verwerkingseenheid
                        'ba1e055e-6a83-4a1a-b613-5e93ecb0baab' -- PT-demodulatoren
                )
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
            )
            -- main query
            /*
             * PT-verwerkingseenheden zonder Bevestiging-relatie naar PR-demodulatoren
             * */
            select
                a1.uuid as "uuid_PT-verwerkingseenheid"
                , a1.assettype_naam
                , a1.naam
                , st_astext(a1.geometry)
                , a2.uuid as "uuid_PT-demodulator"
                , a2.assettype_naam
                , st_astext(a2.geometry)
                , st_distance(a1.geometry, a2.geometry) as afstand_tussen_verwerkingseenheid_en_demodulator
            --    , a1.bestek_startdatum
            --    , a1.bestek_einddatum
            --    , a1.edelta_dossiernummer
                , a1.edelta_besteknummer
                , a1.aannemer_naam
                , a1.asset_versie_context as assetVersie_context
                , a1.asset_versie_versienummer as assetVersie_versienummer
                , a1.asset_versie_timestamp as assetVersie_timestamp
            from cte_assets_PT a1
            left join cte_bevestiging rel on a1.uuid = rel.doel_asset_uuid -- Bevestiging
            left join cte_assets_PT a2 on st_dwithin(a1.geometry, a2.geometry, 100) and a2.assettype = 'ba1e055e-6a83-4a1a-b613-5e93ecb0baab' -- PT-demodulatoren
            where
                a1.assettype = '0390242b-4462-436b-bcfa-035f2ee72130' -- PT-verwerkingseenheid
                and rel.uuid is null
            order by assetversie_context
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
