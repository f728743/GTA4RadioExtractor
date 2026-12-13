"""Lossless extraction of PC RPF3 audio and GXT4 text."""
import argparse
import hashlib
import json
import os
import re
import struct
from pathlib import Path
from progress import progress
from aes import AES
from constants import KEY_OFFSETS, KEY_SHA1S
from copy_source import PROJECT, SOURCE, selected

OUT = PROJECT/'data/Extracted'
REF = Path('/Users/comrade/Developer/GTA Radio Data/convert_gta4_audio/result')


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
    tmp.replace(path)


def joaat(word):
    h=0
    for b in word.lower().encode():
        h=((h+b)*1025)&0xffffffff
        h^=h>>6
    h=h*9&0xffffffff
    return ((h^(h>>11))*32769)&0xffffffff


def dictionary():
    names={}
    for line in (PROJECT/'hashes.ini').read_text().splitlines():
        if '=' in line:
            key,name=line.split('=',1)
            names[int(key)]=name
    for file in REF.rglob('*.m4a'):
        for word in (file.stem,file.stem+'_left',file.stem+'_right',file.parent.name):
            names.setdefault(joaat(word),word)
    return names


def audio(data,names):
    count=struct.unpack_from('<I',data,16)[0]
    table=struct.unpack_from('<Q',data,0 if count else 20)[0]
    channels=count or struct.unpack_from('<I',data,36)[0]
    streams=[]
    for i in range(channels):
        off,key,_=struct.unpack_from('<QII',data,table+16*i)
        info=table+16*channels+off
        samples=struct.unpack_from('<I',data,info+16)[0]
        rate=struct.unpack_from('<H',data,info+24)[0] if count else struct.unpack_from('<I',data,struct.unpack_from('<Q',data,0)[0]+4)[0]
        streams.append(dict(hash=f'{key:08X}',name=names.get(key),samples=samples,rate=rate,
                            subsong=i+1 if count else 1))
    return streams


def archive(file,cipher,names):
    with file.open('rb') as f:
        magic,size,n,_,enc=struct.unpack('<4s4I',f.read(20))
        if magic!=b'RPF3':raise ValueError(file)
        f.seek(2048)
        toc=f.read(size)
        if enc:
            for _ in range(16):toc=cipher.decrypt(toc)
        entries=list(struct.iter_unpack('<4I',toc[:16*n]))
        parents={}
        for i,(key,_,start,flags) in enumerate(entries):
            if start>>31:
                first=start&0x7fffffff
                count = flags & 0x3fffffff
                if first + count > n: raise ValueError((file, i, first, count))
                for child in range(first,first+count):parents[child]=i
        result=[]
        for i,(key,length,start,flags) in enumerate(entries):
            if start>>31:continue
            f.seek(start)
            data=f.read(length)
            if len(data)!=length:raise IOError(file)
            digest=hashlib.sha256(data).hexdigest()
            path=OUT/'banks'/digest[:2]/(digest+'.ivaud')
            if not path.exists():
                path.parent.mkdir(parents=True,exist_ok=True)
                tmp=path.with_suffix('.tmp')
                tmp.write_bytes(data)
                tmp.replace(path)
            parts=[]
            node=i
            while node:
                h=entries[node][0]
                parts.append(names.get(h,f'0x{h:08X}'))
                node=parents[node]
            result.append(dict(entry=i,name='/'.join(reversed(parts)),hash=f'{key:08X}',sha256=digest,
                               offset=start,size=length,streams=audio(data,names)))
    return result


