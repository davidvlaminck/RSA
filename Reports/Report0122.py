from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0122(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0122',
                               title='Netwerkpoorten hebben een naam',
                               spreadsheet_id='1kOEWxEfBVrft7bxM3F6YiQrNk3YFRXeZmr2edsvhuwQ',
                               datasource='PostGIS',
                               persistent_column='H',
                               link_type='eminfra_onderdeel',
                               excel_filename='[RSA] Netwerkpoorten hebben een naam.xlsx',)

        self.report.result_query = """
            with cte_attribuutwaarden_netwerkpoort_type as (
                select a.uuid, a.attributes ->> 'Netwerkpoort_type' as waarde
                from assets a
                where a.assettype = '6b3dba37-7b73-4346-a264-f4fe5b796c02'
                  and a.actief = true
                  and a.attributes ? 'Netwerkpoort_type'
            )
            , cte_attribuutwaarden_netwerkpoort_merk as (
                select a.uuid, a.attributes ->> 'Netwerkpoort_merk' as waarde
                from assets a
                where a.assettype = '6b3dba37-7b73-4346-a264-f4fe5b796c02'
                  and a.actief = true
                  and a.attributes ? 'Netwerkpoort_merk'
            )
            select
                a."uuid"
                , a.naam
                , attr_type.waarde as type
                , attr_merk.waarde as merk
                , b.edelta_dossiernummer as bestek_dossiernummer
                , b.edelta_besteknummer  as bestek_besteknummer
                , b.aannemer_naam as bestek_aannemernaam
            from assets a
            left join cte_attribuutwaarden_netwerkpoort_type attr_type on a."uuid" = attr_type.uuid
            left join cte_attribuutwaarden_netwerkpoort_merk attr_merk on a."uuid" = attr_merk.uuid
            left join bestekkoppelingen bk on a.uuid = bk.asset_uuid
            left join bestekken b on bk.bestek_uuid = b."uuid"
            where
                a.actief = true
                and
                a.naam is null
                and
                a.assettype = '6b3dba37-7b73-4346-a264-f4fe5b796c02' -- Netwerkpoort
            order by uuid
            """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
