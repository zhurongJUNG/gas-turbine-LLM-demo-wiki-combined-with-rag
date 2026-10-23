"""hd1_97 权重重训入口（py3.12 + xgboost 3.x / sklearn 1.9 / pandas 3）。

原权重由 py3.8 + pandas1.3.5 产出，新环境无法反序列化 → 用源项目全量训练数据
（79 万行，剔除"训练数据可疑时段清单"后）在本环境重训。

用法（backend 目录）：
    python -m src.diagnosis.train              # 全量数据重训（约 10 分钟）
    python -m src.diagnosis.train --small      # 小样本快速重训（6000 行）
"""

import os
import sys

import pandas as pd

from src.diagnosis.core.base_model import BaseModel
from src.diagnosis.core.config_loader import model_dir

_HD_ROOT = r"D:\AI dev\combustion diagnosis and analysis\hd_fault_detect"
# 全量训练数据（79 万行，2024-04 ~ 2025-09，1 分钟采样）
TRAIN_FULL_XLSX = os.path.join(_HD_ROOT, "Models", "datafiles", "1#排气分散度.xlsx")
# 小样本训练数据（6000 行）
TRAIN_SMALL_XLSX = os.path.join(_HD_ROOT, "Models", "datafiles", "97 燃机排气#1",
                                "1#排气_正常工况.xlsx")
# 可疑时段清单（剔除异常时段，源项目 2026-09-04 剔除重训的依据）
SUSPECT_CSV = os.path.join(_HD_ROOT, "Models", "datafiles", "97 燃机排气#1",
                           "训练数据可疑时段清单.csv")
BUFFER_MIN = 30   # 可疑时段前后各留 30 分钟缓冲


class HDModel(BaseModel):
    """与源项目 Models/hd1_97/Model.py 等价（无后处理逻辑）。"""


def _drop_suspect_periods(dp) -> int:
    """按可疑时段清单剔除异常行（前后各 BUFFER_MIN 分钟缓冲）。返回剩余行数。"""
    suspect = pd.read_csv(SUSPECT_CSV)
    suspect['起始时间'] = pd.to_datetime(suspect['起始时间']) - pd.Timedelta(minutes=BUFFER_MIN)
    suspect['结束时间'] = pd.to_datetime(suspect['结束时间']) + pd.Timedelta(minutes=BUFFER_MIN)

    dates = dp.clean_df['date']
    mask = pd.Series(True, index=dp.clean_df.index)
    for _, row in suspect.iterrows():
        mask &= ~((dates >= row['起始时间']) & (dates <= row['结束时间']))
    dropped = int((~mask).sum())
    dp.clean_df = dp.clean_df[mask].reset_index(drop=True)
    print(f"剔除可疑时段 {len(suspect)} 段 / {dropped} 行，剩余 {len(dp.clean_df)} 行")
    return len(dp.clean_df)


def main():
    small = '--small' in sys.argv
    model = HDModel(train_mode=True, model_dir=model_dir("hd1_97"))
    train_file = TRAIN_SMALL_XLSX if small else TRAIN_FULL_XLSX
    print(f"训练数据: {train_file}")
    model.preprocess_data(file_path=train_file, re_split=True)
    if not small:
        _drop_suspect_periods(model.data_processor)
    model.train_model()
    print("重训完成")


if __name__ == '__main__':
    main()
