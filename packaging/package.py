"""Assemble the portable ZIP and hashes from the locally built Windows executables."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
version = (root/'VERSION').read_text().strip()
out = root/'dist'
archive = out/f'MADE90-Lighting-Studio-v{version}-Windows-x64.zip'
payload = {name:out/name for name in ('MADE90-Lighting.exe','MADE90-Panel.exe','made90ctl.exe')}
payload.update({name:root/name for name in ('README.md','LICENSE')})
payload['Update.ps1'] = root/'packaging/Update.ps1'
manifest = {'version':version,'files':{n:sha256(p.read_bytes()).hexdigest() for n,p in payload.items()}}
with ZipFile(archive,'w',ZIP_DEFLATED,compresslevel=5) as z:
    for name,path in payload.items():
        z.write(path,name)
    z.writestr('manifest.json',json.dumps(manifest,indent=2))
    for name in ('Install.ps1','Install-or-Update.cmd','Stop.cmd'):
        z.write(root/'packaging'/name,name)
    z.write(root/'THIRD_PARTY_NOTICES.md','THIRD_PARTY_NOTICES.md')
    for file in (root/'third-party').rglob('*'):
        if file.is_file():
            z.write(file,file.relative_to(root))
digest=sha256(archive.read_bytes()).hexdigest()
(out/(archive.name+'.sha256')).write_text(f'{digest}  {archive.name}\n',encoding='ascii')
print(archive.name,digest)
