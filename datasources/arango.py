import logging
import os
from pathlib import Path
from .base import QueryResult

from .ArangoDBConnectionFactory import ArangoDBConnectionFactory
from arango import ArangoClient
from datetime import datetime
from zoneinfo import ZoneInfo

BRUSSELS = ZoneInfo('Europe/Brussels')

class ArangoDatasource:
    """ArangoDB datasource (AQL)."""

    name = "ArangoDB"

    def __init__(self, db_name: str, username: str, password: str):
        self.factory = ArangoDBConnectionFactory(db_name, username, password)
        self.connection = None
        self.test_connection()

    def _normalize_last_data_update(self, v):
        """Normalize various datetime/string representations to Brussels-local '%Y-%m-%d %H:%M:%S'.
        Accepts: datetime (aware or naive), ISO string with offset, or other string.
        Returns formatted string or None if cannot parse.
        """
        if v is None:
            return None
        # If it's already a datetime
        if isinstance(v, datetime):
            # ensure timezone-aware in Brussels for consistent formatting
            if v.tzinfo is None:
                v = v.replace(tzinfo=BRUSSELS)
            else:
                v = v.astimezone(BRUSSELS)
            return v.strftime("%Y-%m-%d %H:%M:%S")
        # If it's a string, try to parse ISO formats
        if isinstance(v, str):
            try:
                # Python 3.11+ supports fromisoformat with offset; use it and fallback
                dt = datetime.fromisoformat(v)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=BRUSSELS)
                else:
                    dt = dt.astimezone(BRUSSELS)
                return dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                # Try a few common formats
                for fmt in ("%Y-%m-%d %H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                    try:
                        dt = datetime.strptime(v, fmt)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=BRUSSELS)
                        else:
                            dt = dt.astimezone(BRUSSELS)
                        return dt.strftime("%Y-%m-%d %H:%M:%S")
                    except Exception:
                        continue
        # Can't parse
        return None

    def test_connection(self) -> None:
        if hasattr(self, "factory") and self.factory is not None:
            try:
                self.connection = self.factory.create_connection()
                logging.info(f"Connected to ArangoDB: {self.connection.name}")
            except Exception as e:
                logging.error(f"❌ Failed to connect to ArangoDB: {e}")
                raise
        elif hasattr(self, "connection") and self.connection is not None:
            logging.info("Using existing ArangoDB connection.")
        else:
            raise RuntimeError("No ArangoDB connection or factory available.")

    def execute(self, query: str, max_runtime: int | None = None, memory_limit: int | None = None) -> QueryResult:
        if not hasattr(self, 'connection') or not self.connection:
            raise RuntimeError("No active ArangoDB connection.")
        # Prefer an explicit override, else the per-datasource server-side bounds.
        rt = max_runtime if max_runtime is not None else getattr(self, 'max_runtime', None)
        ml = memory_limit if memory_limit is not None else getattr(self, 'memory_limit', None)
        try:
            import time
            start_time = time.time()
            cursor = self.connection.aql.execute(query, max_runtime=rt, memory_limit=ml)
            result = list(cursor)

            # Always provide keys: try cursor metadata first, then infer from rows
            keys: list[str] = []
            try:
                if hasattr(cursor, 'keys'):
                    cursor_keys = cursor.keys()
                    if cursor_keys:
                        keys = list(cursor_keys)
            except Exception:
                keys = []

            # If no keys from cursor, infer by scanning rows preserving first-seen order
            if not keys and len(result) > 0 and isinstance(result[0], dict):
                seen = []
                for row in result:
                    if not isinstance(row, dict):
                        continue
                    for k in row.keys():
                        if k not in seen:
                            seen.append(k)
                keys = seen

            # Fallback for empty result sets: parse keys from the AQL RETURN object literal
            if not keys:
                try:
                    import re as _re
                    m = _re.search(r'RETURN\s*\{([^}]*)\}', query, _re.IGNORECASE | _re.DOTALL)
                    if m:
                        body = m.group(1)
                        for km in _re.finditer(r'(?:^|[,{])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:', body):
                            if km.group(1) not in keys:
                                keys.append(km.group(1))
                except Exception:
                    pass

            query_time_seconds = round(time.time() - start_time, 2)

            # Try to get last_data_update from the cursor or from params collection
            # Try to get last_data_update from the cursor or from params collection
            last_data_update = getattr(cursor, 'last_data_update', None)

            # Debug: log the raw cursor-provided last_data_update for diagnostics
            try:
                logging.debug('Arango cursor last_data_update (raw): %r', last_data_update)
            except Exception:
                pass

            # Normalize if it's present (cursor may provide it)
            normalized = self._normalize_last_data_update(last_data_update)
            if normalized:
                last_data_update = normalized
                source = 'cursor'
            else:
                # fallback: try params collection with several common keys
                try:
                    params_col = self.connection.collection('params')
                    candidate_keys = ['finished_at', 'last_data_update', 'last_sync', 'updated_at']
                    found = False
                    for key in candidate_keys:
                        try:
                            doc = params_col.get(key)
                        except Exception:
                            doc = None
                        if doc and 'value' in doc and doc.get('value') is not None:
                            try:
                                logging.debug('Arango params.%s raw value: %r', key, doc.get('value'))
                            except Exception:
                                pass
                            normalized = self._normalize_last_data_update(doc['value'])
                            if normalized:
                                last_data_update = normalized
                                source = f'params.{key}.normalized'
                            else:
                                last_data_update = doc['value']
                                source = f'params.{key}.raw'
                            found = True
                            break
                    if not found:
                        last_data_update = None
                except Exception:
                    # ignore failures reading params
                    last_data_update = last_data_update
                    if not locals().get('source'):
                        source = 'unknown'

                # If params didn't yield a timestamp, try inferring from result rows
                if not last_data_update:
                    try:
                        import re as _re
                        candidates = []
                        key_pattern = _re.compile(r'(date|time|updated|modified|finished|ts)', _re.IGNORECASE)
                        for r in result:
                            if not isinstance(r, dict):
                                continue
                            for k, v in r.items():
                                if key_pattern.search(k):
                                    norm = self._normalize_last_data_update(v)
                                    if norm:
                                        candidates.append(norm)
                        if candidates:
                            # parse candidates to datetimes and pick the latest
                            parsed = []
                            for s in candidates:
                                try:
                                    # s is expected as 'YYYY-MM-DD HH:MM:SS'
                                    parsed.append(datetime.fromisoformat(s.replace(' ', 'T')))
                                except Exception:
                                    try:
                                        parsed.append(datetime.strptime(s, '%Y-%m-%d %H:%M:%S'))
                                    except Exception:
                                        pass
                            if parsed:
                                latest = max(parsed)
                                last_data_update = latest.astimezone(BRUSSELS).strftime('%Y-%m-%d %H:%M:%S')
                                source = 'inferred.rows'
                    except Exception:
                        pass

            # Log resolved last_data_update and its source at INFO level for visibility
            try:
                logging.info('Arango last_data_update resolved (source=%s): %r', locals().get('source'), last_data_update)
            except Exception:
                pass

            return QueryResult(keys=keys, rows=result, query_time_seconds=query_time_seconds, last_data_update=last_data_update)
        except Exception as e:
            logging.error(f"❌ Query execution failed: {e}")
            raise

    @classmethod
    def from_existing_connection(cls, connection, max_runtime=None, memory_limit=None):
        obj = cls.__new__(cls)
        # keep compatibility with test_connection checks that look for a 'factory' attribute
        obj.factory = None
        obj.connection = connection
        obj.max_runtime = max_runtime
        obj.memory_limit = memory_limit
        return obj

