from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0179(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0179', title='Assets gelinkt aan bestekken zonder aannemer',
                               spreadsheet_id='1KoN2tfOLSmJJ6OT540hyIwkf3MXX6vrnnLkONS-nIis', datasource='PostGIS',
                               persistent_column='L', link_type='eminfra',
                               excel_filename='[RSA] Assets gelinkt aan bestekken zonder aannemer.xlsx',)

        self.report.result_query = """
with cte_bestek_zonder_aannemer as (
	select uuid as bestek_uuid, edelta_dossiernummer, edelta_besteknummer, aannemer_naam
	from bestekken
	where aannemer_naam is null
)
select
	a."uuid"
	, a.assettype
	, a.toestand
	, a.actief 
	, a.naampad 
	, a.naam
	, a.notitie
	, bk.koppelingstatus
	, b.bestek_uuid
	, b.edelta_dossiernummer
	, b.edelta_besteknummer
	, b.aannemer_naam
from assets a
left join bestekkoppelingen bk on a.uuid = bk.asset_uuid 
left join cte_bestek_zonder_aannemer b on bk.bestek_uuid = b.bestek_uuid
where
	bk.koppelingstatus = 'actief'
	and
	b.bestek_uuid is not null
--	and 
--	a."uuid" = 'af795ae4-33d8-43f5-a5c5-fc5576866d45'
order by b.bestek_uuid, toestand
	    """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
