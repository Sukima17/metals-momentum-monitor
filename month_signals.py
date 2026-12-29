"""Build signal K lines without future back-adjustment. Raw legs alone set cash risk."""
import json
from collections import defaultdict
from datetime import datetime
from domestic_sessions import session_day
from close_packet import build
from month_data import ASSETS,CFG,ROOT,cleanbar
import momentum_monitor as m
from research_backtest import compare_strategies

def trading_day(stamp, symbol=None):
    root = symbol.rstrip('0123456789') if symbol is not None else None
    return session_day(datetime.fromisoformat(stamp), root)


class Source:
    def __init__(self,vintage):
        self.daily={};self.hour={};self.hourdays=defaultdict(dict)
        # Later vintages cannot override an earlier run if an explicit vintage is requested.
        for folder in sorted((ROOT/'vendor').glob('*')):
            if folder.name>vintage:continue
            for p in folder.glob('*.json'):
                s,tf=p.stem.split('-');bars=json.loads(p.read_text(encoding='utf8'))['bars']
                if tf=='daily':self.daily[s]=bars
                if tf=='60':
                    self.hour[s]=bars
                    grouped=defaultdict(list)
                    for b in bars:
                        if cleanbar(b) and (day := trading_day(b['datetime'], s)):
                            grouped[day].append(b)
                    self.hourdays[s]=grouped
def scaled(b,k):
    return {**b,**{f:b[f]*k for f in ('open','high','low','close')}}
class Series:
    def __init__(self):
        self.raw=[];self.adj=[];self.hr=[];self.ha=[];self.seg=None
    def push(self,day,root,route,chain,src):
        symbol=route['active'] or (route['plan'] or {}).get('to')
        if not symbol or not cleanbar(chain.get(symbol)):return None
        bar=dict(chain[symbol],datetime=day);k=route['scale']
        if self.seg!=route['segment']:
            self.__init__();self.seg=route['segment']
            # The chosen leg's own past is allowed only to warm TODAY's indicators.
            # No earlier mapping, signal, position or fill is created by this seed.
            warm=[b for b in src.daily.get(symbol,[]) if b['datetime'][:10]<day and cleanbar(b)][-450:]
            self.raw=warm[:];self.adj=[scaled(b,k) for b in warm]
            hs=[b for b in src.hour.get(symbol,[]) if (trading_day(b['datetime'], symbol) or '9999')<day and cleanbar(b)][-180:]
            self.hr=hs[:];self.ha=[scaled(b,k) for b in hs]
        self.raw.append(bar);self.adj.append(scaled(bar,k))
        hours=src.hourdays[symbol].get(day,[])
        if not hours or hours[-1]['datetime'].replace('T',' ')!=day+' 15:00:00':
            self.hr=[];self.ha=[]
        else:
            self.hr=(self.hr+hours)[-200:];self.ha=(self.ha+[scaled(b,k) for b in hours])[-200:]
        return symbol
    def signal(self,day,root,adjusted,raw_symbol,chain,src):
        d=self.adj if adjusted else self.raw;h=self.ha if adjusted else self.hr
        if len(d)<65 or len(m.aggregate_weekly(d))<25:return None,'待核：真实日K/周K预热不足'
        if not h or len(h)<25 or h[-1]['datetime'].replace('T',' ')!=day+' 15:00:00':return None,'待核：缺同分月、同日收盘小时K或预热不足'
        if d[-1]['datetime'][:10]!=day:return None,'待核：缺同日确认收盘'
        a=ASSETS[root];tick=a['tick']*d[-1]['close']/self.raw[-1]['close']
        # rank using exactly the existing model's daily candidates / thresholds, not a new champion list.
        comp=compare_strategies(d,[],dict(a,tick=tick),CFG)
        selection=m.select_asset_strategy(comp,CFG)
        bar=d[-1];virtual=dict(a,tick=tick,daily_date=day,daily_open=bar['open'],daily_close=bar['close'],
            daily_candles=[dict(bar,date=day)],strategy_selection=selection,risk_levels={'entry_reference':bar['close'],'source_date':day})
        pkt=build(virtual,d,h,CFG)
        if not pkt:return None,'待核：收盘信号口径未通过'
        b=chain.get(raw_symbol);atr=raw_atr(raw_symbol,day,chain,src)
        if not cleanbar(b) or not atr:return None,'待核：缺目标实月日K/ATR'
        px=b['close'];levels=m.research_risk_levels(px,px,px,atr)
        sel=selection.get('selected')
        if sel and pkt['strategy_comparison']:
            sel={**sel,'latest_target':pkt['strategy_comparison'][0]['latest_target']}
        return {**a,**pkt,'risk_levels':levels,'strategy_selection':{'selected':sel},'daily_date':day,'price':px,
            'daily_close':px,'raw_atr':atr,'raw_symbol':raw_symbol},None
def raw_atr(symbol,day,chain,src):
    if symbol not in chain or not cleanbar(chain[symbol]):return None
    history=[b for b in src.daily.get(symbol,[]) if b['datetime'][:10]<day and cleanbar(b)][-40:]
    history.append(dict(chain[symbol],datetime=day))
    return m.rolling_atr(history,14)[-1] if len(history)>=15 else None
