"""XGBoost 残差/分位区间异常检测器（源项目 detection_algorithm/xgb.py）。

移植适配：
- xgboost 3.x：objective 'reg:quantileerror' 参数名保持（3.x 兼容旧名 reg:quantileerror）
- numpy 2 / sklearn 1.9：API 无破坏性变化
- 剔除文档级示例代码；保持类名与训练/推理接口不变（权重 pickle 按本模块路径反序列化）
"""

import numpy as np
import xgboost as xgb
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from src.diagnosis.algorithm.base import OutlierDetector


class XGBoostResidualAnomalyDetector(OutlierDetector):
    def __init__(self, threshold_multiplier=3, contamination=None, quantile_alpha=None, quantile_beta=None):
        """
        参数：
        - threshold_multiplier: 异常检测的阈值倍数（基于残差的标准差）。
        - contamination: 异常点的比例（如果指定，则忽略 threshold_multiplier）。
        - quantile_alpha: 分位数回归的分位数（如 0.005 表示 0.5% 分位数）。
        - quantile_beta: 残差占预测中位数比例的业务阈值（训练端规则，推理端由统一口径覆盖）。
        """
        super().__init__()
        self.model = xgb.XGBRegressor(objective='reg:squarederror', n_estimators=100, learning_rate=0.1)
        self.threshold_multiplier = threshold_multiplier
        self.residual_mean = None
        self.residual_std = None
        self.sigma_threshold = None
        self.contamination_threshold = None
        self.contamination = contamination
        self.quantile_alpha = quantile_alpha
        self.quantile_model_lower = None
        self.quantile_model_upper = None
        self.quantile_model_median = None
        self.quantile_beta = quantile_beta

    def fit(self, X, y, weights=None):
        if weights is None:
            x_train, x_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42)
            self.model.fit(x_train, y_train)
        else:
            x_train, x_test, y_train, y_test, weights_train, weights_test = train_test_split(
                X, y, weights, test_size=0.2, random_state=42)
            self.model.fit(x_train, y_train, sample_weight=weights_train)

        y_pred = self.model.predict(x_test)
        mse = mean_squared_error(y_test, y_pred)
        print(f"测试集 MSE: {mse:.4f}")
        r2 = r2_score(y_test, y_pred)
        print(f"测试集 R² Score: {r2:.4f}")

        # 分位数回归（区间带）
        if self.quantile_alpha is not None:
            self.quantile_model_lower = xgb.train(
                {"objective": "reg:quantileerror", "quantile_alpha": self.quantile_alpha},
                xgb.QuantileDMatrix(X, y), num_boost_round=100)
            self.quantile_model_upper = xgb.train(
                {"objective": "reg:quantileerror", "quantile_alpha": 1 - self.quantile_alpha},
                xgb.QuantileDMatrix(X, y), num_boost_round=100)
            self.quantile_model_median = xgb.train(
                {"objective": "reg:quantileerror", "quantile_alpha": 0.5},
                xgb.QuantileDMatrix(X, y), num_boost_round=100)

        self.decision_scores(X, y)

    def decision_scores(self, X, y):
        y_pred = self.model.predict(X)
        residuals = y - y_pred
        residuals_abs = np.abs(residuals)

        self.residual_mean = np.mean(residuals_abs)
        self.residual_std = np.std(residuals_abs)
        print(f"训练集上的残差均值: {self.residual_mean:.4f}, 残差标准差: {self.residual_std:.4f}")

        if self.contamination is not None:
            self.contamination_threshold = np.percentile(residuals_abs, 100 * (1 - self.contamination))
        else:
            self.sigma_threshold = self.residual_mean + self.threshold_multiplier * self.residual_std

    def predict(self, X: np.ndarray, y: np.ndarray):
        """返回 (y_pred, y_pred_lower, y_pred_upper, anomalies)。"""
        y_pred = self.model.predict(X)
        y_pred_lower, y_pred_upper = [], []

        if self.quantile_alpha is not None:
            y_pred_lower = self.quantile_model_lower.predict(xgb.DMatrix(X))
            y_pred_upper = self.quantile_model_upper.predict(xgb.DMatrix(X))
            y_pred_median = self.quantile_model_median.predict(xgb.DMatrix(X))
            anomalies = (y < y_pred_lower) | (y > y_pred_upper)
            if self.quantile_beta is not None:
                # 训练端相对规则（demo 推理侧被统一绝对阈值口径覆盖，见 service.py）
                anomalies = anomalies & (np.abs(y - y_pred_median) > self.quantile_beta * y_pred_median)
        else:
            residuals = np.abs(y - y_pred)
            if self.contamination is not None:
                anomalies = residuals > self.contamination_threshold
            else:
                anomalies = residuals > self.sigma_threshold

        return y_pred, y_pred_lower, y_pred_upper, anomalies
