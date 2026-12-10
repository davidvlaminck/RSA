from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0062(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0062',
                               title="Failover assets",
                               spreadsheet_id='1hX4KW6lRgUWb-uhtmdmBVeHUb-7xDs1Mg5sCvMZ-jhA',
                               datasource='PostGIS',
                               persistent_column='L',
                               excel_filename='[RSA] Failover assets.xlsx',)

        self.report.result_query = """
WITH assets_met_aim_id_part AS (
	SELECT assets.uuid, substr(attributes ->> 'aim_id', strpos(attributes ->> 'aim_id', 'identificator')+17) AS aim_id_part 
	FROM assets 
	WHERE assets.actief = true 
	  AND assets.attributes ? 'aim_id'),
assets_met_aim_id AS (
	SELECT uuid, substr(aim_id_part, 0, strpos(aim_id_part, '''')) AS aim_id FROM assets_met_aim_id_part),
failovertypes AS (SELECT * FROM assettypes WHERE uri IN 
    ('https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#ActivityComplex',
    'https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#ElectricityAppurtenance',
    'https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#ElectricityCable',
    'https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#TelecommunicationsAppurtenance',
    'https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#TelecommunicationsCable',
    'https://wegenenverkeer.data.vlaanderen.be/ns/implementatieelement#Pipe'))
SELECT a.uuid, failovertypes.naam, assets_met_aim_id.aim_id, b.uuid as legacy_uuid, b.naampad, b.actief, b.toestand, 
    assettypes."label" AS legacy_afkorting, assettypes.naam AS legacy_type,
    (b.tz ->> 'toezichtgroep')::jsonb ->> 'referentie' AS toezichtgroep, 
    (b.tz ->> 'toezichter')::jsonb ->> 'voornaam' || ' ' || (b.tz ->> 'toezichter')::jsonb ->> 'naam' AS toezichter
FROM failovertypes 
	LEFT JOIN assets a ON a.assettype = failovertypes.uuid AND a.actief = TRUE
	LEFT JOIN assets_met_aim_id ON a.uuid = assets_met_aim_id.uuid
	LEFT JOIN assetrelaties ON a.uuid = assetrelaties.bron_asset_uuid AND assetrelaties.relatietype_uuid = 
	    '812dd4f3-c34e-43d1-88f1-3bcd0b1e89c2' AND assetrelaties.actief = TRUE
	LEFT JOIN assets b ON b.uuid  = assetrelaties.doel_asset_uuid
	LEFT JOIN assettypes ON b.assettype = assettypes.uuid;
"""

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
