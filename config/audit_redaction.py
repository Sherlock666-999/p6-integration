"""Line-buffered redaction for audit console output, including split writes."""


class RedactingStream:
    def __init__(self,stream,secrets):
        self.stream=stream
        self.secrets=tuple(value for value in secrets if isinstance(value,str) and value)
        self.pending=''

    def write(self,text):
        self.pending+=text
        while '\n' in self.pending:
            line,self.pending=self.pending.split('\n',1)
            for secret in self.secrets:line=line.replace(secret,'[REDACTED]')
            self.stream.write(line+'\n')
        return len(text)

    def finish(self):
        if self.pending:
            value=self.pending;self.pending=''
            for secret in self.secrets:value=value.replace(secret,'[REDACTED]')
            self.stream.write(value)
        self.stream.flush()

    def flush(self):
        # Keep partial lines private until complete so split secrets cannot leak.
        self.stream.flush()

    def isatty(self):return False
    def fileno(self):return self.stream.fileno()
    @property
    def encoding(self):return self.stream.encoding
