# 周度基金持仓数据

独立 CTA 预览使用两组公开报告，分别展示基金多头、空头及净持仓。净持仓等于多头减空头，单位沿用各交易所口径。基金分类同时涵盖多种交易策略，报告无法单独识别 CTA。境外价格面板采用连续报价，持仓对应下表所列交易所和整组到期合约。

| 数据 | 品种与代码 | 原始字段 | 频率与单位 |
| --- | --- | --- | --- |
| LME COTR | 铜 CA、铝 AH、铅 PB、锌 ZS、镍 NI、锡 SN | Number of Positions → Total → Investment Funds → Long / Short | 周度，手，包含期权 Delta 等值，保留小数 |
| CFTC Disaggregated Futures Only | COMEX 铜 085692、金 088691、银 084691 | M_Money_Positions_Long_All、M_Money_Positions_Short_All | 周度，期货张数，Spreading 单列 |

LME 工作簿的 A3 是持仓日，A4 是报告生成时间，F12 和 G12 是基金多头和空头合计。常规周取周五收盘，次周二公布；遇英国银行假日，以工作簿持仓日和文件时间为准。2026 年早期工作簿为旧版二进制 Excel，部分官方链接使用相同名称的 xlsx 后缀。[LME 报告口径](https://www.lme.com/en/Market-Data/Reports-and-data/Commitments-of-traders) · [铜周报索引](https://www.lme.com/Market-data/Reports-and-data/Commitments-of-traders/Copper) · [英国银行假日](https://www.gov.uk/bank-holidays)

CFTC 从分项纯期货年度文件提取三个市场代码，再逐期核对官方日期归档的 Managed Money 多空列。常规报告在纽约周二观测、周五 15:30 美东时间公布，联邦假日可能顺延。年度文件与逐期原报意见不一致时，刷新会输出具体日期与品种并保留现有快照。[CFTC 数据定义](https://publicreporting.cftc.gov/stories/s/ubmb-6exi) · [2026 年度文件](https://www.cftc.gov/files/dea/history/fut_disagg_txt_2026.zip) · [官方发布日程](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)

## 历史日期如何取数

每行的 `date` 是持仓日。`source_updated_at` 对应周报文件的 HTTP Last-Modified，LME 还取其与工作簿生成时间的较晚者。缺少响应时间戳时，使用实际抓取时间。文件时间是可核验的代理值，不能精确到首次公开的时刻。因此，`available_from` 统一从文件时间转换为上海日期的**下一个自然日**起生效。选定日期 D 时，只允许使用 `date <= D` 且 `available_from <= D` 的记录，再按持仓日选最近一期。早期无可见记录时留空。

例如，2026-11-24 的 COMEX 报告因感恩节于 11 月 30 日美东时间归档。上海日期为 12 月 1 日，预览从 12 月 2 日起可见。该期金多头 122,882 张、空头 21,471 张、净多 101,411 张。LME 铜 11 月 27 日当周多头 41,821.20 手、空头 39,987.08 手、净多 1,834.12 手，同样从 12 月 2 日可见。[CFTC 当期原报](https://www.cftc.gov/files/dea/cotarchives/2026/futures/other_sf112426.htm) · [LME 铜当期工作簿](https://www.lme.com/-/media/files/data/cotrs/ca-copper/mifid-weekly-cotr-report--ca--01122026.xlsx)

## 本地刷新

在预览工作目录运行 `python cta_weekly.py`。从空文件重建 2026 年早期二进制工作簿时，需在运行环境安装 `xlrd==2.0.2`。日常刷新补入缺期，并复核最近两期附近的文件；`python cta_weekly.py --full` 会复核全期历史。官方文件可用、各项均核对通过后，脚本原子替换 `data/cta-weekly.json`。数值修订会中止刷新，保留上一版以供核查。周度文件使用本地代码手动刷新，网页切换日期只读取快照。
