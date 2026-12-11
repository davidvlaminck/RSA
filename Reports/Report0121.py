from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0121(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0121',
                               title='Netwerkpoorten hebben een unieke naam',
                               spreadsheet_id='1QPnohwuI7ziIFU2wac_9ZbOcJWr20asu4gvsr0t3x3E',
                               datasource='PostGIS',
                               persistent_column='I',
                               link_type='eminfra_onderdeel',
                               excel_filename='[RSA] Netwerkpoorten hebben een unieke naam.xlsx',)

        self.report.result_query = """
                    WITH dubbele_namen AS (
            SELECT a.naam, count(*) AS aantal          
            FROM assets a 
            WHERE a.assettype = '6b3dba37-7b73-4346-a264-f4fe5b796c02' -- Netwerkpoort
                AND a.actief = TRUE
            GROUP BY a.naam
            HAVING count(a.naam) > 1)
        SELECT
            a.uuid
            , a.naam
            , dubbele_namen.aantal
            , a.attributes ->> 'Netwerkpoort_type' AS "type"
            , a.attributes ->> 'Netwerkpoort_merk' AS merk
            , b.edelta_dossiernummer AS bestek_dossiernummer
            , b.edelta_besteknummer  AS bestek_besteknummer
            , b.aannemer_naam AS bestek_aannemernaam
        FROM assets a
            INNER JOIN dubbele_namen ON dubbele_namen.naam = a.naam
            LEFT JOIN bestekkoppelingen bk ON a.uuid = bk.asset_uuid 
            LEFT JOIN bestekken b ON bk.bestek_uuid = b.uuid
        WHERE a.actief = TRUE AND a.assettype = '6b3dba37-7b73-4346-a264-f4fe5b796c02' -- Netwerkpoort
        ORDER BY a.naam;
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
