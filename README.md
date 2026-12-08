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
4. 使用页面底部的**损耗反推工具**：选择器件、核对波长、方向（正向 ab / 反向 ba 各自处理）与观察截止条件，从引用该器件的光路中复用有效同配置双端配对，结合发送规格、读数误差和其余已知段损耗，得到该器件非负损耗的单条约束与多条光路的共同可行区间；冲突时列出冲突光路及各自约束，缺谱或读数波长不对的证据逐条标明无法参与。点击“载入反推演示批次”可用北站/西站共用无源段结构一键演示重叠约束、互斥约束和缺数据三种情况。反推只给出测得约束，不改写清单、不触发验收。
5. 封存并下载交接件。任何独立实例可导入交接件，使用其包含的清单与参数复算并校验完整结果。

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
python3 -m lumengauge.verify_workflow infer
```

验证在临时数据库执行真实领域操作并输出结果，正式自动化测试延后安排。`infer` 工作流覆盖内置批次的重叠/反向约束、读数改写造成的互斥、其余段缺谱与读数波长不符的排除、截止收紧导致无证据、器件未被引用，以及 `examples/inference-demo.json` 三个页面预设场景，并断言反推前后验收汇总与持久化清单不变。
