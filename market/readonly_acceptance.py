"""Fail closed on application SQL writes during explicit local source acceptance."""
import re
from django.db import connections,DatabaseError
from django.db.backends.signals import connection_created
from django.conf import settings
from contextlib import ExitStack


def read_only_sql(execute,sql,params,many,context):
    normalized=sql.strip().upper().rstrip(';').strip()
    allowed=normalized.startswith('SELECT ') and not re.search(r'\b(INTO|FOR\s+UPDATE|LOCK\s+IN)\b|;',normalized)
    # Django's MySQL connection initialization changes only session properties.
    allowed=allowed or normalized in {'SET SQL_AUTO_IS_NULL = 0','SET SQL_AUTO_IS_NULL=0'}
    allowed=allowed or bool(re.fullmatch(r'SET SESSION TRANSACTION ISOLATION LEVEL (READ UNCOMMITTED|READ COMMITTED|REPEATABLE READ|SERIALIZABLE)',normalized))
    allowed=allowed or normalized=='SET SESSION TRANSACTION READ ONLY'
    if not allowed:
        raise DatabaseError('READ_ONLY_ACCEPTANCE_WRITE_BLOCKED')
    return execute(sql,params,many,context)


def enforce_readonly_session(sender,connection,**kwargs):
    if connection.vendor=='mysql' and getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
        with connection.cursor() as cursor:
            cursor.execute('SET SESSION TRANSACTION READ ONLY')


connection_created.connect(enforce_readonly_session,dispatch_uid='v3-readonly-acceptance',weak=False)


class ReadOnlyAcceptanceMiddleware:
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        with ExitStack() as stack:
            for connection in connections.all():
                stack.enter_context(connection.execute_wrapper(read_only_sql))
            response=self.get_response(request)
        response['X-Data-Write-Policy']='read-only-acceptance'
        return response
