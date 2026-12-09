from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0183(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0183', title='Teletransmissieverbinding (TT) ODF met meerdere HoortBij-relaties naar een KabelnetToegang',
                               spreadsheet_id='1xrzVWW4K4InhtoDMF3ETxcbZSo1MmyUy4EtbAAoMEmY', datasource='PostGIS',
                               persistent_column='J', link_type='eminfra',
                               excel_filename='[RSA] Teletransmissieverbinding (TT) ODF met meerdere HoortBij-relaties naar een KabelnetToegang.xlsx',)

        self.report.result_query = """
        with 
        cte_assets_TT_ODF as (
            select a.*, ST_AsText(ST_Force2D(ag.geom)) as geometry
            from assets a
            left join public.assets_geometry ag on a.uuid = ag.asset_uuid
            where
                a.naam ~ '.ODF$'
                and
                a.assettype = '8c2c8fb4-9e64-467c-a7a2-a72e9dbcff48'  -- Teletransmissieverbinding (Legacy)
                and 
                a.actief is true
        )
        , cte_relaties_hoortbij as (
            select
                rel.*
            from hoortbij_relaties rel
            where
                rel.actief is true
        )
        , cte_assets_kabelnettoegang as (
            select a.*
            from assets a 
            where
                a.assettype = 'c505b262-fe1f-42cb-970f-7f44487b24ec'  -- Kabelnettoegang
                and 
                a.actief is true
        )
        -- main query
        -- TT_ODF met meer dan 1 HoortBij-relatie
        select
            a.uuid
            , a.toestand
            , a.naampad
            , a.naam
            , a.geometry
            , (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_adres'->>'DtcAdres_gemeente') as gemeente
            , (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_adres'->>'DtcAdres_provincie') as provincie
            , count(a.uuid) as aantal_kabelnettoegangen
            , string_agg(concat('uuid: ', a2.uuid::text, ' naam: ', a2.naam::text), '; ') as kabelnettoegang_info
        from cte_assets_TT_ODF a
        left join cte_relaties_hoortbij rel on a.uuid = rel.doel_asset_uuid
        left join cte_assets_kabelnettoegang a2 on rel.bron_asset_uuid = a2.uuid
        where rel.uuid is not null
        group by a.uuid, a.toestand, a.naampad, a.naam, a.geometry, gemeente, provincie
        having count(a.uuid) > 1
        order by aantal_kabelnettoegangen desc, a.naampad asc
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
