"""Explain exact interval and bounded transitive query plans; not EW E decisions."""
import sqlite3
import json

PTS = (1 << 53) + 100
EDGES = [
    (0,PTS+2,PTS+5), (1,PTS,PTS+2), (2,PTS+2,PTS+4),
    (3,PTS+4,PTS+5), (4,PTS+5,PTS+6), (5,PTS+1,PTS+5)]
INTERVAL="SELECT i,p,z FROM edges WHERE p < ? AND z > ? ORDER BY p,i"
# Unique native ids provide a sortable, zero-padded ordinal tuple.
# Ambiguous peers retained. Depth and deterministic output order are explicit.
CLOSURE="""
WITH RECURSIVE reach(id,depth,endpoint,path) AS (
 SELECT i,1,z,printf('%08d',i) FROM edges WHERE p=?
 UNION ALL
 SELECT e.i,r.depth+1,e.z,r.path||'/'||printf('%08d',e.i)
 FROM reach r JOIN edges e ON e.p=r.endpoint WHERE r.depth<?
)
SELECT id,depth,endpoint,path FROM reach ORDER BY path
"""


def python_paths(edges, start, depth):
    rows=[]
    def expand(p, ids):
        for i,a,z in edges:
            if a==p:
                path=ids+[i]
                rows.append((i,len(path),z,"/".join(f"{j:08d}" for j in path)))
                if len(path)<depth:
                    expand(z,path)
    expand(start,[])
    return sorted(rows,key=lambda x:x[-1])


def main():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""CREATE TABLE edges(i INTEGER PRIMARY KEY,p INTEGER NOT NULL,
            z INTEGER NOT NULL CHECK(z>p)); CREATE INDEX ix ON edges(p,i,z);""")
        db.executemany("INSERT INTO edges VALUES (?,?,?)",EDGES)
        a,b=PTS+2,PTS+4
        nodes=db.execute(INTERVAL,(b,a)).fetchall()
        assert nodes==sorted((e for e in EDGES if e[1]<b and e[2]>a),key=lambda e:(e[1],e[0]))
        walk=db.execute(CLOSURE,(PTS,3)).fetchall()
        assert walk==python_paths(EDGES,PTS,3)
        assert db.execute("SELECT NULL=0, NULL IS NULL, COALESCE(NULL,0)=0").fetchone()==(None,1,1)
        print(json.dumps(dict(interval_count=len(nodes),closure_count=len(walk),
          interval=[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+INTERVAL,(b,a))],
          closure=[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+CLOSURE,(PTS,3))],
          scope="Synthetic exact-tick support only. CTE enumerates dependency candidates, not E first success."),
          indent=2))

if __name__=="__main__":
    main()
