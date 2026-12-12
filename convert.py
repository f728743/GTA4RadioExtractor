"""Decode distinct radio subsongs to AAC and preserve their archive paths."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy_source import PROJECT

OUT = PROJECT / 'data' / 'Extracted'
DEST = PROJECT / 'data' / 'M4A'
CLI = os.environ.get('VGMSTREAM_CLI') or shutil.which('vgmstream-cli') or str(PROJECT/'bin/vgmstream-cli-macos-arm64')


def convert(job):
    (digest, sub), paths = job
    source = OUT/'banks'/digest[:2]/(digest+'.ivaud')
    dest = DEST/paths[0]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            wav = Path(tmp)/'audio.wav'
            encoded = Path(tmp)/'audio.m4a'
            subprocess.run([CLI,'-i','-s',str(sub),'-o',str(wav),str(source)],check=True,stdout=subprocess.DEVNULL)
            subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(wav),'-c:a','aac','-b:a','192k',str(encoded)],check=True)
            encoded.replace(dest)
    for rel in paths[1:]:
        link = DEST/rel
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            os.link(dest,link)


def main():
    jobs = {}
    for file in sorted((OUT/'archives').rglob('*.rpf.json')):
        folder = file.relative_to(OUT/'archives').with_suffix('')
        for row in json.loads(file.read_text()):
            seen = set()
            for stream in row['streams']:
                sub = stream['subsong']
                if sub in seen:
                    continue
                seen.add(sub)
                name = stream['name'] or stream['hash']
                label = re.sub(r'[^\w.-]+','_',row['name'].split('/')[-1]+'_'+name)
                filename = f"{row['entry']:04d}_{sub:04d}_{label}.m4a"
                jobs.setdefault((row['sha256'],sub),[]).append(folder/filename)
    with ThreadPoolExecutor(4) as pool:
        for _ in pool.map(convert,jobs.items()):
            pass
    print(len(jobs),'unique audio files')

if __name__ == '__main__':
    main()
