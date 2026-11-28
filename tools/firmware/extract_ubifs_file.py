#!/usr/bin/env python3
import sys, subprocess, struct, collections, ctypes, os

def build_index(iso_path):
    img=subprocess.run(['7z','x','-so',iso_path,'SYSTEM.UBI'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True).stdout
    MAGIC=0x06101831; LEB=126976
    nodes=[]
    for base in range(0,len(img),LEB):
        end=min(base+LEB,len(img))
        for off in range(base,end-24,8):
            if struct.unpack_from('<I',img,off)[0]!=MAGIC: continue
            magic,crc,sq,ln,nt,gt=struct.unpack_from('<IIQIBB',img,off)
            if 24<=ln<=end-off and ln<200000: nodes.append((off,ln,nt))
    dents=[]; datas=[]; inodes={}
    for off,ln,nt in nodes:
        if nt not in (0,1,2): continue
        key=img[off+24:off+40]; ino=struct.unpack_from('<I',key)[0]
        if nt==0:
            inodes[ino]={"size":struct.unpack_from("<Q",img,off+48)[0],"sq":sq}
        elif nt==2:
            target=struct.unpack_from('<Q',img,off+40)[0]
            nlen=struct.unpack_from('<H',img,off+50)[0]
            dents.append((ino,target,img[off+56:off+56+nlen]))
        else:
            block=struct.unpack_from('<I',key,4)[0]&0x1fffffff
            usize=struct.unpack_from('<I',img,off+40)[0]
            compr=struct.unpack_from('<H',img,off+44)[0]
            datas.append((ino,block,usize,compr,img[off+48:off+ln],sq,off))
    bp=collections.defaultdict(list)
    for p,t,n in dents: bp[p].append((t,n))
    paths={1:''}
    def walk(i,p):
        for t,n in bp.get(i,[]):
            q=p+'/'+n.decode('utf-8','replace')
            paths[t]=q
            walk(t,q)
    walk(1,'')
    return {p:i for i,p in paths.items()}, datas, inodes

def lzo_decompress(data,outlen):
    lzo=ctypes.CDLL('liblzo2.so.2')
    out=ctypes.create_string_buffer(outlen)
    sz=ctypes.c_size_t(outlen)
    r=lzo.lzo1x_decompress_safe(data,len(data),out,ctypes.byref(sz),None)
    if r: raise RuntimeError('lzo decompression failed: '+str(r))
    return out.raw[:sz.value]

def read_file(iso_path, ubifs_path):
    p2i,datas,inodes=build_index(iso_path)
    ino=p2i[ubifs_path]
    size=inodes.get(ino,{}).get("size",0)
    out=bytearray(size)
    selected={}
    for row in [x for x in datas if x[0]==ino]:
        ii,block,usize,compr,payload,sq,off=row
        old=selected.get(block)
        if old is None or (sq,off)>(old[4],old[5]): selected[block]=row
    for block,row in sorted(selected.items()):
        ii,blk,usize,compr,payload,sq,off=row
        if compr==0: data=payload[:usize]
        elif compr==1: data=lzo_decompress(payload,usize)
        else: raise RuntimeError(f'unsupported compression type {compr}')
        start=blk*4096
        end=min(size,start+len(data))
        if start<size: out[start:end]=data[:end-start]
    return bytes(out)

def main():
    if len(sys.argv)!=4:
        print('usage: extract_ubifs_file.py ISO UBI_PATH OUTPUT',file=sys.argv)
        return 2
    data=read_file(sys.argv[1],sys.argv[2])
    os.makedirs(os.path.dirname(sys.argv[3]) or '.',exist_ok=True)
    with open(sys.argv[3],'wb') as f: f.write(data)
    print(f'{sys.argv[2]} -> {sys.argv[3]}: {len(data)} bytes')
    return 0
if __name__=='__main__': raise SystemExit(main())