class SingleArangoConnector:
    _instance = None
    _db = None
    _client = None
    # Server-side query bounds applied to every AQL execution (see issue B: a query
    # that hangs client-side keeps running on the ArangoDB server and pegs the box).
    _max_runtime = None
    _memory_limit = None
    DEFAULT_MAX_RUNTIME = 240  # seconds; abort runaway queries server-side by default

    @classmethod
    def init(cls, host, port, user, password, database, request_timeout=360):
        """Initialize the ArangoDB singleton connection.

        Args:
            host: ArangoDB host
            port: ArangoDB port
            user: Username
            password: Password
            database: Database name
            request_timeout: Request timeout in seconds (default 180)
        """
        # Close a previously held client (and its connection pool) before replacing it,
        # otherwise each re-init leaks an urllib3 pool of sockets (seen as climbing RSS).
        cls._close_client()
        # Remember the connection parameters so a forked child can lazily
        # recreate its own independent connection (see _reset_after_fork).
        cls._conn_params = dict(host=host, port=port, user=user, password=password,
                                database=database, request_timeout=request_timeout)
        if cls._instance is None:
            cls._instance = cls()
        client = ArangoClient(hosts=f'http://{host}:{port}', request_timeout=request_timeout)
        # Connect to ArangoDB server
        try:
            _ = client.db('_system', username=user, password=password)
        except Exception:
            # if system DB connect fails, continue and let later calls surface the error
            pass
        # Connect to the actual database
        cls._db = client.db(database, username=user, password=password)
        cls._client = client

        # Read per-query server-side bounds. query_max_runtime overrides the default;
        # query_memory_limit is opt-in (None = no server-side memory cap).
        arango_cfg = getattr(cls, '_arango_settings', None) or {}
        max_runtime = arango_cfg.get('query_max_runtime')
        if max_runtime is None:
            max_runtime = cls.DEFAULT_MAX_RUNTIME
        cls._max_runtime = max_runtime
        cls._memory_limit = arango_cfg.get('query_memory_limit')

    @classmethod
    def set_query_bounds(cls, max_runtime: int | None = None, memory_limit: int | None = None) -> None:
        """Configure server-side query bounds after init (e.g. from settings)."""
        if max_runtime is not None:
            cls._max_runtime = max_runtime
        if memory_limit is not None:
            cls._memory_limit = memory_limit

    @classmethod
    def get_max_runtime(cls):
        return cls._max_runtime

    @classmethod
    def get_memory_limit(cls):
        return cls._memory_limit

    @classmethod
    def _close_client(cls):
        """Best-effort close of the underlying ArangoClient connection pool."""
        client = cls._client
        cls._client = None
        if client is None:
            return
        try:
            client.close()
        except Exception:
            pass

    @classmethod
    def reset(cls):
        """Reset the singleton to allow reinitialization with new settings."""
        cls._close_client()
        cls._instance = None
        cls._db = None
        cls._conn_params = None

    @classmethod
    def get_db(cls):
        if cls._db is None:
            # Lazily (re)create an independent connection. This is what makes
            # the singleton fork-safe: after os.fork() the child drops the
            # inherited connection (see _reset_after_fork) and rebuilds a
            # fresh one here on first use, so it never shares the parent's
            # sockets/requests.Session. A report that hangs or is killed
            # therefore cannot poison the connection used by the next report.
            params = getattr(cls, '_conn_params', None)
            if params:
                try:
                    cls.init(**params)
                except Exception:
                    pass
            if cls._db is None:
                raise Exception(
                    "SingleArangoConnector not initialized. Call init() first.")
        return cls._db


