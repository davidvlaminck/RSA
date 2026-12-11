from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0181(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0181', title='Wetenschappelijke notaties komen niet voor',
                               spreadsheet_id='1GDwzQP9TxQuMDc6_B57tx8ct_gjkoTQhvNQcil5iETo', datasource='PostGIS',
                               persistent_column='G', link_type='eminfra',
                               excel_filename='[RSA] Wetenschappelijke notaties komen niet voor.xlsx',)

        self.report.result_query = r"""
        WITH RECURSIVE attr_paths AS (
            SELECT a.uuid AS asset_uuid, key AS path, value AS val
            FROM assets a, jsonb_each(a.attributes)
            UNION ALL
            SELECT ap.asset_uuid, ap.path || '.' || k.key, k.value
            FROM attr_paths ap
            JOIN LATERAL jsonb_each(ap.val) k ON true
            WHERE jsonb_typeof(ap.val) = 'object'
            UNION ALL
            SELECT ap.asset_uuid, ap.path || '[' || e.idx || ']', e.val
            FROM attr_paths ap
            JOIN LATERAL jsonb_array_elements(ap.val) WITH ORDINALITY AS e(val, idx) ON true
            WHERE jsonb_typeof(ap.val) = 'array'
        )
        SELECT a.uuid AS asset_uuid, at.naam AS assettype, a.naam, a.naampad,
               ap.path AS attribuutnaam, ap.val::text AS attribuutwaarde
        FROM assets a
        LEFT JOIN assettypes at ON a.assettype = at."uuid"
        JOIN attr_paths ap ON ap.asset_uuid = a.uuid
        WHERE a.actief IS TRUE
          AND ap.val::text ~* '^\d{1}.\d*e\+\d+$'
        ORDER BY assettype, naampad, naam
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
