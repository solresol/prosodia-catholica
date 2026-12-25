"""Hosted lifecycle. No credentials/configuration are installed by this program."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ci.ssh_publish import EXACT_MAIN, SSH_PUBLISH, PublicationError, publish, subprocess_diagnostic, verified_gate


def command(*args,env=None):
    return subprocess.check_output(
        list(args), cwd=ROOT, env=env, text=True, errors='replace', stderr=subprocess.PIPE
    ).strip()


class Operations:
    def __init__(self,args):self.args=args
    def sha(self):return command('git','rev-parse','HEAD')
    def current(self):return command('git','ls-remote','origin','refs/heads/main').split()[0]
    def guard(self):
        if command('git','branch','--show-current')!='main' or command('git','status','--porcelain','--untracked-files=no') or self.sha()!=self.current():
            raise RuntimeError('Clean exact current main required')
    def reconcile(self):command(sys.executable,'git_content_workflow.py','import-ready')
    def checks(self,sha):
        command(sys.executable,'-m','unittest','discover','-s','tests','-v')
        env=dict(os.environ,SOURCE_DATE_EPOCH=command('git','show','-s','--format=%ct',sha))
        command(sys.executable,'tests/offline_build.py','--out',str(self.args.site),env=env)
    def publication(self,sha):
        verified_gate(sha,sha,self.current(),'success')
        if self.args.cloudflare:
            from ci.cloudflare_publish import STAGE, publish as cloudflare_publish
            self.stage=STAGE
            return cloudflare_publish(self.args.site,self.args.wrangler)
        self.stage=SSH_PUBLISH
        return publish(self.args.site,self.args.host,self.args.path,self.args.key,self.args.known_hosts)
    def receipt(self,record):
        self.args.receipt.parent.mkdir(parents=True,exist_ok=True)
        self.args.receipt.write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    def enqueue(self,sha):
        if sha!=self.current():raise RuntimeError('Main advanced after publication; enqueue deferred')
        command(sys.executable,'git_content_workflow.py','enqueue','--published-file',str(self.args.site/'passages.json'))


def cycle(ops,now):
    """No publication cache: late results and failed publications cannot be skipped."""
    ops.stage='source gate'
    ops.guard()
    ops.stage='content reconciliation'
    ops.reconcile()  # Includes content commit/push before handoff acknowledgement.
    ops.stage='resulting source gate'
    ops.guard()
    sha=ops.sha()
    ops.stage='resulting SHA checks and build'
    ops.checks(sha)  # Tests and artifact are bound to resulting SHA, not triggering SHA.
    ops.stage=EXACT_MAIN
    if ops.sha()!=sha:raise PublicationError(EXACT_MAIN, 'Source changed during checks')
    files=ops.publication(sha)
    ops.stage='publication receipt'
    ops.receipt({'sha':sha,'day':now.date().isoformat(),'files':files,'published':True})
    ops.stage='next assignment enqueue'
    ops.enqueue(sha)
    return sha


def main():
    p=argparse.ArgumentParser(__doc__)
    for name in ('host','path','key','known-hosts'):p.add_argument('--'+name)
    p.add_argument('--cloudflare',action='store_true')
    p.add_argument('--wrangler')
    p.add_argument('--site',type=Path,default=ROOT/'site')
    p.add_argument('--receipt',type=Path,default=ROOT/'publication.json')
    a=p.parse_args()
    if a.cloudflare and not a.wrangler:p.error("Cloudflare mode requires explicit Wrangler path")
    if not a.cloudflare and not all((a.host,a.path,a.key,a.known_hosts)):p.error("SSH mode requires explicit host/path/key/known-hosts")
    ops=Operations(a)
    try:print('Published checked source '+cycle(ops,datetime.now(ZoneInfo('Australia/Sydney'))))
    except Exception as error:
        stage = getattr(ops, 'stage', 'initialization')
        if isinstance(error, PublicationError):
            stage, detail = error.stage, str(error)
        elif isinstance(error, subprocess.CalledProcessError):
            detail = subprocess_diagnostic(error)
        else:
            detail = type(error).__name__
        print(f'Herodian hosted lifecycle failed at {stage} ({detail}); later stages not claimed successful.',
              file=sys.stderr)
        raise SystemExit(1) from None

if __name__=='__main__':main()
