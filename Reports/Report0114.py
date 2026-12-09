from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0114(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0114',
                               title='EAN Nummer niet als commentaar gedocumenteerd',
                               spreadsheet_id='188xxFUa1uZ8GPgwB9a2c0gtkrdtacg5ft5TkODanatk',
                               datasource='PostGIS',
                               persistent_column='J',
                               link_type='eminfra',
                               excel_filename='[RSA] EAN Nummer niet als commentaar gedocumenteerd.xlsx',)

        self.report.result_query = """
            select
                a."uuid",
                a.naampad,
                at.uri,
                a.actief, 
                a.toestand,
                a.notitie,
                a.tz->'Toezicht_toezichter'->>'DtcToezichter_voornaam' AS voornaam,
                a.tz->'Toezicht_toezichter'->>'DtcToezichter_naam' AS naam, 
                a.tz->'Toezicht_toezichter'->>'DtcToezichter_gebruikersnaam' AS gebruikersnaam 
            from assets a
            left join assettypes at on a.assettype = at."uuid"
            where
                a.actief is true
                and
                a.assettype not in ('92240246-a6b7-49ee-9726-a6d145e79c86')
                and
                a.notitie ~ '54[0-9]{16}'
            order by at.uri, a.uuid
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
