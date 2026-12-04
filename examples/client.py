"""Read an acknowledged frame or change settings through the same JSON API as an AI tool."""
import argparse
import base64
import json
import subprocess

def call(exe, command, patch=None):
    args = [exe, command]
    if patch is not None:
        args.append('-')
    result = subprocess.run(args, input=json.dumps(patch) if patch is not None else None,
                            text=True, encoding='utf-8', capture_output=True, check=False)
    response = json.loads(result.stdout)
    if result.returncode or not response['ok']:
        raise RuntimeError(response.get('error', result.stderr))
    return response['data']

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('exe', help='path to made90ctl.exe')
    parser.add_argument('--brightness', type=int)
    args = parser.parse_args()
    if args.brightness is not None:
        print(call(args.exe, 'set', {'brightness': args.brightness}))
    frame = call(args.exe, 'frame')
    print('State:', frame['state'])
    if 'rgb' in frame:
        rgb = base64.b64decode(frame['rgb'])
        print('G RGB:', list(rgb[55*3:55*3+3]))
