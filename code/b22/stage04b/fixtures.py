"""Manual expected net per box in initial units."""
from reference import run,net,exact
from fractions import Fraction as Q
import json
CASES=[
 ('positive peek T','5T6A',{'A':[-1]}),
 ('positive peek A','8A8T',{'A':[-1]}),
 ('negative peek T','5T69T',{'A':[2]}),
 ('negative peek A','9A773',{'A':[1]}),
 ('hidden blackjack','5T6A5',{'H':[-2]}),
 ('double','5T65A',{'B':[-2],'E':[-1],'F':[-1]}),
 ('double upcard T adapted','5T6TA',{'C':[-1],'D':[-1]}),
 ('natural tie','ATTA',{'B':[0],'D':[0]}),
 ('natural paid','ATTT',{'B':[1.5]}),
 ('split 21','ATATTA',{'B':[-2],'F':[-1],'E':[-1]}),
 ('split 21 even money','ATATT9',{'B':[2]}),
 ('split aces one card','ATAATA',{'B':[-2]}),
 ('resplit','8T88TTTA',{'B':[-3],'E':[-1],'F':[-1]}),
 ('four hand cap','8T8888TTTTA',{'B':[-4],'E':[-1],'F':[-2]}),
 ('one bust','8T85TTA',{'B':[-2],'E':[-1],'F':[-2]}),
 ('two bust','8T85T5TA',{'B':[-2],'E':[-1],'F':[-2]}),
 ('double after split','8T83TTA',{'B':[-3],'E':[-1],'F':[-1]}),
 ('two boxes double and split','58T6855TTA',{'B':[-2,-2],'E':[-1,-1],'F':[-1,-2]}),
 ('two boxes natural and double','A5TT65A',{'B':[0,-2],'E':[0,-1]}),
 ('soft 17 dealer','TAA6',{'B':[1.5]}),
 ('stand on soft 17','TA86',{'B':[1]}),
 ('hit instead of split','8A82T',{'C':[-1]}),
 ('dealer skipped after bust','T76T5',{'B':[-1]})
]
def fixtures():
    records=[]
    for label,deck,checks in CASES:
        for arm,expected in checks.items():
            r=run(deck,arm,len(expected))
            assert net(r)==expected and r['cards']==deck,(label,arm,r)
            records.append(dict(label=label,arm=arm,boxes=len(expected),stream=deck,expected=expected,observed=r))
    return records
if __name__=='__main__': print(len(fixtures()),len(exact()))
