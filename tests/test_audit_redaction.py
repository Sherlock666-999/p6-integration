from io import StringIO
import pytest
from config.audit_redaction import RedactingStream


@pytest.mark.parametrize('chunks',[
    ['prefix demo-private-credential suffix\n'],
    ['prefix demo-','private-','credential suffix\n'],
    ['demo-private-credential\n','demo-private-credential\n'],
    ['prefix demo-private-credential'],
])
def test_secret_removed_even_across_writes_and_flushes(chunks):
    underlying=StringIO();stream=RedactingStream(underlying,['demo-private-credential'])
    for chunk in chunks:stream.write(chunk);stream.flush()
    stream.finish()
    assert 'demo-private-credential' not in underlying.getvalue()
    assert '[REDACTED]' in underlying.getvalue()


def test_partial_line_is_not_emitted_on_regular_flush():
    underlying=StringIO();stream=RedactingStream(underlying,['demo-private-credential'])
    stream.write('demo-private-');stream.flush()
    assert underlying.getvalue()==''
    stream.write('credential\n')
    assert underlying.getvalue()=='[REDACTED]\n'
