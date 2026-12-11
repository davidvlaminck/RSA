from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0107(BaseReport):
    def init_report(self) -> None:
        self.report = DQReport(name='report0107', title='Geometrie is geldig: in Vlaanderen gelegen',
                               spreadsheet_id='1aUVoYhqKe1k4KwuAyNcfWXkH9uwj1Cls_ufH2j37gNg', datasource='PostGIS',
                               persistent_column='D',
                               excel_filename='[RSA] Geometrie is geldig_ in Vlaanderen gelegen.xlsx',)

        self.report.result_query = """
             WITH cte_vlaanderen_buffered (geom) AS (
                 values(
                     -- buffer rondom Vlaanderen met een 1 km buffer en coordinaten gegeneraliseerd tot op 500 meter.
                     -- Coördinaten afgerond tot op 1 meter.
                     -- Donut holes opgevuld
                     ST_SetSRID(ST_GeomFromText(
                     '
                     MULTIPOLYGON (((255283 156375,251372 156165,249347 159629,245640 159269,242793 159920,241583 161839,242185 162602,246054 163199,248836 165559,250209 165468,250412 164181,251951 162755,254171 163796,257840 164079,259858 159047,257744 155805,255283 156375)),((191308 239032,191562 237245,190762 235711,193230 237903,193705 240930,195732 243149,197109 243079,197697 241388,200076 241143,202195 236153,200094 231918,203976 227241,204332 223900,208209 225008,211724 222733,210983 218359,216952 218475,218146 219932,222814 218631,227361 222782,230483 222126,233958 218140,234145 213881,239769 211651,240854 210240,246782 210707,249352 209095,249620 207395,252204 208384,255055 205421,253839 202760,252139 201774,253413 200878,253435 199182,251521 198080,251198 194964,249364 194304,248771 192731,249753 191400,249156 188368,246893 185377,248284 184539,248598 182909,245954 177820,244421 177460,242705 174267,241765 174289,240801 173118,241355 169771,243926 168117,243699 166091,241350 165847,237979 162475,232671 160518,232488 159183,228865 156629,224058 155982,221397 158506,219730 159027,216606 155586,214379 156555,213130 155431,209230 155966,206497 153138,204984 153156,202502 154507,201474 153987,198953 154490,196795 156544,196562 158491,194238 160906,188772 158304,187309 159205,186958 160538,182184 160715,179293 164514,176968 165128,174896 163321,170639 163723,170146 162574,171160 160103,169479 158326,166246 158025,165328 158939,163065 158444,160801 156409,156708 159244,154352 157468,151253 156866,150624 155139,146903 154994,146452 153736,144599 152693,142802 153253,140774 152343,138362 154338,136122 154222,135029 156184,131087 153987,129583 154576,128366 152773,127180 153276,124523 152974,123508 152087,119094 152211,117174 152618,115300 155124,115309 158895,112228 158099,110242 159106,107838 158860,106041 161531,103810 161135,102443 161757,99742 158405,99359 156425,97813 155952,95908 157179,93206 156816,91033 157527,90541 160623,88534 160145,86317 160728,82899 158... (line truncated to 2000 chars)
                     '
                     ), 31370)
                 )
             ), cte_asset_withGeom as (
                 select a.uuid, a.assettype, g.wkt, g.geom
                 from assets a
                 left join geometrie g on a.uuid = g.asset_uuid
                 where
                     a.actief = true
                     and
                     g.wkt is not null
             )
             select
                 a.uuid
                 , at.label
                 , left(a.wkt, 2000) as wkt_string
             FROM cte_asset_withGeom a
             left join cte_vlaanderen_buffered vla on st_within(a.geom, vla.geom)
             left join assettypes at on a.assettype = at.uuid
             where
                 vla.geom is null
                 -- blacklist of assets that lie outside Vlaanderen. Exclude these assets from the report. They are correct and should not be reported.
                 and
                 a.uuid not in
                     (
                     '51156ab8-dd2f-407e-b846-c7e5f8976b80'  -- E40 Borgworm
                     , '4afb02a7-35f7-47aa-89fe-99d4fe5c70cc'  -- E40 Borgworm
                     , 'c85ef953-2e2b-4345-8ace-332af31f89c2'  -- Kabel Kortrijk - Moeskroen
                     , 'b09b6522-4c48-4b3f-ae50-ece929ac9337'  -- Kabel Kortrijk - Moeskroen
                     , 'e5bfa05c-cf08-431a-aa8c-13968d6c0ac4'  -- Kabel Kortrijk - Moeskroen
                     )
             ;
             """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)
