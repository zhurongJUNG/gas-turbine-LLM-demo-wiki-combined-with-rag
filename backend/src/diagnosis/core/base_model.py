"""模型基类（源项目 Models/BaseModel.py）。

移植适配：
- 去掉 inspect 调用栈定位 json/权重的魔法，显式传 model_dir
- 剔除 matplotlib 绘图（plot_result/plot_data）
- 保持滑窗特征提取/训练/推理逻辑逐行一致（口径不变）
"""

import copy
import glob
import os
import time

import numpy as np
import pandas as pd
from joblib import dump

from src.diagnosis.core.config_loader import Config
from src.diagnosis.core.data_processor import DataProcessor
from src.diagnosis.core.detector import Detector
from src.diagnosis.core import operating_online as _op_mod


class BaseModel:
    def __init__(self, train_mode=False, model_file_folder: str = None, model_dir: str = None):
        self.train_mode = train_mode
        self.one_predictor_flag = False

        # json 配置：训练模式读模型根目录，推理模式读权重目录（与权重同源）
        self.model_dir = model_dir
        self.model_file_path = os.path.join(model_dir, 'data', 'model_files')
        self.model_dict = {}

        self.ts_detector = Detector()
        if train_mode:
            temp_dir = model_dir
        else:
            if model_file_folder is None:
                folder_paths = glob.glob(os.path.join(self.model_file_path, '*'))
                folders = [f for f in folder_paths if os.path.isdir(f)]
                folders.sort(reverse=True)
                if not folders:
                    raise FileNotFoundError(f"No model weights found in the {self.model_file_path}.")
                temp_dir = folders[0]
            else:
                temp_dir = model_file_folder

        json_files = [f for f in os.listdir(temp_dir) if f.endswith('.json')]
        if not json_files:
            raise FileNotFoundError("No configuration JSON file found.")
        self.config_json_file = os.path.join(temp_dir, json_files[0])

        self.config = Config(self.config_json_file)
        self.model_config = self.config.get("MODEL_CONFIG")
        self.mid = os.path.splitext(os.path.basename(self.config_json_file))[0]

        # 测点信息
        self.ker_point_tags = list(self.config.get('kernel_points').keys())
        self.all_point_dict = self.config.get('measure_points')
        self.ver_point_compute_str = self.config.get('rule_strings')
        self.phase_types_dict = self.config.get('phase_types')
        self.phase_for_model = self.config.get("phase_for_model")

        self.get_points_for_model()
        self.win_size = self.model_config.get("window_size")

        if not self.train_mode:
            self.load_model(temp_dir)

        if self.train_mode:
            self.detector_obj_for_model = {}
            for dt_str in self.points_for_model.keys():
                self.detector_obj_for_model[dt_str] = {'detectors': []}
                detector_params_list = self.model_config[dt_str]
                assert len(detector_params_list) > 0, f"工况:{dt_str}，没有定义检测器"
                for detector_params in detector_params_list:
                    detector = self.config.load_class_instance(detector_params['detector_params'])
                    self.detector_obj_for_model[dt_str]['detectors'].append(detector)

        # 工况检测类
        phase_detector_params = self.model_config["phase_detector_params"]
        self.phase_detector = self.config.load_class_instance(phase_detector_params)
        assert isinstance(self.phase_detector, (_op_mod.OperatingDetBase,)), "工况识别类实例初始化失败！"

        # 数据处理类
        self.data_processor = DataProcessor(vir_point_compute_rules=self.ver_point_compute_str,
                                            point_names=self.all_point_dict)

    def get_points_for_model(self):
        if self.model_config.get("all"):
            self.one_predictor_flag = True
            phase_config = self.model_config["all"][0]
            algorithm_type = phase_config.get("algorithm_type")
            is_features_regression = algorithm_type == "features_regression"
            aux_points = phase_config["auxiliary_points"]
            self.points_for_model = {"all": {
                k: aux_points + [k] if not is_features_regression else aux_points
                for k in self.ker_point_tags}}
        else:
            self.points_for_model = {}
            for phase_str in self.phase_for_model:
                phase_config = self.model_config.get(phase_str)
                phase_config = phase_config[0] if len(phase_config) > 0 else None
                if phase_config is None:
                    raise ValueError(f"{phase_str}的值为 None")
                algorithm_type = phase_config.get("algorithm_type")
                is_features_regression = algorithm_type == "features_regression"
                aux_points = phase_config["auxiliary_points"]
                self.points_for_model[phase_str] = {
                    k: aux_points + [k] if not is_features_regression else aux_points
                    for k in self.ker_point_tags}
        print(f"模型构建使用的测点为：{ {p: len(v) for p, v in self.points_for_model.items()} } 种工况")

    def load_model(self, weight_file_folder: str = None):
        weight_file_path = os.path.join(weight_file_folder, "model_weights.pkl")
        self.model_dict, self.one_predictor_flag = \
            self.ts_detector.load_model(weight_file_path, self.ker_point_tags)
        print('模型加载成功')

    def save_model(self):
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        folder_path = os.path.join(self.model_file_path, timestamp)
        os.makedirs(folder_path, exist_ok=True)
        weight_file_path = os.path.join(folder_path, "model_weights.pkl")
        json_file_path = os.path.join(folder_path, os.path.basename(self.config_json_file))
        dump(self.model_dict, weight_file_path)
        import shutil
        shutil.copy(self.config_json_file, json_file_path)
        print(f"Model weights saved to {weight_file_path}")

    def preprocess_data(self, file_path: str = None, re_split=True, pkl_save_path: str = None):
        """加载 → 清洗 → 工况划分（训练前调用）。"""
        self.data_processor.load_data(file_path=file_path)
        self.data_processor.process_data()
        if ("phase" not in self.data_processor.clean_df) or re_split:
            self.data_processor.split_train_data(det_win_size=self.win_size,
                                                 operating_det=self.phase_detector,
                                                 data_type_dict=self.phase_types_dict)
            if pkl_save_path is not None:
                self.data_processor.save_data(file_path=pkl_save_path)
        print("preprocessed data done")

    def train_model(self):
        if not self.train_mode:
            print("非训练模式！")
            return
        all_df = self.data_processor.clean_df
        assert all_df is not None, "没有训练数据！"
        print(f"用于构建模型的测点为：{self.points_for_model}")
        start_time = time.time()

        for dt_str in self.points_for_model.keys():
            self.model_dict[dt_str] = {key: {'detectors': []} for key in self.ker_point_tags}
            points_dict = self.points_for_model[dt_str]
            assert len(points_dict) > 0, "当前工况模型没有初始化参数"
            for j, k_tag in enumerate(points_dict.keys()):
                detector_list = copy.deepcopy(self.detector_obj_for_model[dt_str]["detectors"])
                print(f"当前构建模型测点为：{k_tag}，工况为：{dt_str}")
                X, y, _ = self.extract_sliding_window_features(
                    df=all_df, target_col=k_tag, feature_cols=points_dict[k_tag],
                    win_size=self.win_size, phase_str=dt_str)
                if j == 0:
                    print(f"工况 {dt_str}，训练样本数量：{y.shape[0]}")
                for detector in detector_list:
                    detector_dict = self.ts_detector.train_detector(detector, X, y)
                    self.model_dict[dt_str][k_tag]['detectors'].append(detector_dict)

        self.save_model()
        print("训练消耗时间: {:.2f} 分钟".format((time.time() - start_time) / 60))

    def extract_sliding_window_features(self, df: pd.DataFrame, target_col: str, feature_cols: list,
                                        win_size: int = 5, phase_str: str = None):
        """滑窗特征（向量化实现，与源项目逐窗口循环数值一致）。

        每个样本对应数据行 i（win_size-1 <= i < n）：
        - 特征列窗口 = rows[i-w+1 .. i]（win_size 个值）
        - 目标列窗口 = rows[i-w+1 .. i-1]（win_size-1 个值，防泄漏）
        - 每列特征 = 窗口原始值 + [均值, 标准差, 变化率]
        - phase 在 df 时：窗口末值为 barring/unknown 跳过；窗口含 start → start，
          含 stop → stop，否则 stable；非统一建模时仅保留 phase_str 工况样本
        """
        from numpy.lib.stride_tricks import sliding_window_view

        n = len(df)
        if n < win_size:
            return np.empty((0, 0)), np.empty(0), np.empty(0, dtype=int)

        # ---- phase 标签（向量化，cumsum 实现 O(n)） ----
        if "phase" in df:
            phase_arr = df['phase'].values.astype(object)
            phase_last = phase_arr[win_size - 1:]                      # 各窗口末值

            def _win_has(val):
                mask = (phase_arr == val).astype(np.int64)
                cs = np.concatenate([[0], np.cumsum(mask)])
                return (cs[win_size:] - cs[:-win_size]) > 0            # 长度 n-win+1

            is_start = _win_has('start')
            is_stop = _win_has('stop')
            keep = ~np.isin(phase_last, ['barring', 'unknown'])
            labels = np.where(is_start, 'start', np.where(is_stop, 'stop', 'stable'))
        else:
            labels = np.full(n - win_size + 1, phase_str, dtype=object)
            keep = np.ones(n - win_size + 1, dtype=bool)

        # ---- 特征（向量化） ----
        n_samples = n - win_size + 1
        col_blocks = []
        for col in feature_cols:
            arr = df[col].values.astype(float)
            w = win_size - 1 if col == target_col else win_size
            if w == 0:
                continue
            # 目标列窗口少末值（防泄漏），swv 产出多一行 → 截断对齐样本数
            wins = sliding_window_view(arr, w)[:n_samples]
            mean_win = wins.mean(axis=1)
            std_win = wins.std(axis=1)             # ddof=0，与 np.std 默认一致
            first, last = wins[:, 0], wins[:, -1]
            rate_win = np.where(first != 0, (last - first) / np.where(first != 0, first, 1), 0.0)
            col_blocks.append(np.column_stack([wins, mean_win, std_win, rate_win]))
        X = np.hstack(col_blocks)

        target_arr = df[target_col].values.astype(float)
        y = target_arr[win_size - 1:]
        idx_arr = np.arange(win_size - 1, n)

        # ---- 过滤（与源实现顺序一致：先剔 barring/unknown，再按工况筛） ----
        X, y, idx_arr, labels = X[keep], y[keep], idx_arr[keep], labels[keep]
        if not self.one_predictor_flag and phase_str is not None:
            sel = labels == phase_str
            X, y, idx_arr = X[sel], y[sel], idx_arr[sel]

        return X, y, idx_arr


class EmptyDictionaryError(Exception):
    pass
