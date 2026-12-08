"""光尺 LumenGauge 独立验证套件。

本包是与生产代码 ``lumengauge`` 完全解耦的长期自动化验证：

- :mod:`independent_verify.oracle` 是独立有限模型预言机，**不导入
  ``lumengauge`` 任何模块**；
- :mod:`independent_verify.generator` 用小而可穷举的整数网格生成受控光路；
- :mod:`independent_verify.catalog` 是可手工算出边界的命名用例与三条特别证明；
- :mod:`independent_verify.engine` 把预言机、手工边界值与生产实现三方比对，
  出现偏差时保存最小可重放束；
- :mod:`independent_verify.replay` 重放偏差束或命名用例。

运行：``python3 -m independent_verify``（仓库根目录）。
"""

__version__ = "1.0.0"
