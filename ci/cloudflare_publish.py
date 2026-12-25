"""Exact static publication. No tokens logged and no infrastructure routes managed."""
import argparse
import concurrent.futures
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from ci.ssh_publish import PublicationError, manifest, verified_gate

ROOT=Path(__file__).resolve().parents[1]
CANARY_URL='https://herodian-static-canary.ifost.workers.dev'
PRODUCTION_URL='https://prosodia-catholica.symmachus.org'
STAGE='Cloudflare Static Assets'
# Narrowly remove only a single known Cloudflare analytics script immediately before the body close.
BEACON=re.compile(rb'<script\b[^>]*\bsrc="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"\s]+"[^>]*></script>\n?(?=</body>)')
MIME={'.html':'text/html','.css':'text/css','.json':'application/json'}


def stage(root,mode):
    expected=manifest(root)
    if len(expected)>20000:raise ValueError('Static Assets free-tier file limit exceeded')
    if any((Path(root)/name).stat().st_size>25*1024*1024 for name in expected):
        raise ValueError('Static Assets file size limit exceeded')
    if any(Path(name).suffix not in MIME for name in expected):raise ValueError('Unexpected site asset type')
    target=ROOT/'cf-site'
    if Path(root).resolve()==target.resolve():raise ValueError('Cannot stage into source tree')
    if target.exists():shutil.rmtree(target)
    shutil.copytree(root,target)
    # Header is applied to direct static assets; the root rewrite receives the same asset policy.
    headers='/*\n  X-Content-Type-Options: nosniff\n'
    if mode=='canary':headers+='  X-Robots-Tag: noindex, nofollow\n'
    (target/'_headers').write_text(headers)
    return expected


def verify_file(root,relative,digest,mode,route):
    base=CANARY_URL if mode=='canary' else PRODUCTION_URL
    url=base+'/'+quote(route,safe='/')+'?publication='+digest
    request=Request(url,headers={'Cache-Control':'no-cache','User-Agent':'Prosodia-Catholica-deployment-check (+https://github.com/solresol/prosodia-catholica)'})
    with urlopen(request,timeout=30) as response:
        if response.status!=200 or response.geturl()!=url:raise PublicationError(STAGE,'Unexpected status or redirect: '+relative)
        actual=response.headers.get_content_type()
        required=MIME[Path(relative).suffix]
        if actual!=required:
            safe_actual=actual if re.fullmatch(r'[a-z0-9.+-]+/[a-z0-9.+-]+',actual) else 'invalid MIME'
            raise PublicationError(STAGE,f'Unexpected MIME type: {relative} (expected {required}, got {safe_actual})')
        robots=response.headers.get('X-Robots-Tag','').lower()
        if ('noindex' in robots)!=(mode=='canary'):raise PublicationError(STAGE,'Unexpected robots header: '+relative)
        body=response.read((Path(root)/relative).stat().st_size+4097)
    if mode=='production' and relative.endswith('.html'):body=BEACON.sub(b'',body,count=1)
    if hashlib.sha256(body).hexdigest()!=digest:raise PublicationError(STAGE,'Content mismatch: '+relative)


def verify(root,expected,mode,full=False):
    # Verify all routes on initial exposure; routine hourly publishing verifies index, all data and sampled passage pages.
    names=list(expected) if full else ['index.html','style.css','passages.json','lines.json','about/lentz.html','analysis/progress.html']
    if not full:
        passages=sorted(n for n in expected if n.startswith('passages/') and n.endswith('.html'))
        names.extend([passages[0],passages[len(passages)//2],passages[-1]])
    jobs=[(n,n) for n in names]+[('index.html','')]
    for name,route in jobs:
        if name not in expected:raise ValueError('Missing site route '+name)
    def check(job):
        n,r=job
        # Bounded propagation retry for stale bytes, robots or MIME headers only, never HTTP auth/denials.
        until=time.monotonic()+90
        while True:
            try:verify_file(root,n,expected[n],mode,r);return
            except PublicationError as error:
                if time.monotonic()>=until or not str(error).startswith(('Content mismatch: ','Unexpected robots header: ','Unexpected MIME type: ')):raise
                time.sleep(5)
            except (HTTPError,URLError,TimeoutError) as error:
                raise PublicationError(STAGE,'HTTP check failed: '+n+' ('+type(error).__name__+')') from None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(check,jobs))
    missing=Request((CANARY_URL if mode=='canary' else PRODUCTION_URL)+'/not-a-herodian-passage-404.html',headers={'User-Agent':'Prosodia-Catholica-deployment-check (+https://github.com/solresol/prosodia-catholica)'})
    try:
        with urlopen(missing,timeout=30):raise PublicationError(STAGE,'Missing route unexpectedly served content')
    except HTTPError as error:
        if error.code!=404:raise PublicationError(STAGE,'Missing route did not return 404') from None
    print(f'Verified {len(jobs)} existing routes plus 404 ({mode})')


def publish(root,wrangler,mode='production',full=False,dry=False):
    expected=stage(root,mode)
    args=[str(wrangler),'deploy','--config',str(ROOT/'infra/cloudflare'/f'{mode}.json')]
    if dry:args+=['--dry-run','--outdir',str(ROOT/'.wrangler'/'dryrun')]
    result=subprocess.run(args,check=False,cwd=ROOT,capture_output=True)
    if result.returncode:raise PublicationError(STAGE,f'Wrangler failed (exit code {result.returncode}); no unverified publication claimed')
    if not dry:verify(root,expected,mode,full)
    return expected


def main():
    p=argparse.ArgumentParser(__doc__)
    p.add_argument('--site',type=Path,default=ROOT/'site');p.add_argument('--wrangler',required=True)
    p.add_argument('--mode',choices=['canary','production'],required=True);p.add_argument('--dry-run',action='store_true');p.add_argument('--full',action='store_true')
    a=p.parse_args();publish(a.site,a.wrangler,a.mode,a.full,a.dry_run)
if __name__=='__main__':main()
