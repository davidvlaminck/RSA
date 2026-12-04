import datetime
import sqlite3
import urllib.request

URL_OTL = r"https://wegenenverkeer.data.vlaanderen.be/doc/implementatiemodel/master/html/OTL.db"


class OTLCursorPool:
    """
    Single source for connections and cursors to the OTL SQLite database.
    Downloads the latest version of the SQLite database file once per day and
    reuses the cached file for every connection request that day.
    """
    _instance = None
    _db_file = None
    _db_date = None

    def __new__(cls, *args, **kwargs):
        if not isinstance(cls._instance, cls):
            cls._instance = super(OTLCursorPool, cls).__new__(cls, *args, **kwargs)
        return cls._instance

    @classmethod
    def _get_db_file(cls):
        """
        Return the local path to the OTL SQLite database, downloading it if it
        is not already cached for today.

        :return: path to the local OTL SQLite database file
        """
        today = datetime.date.today()
        if cls._db_file is None or cls._db_date != today:
            cls._db_file, _ = urllib.request.urlretrieve(URL_OTL)
            cls._db_date = today
        return cls._db_file

    @staticmethod
    def get_connection():
        """
        Create and return a read-only connection with the local OTL SQLite database.

        :return: An open SQLite database represented by a sqlite3.Connection object
        """
        db_file = OTLCursorPool._get_db_file()
        return sqlite3.connect(f'file:{db_file}?mode=ro', uri=True)

    @staticmethod
    def get_cursor():
        """
        Create and return a Cursor object for the local OTL SQLite database.

        :return: A cursor represented by a sqlite3.Cursor object.
        """
        return OTLCursorPool().get_connection().cursor()