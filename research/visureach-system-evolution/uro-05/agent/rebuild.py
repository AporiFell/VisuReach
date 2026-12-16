"""Research recovery of *only* the private Q6 page index after eviction.

Requires an already authorized stream, a trusted committed digest, and a fresh
private target. No filename/grant resolver. Never use this on an interrupted
relation calculation or to resume a different task. Caller discards the target
on error. Current control checks the reconstructed index against the live one.
"""
import codecs, hashlib, json

class Scan:
    def __init__(self, src, chunk, ceiling):
        if not 0 < chunk <= ceiling:
            raise ValueError('bad buffer sizes')
        self.src, self.chunk, self.ceiling = src,chunk,ceiling
        self.pos = self.peak = 0
        self.buf = ''
        self.digest = hashlib.sha256()
        self.decoder = json.JSONDecoder()
        self.text = codecs.getincrementaldecoder('utf-8')('strict')

    def grow(self):
        n = min(self.ceiling-len(self.buf),self.chunk)
        if n<=0:
            raise ValueError('single field exceeds replay limit')
        part=self.src.read(n)
        if not part:
            raise EOFError('incomplete routes file')
        self.digest.update(part)
        self.buf+=self.text.decode(part)
        self.peak=max(self.peak,len(self.buf))

    def take(self,token):
        while len(self.buf)<len(token):
            self.grow()
        if not self.buf.startswith(token):
            return False
        self.buf=self.buf[len(token):]
        self.pos+=len(token.encode())
        return True

    def require(self,token):
        if not self.take(token):
            raise ValueError('unexpected wire schema')

    def value(self):
        while True:
            try:
                obj,n=self.decoder.raw_decode(self.buf)
            except json.JSONDecodeError:
                self.grow()
                continue
            raw=self.buf[:n].encode()
            off=self.pos
            self.pos+=len(raw)
            self.buf=self.buf[n:]
            return obj,off,raw

    def seq(self):
        self.require('[')
        if self.take(']'):
            return
        while True:
            yield self.value()
            if self.take(']'):
                return
            self.require(',')

def recover(src, seal, source, time_base, fresh, chunk=16384, ceiling=4<<20):
    """One pass over native minified routes, including both copies of each edge."""
    s=Scan(src,chunk,ceiling)
    if fresh.count or fresh.db.execute('select count(*) from ix').fetchone()[0]:
        raise ValueError('new private target required')
    def slot(c,off,b):
        fresh.db.execute('insert into ix values(?,?,?,?,?)',
               (c,fresh.count[c],off,len(b),hashlib.sha256(b).digest()))
        fresh.count[c]+=1
    s.require('{')
    header={}
    for key in ('schema','source_sha256','time_base','coordinate_scope','grid_size','native_size','enabled'):
        s.require('"'+key+'":')
        header[key]=s.value()[0]
        s.require(',')
    if header['source_sha256']!=source or header['time_base']!=time_base or header['schema']!=1:
        raise ValueError('binding mismatch')
    for section in ('per_pts','domains_by_pts'):
        s.require('"'+section+'":{')
        if not s.take('}'):
            while True:
                p,_,_=s.value()
                s.require(':')
                for row,off,b in s.seq():
                    if section=='domains_by_pts':
                        if p!=str(row['measurement']['target_pts']):
                            raise ValueError('spatial key mismatch')
                        slot('spatial',off,b)
                    elif p==str(row['pts'][0]):
                        slot(row['channel'],off,b)
                    elif p!=str(row['pts'][1]):
                        raise ValueError('route key mismatch')
                if s.take('}'):
                    break
                s.require(',')
        s.require(',')
    s.require('"evolution":')
    for _,off,b in s.seq():
        slot('E',off,b)
    s.require('}')
    if s.buf or s.text.decode(b'',final=True) or src.read(1):
        raise ValueError('trailing bytes')
    if s.pos!=seal['length'] or s.digest.hexdigest()!=seal['sha256']:
        raise ValueError('unsealed or changed artifact')
    fresh.db.commit()
    return dict(bytes=s.pos,peak_buffer_chars=s.peak,channels=dict(fresh.count))
