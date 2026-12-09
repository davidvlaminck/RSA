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
            select a.*, st_astext(l.geometry) as geometry, gem.gemeente, gem.provincie
            from assets a
            left join locatie l on a.uuid = l.assetuuid
            left join gemeente gem on st_dwithin(l.geometry, gem.geom, 0)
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
            from assetrelaties rel
            where
                rel.relatietype_uuid = '812dd4f3-c34e-43d1-88f1-3bcd0b1e89c2'  -- HoortBij
                and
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
            , a.gemeente
            , a.provincie
            , count(a.uuid) as aantal_kabelnettoegangen
            , string_agg(concat('uuid: ', a2.uuid::text, ' naam: ', a2.naam::text), '; ') as kabelnettoegang_info
        from cte_assets_TT_ODF a
        left join geometrie g on a.uuid = g.asset_uuid
        left join locatie l on a.uuid = l.assetuuid
        left join cte_relaties_hoortbij rel on a.uuid = rel.doel_asset_uuid
        left join cte_assets_kabelnettoegang a2 on rel.bron_asset_uuid = a2."uuid"
        where rel.uuid is not null
        group by a.uuid, a.toestand, a.naampad, a.naam, a.geometry, a.gemeente, a.provincie
        having count(a.uuid) > 1
        order by aantal_kabelnettoegangen desc, a.naampad asc
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
