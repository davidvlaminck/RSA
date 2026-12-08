from lib.reports.DQReport import DQReport
from lib.reports.BaseReport import BaseReport


class Report0118(BaseReport):
    def init_report(self) -> None:
        aql_query = """
FOR a IN assets
  FILTER a.AIMDBStatus_isActief == true
  FILTER a.AIMNaamObject_naampad != null AND a.AIMNaamObject_naampad != ""
  LET has_active_bestek = LENGTH(
    FOR b IN bestekkoppelingen
      FILTER b._from == a._id
      FILTER b.status == "actief"
      FOR bk IN bestekken
        FILTER bk._id == b._to
        FILTER bk.isActief == true
        LIMIT 1
        RETURN 1
  ) > 0
  FILTER !has_active_bestek
  FOR at IN assettypes
    FILTER at._key == a.assettype_key
    RETURN DISTINCT {
      uuid: a._key,
      typeURI: at.short_uri,
      naampad: a.AIMNaamObject_naampad,
      naam: a.AIMNaamObject_naam
    }
        """
        self.report = DQReport(name='report0118',
                               title='Elke installatie heeft een bestekkoppeling',
                               spreadsheet_id='1bpZLWgqFp6AsRqxaTCnvc8IqpnnmSnoajlCABGD4TbY',
                               datasource='ArangoDB',
                               persistent_column='E',
                               excel_filename='[RSA] Elke installatie heeft een bestekkoppeling.xlsx',)

        self.report.result_query = aql_query

        self.report.cypher_query = """
            MATCH (a:Asset {isActief: TRUE})-[:HeeftBestek]->(b:Bestek)
            WHERE b.bestekuuid IS NULL
            RETURN DISTINCT a.uuid AS uuid, a.typeURI AS typeURI, a.naampad AS naampad, a.naam AS naam
        """

    def run_report(self, sender) -> None:
        self.report.run_report(sender=sender)