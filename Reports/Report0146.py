from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0146(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0146',
                               title='Dubbele bomen (Oost-Vlaanderen)',
                               spreadsheet_id='19vxyBuwy-JO3U3tCYNmrk2YXBEP8vO51oyGfvfb88sQ',
                               datasource='PostGIS',
                               persistent_column='T',
                               excel_filename='[RSA] Dubbele bomen (Oost-Vlaanderen).xlsx',
                               )

        self.report.result_query = """
with cte_gemeente as (
    select
        a.uuid,
        (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_adres'->>'DtcAdres_gemeente') as naam_gemeente
        , (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_adres'->>'DtcAdres_provincie') as naam_provincie
        , ST_Force2D(g.geom) as geometry
    from assets a
    join geometrie g on a.uuid = g.asset_uuid
    where
        (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_adres'->>'DtcAdres_provincie') = 'Oost-Vlaanderen'
)
, cte_boom AS (
    SELECT
        a.uuid
        , a.toestand
        , a.actief
        , a.naam
        , (a.attributes->>'VegetatieElement_soortnaam') as soortnaam_origineel
        , g.geom as geometry
        , (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_weglocatie'->>'DtcWeglocatie_ident2') as ident2
        , (a.loc->'Locatie_puntlocatie'->'DtcPuntlocatie_weglocatie'->>'DtcWeglocatie_ident8') as ident8
    from assets a
    join geometrie g on a.uuid = g.asset_uuid
    where
        a.assettype = 'cd77f043-dc69-46ae-98a1-da8443ca26bf'
        and
        a.actief = true
        and
        a.toestand = 'in-gebruik'
        and
        g.geom is not null
)
, cte_boom_incl_gemeente as NOT MATERIALIZED (
    select
        boo.*
        , gem.naam_gemeente
        , gem.naam_provincie
    from cte_boom boo
    join cte_gemeente gem on ST_Within(boo.geometry, gem.geometry)
)
-- Main query
select
    b1.uuid as boom1_uuid
    , b1.ident2 as boom1_ident2
    , b1.ident8 as boom1_ident8
    , b1.naam as boom1_naam
    , b1.soortnaam_origineel as boom1_soortnaam_origineel
    , SUBSTRING(b1.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.soortnaamNederlands''\s*:\s*''([^'']*)''') as boom1_soortnaamNederlands
    , SUBSTRING(b1.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.soortnaamWetenschappelijk''\s*:\s*''([^'']*)''') as boom1_soortnaamWetenschappelijk
    , SUBSTRING(b1.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.wetenschappelijkeSoortnaam''\s*:\s*''([^'']*)''') as boom1_wetenschappelijkeSoortnaam
    , st_astext(b1.geometry) as boom1_geometry
    , ROUND(ST_Distance(b1.geometry, b2.geometry)::numeric, 3) as afstand
    , b2.uuid as boom2_uuid
    , b2.ident2 as boom2_ident2
    , b2.ident8 as boom2_ident8
    , b2.naam as boom2_naam
    , b2.soortnaam_origineel as boom2_soortnaam_origineel
    , SUBSTRING(b2.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.soortnaamNederlands''\s*:\s*''([^'']*)''') as boom2_soortnaamNederlands
    , SUBSTRING(b2.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.soortnaamWetenschappelijk''\s*:\s*''([^'']*)''') as boom2_soortnaamWetenschappelijk
    , SUBSTRING(b2.soortnaam_origineel FROM 'DtcVegetatieSoortnaam.wetenschappelijkeSoortnaam''\s*:\s*''([^'']*)''') as boom2_wetenschappelijkeSoortnaam
    , st_astext(b2.geometry) as boom2_geometry
from cte_boom_incl_gemeente b1
inner join cte_boom_incl_gemeente b2 on
    b1.naam_gemeente = b2.naam_gemeente
    and b1.uuid <> b2.uuid
    and ST_DWithin(b1.geometry, b2.geometry, 1)
order by b1.uuid, b2.uuid;
"""

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
