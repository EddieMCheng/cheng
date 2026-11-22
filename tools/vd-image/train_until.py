"""Grow byte-qualified shards and evaluate fresh checkpoints until a UTC deadline."""
from argparse import ArgumentParser
from datetime import UTC, datetime
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
import signal
from subprocess import Popen, TimeoutExpired
import sys
import time

from train_structures import _write

CLI = Path(__file__).with_name('vd_image.py')


def now():
    return datetime.now(UTC)


def load(path):
    return json.loads(path.read_text())


def run(root, deadline, label, command):
    state = root/'status.json'
    previous = load(state) if state.exists() else {}
    _write(state,dict(previous,status=label,updated=now().isoformat(),deadline=deadline.isoformat()))
    outfile = root/f'{label}.log'
    with outfile.open('a',buffering=1) as log:
        print(f'[{now().isoformat()}] {label}',file=log)
        with Popen([sys.executable,str(CLI),*map(str,command)],stdout=log,stderr=log,
                   start_new_session=True) as child:
            while True:
                remaining = (deadline-now()).total_seconds()
                if remaining<=0:
                    break
                try:
                    return child.wait(timeout=min(45,remaining))==0
                except TimeoutExpired:
                    _write(state,dict(load(state),updated=now().isoformat()))
                    continue
            if child.poll() is not None:
                return child.returncode==0
            try:
                os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:
                return child.wait()==0
            try:
                child.wait(timeout=8)
            except TimeoutExpired:
                os.killpg(child.pid,signal.SIGKILL)
                child.wait()
    return False


def rounds(args):
    root = args.output.resolve()
    root.mkdir(parents=True,exist_ok=True)
    state = root/'status.json'
    ledger = root/'rounds.jsonl'
    completed = [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
    baseline = root/'round-000'
    corpora = [path.resolve() for path in args.corpora]
    holdout = args.holdout.resolve()
    if not all((folder/'summary.json').is_file() for folder in [*corpora,holdout]):
        raise ValueError('Complete the bootstrap and holdout corpora before starting the timed run.')
    _write(state,dict(status='starting',started=now().isoformat(),deadline=args.until.isoformat(),
                      completed=len(completed),champion=max(completed,key=lambda row:row['score']) if completed else None))
    index = 0
    while now()<args.until:
        destination = root/f'round-{index:03d}'
        if index:
            seed = args.seed+index
            shard = root/f'structured-{seed}'
            if not (shard/'summary.json').is_file():
                seconds = (args.until-now()).total_seconds()
                if seconds<180:
                    # Keep monitoring until the deadline, with time to close files.
                    _write(state,dict(load(state),status='waiting-for-deadline',updated=now().isoformat()))
                    time.sleep(min(30,seconds))
                    continue
                attempts = min(args.attempts,max(24,int((seconds-120)/3)))
                for retry in range(2):
                    if shard.exists():
                        shard.rename(shard.with_name(f'{shard.name}.partial-{time.time_ns()}'))
                    command = ['text-corpus',shard,'--curriculum',args.curriculum,'--seed',seed,'--attempts',attempts]
                    if args.adaptive:
                        command.extend(['--prefer-novel-from',*corpora])
                    if run(root,args.until,shard.name,command):
                        break
                    if now()>=args.until:
                        break
            if (shard/'summary.json').is_file():
                corpora.append(shard)
            else:
                index += 1
                continue

        if not (destination/'summary.json').is_file():
            reference = args.reference if index==0 else baseline
            comparison = (['--frozen',reference/'split.json','--baseline-from',reference/'outcomes.json']
                          if reference else ['--baseline'])
            command = ['train-structures',destination,*corpora,'--holdout',holdout,'--limit',args.limit,*comparison]
            if not run(root,args.until,destination.name,command) and now()<args.until:
                run(root,args.until,destination.name,command)
        if (destination/'summary.json').is_file() and not any(row['round']==index for row in completed):
            results = load(destination/'summary.json')
            score = [
                sum(item['learned'] for item in results['families'].values()),
                sum(item['same_geometry'] for item in results['families'].values()),
                results['qualified_training'],
            ]
            record = dict(round=index,finished=now().isoformat(),output=str(destination),
                          families=results['families'],score=score,training=results['used'])
            with ledger.open('a') as ledger_file:
                print(json.dumps(record),file=ledger_file)
            completed.append(record)
            _write(state,dict(load(state),status='verified',updated=now().isoformat(),completed=len(completed),
                              latest=record,champion=max(completed,key=lambda row:row['score'])))
        index += 1
        if not completed and index==1:
            raise RuntimeError('The fixed benchmark could not be evaluated. Inspect round-000.log.')
    _write(state,dict(load(state),status='deadline-reached',updated=now().isoformat()))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('corpora',type=Path,nargs='+')
    parser.add_argument('--holdout',type=Path,required=True)
    parser.add_argument('--reference',type=Path,help='Reuse the frozen split and comparator results of a completed round')
    parser.add_argument('--until',type=datetime.fromisoformat,required=True,help='UTC ISO timestamp with offset')
    parser.add_argument('--seed',type=int,default=44000)
    parser.add_argument('--attempts',type=int,default=150)
    parser.add_argument('--curriculum',choices=('structured','structured-compact','structured-multilane'),
                        default='structured-compact')
    parser.add_argument('--adaptive',action='store_true',help='Prefer new geometries during each new shard')
    parser.add_argument('--limit',type=int,default=14)
    args = parser.parse_args()
    if args.until.tzinfo is None or args.until.utcoffset().total_seconds()!=0 or args.until<=now():
        parser.error('Supply a future UTC deadline such as 2026-11-22T18:00:00Z.')
    if args.attempts<1 or args.limit<1:
        parser.error('Choose positive shard and test sizes.')
    args.output.mkdir(parents=True,exist_ok=True)
    with (args.output/'.campaign.lock').open('a') as lock:
        try:
            flock(lock,LOCK_EX|LOCK_NB)
        except BlockingIOError:
            parser.error('A timed run already owns this output directory.')
        rounds(args)


if __name__=='__main__':
    main()
