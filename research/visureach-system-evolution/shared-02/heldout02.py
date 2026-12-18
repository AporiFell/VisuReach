"""Bounded public immutable Video-MME one-member holdout selection and acquisition."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path,PurePosixPath
from urllib.parse import urlsplit
import io,json,os,re,subprocess,urllib.request,zipfile,zlib

REV='ead1408f75b618502df9a1d8e0950166bf0a2a0b'
ARCHIVE='videos_chunked_01.zip'
NBYTES=5179377199
SEED='Shared-02-heldout-v1:2026-12-18'
CAP=12<<20
BASE='https://huggingface.co/datasets/lmms-eval/Video-MME/resolve/'+REV+'/'+ARCHIVE
HOSTS={'huggingface.co','us.aws.cdn.hf.co'}
OLDS={'4ZK-m01XSQ8','GWNzRtKzIRA','EVBCLAaflaw'}

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,new):
        u=urlsplit(new)
        if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password:
            raise ValueError('unexpected public dataset redirect')
        return super().redirect_request(req,fp,code,msg,headers,new)

class RemoteArchive(io.RawIOBase):
    """Seekable bounded HTTP Range reader; never accept a full archive response."""
    def __init__(self):
        self.at=self.bytes=self.calls=0
        self.hosts=set()
        self.client=urllib.request.build_opener(Redirect())
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.at
    def seek(self,by,unit=0):
        if unit==0:new=by
        elif unit==1:new=self.at+by
        elif unit==2:new=NBYTES+by
        else:raise ValueError('seek unit')
        if not 0<=new<=NBYTES:raise OSError('outside archive')
        self.at=new
        return new
    def read(self,n=-1):
        if n<0:n=NBYTES-self.at
        n=min(n,NBYTES-self.at)
        if not n:return b''
        if self.bytes+n>CAP or self.calls>=20:raise ValueError('private acquisition budget hit')
        left,right=self.at,self.at+n-1
        self.calls+=1
        q=urllib.request.Request(BASE,headers={'Range':f'bytes={left}-{right}',
                                   'Accept-Encoding':'identity'})
        with self.client.open(q,timeout=35) as r:
            if (r.status!=206 or r.headers.get('Content-Range')!=f'bytes {left}-{right}/{NBYTES}'
                or r.headers.get('Content-Encoding','identity')!='identity'):
                raise ValueError('unverified archival range')
            self.hosts.add(urlsplit(r.url).hostname)
            result=r.read(n+1)
        if len(result)!=n:raise ValueError('archive bytes mismatched range')
        self.bytes+=n;self.at+=n
        return result

def used_here(stem):
    p=subprocess.run(['git','grep','-q','-F',stem,'ec798614d1b558e570fc8d537f32de6faefa6025',
                      '--',':(top)research/visureach-system-evolution'],check=False)
    if p.returncode not in (0,1):raise RuntimeError('cannot verify holdout history')
    return p.returncode==0

def get(root):
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.stat().st_mode&0o077:raise ValueError('holdout directory not private')
    with RemoteArchive() as raw,zipfile.ZipFile(raw) as z:
        eligible=[]
        for x in z.infolist():
            k=PurePosixPath(x.filename)
            if (not k.is_absolute() and '..' not in k.parts and x.flag_bits&1==0
                and re.fullmatch(r'[A-Za-z0-9_-]{11}\.mp4',k.name) and k.stem not in OLDS
                and 786432<=x.file_size<=6<<20 and x.compress_size<=x.file_size+(1<<18)
                and x.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                eligible.append((sha256((SEED+':'+x.filename).encode()).hexdigest(),x))
        ranked=sorted(eligible,key=lambda p:p[0])
        order,(score,i)=next((j,(s,x))for j,(s,x)in enumerate(ranked,1)
                             if not used_here(PurePosixPath(x.filename).stem))
        receipt={'kind':'predeclared-holdout-selection','revision':REV,'archive':ARCHIVE,
                  'archive_size':NBYTES,'seed':SEED,'historically_unpinned_rank':order,
                  'eligible_archive_members':len(ranked),'candidate':i.filename,'rank_key':score,
                  'length':i.file_size,'crc32':f'{i.CRC:08x}'}
        print(json.dumps(receipt,ensure_ascii=False),flush=True)
        with z.open(i) as f:b=f.read(i.file_size+1)
        if len(b)!=i.file_size or (zlib.crc32(b)&0xffffffff)!=i.CRC:raise ValueError('member check failed')
        path=root/PurePosixPath(i.filename).name
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'wb') as w:w.write(b)
        seal=sha256(b).hexdigest()
        if sha256(path.read_bytes()).hexdigest()!=seal:raise ValueError('file readback changed')
        print(json.dumps(dict(receipt,kind='archival-length-crc-sha-verified',
               sha256=seal,cdn_hosts=sorted(raw.hosts),range_payload=raw.bytes,range_requests=raw.calls)),
               flush=True)

if __name__=='__main__':
    a=ArgumentParser();a.add_argument('private_root',type=Path);r=a.parse_args()
    get(r.private_root)
