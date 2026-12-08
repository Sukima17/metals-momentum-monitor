import unittest
from copy import deepcopy
from month_route import routes,eligible
from month_books import book,step,freeze,attribution,opening

def bar(px,oi=200,v=100):return dict(open=px,close=px,high=px+1,low=px-1,volume=v,hold=oi)
S={'CU':dict(tick=10,fee=.00012,slip=1,multiplier=5)}
def depth(s,px,day,sz=100):
    return dict(contract=s,event='session_open',trade_date=day,timestamp=day+'T09:00:00+08:00',observed_at=day+'T09:00:01+08:00',
                bid=px-1,ask=px+1,bid_qty=sz,ask_qty=sz,source='test')
class Month(unittest.TestCase):
    def test_streak_no_lookahead_and_forward_only(self):
        ds=['2026-07-06','2026-07-07','2026-07-08','2026-07-09','2026-07-10','2026-07-13']
        a,b='CU2611','CU2612'
        c={d:{'CU':{a:bar(100,200),b:bar(110,300 if i else 100)}} for i,d in enumerate(ds)}
        r,e=routes(c)
        self.assertEqual(r[ds[0]]['CU']['plan']['to'],a);self.assertIsNone(r[ds[0]]['CU']['active'])
        self.assertEqual(r[ds[3]]['CU']['plan']['to'],b)
        self.assertEqual(r[ds[3]]['CU']['active'],a)
        self.assertAlmostEqual(r[ds[4]]['CU']['scale']*110,100)
        c[ds[4]]['CU'][a]['open']=102;c[ds[4]]['CU'][a]['high']=103
        m,_=routes(c);self.assertAlmostEqual(m[ds[4]]['CU']['scale']*110,102)
        self.assertEqual(routes({d:c[d] for d in ds[:4]})[0][ds[3]],r[ds[3]])
        c[ds[2]]['CU'][b]['volume']=1
        self.assertIsNone(routes(c)[0][ds[3]]['CU']['plan'])
    def test_caps_and_missing_days(self):
        self.assertFalse(eligible('CU2701','2026-11-23',{}))
        self.assertTrue(eligible('CU2701','2026-11-20',{}))
        self.assertFalse(eligible('CU2702','2026-11-20',{'CU2702':'2026-11-19'}))
    def test_signed_roll_gap_reconciles(self):
        for q in [2,-2]:
            b=book(1000000);b['positions']['CU']=dict(qty=q,month='CU2611',mark=1000,stop=None)
            freeze(b,'CU','2026-07-06','CU2612',q,'移仓',10)
            pools={'CU':{'CU2611':bar(1000),'CU2612':bar(1100)}};day='2026-07-07'
            qs={s:depth(s,px,day) for s,px in [('CU2611',1000),('CU2612',1100)]}
            stamp=qs['CU2611']['timestamp']
            bad=deepcopy(qs);bad['CU2612'].update(bid_qty=1,ask_qty=1)
            blocked=deepcopy(b);step(blocked,day,pools,S,{stamp:bad})
            self.assertEqual(blocked['positions']['CU']['month'],'CU2611');self.assertFalse(blocked['fills'])
            self.assertEqual(blocked['waits'][0]['status'],'待移仓')
            step(b,day,pools,S,{stamp:qs});self.assertEqual(len(b['fills']),2)
            self.assertAlmostEqual(b['jump'],q*5*100)
            self.assertAlmostEqual(b['equity'],1000000-b['extra'])
            f=attribution(b,b);self.assertAlmostEqual(f['remove_jump']+f['roll_friction']+f['signal_stop'],f['difference'])
            step(b,day,pools,S,{stamp:qs});self.assertEqual(len(b['fills']),2)
    def test_close_stop_only_and_missing_mark(self):
        b=book(10000);b['positions']['CU']=dict(month='CU2611',qty=1,mark=100,stop=95)
        freeze(b,'CU','2026-07-03','CU2612',1,'移仓')
        step(b,'2026-07-06',{'CU':{'CU2611':{**bar(100),'low':90}}},S,{})
        self.assertFalse(b['stops'])
        step(b,'2026-07-07',{'CU':{'CU2611':bar(93)}},S,{})
        self.assertTrue(b['pending']['CU']['stop_exit']);self.assertEqual(b['pending']['CU']['lots'],0)
        step(b,'2026-07-08',{},S);self.assertFalse(b['valid']);self.assertIsNone(attribution(b,b))
    def test_non_open_quote_not_used(self):
        q=depth('CU2611',100,'2026-07-07');q['timestamp']='2026-07-07T14:58:00+08:00'
        self.assertIsNone(opening('CU2611',1,{}, {'CU2611':q},True,'2026-07-07'))
    def test_same_day_high_low_dont_pick_reference_fill(self):
        for b in [bar(100),dict(open=100,high=100,low=100,volume=0),dict(open=100)]:
            self.assertEqual(opening('CU2611',1,{'CU2611':b},{},False,'2026-07-07')[0],100)
            self.assertIsNone(opening('CU2611',1,{'CU2611':b},{},True,'2026-07-07'))
    def test_asynchronous_legs_do_not_trade(self):
        day='2026-07-07';b=book(10000);b['positions']['CU']=dict(month='CU2611',qty=-2,mark=100,stop=None)
        freeze(b,'CU','2026-07-06','CU2612',-1,'减仓且移仓',10)
        a=depth('CU2611',100,day);c=depth('CU2612',105,day)
        c['timestamp']=day+'T09:00:01+08:00'
        quotes={a['timestamp']:{'CU2611':a},c['timestamp']:{'CU2612':c}}
        step(b,day,{'CU':{'CU2611':bar(100),'CU2612':bar(105)}},S,quotes)
        self.assertEqual(len(b['fills']),0);self.assertIn('CU',b['pending']);self.assertAlmostEqual(b['equity'],10000)
if __name__=='__main__':unittest.main()
