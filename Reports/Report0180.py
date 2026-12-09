from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0180(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0180', title='SegmentControllers hun serienummer volgt een bepaalde regex validatie',
                               spreadsheet_id='1CQgzLh1L0qEdVpjRz2NiKnZPkIuphc8BvOk1J8a1q_0', datasource='PostGIS',
                               persistent_column='F', link_type='eminfra',
                               excel_filename='[RSA] SegmentControllers hun serienummer volgt een bepaalde regex validatie.xlsx',)

        self.report.result_query = r"""
        WITH cte_segmentcontroller AS (
            SELECT 
                a.uuid,
                a.naam,
                a.naampad,
                a.attributes->>'Controller_serienummer' AS serienummer
            FROM assets a
            WHERE a.actief IS TRUE 
                AND a.assettype = '6c1883d1-7e50-441a-854c-b53552001e5f'
                AND a.attributes->>'Controller_serienummer' IS NOT NULL
                AND a.attributes->>'Controller_serienummer' !~ '^APS-G3-\d{4}-\d{3}$'
        )
        SELECT *
        FROM cte_segmentcontroller
        ORDER BY naam;
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
