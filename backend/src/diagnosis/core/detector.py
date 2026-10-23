"""检测器调度（源项目 Models/detector.py）——训练/推理/权重加载。"""

import numpy as np
from joblib import load

from src.diagnosis.algorithm.xgb_detector import XGBoostResidualAnomalyDetector


class Detector:
    @staticmethod
    def train_detector(detector, x: np.ndarray, y: np.ndarray) -> dict:
        detector_dict = {'detector_model': None, 'detector_params': {}}
        if isinstance(detector, (XGBoostResidualAnomalyDetector,)):
            detector.fit(x, y, None)
            detector_dict['detector_model'] = detector
        else:
            raise InvalidTypeError("当前检测器实例不是指定类型")
        return detector_dict

    @staticmethod
    def predict_sample(detector_list=None, X: np.ndarray = None, y: np.ndarray = None):
        """批量推理：返回 ([pred, lower, upper], anomalies, [])。"""
        if detector_list is None:
            detector_list = []
        assert len(detector_list) > 0, "预测模型不能为空！"

        predict_values, detect_labels, det_scores = [], [], []
        det_dict = detector_list[0]
        detector_model = det_dict['detector_model']

        if isinstance(detector_model, (XGBoostResidualAnomalyDetector,)):
            pred_m, pred_l, pred_u, anomalies = detector_model.predict(X, y)
            detect_labels = anomalies.astype(int)
            predict_values = [pred_m, pred_l, pred_u]
        else:
            raise InvalidTypeError("当前检测器实例不是指定类型")

        return predict_values, detect_labels, np.array(det_scores)

    @staticmethod
    def load_model(load_model_path, ker_points):
        model_dict = load(load_model_path)
        one_predictor_flag = False
        for work_state_str in model_dict.keys():
            if work_state_str == 'all' and len(model_dict['all'][ker_points[-1]]['detectors']):
                one_predictor_flag = True
        return model_dict, one_predictor_flag


class InvalidTypeError(Exception):
    pass
