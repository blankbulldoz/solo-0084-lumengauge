# 光尺 LumenGauge

光纤交付现场的本地光功率验算与验收复核工作台。Python 标准库、HTML、CSS 和原生 JavaScript，无外部服务依赖。

## 启动

在项目根目录运行 Python 3.10 或更新版本：

```bash
python3 -m lumengauge.server
```

浏览器打开 `http://127.0.0.1:8764/`。默认数据保存至 `var/lumengauge.sqlite`。可用 `--port` 与 `--data` 设置回环端口及数据文件。

## 操作

1. 载入演示光路或导入符合 `examples/commission.json` 结构的 JSON 清单。
2. 调整观察截至刻度及双端允许时间差，点击复核清单。选择光路查看甲乙两方向的余量、接收区间、实测及损耗账。
3. 选择器件并编辑候选损耗谱，执行替换演练，观察共用器件带来的多光路变化。
4. 封存并下载交接件。任何独立实例可导入交接件，使用其包含的清单与参数复算并校验完整结果。

数据中的功率、损耗及误差以十分之一 dBm/dB 的整数表示。样例只包含合成光路及读数。详细边界参见 `PROJECT_SPEC.md`。

## 运行验证

```bash
python3 -m compileall -q lumengauge
python3 -m lumengauge.verify_workflow intake
python3 -m lumengauge.verify_workflow budget
python3 -m lumengauge.verify_workflow direction
python3 -m lumengauge.verify_workflow pair
python3 -m lumengauge.verify_workflow reconcile
python3 -m lumengauge.verify_workflow qualification
python3 -m lumengauge.verify_workflow segments
python3 -m lumengauge.verify_workflow trial
python3 -m lumengauge.verify_workflow compare
python3 -m lumengauge.verify_workflow receipt
python3 -m lumengauge.verify_workflow verify
```

验证在临时数据库执行真实领域操作并输出结果。

## 独立边界验证（长期自动化）

另有一套与生产代码解耦的独立验证套件 `independent_verify/`（自带不导入
`lumengauge` 的有限整数模型预言机：端点不等式模型与整数点集枚举模型双路
交叉核对，并附 44 个可手工算边界的命名用例与三条特别证明）：

```bash
python3 -m independent_verify            # 或 ./run_independent_verify.sh
python3 -m independent_verify.replay --list
python3 -m independent_verify.replay --case DUAL-03-PREC-CORNER-OUTSIDE
```

它用小而可穷举的整数功率/损耗/误差网格（预算 91,125 例 + 储备等号
精确扫掠 7,394 例、证据 89,103 例、配对 980 例、44 个命名用例、
240 个组合世界，并在同一进程复跑上述 11 条工作流）三方比对
“手工边界论证 = 独立模型 = 生产实现”，覆盖闭区间等号、双侧储备正好
达标/不足、窗口包含与相交边界、读数误差跨窗与预测点交集、双波长交叉、
缺损耗谱、同组配对与跨配置过滤，以及通过/待复核/不通过优先级；并明确
证明：减小损耗可能因接收功率越过窗口上沿而让验收变差、收窄误差只改变
观测状态而不能替代预算、跨配置读数不构成有效证据。报告写入
`var/independent-verify/report-latest.md`（JSON 同名），偏差自动保存
可重放束到 `var/independent-verify/deviations/`；边界论证与已修复的
PREC-001 优先级偏差见 `independent_verify/BOUNDARY_ARGUMENTS.md` 与
`independent_verify/findings/FINDINGS.md`。全部检查通过时退出码为 0。
