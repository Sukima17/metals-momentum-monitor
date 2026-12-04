# CTA Tracker 发布与本地预览

正式页面从主页目录第 14 项 CTA 进入。默认使用报告起点仓位，周报调整可在页面中手动开启。GitHub Pages 每次发布时按当次已收盘的行情生成 CTA 页面。官方基金周报每天首次成功刷新后单独缓存；数据源暂时不可用时沿用最近已核验的周报，并在下次发布时重试。页面上可查看每份周报的持仓日和可用日期。此流程仅生成研究数据，模拟盘没有 CTA 输入。

双击 `dist/cta.html` 即可离线查看，`dist/cta-preview.html` 是每次刷新一起生成的独立单文件版本。四个视图使用同一份静态收盘快照，品种详情、情景价、中文解读与周报都由代码计算。首页的“返回主页”链接回正式动量站。

## 日常刷新

双击 `refresh-cta-preview.cmd` 更新公开价格和 LME、CFTC 周报，或在本目录运行 `python refresh_cta.py`。有网络时，价格取动量网站发布的已收盘独立 CTA 行情文件。每个品种保留自己的观察日期。程序不读取模拟盘持仓、不发交易委托，不调用语言模型。输出 `dist/cta-insights-data.js` 采用原子替换。断网时可运行 `python refresh_cta.py --offline`，使用本地保存的可核对输入。按日执行同一个命令即可更新，不需要打开聊天。

**新 Kpler 报告。** 可把新 PDF 放入此目录新建的 `kpler-inbox`，或运行 `refresh-cta-preview.cmd --kpler-dir "报告目录"`。本机工具会读取封面和分品种行情截止日，使用既有本地 OCR 和柱长识别程序，将新起点补入 `data/cta-reports.json`。原 PDF 不进入页面。解析器来自工作区 `review/cta_report_replay.py`；依赖 pypdf、Pillow、numpy、tesserocr 和英文 Tesseract 语言包，可用 `--ocr-dir` 指定。未提供新报告时价格、情景与周报照常更新。该页中的 8 期开发 / 5 期评估是本次模型版本的固定对照，新增报告作为未来独立检验。

**维护与复核。** 首次重建 2026 年以前的预热序列时，运行 `python cta_preview.py --offline --raw-dir "原行情缓存目录"`。日常运行使用已随版本保存的预热数据。运行 `python -m unittest discover` 验证阈值、截至日期、仓位、不可见公告和周报原始字段。刷新详细数据来源和实验口径见下列文件。

- [连续强度与留出核验](cta-calibration.md)
- [LME 与 CFTC 原始字段、数据日期与发布时间](cta-weekly.md)
