"""SQL scope for a fresh, owned integration-test schema, never production."""
import re
from threading import RLock


class DisposableMySQLScope:
    def __init__(self, schema):
        if not isinstance(schema,str) or re.fullmatch(r'test_v3_audit_[a-f0-9]{12}',schema) is None:
            raise ValueError('A unique V3 disposable schema identity is required')
        self.schema=schema
        self.created=False
        self.dropped=False
        self.counts={'creates':0,'drops':0,'test_writes':0,'reads':0,'session_statements':0,'denied':0}
        self._lock=RLock()

    def _deny(self):
        self.counts['denied']+=1
        raise ValueError('SQL outside the owned disposable test scope was blocked')

    def __call__(self,execute,sql,params,many,context):
        # No SQL/parameters are logged: they may contain credentials or row values.
        text=sql.strip() if isinstance(sql,str) else ''
        if not text or ';' in text.rstrip(';') or text.startswith(('--','#','/*')):
            return self._deny()
        if re.search(r'\b(?:OUTFILE|DUMPFILE|LOAD_FILE)\b',text,re.I):return self._deny()
        schema_statement=re.fullmatch(r'(CREATE|DROP)\s+DATABASE\s+`?([A-Za-z0-9_]+)`?(?:\s+CHARACTER\s+SET\s+[A-Za-z0-9_]+)?(?:\s+COLLATE\s+[A-Za-z0-9_]+)?\s*;?',text,re.I)
        if schema_statement:
            action,target=schema_statement.groups()
            with self._lock:
                if target!=self.schema:return self._deny()
                if action.upper()=='CREATE':
                    if self.created or self.dropped:return self._deny()
                    result=execute(sql,params,many,context)
                    self.created=True;self.counts['creates']+=1
                    return result
                if not self.created or self.dropped:return self._deny()
                result=execute(sql,params,many,context)
                self.dropped=True;self.counts['drops']+=1
                return result
        # A database-qualified table must also stay within the test schema.
        verb=text.split(None,1)[0].upper().rstrip(';')
        references=r'\b(?:FROM|JOIN|UPDATE(?:\s+LOW_PRIORITY)?(?:\s+IGNORE)?|INTO|TABLE|REFERENCES|TRUNCATE(?:\s+TABLE)?|RENAME\s+TO)\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?`?([A-Za-z0-9_]+)`?\s*\.\s*`?[A-Za-z0-9_]+'
        qualifiers=re.findall(references,text,re.I)
        if re.match(r'^(?:CREATE\s+(?:UNIQUE\s+)?INDEX|DROP\s+INDEX)\b',text,re.I):
            qualifiers+=re.findall(r'\bON\s+`?([A-Za-z0-9_]+)`?\s*\.\s*`?[A-Za-z0-9_]+',text,re.I)
        for name in qualifiers:
            allowed={self.schema,'information_schema','performance_schema'} if verb in {'SELECT','SHOW','DESCRIBE'} else {self.schema}
            if name.casefold() not in allowed:
                return self._deny()
        if verb in {'SELECT','SHOW','DESCRIBE'}:
            self.counts['reads']+=1
            return execute(sql,params,many,context)
        if verb=='SET':
            if re.search(r'\b(GLOBAL|PERSIST|PASSWORD|ROLE|SQL_LOG_BIN)\b|@@global',text,re.I):
                return self._deny()
            self.counts['session_statements']+=1
            return execute(sql,params,many,context)
        if verb in {'BEGIN','COMMIT','ROLLBACK','SAVEPOINT','RELEASE'}:
            self.counts['session_statements']+=1
            return execute(sql,params,many,context)
        database=context['connection'].settings_dict.get('NAME')
        ddl=re.match(r'^(?:CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX)|ALTER\s+TABLE|DROP\s+(?:TABLE|INDEX))\b',text,re.I)
        if (verb in {'INSERT','UPDATE','DELETE','REPLACE','TRUNCATE'} or ddl) and database==self.schema:
            if not self.created or self.dropped:return self._deny()
            self.counts['test_writes']+=1
            return execute(sql,params,many,context)
        return self._deny()
