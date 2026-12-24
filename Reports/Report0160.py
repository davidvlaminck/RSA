from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0160(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0160',
                               title='Ontbrekende gegevens installaties Telematica',
                               spreadsheet_id='1VyZLJl1H98VHsVLX-qPCWBlfcvK0EtxMJ5ySiy-1ixI',
                               datasource='PostGIS',
                               persistent_column='K',
                               excel_filename='[RSA] Ontbrekende gegevens installaties Telematica.xlsx',
                               )

        self.report.result_query = """
        WITH records AS ( 
            SELECT a.uuid, naampad, at.label AS "type", a.toestand , 
                CASE WHEN (a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%') AND i.gebruikersnaam IS NULL THEN '1' ELSE '0' END AS zonder_toezichter, 
                CASE WHEN (a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%') AND NOT EXISTS (SELECT 1 FROM bestekkoppelingen WHERE bestekkoppelingen.asset_uuid = a.uuid AND lower(bestekkoppelingen.koppeling_status) = 'actief') THEN '1' ELSE '0' END AS zonder_bestek, 
                CASE WHEN (a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%') AND (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_weglocatie'->>'DtcWeglocatie_ident8') IS NULL THEN '1' ELSE '0' END AS zonder_locatie, 
                CASE WHEN (a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%') AND b.uuid IS NULL THEN '1' ELSE '0' END AS zonder_beheerder, 
                CASE WHEN (a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%') AND NOT EXISTS (SELECT 1 FROM assetrelaties WHERE assetrelaties.doel_asset_uuid = a.uuid AND assetrelaties.relatietype_uuid = '812dd4f3-c34e-43d1-88f1-3bcd0b1e89c2' AND assetrelaties.actief = TRUE)
                    THEN '1' ELSE '0' END AS zonder_voeding, 
                i.gebruikersnaam AS toezichter
            FROM assets a
                LEFT JOIN toezichtgroepen tg ON a.tz->'Toezicht_toezichtgroep'->>'DtcToezichtGroep_naam' = tg.naam
                LEFT JOIN identiteiten i ON a.tz->'Toezicht_toezichter'->>'DtcToezichter_gebruikersnaam' = i.gebruikersnaam
                LEFT JOIN assettypes at ON a.assettype = at.uuid
                LEFT JOIN beheerders b ON a.tz->'Schadebeheerder_schadebeheerder'->>'DtcBeheerder_naam' = b.naam
                 
            WHERE a.actief = TRUE AND at.uri NOT LIKE 'https://grp%' AND a.naampad IS NOT NULL AND a.naampad NOT LIKE 'DA-20%' AND a.naampad NOT LIKE 'WEGEN%' AND tg.naam = 'EMT_TELE' ) 
        SELECT *
        FROM records
        WHERE zonder_toezichter = '1' OR zonder_bestek = '1' OR zonder_locatie = '1' OR zonder_beheerder = '1' OR zonder_voeding = '1';
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
