"""Byte floor of the unchanged full-source relation path, NOT measured RSS."""
import json

FIXTURES=[{'id':'068','duration_s':90.957533,'source_frames':2726,'width':640,'height':360},
          {'id':'381','duration_s':338.338,'source_frames':8112,'width':640,'height':360},
          {'id':'644','duration_s':3047.4,'source_frames':76185,'width':640,'height':360},
          {'id':'one_hour_25fps_counterfactual','duration_s':3600,'source_frames':90000,'width':640,'height':360}]

def calculate(records):
    results=[]
    for row in records:
        n=row['source_frames']; w=320; h=max(8,round(w*row['height']/row['width']))
        bgr=n*w*h*3; gray=n*w*h
        results.append(dict(row,analysis_dimensions=[w,h],bgr_payload=bgr,gray_payload=gray,
                            payload_bytes=bgr+gray,payload_gib=(bgr+gray)/2**30))
    return results

if __name__=='__main__':
    print(json.dumps(dict(status='structural lower bound only',
        implementation='EvidenWeft 323df669 full-source relations; BGR24 rasters dict and uint8 gray dict both live',
        excludes=['native allocator','Python overhead','clock','descriptor/trajectory cache','tables',
                  'output buffers','per-process runtime','OS cache'],
        rows=calculate(FIXTURES)),indent=2))
