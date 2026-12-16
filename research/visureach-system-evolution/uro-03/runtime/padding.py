"""Text-only diagnostic, not part of the timing matrix. No cross-grant data access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os, json
from hashlib import sha256
import numpy as np
from lifecycle import Guarded, Pool, require, recipe
from processes import prepare
from checkpoint import Limits, trace


def control(directory):
    path,meta=prepare("short",directory)
    grant=dict(task_id="padding",source=meta["source"],scope="whole:stream0:v1")
    pool=Pool(os.environ["Q5_WEIGHTS"])
    anchor="a red geometric object"
    near="a blue moving shape"
    far="a green rectangle moving across the bottom of the image"
    q=json.dumps(dict(points=[0,30,59],texts=[anchor,near]))
    with Guarded(path,grant,allowed_root=directory,enable=["qcsf"],observer=False,
                 weights=pool.weights,pool=pool,policy="historical_unsafe") as cp:
        r=cp.run("Locate",trace([dict(calls=[dict(query=q,algorithm="qcsf",limit=6,
                 gap="Task-local reference vectors",expect="Proposals only")]),
                 dict(stop="UNKNOWN",reason="not evidence")]),mode="regression",limits=Limits(observations=0))
        h,=r["view"]["history"]
        require(h["error"] is None and not h["receipts"] and h["result"]["support"]==[0,30,59],"guard")
        a=cp.adapters
        a._guard()
        require(cp._valid(grant),"denied")
        V=np.stack([a.features.data[i][0] for i in (0,30,59)])
        addr=sha256(V.tobytes()).hexdigest()
        lease=a.model
        import torch
        cases=[("alone",[anchor]),("equal",[anchor,near]),("equal-rev",[near,anchor]),
               ("long",[anchor,far]),("long-rev",[far,anchor]),("equal-force-pad",[anchor,near])]
        rows=[]
        for rep,order in enumerate([cases,cases[::-1]]):
            for label,texts in order:
                pos=texts.index(anchor)
                args={"padding":True}
                if label=="equal-force-pad":
                    length=lease.processor(text=[anchor,far],return_tensors="pt",padding=True).input_ids.shape[1]
                    args=dict(padding="max_length",max_length=length)
                with torch.inference_mode():
                    tok=lease.processor(text=texts,return_tensors="pt",truncation=False,**args)
                    # Match the inherited normalizer. Forced padding is diagnostic only.
                    T=torch.nn.functional.normalize(lease.model.get_text_features(**tok)).numpy()
                if label!="equal-force-pad":
                    require(T.tobytes()==lease.text(texts).tobytes(),"encoder drift")
                ids=tok.input_ids[pos][tok.attention_mask[pos].bool()].tolist()
                v=T[pos].copy()
                s=(V@v.reshape(-1,1)).ravel()
                if not rows:
                    base,score,anchor_ids=v,s,ids
                require(ids==anchor_ids and sha256(V.tobytes()).hexdigest()==addr,"anchor changed")
                rows.append(dict(repeat=rep,label=label,shape=list(tok.input_ids.shape),position=pos,
                    digest=sha256(v.tobytes()).hexdigest(),delta=float(np.max(np.abs(v-base))),
                    vector_changes=int((base!=v).sum()),scores=s.tolist(),score_changes=int((s!=score).sum()),
                    order=np.argsort(-s,kind="stable").tolist()))
        require(rows[1]["shape"][1]==rows[0]["shape"][1]<rows[3]["shape"][1],"token widths")
        require(all(rows[i]["digest"]==rows[-i-1]["digest"] for i in range(6)),"unstable repetition")
        a._guard()
        require(cp._valid(grant),"revoked")
        torch.set_num_threads(1)
        try:
            recipe(lease)
        except ValueError:
            refused=True
        else:
            raise AssertionError("thread drift not rejected")
        finally:
            torch.set_num_threads(2)
    pool.close()
    return dict(source=meta["source"],vision=addr,anchor=anchor,near=near,far=far,
                rows=rows,drift_refused=refused)


if __name__=="__main__":
    with TemporaryDirectory() as d:
        print(json.dumps(control(Path(d)),indent=1))
