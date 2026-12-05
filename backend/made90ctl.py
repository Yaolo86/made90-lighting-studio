"""MADE90 v1 local JSON interface. Use - for JSON from stdin."""
import argparse
import json
from pathlib import Path
import sys
from made90_ipc import FrameBus
from made90_settings import CHOICES, COLORS, DEFAULTS, LIMITS, SWITCHES, profiles, read_settings, save_settings


def schema():
    rgb={'type':'string','pattern':'^#[0-9A-Fa-f]{6}$'}
    stop={'type':'array','prefixItems':[{'type':'integer','minimum':0,'maximum':100},rgb],
          'minItems':2,'maxItems':2}
    props={k:{'type':'integer','minimum':lo,'maximum':hi} for k,(lo,hi) in LIMITS.items()}
    props.update({k:rgb for k in COLORS})
    props.update({k:{'enum':list(options)} for k,options in CHOICES.items()})
    props.update({k:{'type':'boolean'} for k in SWITCHES})
    props['gradient_stops']={'type':'array','minItems':2,'maxItems':8,'items':stop,
                             'description':'Center to edge. Positions must be strictly increasing.'}
    return {'$schema':'https://json-schema.org/draft/2020-12/schema','title':'MADE90 settings patch v1',
            'type':'object','additionalProperties':False,'properties':props,'default':DEFAULTS}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('get','status','frame','layout','schema'):
        subs.add_parser(cmd)
    subs.add_parser('set').add_argument('json',nargs='?',default='-')
    profile=subs.add_parser('profile')
    profile.add_argument('action',choices=['list','save','apply','delete'])
    profile.add_argument('name',nargs='?',default='')
    args=parser.parse_args()
    if args.cmd=='profile':
        return profiles(args.action,args.name)
    if args.cmd=='get':
        return read_settings()
    if args.cmd=='set':
        raw=sys.stdin.buffer.read(65537) if args.json=='-' else args.json.encode()
        if len(raw)>65536:
            raise ValueError('JSON exceeds 64 KiB')
        return save_settings(json.loads(raw))
    if args.cmd=='schema':
        return schema()
    if args.cmd=='layout':
        return json.loads((Path(__file__).with_name('panel')/'lamps.json').read_text(encoding='utf-8-sig'))
    bus=FrameBus()
    try:
        frame=bus.read()
        if args.cmd=='status':
            frame.pop('rgb',None)
        return frame
    finally:
        bus.close()


if __name__=='__main__':
    try:
        print(json.dumps({'version':1,'ok':True,'data':main()},separators=(',',':')))
    except (ValueError,OSError) as exc:
        print(json.dumps({'version':1,'ok':False,'error':str(exc)}))
        sys.exit(1)
