"""Regression cases for passive S33 capture analysis. No USB."""
from observe import classify,size
assert __debug__
def case(read,write,shadow,**kwargs):
    x=dict(read=read,write=write,rd=True,wr=True,shadow=shadow,
           read_dims=[[8,215],[1152,7],[1152,7]],write_dims=[[8,431],[40,0],[40,0]],
           first_tick=66,last_tick=69,samples=3)
    x.update(kwargs)
    return classify(x)
assert size([[17,3],[576,431],[576,431]])==17915904
a=case(28,22,[10,1,2,5])
assert a['route']=='encode-candidate' and a['half'] and a['rd_bytes']==17915904
assert case(28,22,[10,1,2,5],wr=False)['route']=='one-sided'
assert case(28,22,[10,1,2,5],rd=False)['rd_bytes'] is None
assert case(28,22,[10,1,10,5])['route']=='ambiguous'
assert case(28,22,[10,1,2,3])['route']=='unclassified'
a=case(28,21,[10,1,2,3])
assert a['route']=='side-candidate' and a['wr_bytes']==155520
assert case(25,18,[1,7,2,3])['route']=='decode-candidate'
assert case(25,18,[1,7,7,3])['route']=='ambiguous'
assert case(25,18,[1,2,7,6])['route']=='copy-candidate'
assert case(13,20,[1,2,5,17])['route']=='unclassified'
print('PASS active endpoints, geometry, partial matches, ambiguity and unrelated routes')