# --- fork-safety ---------------------------------------------------------
# ArangoDB reports run inside os.fork()ed children (see lib/reports/worker.py).
# A fork duplicates the file-descriptor table, so the child inherits the
# parent's ArangoClient / requests.Session and, crucially, the *same* kernel
# TCP sockets. Reusing those inherited sockets from the child is unsafe:
#  * a request sent by a child that is SIGKILLed mid-flight leaves a pending
#    response on the shared socket, so the next user of that socket blocks in
#    a C call that signal.SIGALRM cannot interrupt (only a hard SIGKILL
#    escapes) -- this is the "hanging report" cascade seen in RSA.log;
#  * closing/shutting-down the inherited socket in the child would break the
#    connection for the parent as well.
# We therefore drop the inherited connection in every forked child (without
# closing it) and let get_db() lazily build a fresh, independent connection.
_abandoned_after_fork = []


def _reset_after_fork():
    """Runs in a forked child: abandon the inherited connection.

    The inherited client/db are kept referenced (never GC'd, never closed)
    because their sockets are shared with the parent. They simply disappear
    when the child exits. The next get_db() in this child creates a fresh
    connection with its own sockets.
    """
    try:
        if SingleArangoConnector._client is not None:
            _abandoned_after_fork.append(SingleArangoConnector._client)
        if SingleArangoConnector._db is not None:
            _abandoned_after_fork.append(SingleArangoConnector._db)
    except Exception:
        pass
    SingleArangoConnector._instance = None
    SingleArangoConnector._db = None
    SingleArangoConnector._client = None
    # _conn_params is intentionally kept so get_db() can lazily rebuild.


try:
    os.register_at_fork(after_in_child=_reset_after_fork)
except (AttributeError, ValueError):
    # Platform without os.register_at_fork (non-Unix): the lazy get_db()
    # path above still applies whenever the connection is reset manually.
    pass
