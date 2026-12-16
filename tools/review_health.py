"""Explain the coverage denominator without inventing a missing tick or signal."""
from math import isfinite

STYLE = '风格：估值、月差、分位、模型分齐全'


def explain(mods, day, styles, market, foreign, reports, zero=()):
    quotes = {x['symbol']:x.get('quote_time') for c in (market.get('categories') or {}).values()
              for x in c.get('members', [])}

    def reason(name, k):
        if name == '全市场报价':
            if k in zero and not quotes.get(k):
                return '郑商所日表各月合计成交 0 手，主连无有效报价'
            return ('报价停在 ' + quotes[k]) if quotes.get(k) else '主连未返回有效价格和前结算价，未计入涨跌'
        if name == STYLE:
            row = styles.get(k)
            if not row:
                return '缺 ' + day + ' 风格行情'
            why = []
            def absent(f):
                return not isinstance(row.get(f), (float,int)) or not isfinite(row[f])
            if absent('value'):
                why.append('估值：约五年前窗口有效收盘不足 180 条')
            if absent('spread'):
                code = k[:-1] + day[2:4] + day[5:7]
                why.append((code + ' 当日成交量为 0' if code in zero else '近月两腿收盘未核齐') + '，不算月差与分位')
            elif absent('rank'):
                why.append('月差腿连续不变，分位暂停' if row.get('curveStatus')=='stale' else '分位缺 252 个有效历史样本')
            if absent('votes'):
                why.append('无同日模型分')
            return '；'.join(why)
        if name=='海外 CTA':
            a = foreign[k]
            return '应核 '+a['expected_weekday']+'，实有 '+(a['latest'] or '无收盘')+('，缺同日模型' if not a['same_model_row'] else '')
        if name=='官方基金周报':
            return '最近可核实周报 '+(reports.get(k) or '缺失')+'，不以行情推算'
        return '未通过「'+mods[name]['policy']+'」核验，基准收盘 '+day

    for name, row in mods.items():
        if row.get('missing') and not row.get('missing_detail'):
            row['missing_detail']={k:reason(name,k) for k in row['missing']}


def budget(plan, day, next_day):
    from math import floor
    if not plan or not next_day or plan.get('signal_date')!=day or plan.get('execution_date')!=next_day:
        return '缺当日下期目标'
    n=plan.get('target_lots')
    if plan.get('stop_exit'):
        return '' if n==0 else '收盘止损未清零'
    b=plan.get('sizing_basis') or {}
    if b.get('sizing_policy')!='post_cap_v1':
        return '无封顶后降仓依据'
    keys=['pre_vol_budget_pct','vol_multiplier','budget_pct','equity','margin_per_lot']
    if not all(isinstance(b.get(k),(int,float)) and isfinite(b[k]) and b[k]>=0 for k in keys):
        return '预算或乘数缺项'
    pre,factor,after,equity,margin=(b[k] for k in keys)
    if factor>1 or after>pre*factor+1e-8 or not equity or not margin:
        return '降仓后预算或权益不符'
    if not isinstance(n,int) or abs(n)!=floor(after/100*equity/margin+1e-10):
        return '冻结手数与预算不符'
    return ''

def audit_budget(mods,book,pool,ids,d):
    if d<'2026-12-16':
        return
    labels={'original':'原盘','overview_method_v1':'总览适配盘','overview_four_v1':'四法共识盘'}
    missing={}
    stops={}
    def protection(k,p,confirmed):
        if confirmed!=d:
            stops[k]='缺同日盯市，不能沿用此前持仓状态'
            return
        q=p.get('signed_lots')
        stop=p.get('stop_price')
        if not isinstance(q,int) or (q and not (isinstance(stop,(int,float)) and isfinite(stop) and stop>0)):
            stops[k]='缺实持手数或止损线'
    for key,label in labels.items():
        group=book if key=='original' else (book.get('selective_challengers') or {}).get(key,{})
        entries={p['asset_id']:p for p in group.get('positions',[])}
        for i in pool:
            p=entries.get(i,{})
            k=label+'/'+i
            reason=budget(p.get('frozen_plan'),d,book.get('next_session')) if group.get('book_day')==d else '账户未确认同日盯市'
            if reason:
                missing[k]=reason
            protection(k,p,group.get('book_day'))
    solo={p['asset_id']:p for p in book.get('individual_forced',{}).get('accounts',[])}
    for i in ids:
        item=solo.get(i,{})
        protection('进攻盘/'+i,item,item.get('confirmed_date'))
    for label,n,why in [('三盘波动仓控：预算与手数',3*len(pool),missing),
                        ('实持止损线或空仓状态',3*len(pool)+len(ids),stops)]:
        mods[label]=dict(ready=n-len(why),total=n,missing=list(why),missing_detail=why,
                         dates=[d] if n>len(why) else [],policy='同日核验，止损退出优先，不补单')
