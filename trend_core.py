"""One definition for t versus t-20; all inputs must be closed, positive bars."""
import math,statistics
def trend20(closes):
    if len(closes)<21:return None
    p=closes[-21:]
    if not all(math.isfinite(x) and x>0 for x in p):return None
    r=p[-1]/p[0]-1;r3=p[-1]/p[-4]-1
    v=statistics.stdev(b/a-1 for a,b in zip(p,p[1:]))*math.sqrt(20)
    return r,r3,v,r/v if v else 0.,abs(r3)/max(abs(r),1e-6)
def noise_for_sizing(value):
    return 99. if value is None else float(value)