def texts(file):
    d=file.read_bytes()
    if d[4:8]!=b'TABL':raise ValueError(file)
    n=struct.unpack_from('<I',d,8)[0]
    tables={}
    for raw,pos in struct.iter_unpack('<8sI',d[12:12+n]):
        name=raw.rstrip(b'\0').decode()
        if d[pos:pos+4]!=b'TKEY':pos+=8
        if d[pos:pos+4]!=b'TKEY':raise ValueError((file,name))
        size=struct.unpack_from('<I',d,pos+4)[0]
        end=pos+8+size
        if d[end:end+4]!=b'TDAT':raise ValueError((file,name))
        keys=list(struct.iter_unpack('<II',d[pos+8:end]))
        payload=d[end+8:end+8+struct.unpack_from('<I',d,end+4)[0]]
        values={}
        for offset,key in keys:
            stop=offset
            while stop+1<len(payload) and payload[stop:stop+2]!=b'\0\0':stop+=2
            values[f'{key:08X}']=payload[offset:stop].decode('utf-16le',errors='replace')
        tables[name]=values
    return tables


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--partial', action='store_true', help='Extract available archives (default)')
    mode.add_argument('--strict', action='store_true', help='Require every source referenced by station switches')
    args=parser.parse_args()
    exe=(SOURCE/'GTAIV.exe').read_bytes()
    key=next(exe[o:o+32] for v,o in KEY_OFFSETS.items() if hashlib.sha1(exe[o:o+32]).hexdigest().upper()==KEY_SHA1S[v])
    cipher=AES.new(key,AES.MODE_ECB)
    names=dictionary()
    files={p.relative_to(SOURCE).as_posix().lower():p for p in SOURCE.rglob('*') if p.is_file() and selected(p.relative_to(SOURCE))}
    base={k:k for k in files if not k.startswith('_radio/') and not k.endswith(('.exe','.bat','.partial'))}
    profiles={}
    missing={}
    for bat in sorted(SOURCE.glob('*.bat')):
        active=base.copy()
        for line in bat.read_text().splitlines():
            match=re.fullmatch(r'copy "([^"]+)" "([^"]+)"',line.strip(),re.I)
            if match:
                src,dst=(p.replace('\\','/').lower() for p in match.groups())
                if not selected(Path(src)):
                    continue
                if src not in files:
                    missing.setdefault(bat.stem,[]).append(src)
                    active.pop(dst, None)
                    continue
                active[dst]=src
            elif line.lower().startswith('del '):
                active.pop(line[4:].strip().strip('"').replace('\\','/').lower(),None)
        profiles[bat.stem]=active
    save(OUT/'missing.json',missing)
    if missing:
        count = len({path for paths in missing.values() for path in paths})
        print(f"Missing {count} switch sources. See {OUT / 'missing.json'}", flush=True)
    if missing and args.strict:
        raise FileNotFoundError('Incomplete radio source. See '+str(OUT/'missing.json'))
    save(OUT/'profiles.json',profiles)
    catalog={}
    unknown={}
    resolved={}
    inputs = sorted((k, f) for k, f in files.items() if k.endswith(('.rpf', '.gxt')))
    with progress("Извлечение базы", len(inputs)) as show:
        for count, (k, file) in enumerate(inputs, 1):
            if k.endswith('.gxt'):
                save(OUT/'texts'/(k+'.json'),texts(file))
            elif k.endswith('.rpf'):
                rows=archive(file,cipher,names)
                for row in rows:
                    for key, name in [(row['hash'], names.get(int(row['hash'],16)))] + [(s['hash'],s['name']) for s in row['streams']]:
                        if name:
                            resolved[key]=name
                        else:
                            unknown.setdefault(key,set()).add(k)
                    base_name = re.sub(r'[^\w.-]+', '_', row['name'].split('/')[-1])
                    target = OUT/'audio'/k/f"{row['entry']:04d}_{base_name}.ivaud"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    digest = row['sha256']
                    bank = OUT/'banks'/digest[:2]/(digest+'.ivaud')
                    if not target.exists() or not target.samefile(bank):
                        pending = target.with_suffix('.link')
                        pending.unlink(missing_ok=True)
                        os.link(bank,pending)
                        pending.replace(target)
                    row['file'] = target.relative_to(OUT).as_posix()
                save(OUT/'archives'/(k+'.json'),rows)
                catalog[k]=len(rows)
            show(count)
    save(OUT/'names.json',dict(sorted(resolved.items())))
    save(OUT/'unknown.json',{key:sorted(paths) for key,paths in sorted(unknown.items())})
    save(OUT/'catalog.json',catalog)

if __name__=='__main__':main()
