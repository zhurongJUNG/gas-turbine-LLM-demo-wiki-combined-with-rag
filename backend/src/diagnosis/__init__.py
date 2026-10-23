"""运行诊断模块 — hd_fault_detect XGBoost 异动检测内核移植（PRD v2.0 四.0）。

源项目：D:\\AI dev\\combustion diagnosis and analysis\\hd_fault_detect
移植要点：
- 权重在 py3.12 + 新版依赖下重训（原 pkl 由 py3.8 + pandas1.3.5 产出，无法加载）
- 异常判定/事件切分/事件分类口径与源项目一致（见 service.py）
- 剔除 matplotlib/tqdm 交互绘图，适配 pandas 3 / numpy 2
"""
