# 20 个期货品种的日终总持仓：来源、时点与核对

**16:00–17:00（上海时间）可作为核验窗口，不能视为四所数据已齐的保证。** 下列规则或报表说明了闭市后发布、结算标识或字段含义，未找到四所均承诺在这个时段前完成日表发布的依据。文件时间、首次成功取得完整日表的时间、项目留档时间是三个不同的时间。本文只核对数据口径和证据，不调整交易规则或账本。

## 四所各取哪一列

2026-12-18 更新：下文末尾的 6 日对照是较早的来源排查。实际启用名单以这次 **11 月 6 日至 12 月 17 日的 30 个交易日** 以及 12 月 17 日网站的加权历史为准（仍排除分月回填和来源标记区间）。历史文件没有当时逐分钟可达性的证据。

- CU、AL、PB、ZN、NI、SN、AU、AG、RB、HC、SS、LC：总手数 354/354 一致，1/5/20 日变动分别有 342/294/114 对可比记录，全部一致。可优先取日表，已有加权观测只要出现冲突就不在早批发布。上期所 29/30 份日表正文更新时间早于 16:00，11 月 23 日为 17:33:54。郑商所文件时间 27/30 早于 16:00，30/30 在 16:23:59 之前。
- SF、SM：独立加权历史分别仅 15/28、23/30 一致，早批不采用孤立加权值，要求 7 个基准日全量一致。AO、PT、PD 没有独立加权历史作批量验收；只在双源完全一致时提前用日表，缺日表可沿用经核验的原加权。I、J、JM 沿用加权，不声称大商所直连。缺源不等于零。
- 逐日统计当时真实存在的合约。12 月 17 日 PD 合计 19,389；11 月 19 日合计 15,501（含 PD2612 的 3,220），20 日变化 +25.08%；仅用现存合约回查会得到 +57.90%。未改旧快照或账户。
- 既有上海收盘时钟在 16:00–16:34、16:35–16:59 两段各至多采一次，已取齐不再请求；17 点后只交接同日既有数据。早批仅在当日收盘、盯市和下期冻结齐备后补缺。18:23、20:20 保留原流程。缓存未命中或日期不符不作为当日数据。查看时钟任务摘要的采集时间和来源、网站 refresh-status.json 的实际覆盖，二者可能不同。
- [只读云端回放](https://github.com/Sukima17/metals-momentum-monitor/actions/runs/50236018816)：12 月 17 日数据可核 15/20（交易所 11、加权 4），不等同于 16 点的数据实测。历史启动文件只用于回看基准日，今天永远单独采集。没有分月交易或账户写入。

品种总持仓指同一交易日、同一品种全部挂牌**期货**月份的未平仓单边手数之和。逐月只算一次；保留零成交但有持仓的月份。小计只用来验算，不能再次相加。不可加总多空两边、前 20 名会员、期权、主连或加权代码。每个历史日按当日实际月份分别汇总，例如[郑商所 12 月 10 日行情](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261210/FutureDataDaily.txt)中 SF612 成交 0 手、持仓 4,474 手，硅铁小计 439,853 手；排除零成交合约会少算。[项目日表解析与加总](../tools/interest_close.py)

| 交易所及覆盖品种 | 期货行情与计量依据 | 时间和证据边界 |
|---|---|---|
| 上期所 SHFE（12）：CU AL PB ZN NI SN AO AU AG RB HC SS | [日交易快讯](https://www.shfe.com.cn/reports/tradedata/dailyandweeklydata/?query_date=20260227&query_options=1&query_params=kx&query_product_code=sn_f)的“持仓手”是单边手数，期货与期权分开。[期货日表](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261216.dat)在 `o_curinstrument` 内按 `PRODUCTID`、`DELIVERYMONTH` 取 `OPENINTEREST`。 | 页面注明显示交易期数后才是结算后数据。12 月 16 日样本的 `report_date=20261216`，`o_year_num=231`、`o_total_num=8295`；单有对应日期不足以判定已结算。 |
| 广期所 GFEX（3）：LC PT PD | [日行情](https://www.gfex.com.cn/gfex/rihq/hqsj_tjsj.shtml)与会员排名分列；[交易规则第 85 条（2022 版）](https://www.gfex.com.cn/gfex/llbb/202402/e91439278d3a44b4aefe7ca126167e1a/files/%E5%B9%BF%E5%B7%9E%E6%9C%9F%E8%B4%A7%E4%BA%A4%E6%98%93%E6%89%80%E4%BA%A4%E6%98%93%E8%A7%84%E5%88%99%EF%BC%882022%E5%B9%B44%E6%9C%8829%E6%97%A5%E7%89%88%EF%BC%89.pdf#page=18)列示合约月份、持仓量和变化；[交易管理办法第 41 条（交易所原文，期货公司存档）](https://cfc108.com/zxjtqh/articleFileDir/2024-01/02/c619c50a4d294b4397324a93f3a2d023/2024010214414655715.pdf?aisite-article-file=zxjtqh%2Cc619c50a4d294b4397324a93f3a2d023%2C2024-01-02+14%3A41%3A57#page=11)定义为单边未平仓量。[广期所碳酸锂手册](https://www.gfex.com.cn/gfex/tslcpjt/202608/8ac6f2a81b754582876d921cafa64e20/files/af7181a46b4f4d91a50abe2c306151e9.pdf#page=12)也以手计单边持仓。 | [项目请求](../tools/interest_close.py)用 `trade_type=0`，按 `varietyOrder`、`delivMonth` 核 `openInterest` 及小计。此次重查返回验证页，日期与数值仅据[项目留档](../data/oi-evidence/2026-12-16.json)，无首发时点证据。 |
| 大商所 DCE（3）：I J JM | [日行情入口](https://www.dce.com.cn/dce/channel/list/168.html)应选期货，按品种和交割月份取持仓量。[交易所月报期货行情表注 3](https://www.dce.com.cn/dalianshangpin/resource/cms/article/489932/8507992/2022080208291768754.pdf#page=60)说明单边、手，期权另表。 | [信息管理办法第 9 条（2018 修订文本，期货公司存档）](https://zaixian.dfitc.com.cn/dfitc/resource/cms/article/372783/372812/%E5%A4%A7%E8%BF%9E%E5%95%86%E5%93%81%E4%BA%A4%E6%98%93%E6%89%80%E4%BF%A1%E6%81%AF%E7%AE%A1%E7%90%86%E5%8A%9E%E6%B3%95.pdf#page=2)列明每日行情在闭市后公布，与会员排名分列。这是历史文本，不能证明现时分秒承诺。此次日行情访问超时，未取得三品种官方当日分月小计。 |
| 郑商所 CZCE（2）：SF SM | [期货每日行情文本](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261210/FutureDataDaily.txt)按合约代码读第 11 列“持仓量”，不是“增减量”。[统计表单位说明](https://www.czce.com.cn/cn/rootfiles/2024/11/13/1726395203999319-1726395204016792.pdf#page=44)为单边、手。 | [期货交易管理办法第 32、39 条（2023 版）](https://www.czce.com.cn/cn/uploadfile/2023/04/27/20230427112409129.pdf#page=11)定义单边未平仓量，规定闭市后发布每日信息，未列固定分钟。 |

## 文件时点样本

下表均为 2026 年、上海时间。上期所读日表正文 `update_date`，七份均有期数；郑商所读相应日表 HTTP 响应头 `Last-Modified`，由 GMT 加 8 小时。时间链接指向原始文件，可用 `curl -I` 查看响应头。超时表示本次未取得该响应头，不表示当日未发布。

| 日期 | 上期所：内容更新时间 | 郑商所：文件修改时间 |
|---|---|---|
| 12-09 | [15:24:21](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261209.dat) | 请求超时 |
| 12-10 | [15:26:22](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261210.dat) | 请求超时 |
| 12-11 | [15:22:22](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261211.dat) | 请求超时 |
| 12-14 | [15:18:23](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261214.dat) | [15:40:15](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261214/FutureDataDaily.txt) |
| 12-15 | [15:51:19](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261215.dat) | [15:40:03](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261215/FutureDataDaily.txt) |
| 12-16 | [15:22:19](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261216.dat) | [15:40:32](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261216/FutureDataDaily.txt) |
| 12-17 | [15:38:18](https://www.shfe.com.cn/data/tradedata/future/dailydata/kx20261217.dat) | [15:39:35](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261217/FutureDataDaily.txt) |

这些样本的文件时间都早于 16:00，无法反推当时从运行环境请求是否成功。另据 [12 月 16 日留档](../data/oi-evidence/2026-12-16.json)，`observed_at` 是 20:30:53，内含 17 个品种的分月记录和 3 个大商所品种的加权序列；不构成 17:00 前四所官方日行情全量到齐的证明。若要验证窗口可靠性，应分所记录首次拿到目标日、已结算、分月与小计一致的数据时间，另记未通过原因；不可把计划运行时间当作成功时间。

## 东财加权序列能否直接等同官方合计

[项目取数代码](../style_interest.py)向[东方财富日线接口（硅铁示例）](https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=159.sffi&klt=101&fqt=1&lmt=5&end=20261215&iscca=1&fields1=f1,f2,f3,f4,f5,f6,f7,f8&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64&forcect=1)请求 `159.<品种>fi`，将第 13 项（按该请求顺序为 `f63`）读作持仓。这是项目字段解释；本次未取得可独立复核的东财实时回包，也未找到东财保证该字段等于每个交易所结算后分月之和的定义。东财公开的[主连](https://quote.eastmoney.com/qihuo/SFm.html)、[分月](https://quote.eastmoney.com/qihuo/SF703.html)和[会员持仓结构](https://data.eastmoney.com/futures/sh/position.html)是不同对象，不能替代对加权序列的核验。

本地交叉核对使用两个不同日期的快照：[加权候选历史](../dist/style-interest-data.js)取自 Git 版本 `014ec4836ca0aa7efa8de70eb8643fc600813dc2`，截至 12 月 15 日，排除 `shfeThrough`、`sinaThrough` 覆盖区间及 `monthlyDays` 标记日期；[12 月 16 日分月留档](../data/oi-evidence/2026-12-16.json)按品种逐日加总 `contracts`。仅比较两者重合的 11 月 18 日、12 月 9、10、11、14、15 日，未将前者当作后者的原始加权文件。

- AL、AU、CU、LC、NI、PB、RB、SS、ZN：54 对全部相等。SF、SM：12 对中有 7 对不等。样本不支持把加权值一律视作交易所结算后总持仓，也不足以判断差异成因。
- [12 月 10 日郑商所原表](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261210/FutureDataDaily.txt)：SF、SM 的官方小计分别为 439,853、680,589 手，本地加权候选为 441,652、680,590 手。[12 月 14 日原表](https://www.czce.com.cn/cn/DFSStaticFiles/Future/2026/20261214/FutureDataDaily.txt)：官方 468,638、689,817 手，候选 473,112、698,185 手。
- AG、HC、SN 带上期所来源标记，PT、PD 在该加权快照中无记录，I、J、JM 无对应大商所分月表，均未纳入比较。尤其 JM 在上述加权历史中带有 `sinaThrough=2026-12-15`，不能仅凭 `jmfi` 代码认定每条历史值均来自东财。
