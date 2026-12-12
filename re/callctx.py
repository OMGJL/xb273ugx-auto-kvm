import sys
sys.path.insert(0,'re')
from dis8051 import dis1
d=open(sys.argv[1],'rb').read()
sites=['3:7C41','3:7C51','3:7C7A','3:CAC8','3:F115','3:F652','5:B321','5:C221','5:C27D','5:F968','C:B496','C:F197','D:A0B0','D:D594','D:D63E','D:E19E','D:E8A0','D:E8F7']
for s in sites:
    b,a=s.split(':'); off=int(b,16)*0x10000+int(a,16)
    # walk back up to 14 bytes: brute force a start that decodes cleanly to off
    best=None
    for back in range(14,0,-1):
        p=off-back; ins=[]
        while p<off:
            n,t,_=dis1(d,p); ins.append(t); p+=n
        if p==off: best=ins; break
    print(s, ' | '.join(best[-4:]) if best else '?')
