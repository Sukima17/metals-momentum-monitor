# 趋势看板指标：动能减弱与带外增仓

这两项是独立的日线风险提示，不参与方向投票、仓位或止损。第一项问“原有方向的价格动能是否在减弱”，第二项问“价格是否处于波动带外，同时品种总持仓上升”。两者都不能直接回答“哪一类交易者在拥挤”，也不能据此断定反转。

## 1. 动能减弱：Percentage Price Oscillator Histogram（PPO 柱，12/26/9）

以收盘价计算：`PPO = 100 × (EMA12 − EMA26) / EMA26`，信号线是 PPO 的 9 期 EMA，柱值 `H = PPO − 信号线`，单位是**百分点**，不是价格单位，柱值不乘 2。Python 库 `ta` v0.11.0 的 EMA 用 `adjust=False`；关闭缺失填充时，在连续有效收盘序列上，第 26 个收盘才有 PPO，第 34 个才有柱值，比较连续三根柱至少需要 36 个收盘。[PPO 源码](https://github.com/bukosabino/ta/blob/565478298cb1d9c8461d69b0296d28e999c1b0ae/ta/momentum.py#L637-L657) · [EMA 源码](https://github.com/bukosabino/ta/blob/565478298cb1d9c8461d69b0296d28e999c1b0ae/ta/utils.py#L64-L66)

**本看板规则：**最近三个已完成交易日 PPO 均为正且 `H[t−2] > H[t−1] > H[t]`，标记“上行动能减弱”；三日 PPO 均为负且柱值严格递增则为“下行动能减弱”。PPO 的正负定方向，不要求柱值同号；相等或 PPO 跨零不触发。上行减速可以发生在价格仍上涨时；这不是库内置的卖出信号，也不是经回测验证的反转概率。备选的 ADX 衡量趋势强度，因方向指数使用绝对值，ADX 回落本身分不出多空，不用它代替此处的方向判断。[ADX 源码](https://github.com/bukosabino/ta/blob/565478298cb1d9c8461d69b0296d28e999c1b0ae/ta/trend.py#L795-L812)

## 2. 价格伸展与增仓：Bollinger %B（20,2）＋品种总持仓 5 日变化

%B 取含当日在内的 20 个收盘价，以上下轨 `U/L = SMA20 ± 2 × 总体标准差20`（分母 20，而非 19）计算 `%B = (收盘 − L) / (U − L)`。在上轨取 1，下轨取 0；只有严格大于 1、小于 0 才在轨外。零带宽时无定义，不填作“中性”。[布林带源码](https://github.com/bukosabino/ta/blob/565478298cb1d9c8461d69b0296d28e999c1b0ae/ta/volatility.py#L79-L99) · [%B 源码](https://github.com/bukosabino/ta/blob/565478298cb1d9c8461d69b0296d28e999c1b0ae/ta/volatility.py#L140-L152)

**本看板规则：**确认价格与同品种总持仓（OI）的最近六个交易日逐一对齐，按 `100 × (OI[t] / OI[t−5] − 1)` 计算增幅。%B 在上／下轨外，且增幅严格大于零，才标记“上轨外增仓／下轨外增仓”。这是当前状态，可以连续多天出现，不是首次突破事件。日期不齐、起点无有效分母、只有主连续单一合约时，不确认品种增仓。换月和分月覆盖变化仍可能影响读数。即使价格与持仓同时上升，每张新增期货合约也同时对应多空双方，不能称为“净流入”或已证实的“多头拥挤”。[CME：持仓统计只计合约一侧](https://www.cmegroup.com/trading/about-volume.html)

## 3. 有分组持仓时，才谈哪一侧相对拥挤

CFTC 的分项商品报告披露资金管理者等组别的多仓、空仓和部分组别的套利仓。一个可复核的量是**组别净仓占总持仓比**：`100 × (该组多仓 − 该组空仓) / 同报告总持仓`，不把套利仓当作单边仓。另一个量是 **COT Index**：在固定回看窗口，以组别净仓计算 `100 × (本期净仓 − 窗口最低净仓) / (窗口最高净仓 − 窗口最低净仓)`。后者是极差位置，不是历史排名百分位，也不是该组占市场的份额；若极差为零则无定义。两项结合可区分“相对自身历史偏多”与“绝对净多”：长期净空的组别亦可处于自身历史高点。[CFTC 报告说明](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) · [组别净仓占比与 COT Index 源码](https://github.com/bobbynhub/cot-dashboard/blob/0fd1a690ca7f1afa3b747ea939fb75d39360612c/site/app.mjs#L2-L21)

以上分组指标仅为对照，未接入看板。不能用美国某市场的周报或国内品种总 OI 代填国内市场的交易者分类；要判断持仓拥挤，需同市场、同范围、同口径的分组多空仓与足够历史，并按报告**实际发布时间**回放，不能从持仓统计日提前使用报告。[CFTC 发布与报告口径](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm)

## 4. 操作清单的源码对照：触发、仓位和退出分别判断

- **入场是事件，不是每天重复的方向标签。** vn.py 的 DoubleMa 默认用 10/20 期简单均线；快线必须从上一根严格低于慢线变为本根严格高于慢线（下穿反之），才按已有仓位提交开仓或反手委托。如果两根都在慢线上方，即使趋势仍偏多，也没有新的金叉。[默认参数](https://github.com/vnpy/vnpy_ctastrategy/blob/7a8768de9784dda35a7b261a7ade1dbfbff50919/vnpy_ctastrategy/strategies/double_ma_strategy.py#L20-L23) · [交叉及委托条件](https://github.com/vnpy/vnpy_ctastrategy/blob/7a8768de9784dda35a7b261a7ade1dbfbff50919/vnpy_ctastrategy/strategies/double_ma_strategy.py#L76-L99)
- **触轨与退出可以是两套条件。** vn.py 的 BollChannel 在 15 分钟线上，空仓且 CCI 为正时在上轨挂买入停止单，为负时在下轨挂卖空停止单，默认一手；有持仓时另按持仓阶段高点减 ATR 倍数（多）或低点加 ATR 倍数（空）挂退出单。这个例子用通道等突破，并不把上轨当作天然卖点。[参数](https://github.com/vnpy/vnpy_ctastrategy/blob/7a8768de9784dda35a7b261a7ade1dbfbff50919/vnpy_ctastrategy/strategies/boll_channel_strategy.py#L20-L25) · [入场与退出分支](https://github.com/vnpy/vnpy_ctastrategy/blob/7a8768de9784dda35a7b261a7ade1dbfbff50919/vnpy_ctastrategy/strategies/boll_channel_strategy.py#L90-L124)
- **同一方向不等于同一手数。** pysystemtrade 把目标日现金波动除以单份合约以账户货币计的日波动，再乘以标准化的组合预测，得到单品种子系统的原始目标仓位；在目标与预测不变时，单份合约波动越高，原始目标手数绝对值越小。这一步不是最终组合仓位或下单手数。[波动缩放因子](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/positionsizing.py#L195-L203) · [子系统目标仓位](https://github.com/pst-group/pysystemtrade/blob/bbf5cf823e16be1cca27493a94099eb8cf33f6e7/systems/positionsizing.py#L122-L133)

**本看板怎么用：**读到“上行动能减弱／上轨外增仓”时，空仓者先问原定入场条件是否真的触发，持仓者按原定仓位与退出规则复核；下行按相反方向读。警示本身既不发起委托，也不移动止损。这些源码展示的是不同环节如何分工，不是对本看板日线组合、参数或收益的验证。
