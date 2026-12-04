# COT 持仓怎样进入交易策略

有两份带开源许可证的代码把美国商品期货交易委员会（CFTC）的持仓报告直接转为交易方向。两份代码都用旧版报告（Legacy）的非商业交易者数据。另有针对商品分项报告 Managed Money 的原始研究，交易标的和信号含义与跟踪 CTA 仓位有所区别。

| 来源 | 读取的持仓 | 代码或论文实际做了什么 |
|---|---|---|
| QuantConnect，Apache-2.0 | E-mini 标普 500 期货的 Legacy 非商业净头寸 | 新报告净头寸为正时将 SPY 目标仓位设为 +100%，为负时设为 −100%。净头寸为零时沿用原仓。这是教学策略，源码展示了设置仓位的调用。[策略源码第 20–41 行](https://github.com/QuantConnect/Documentation/blob/a78b5af1a5cb2050479358c385f52342772eb9d8/03%20Writing%20Algorithms/14%20Datasets/11%20Commodity%20Futures%20Trading%20Commission/01%20Commitments%20of%20Traders/98%20Example%20Applications.html#L20-L41) · [许可证](https://github.com/QuantConnect/Documentation/blob/a78b5af1a5cb2050479358c385f52342772eb9d8/LICENSE) |
| costwall/backtest-harness，MIT | Legacy 仅期货报告中，非商业多头与空头占总持仓比例之差 | 以 EUR/USD 为默认品种，用 104 周窗口标准化该比例，在历史样本中确定信号方向和绝对值的第 65 百分位门槛。之后达到门槛才登记模拟多单或空单，四个报告周期后计算收益。代码可核对每笔交易的方向、进出价和成本。[持仓字段](https://github.com/costwall/backtest-harness/blob/83cde6a7f86ae95a8fdb15ce3dd15db12ff6002b/research/cot_backfill.py#L82-L87) · [参数与门槛](https://github.com/costwall/backtest-harness/blob/83cde6a7f86ae95a8fdb15ce3dd15db12ff6002b/research/cot_oos.py#L32-L65) · [交易记录](https://github.com/costwall/backtest-harness/blob/83cde6a7f86ae95a8fdb15ce3dd15db12ff6002b/research/cot_oos.py#L88-L106) · [许可证](https://github.com/costwall/backtest-harness/blob/83cde6a7f86ae95a8fdb15ce3dd15db12ff6002b/LICENSE) |
| 《Journal of Financial and Quantitative Analysis》，表 1 | 商品分项报告中 Managed Money 的持仓变化 | 作者按周把期货持仓变化映射到相应商品生产商的股票。以净变化信号为例，正值买入生产商股票，负值卖空，形成股票多空组合。该例提供论文规则和结果。[论文及表 1](https://doi.org/10.1017/S0022109023000066) |

原油也有更直接的实例。Oxford Institute for Energy Studies 的研究把 Managed Money 持仓的短、长均线用于布伦特期货。短均线在长均线上方时买入，下方时卖出，周五发布后在下周一交易，持有一周。正文展示的是 ICE 布伦特数据。作者提到 CFTC WTI 的结论相近，未刊出 WTI 的明细。[原文第 2 页](https://www.oxfordenergy.org/wpcms/wp-content/uploads/2025/10/Comment-Energy-Quantamentals-7-To-Follow-The-Crowd-or-to-Fade-the-Extremes.pdf#page=2)

## 对 CTA 跟踪的含义

CFTC 的 Managed Money 合并了注册 CTA、注册商品基金运营商（CPO）以及 CFTC 识别的未注册基金。该组的净头寸描述整组资金的合计方向，单凭该数值无法拆分出系统化 CTA 的净头寸。报告通常在美东周五 15:30 公布此前周二的持仓，节假日可能延后，历史回测应从实际发布后才使用该期数据。[CFTC 分类定义](https://www.cftc.gov/MarketReports/CommitmentsofTraders/DisaggregatedExplanatoryNotes/index.htm) · [CFTC 发布日历](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)

Kpler 披露的用途是将模型生成的仓位与 CFTC Managed Money 对照，再将策略表现与 CTA 基准对照。以上开源代码证明 COT 可以驱动交易方向，未提供复现 Kpler 仓位的验证结果。若衡量本项目的仓位跟踪能力，仍须与同品种、同截止日的 Kpler 报告读数计算误差。[Kpler 产品方法说明](https://www.kpler.com/product/commodities/kpler-financial-flows-vs-other-providers) · [本项目校验口径](cta-calibration.md)
