"""Diagnostic only: synthetic PNG round trip, separate isolated interpreter per order."""
import json
import subprocess
import sys
from hashlib import sha256


def child(order):
    import io
    import importlib
    import numpy as np
    from PIL import Image
    for name in order.split(","):
        importlib.import_module(name)
    import cv2
    pixels = np.random.default_rng(73).integers(0,256,(192,320,3),dtype=np.uint8)
    with io.BytesIO() as buf:
        Image.frombytes("RGB",(320,192),pixels.tobytes()).save(buf,format="PNG")
        raw=buf.getvalue()
    got = cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
    return dict(order=order,png_sha=sha256(raw).hexdigest(),readable=got is not None,
                rgb_exact=bool(got is not None and np.array_equal(got[:,:,::-1],pixels)))


if __name__=="__main__":
    if len(sys.argv)==2:
        print(json.dumps(child(sys.argv[1])))
    else:
        rows=[]
        for order in ("cv2","decord,cv2","cv2,decord","torch,decord,cv2","cv2,torch,decord"):
            p=subprocess.run([sys.executable,"-B",__file__,order],capture_output=True,text=True,check=True)
            rows.append(dict(json.loads(p.stdout),zlib_diagnostic="bad parameters to zlib" in p.stderr))
        print(json.dumps(rows,indent=2))
