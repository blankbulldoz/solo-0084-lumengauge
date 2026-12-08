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
5. 不同小组各自封存交接件后，在合流复核区选择两份及以上交接件，按当前观察截至刻度与允许时间差合流：先各自复算，再核对配置与光路定义内容、合并现场读数，查看补全验收与仍不能确认的光路，成功后下载可独立复算的合流交接件。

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
python3 -m lumengauge.verify_workflow confluence
```

验证在临时数据库执行真实领域操作并输出结果，正式自动化测试延后安排。
