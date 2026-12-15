"""Frozen mechanism controls, not natural bench or model strategy."""
PROTOCOL="qcsf6-checkpoint-protocol-v1"

def cfg(*names,source="short",capacity=4<<20,reuse=True,parallel=False):
    return dict(order=list(names),source=source,capacity=capacity,reuse=reuse,parallel=parallel)

CASES={
 "single":cfg("delta"),
 "composed":cfg("overview","navigation","full","dacf","relations","prediloom","retrieve","ew","amr","fine","delta","qcsf","events","aks","qcsf"),
 "warm_semantic":cfg("qcsf","qcsf","events"),
 "cold_semantic":cfg("qcsf","qcsf","events",reuse=False),
 "wide":cfg("delta","delta",source="hour"),
 "tight_parallel":cfg("delta","ew","delta",capacity=64<<10,parallel=True),
 "text_original":cfg("overview","subtitle","subtitle","subtitle","subtitle","subtitle","subtitle","subtitle","subtitle",source="subtitle")
}
