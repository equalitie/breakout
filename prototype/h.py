
import hashlib, requests, base64, concurrent.futures as cf
from collections import Counter
exp="SPLCON-IR-14c7ef"
eva="1049631e795d8d2cb9ce8b738d6e71ab879f3b20c2c4015823600bffa028caf5"
me="058b6e1712f1fe332a3d971a9d6ad01579b4d8d2c39bebcc3a60eb0880054159"
def cands(k):
    out={}
    seps=["",":","-","_","/","|",".",
          " ","\n"]
    combos={}
    for s in seps:
        combos["k%sexp"%repr(s)]=k+s+exp
        combos["exp%sk"%repr(s)]=exp+s+k
    combos["exp"]=exp; combos["k"]=k
    for n,s in combos.items():
        for h in ["sha256","sha1","md5","blake2b","sha512","sha3_256"]:
            d=hashlib.new(h,s.encode()).digest()
            hx=d.hex()
            for L in [64,40,32,24,20,16,12,10,8]:
                out[(n,h,"hex",L)]=hx[:L]
            out[(n,h,"b32",32)]=base64.b32encode(d).decode().lower().strip("=")[:32]
            out[(n,h,"b64u",43)]=base64.urlsafe_b64encode(d).decode().strip("=")[:43]
    for h in ["sha256","blake2b"]:
        d=hashlib.new(h,bytes.fromhex(k)+exp.encode()).digest()
        out[("bytes",h,"hex",64)]=d.hex()
        out[("bytes",h,"hex",32)]=d.hex()[:32]
        out[("bytes",h,"hex",16)]=d.hex()[:16]
    return out
def chk(args):
    base,v=args
    try:
        r=requests.get(base+v,timeout=8,headers={"User-Agent":"Mozilla/5.0"})
        return base,v,r.status_code,len(r.text),r.text[:80]
    except Exception as e: return base,v,"ERR",0,""
def scan(base,k=eva):
    vals=sorted(set(cands(k).values()))
    with cf.ThreadPoolExecutor(16) as ex:
        res=list(ex.map(chk,[(base,v) for v in vals]))
    print(base,len(vals),Counter(r[2] for r in res))
    for r in res:
        if r[2]==200: print(r)
    return res
