"""异常检测器基类（源项目 detection_algorithm/base.py）。"""


class OutlierDetector:
    def fit(self, X, y, weights=None):
        raise NotImplementedError

    def predict(self, X, y):
        raise NotImplementedError
