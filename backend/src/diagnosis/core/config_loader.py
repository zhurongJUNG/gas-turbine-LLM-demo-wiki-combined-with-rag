"""模型配置加载（源项目 config/model_parameters.py Config）。

移植适配：load_class_instance 由 importlib 动态路径改为注册表映射——
源 json 中类名形如 'xgb.XGBoostResidualAnomalyDetector'（prefix 'detection_algorithm.'）
与 'OperatingDet1'（prefix 'utils.operating_online.'），统一映射到本模块类。
"""

import json
import os


# class_name（含 prefix 归一后）→ 类 的注册表
def _class_registry():
    from src.diagnosis.algorithm.xgb_detector import XGBoostResidualAnomalyDetector
    from src.diagnosis.core import operating_online

    return {
        "detection_algorithm.xgb.XGBoostResidualAnomalyDetector": XGBoostResidualAnomalyDetector,
        "xgb.XGBoostResidualAnomalyDetector": XGBoostResidualAnomalyDetector,
        "utils.operating_online.OperatingDet1": operating_online.OperatingDet1,
        "utils.operating_online.OperatingDet2": operating_online.OperatingDet2,
        "utils.operating_online.OperatingDet3": operating_online.OperatingDet3,
        "OperatingDet1": operating_online.OperatingDet1,
        "OperatingDet2": operating_online.OperatingDet2,
        "OperatingDet3": operating_online.OperatingDet3,
    }


class Config:
    def __init__(self, config_file=None):
        if config_file is None:
            raise ValueError("必须显式指定模型配置 json 路径")
        self.config_data = self._load_config(config_file)

    @staticmethod
    def _load_config(config_file):
        with open(config_file, 'r', encoding="utf-8") as f:
            return json.load(f)

    def get(self, key, default=None):
        return self.config_data.get(key, default)

    def load_class_instance(self, class_info, prefix: str = ''):
        """按注册表加载类并实例化（替代源项目的 importlib 动态导入）。"""
        class_name = prefix + class_info["class_name"]
        params = class_info["params"]
        registry = _class_registry()
        cls = registry.get(class_name)
        if cls is None:
            raise ValueError(f"未注册的检测器类: {class_name}")
        return cls(**params)


def model_dir(mid: str) -> str:
    """模型目录（models/<mid>/，含 json 配置与 data/model_files 权重）。"""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "models", mid)
