"""Untimed A0 behavior controls, generated local files and a loopback-only fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from baseline import HERE, LOCK, prepare, server, save, cmd, h, Path, sys, tempfile, json
import re


def test(kind,work,root,supply,py):
    result={}
    src=root/'media/clock.mkv'
    def session(key,**cfg):
        result[key]={}
        return server(root,py,work/key,work/(key+'-cache'),kind,result[key],
                      extra=cfg,yt=supply/'yt')

    def error(client,name,expected,**args):
        reply=client.rpc('tools/call',name=name,arguments=args)
        assert reply.get('isError') and not any(x['type']=='image' for x in reply['content'])
        text=reply['content'][0]['text']
        if expected and expected not in text:
            raise ValueError(expected)
        return dict(error=True,no_image=True,reason=expected or 'strict_nonframe')

    def text(client,source,**args):
        reply=json.loads(client.call('video_text_search',**args)[0]['text'])
        assert reply['source_sha256']==h(source.read_bytes())
        return {k:reply.get(k) for k in ['status','channel','subtitle_status','stream','items','unfiltered_items','total','source_sha256']}

    class Local(BaseHTTPRequestHandler):
        visits=[]
        data=src.read_bytes()
        def log_message(self,*args):
            pass
        def do_GET(self):
            self.visits.append((self.command,len(self.data)))
            if self.path!='/fixture.mkv':
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type','video/x-matroska')
            self.send_header('Content-Length',str(len(self.data)))
            self.end_headers()
            self.wfile.write(self.data)

    with ThreadingHTTPServer(('127.0.0.1',0),Local) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{http.server_port}/fixture.mkv'
        with session('local') as (cl,_,schemas):
            result['operator_off']=error(cl,'video_open','Downloads disabled' if kind=='dsh' else 'MCP downloads require',path=url)
            assert not Local.visits
            cl.call('video_open',path=str(src))
            gate=cl.rpc('tools/call',name='delivery_request',arguments=dict(pts=[5500],reason='Verify a frame'))
            assert gate.get('isError') and 'observation_goal' in gate['content'][0]['text']
            result['goal']='required'
            cl.call('observation_goal',goal='Verify original source frame and subtitle.')
            result['gap']=error(cl,'delivery_request',None,pts=[5600],**{'reason':'Check only exact PTS'})
            a=dict(query='ABSENT',start=5.375,end=6.125)
            default=text(cl,src,**a)
            assert default==text(cl,src,channel='auto',**a)
            assert default['total']==0 and default['channel']=='subtitle' and default['unfiltered_items'][0]['text']=='ALPHA'
            result['miss']=default
            tail=dict(start=6.125,end=6.375)
            result['empty']=text(cl,src,channel='subtitle',**tail)
            result['fallback']=text(cl,src,**tail)
            assert result['empty']['total']==0 and not result['empty']['unfiltered_items']
            assert result['fallback']['status']=='dependency_missing' and result['fallback']['channel']=='asr'
            for key in ['multi','missing']:
                other=root/'media'/(key+'.mkv')
                cl.call('video_open',path=str(other))
                result[key]=text(cl,other,channel='subtitle',start=5.375,end=6.125)
                if key=='multi':
                    assert result[key]['stream']['index']==3 and result[key]['items'][0]['text']=='ALPHA'
                else:
                    assert result[key]['status']=='unavailable'
                    result['missing_auto']=text(cl,other,start=5.375,end=6.125)
                    assert result['missing_auto']['status']=='dependency_missing'
        downloads=root/'media'/kind
        downloads.mkdir()
        with session('download',allowDownloads=True,downloadDir=str(downloads)) as (cl,_,_):
            hashes=[]
            for file in [src,root/'revision.mkv']:
                Local.data=file.read_bytes()
                opened=cl.call('video_open',path=url)[0]['text']
                link=Path(opened.splitlines()[0].removeprefix('Downloaded: '))
                assert link.parent.parent==downloads and re.fullmatch('source[.]mkv',link.name)
                hashes.append(h(link.read_bytes()))
                assert hashes[-1]==h(Local.data)
                check=text(cl,file,channel='subtitle',start=5.375,end=6.125)
                assert check['items'][0]['text']=='ALPHA'
            assert len(set(hashes))==2
            result['same_url']=dict(hashes=hashes,visits=Local.visits,filename='source.mkv')
        with session('absent_tool',allowDownloads=True,downloadDir=str(downloads),
                     ytDlpPath=str(work/'not-installed')) as (cl,_,_):
            result['missing_downloader']=error(cl,'video_open','Install yt-dlp',path=url)
            assert len(list(downloads.iterdir()))==2
        http.shutdown()
    return result


def main():
    supply,py,ew,out=map(lambda s:Path(s).absolute(),sys.argv[1:])
    out.mkdir()
    with tempfile.TemporaryDirectory() as t:
        work=Path(t)
        root=prepare(work,supply,py,ew,out)
        folder=root/'media'
        (root/'other.srt').write_text('1\n00:00:05,375 --> 00:00:06,125\n第二轨\n\n')
        base=['ffmpeg','-v','error','-copyts','-i',folder/'clock.mkv']
        cmd(*base,'-i',root/'other.srt','-map','0','-map','1:s','-c','copy',
            '-metadata:s:s:0','language=eng','-metadata:s:s:1','language=zho','-fflags','+bitexact',folder/'multi.mkv')
        cmd(*base,'-map','0:v','-map','0:a','-c','copy','-fflags','+bitexact',folder/'missing.mkv')
        for kind in ('mcp','dsh'):
            path=work/kind
            path.mkdir()
            save(out/(kind+'-checks.json'),test(kind,path,root,supply,py))
            print(kind,'controls ok')


if __name__=='__main__':
    main()
