import hashlib
import tempfile
from pathlib import Path
from unittest import TestCase,mock
from io import BytesIO
from email.message import Message
from ci import cloudflare_publish as cf
from ci.ssh_publish import PublicationError

class Response(BytesIO):
    status=200
    def __init__(self,body,url,mime,robots):
        super().__init__(body);self.url=url;self.headers=Message();self.headers['Content-Type']=mime
        if robots:self.headers['X-Robots-Tag']=robots
    def geturl(self):return self.url

class StaticAssetTests(TestCase):
    def test_exact_header_bytes_and_mime_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=(root/'index.html');body=b'<html><body>Greek</body></html>';source.write_bytes(body);digest=hashlib.sha256(body).hexdigest()
            for mode,base,robots in [('canary',cf.CANARY_URL,'noindex, nofollow'),('production',cf.PRODUCTION_URL,'')]:
                url=base+'/?publication='+digest
                for actual_body,actual_url,mime,actual_robots,passes in [(body,url,'text/html',robots,True),(body,url,'text/plain',robots,False),(body,url+'x','text/html',robots,False),(body+b'extra',url,'text/html',robots,False),(body,url,'text/html','' if robots else 'noindex',False)]:
                    with self.subTest(mode=mode,passes=passes),mock.patch.object(cf,'urlopen',return_value=Response(actual_body,actual_url,mime,actual_robots)):
                        if passes:cf.verify_file(root,'index.html',digest,mode,'')
                        else:
                            with self.assertRaises(PublicationError):cf.verify_file(root,'index.html',digest,mode,'')
    def test_single_cdn_beacon_only_in_production(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);body=b'<html><body>Greek</body></html>'; (root/'index.html').write_bytes(body);digest=hashlib.sha256(body).hexdigest()
            appended=body.replace(b'</body>',b'<script defer src="https://static.cloudflareinsights.com/beacon.min.js/abc"></script></body>')
            with mock.patch.object(cf,'urlopen',return_value=Response(appended,cf.PRODUCTION_URL+'/?publication='+digest,'text/html','')):cf.verify_file(root,'index.html',digest,'production','')
            with mock.patch.object(cf,'urlopen',return_value=Response(appended,cf.CANARY_URL+'/?publication='+digest,'text/html','noindex')):
                with self.assertRaises(PublicationError):cf.verify_file(root,'index.html',digest,'canary','')
