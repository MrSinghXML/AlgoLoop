"""Round-trip supported settings without touching the user workspace."""
import tkinter as tk
from unittest.mock import patch
from portfolio import editor
from fast import jobs
from verify_multi import read

def fail(*args,**kwargs):
    raise ValueError(args)

def test_roundtrip():
    root=tk.Tk()
    root.withdraw()
    from fast import probes
    cases=jobs()+probes()
    try:
        with patch('portfolio.messagebox.showerror',fail):
            for case in cases:
                out=[]
                dlg,save=editor(root,case,out.append)
                dlg.update_idletasks()
                save()
                orig=case['overrides']
                after=out[0]['overrides']
                def check(x,y):
                    if isinstance(x,dict):
                        for k,v in x.items():
                            if k in ('atm_offset_unit','quantity','scope','opposite_position','delay_seconds'):continue
                            assert k in y,(case['new_portfolio_id'],k,y)
                            check(v,y[k])
                    elif isinstance(x,list):
                        assert len(x)==len(y)
                        for v,w in zip(x,y):check(v,w)
                    else:assert x==y,(case['new_portfolio_id'],x,y)
                check(orig,after)
        print(len(cases),'supported field checks passed')
    finally:root.destroy()

if __name__=='__main__':test_roundtrip()
