"""数据处理器（源项目 utils/data_processor.py）。

移植适配：
- pandas 3.x：applymap → DataFrame.map；其余 API 兼容
- load_data 不再"同名 pkl 优先"（旧 pkl 由 pandas1.3.5 产出，新环境反序列化必炸）；
  显式传 .pkl 路径仍可读取新环境产出的 pkl 缓存
- 剔除 matplotlib 绘图与 tqdm 进度条（plot_data 交互入口一并移除）
"""

import os
import pickle
import re

import numpy as np
import pandas as pd


class ElementNotFoundError(Exception):
    pass


class DataProcessor:
    def __init__(self, vir_point_compute_rules: str = None, point_names: dict = None):
        self.df = pd.DataFrame()
        self.clean_df = pd.DataFrame()
        self.vir_point_compute_rules = vir_point_compute_rules
        self.point_names = point_names

    def load_data(self, file_path):
        """读取数据：.pkl 直接反序列化（须为本环境导出），.xlsx 走解析。"""
        if file_path is None or not os.path.exists(file_path):
            raise FileNotFoundError(f"The file {file_path} does not exist.")
        if str(file_path).lower().endswith('.pkl'):
            with open(file_path, 'rb') as f:
                self.clean_df = pickle.load(f)
            return
        if str(file_path).lower().endswith('.xlsx'):
            raw_data = pd.read_excel(file_path, sheet_name=None, header=None)
            if isinstance(raw_data, dict):
                df_list = list(raw_data.values())
                if len(df_list) >= 10:  # 只取前10个
                    df_list = df_list[:10]
                # sheet 数据时间是倒序的，反序拼接
                self.df = pd.concat(df_list[::-1], axis=0, ignore_index=True)
            else:
                self.df = raw_data
            return
        raise ValueError(f"不支持的文件格式: {file_path}（仅支持 .xlsx / .pkl）")

    def process_data(self):
        if not self.df.empty:
            self.clean_df = get_clean_data(df=self.df, vir_point_rules=self.vir_point_compute_rules)
            self.check_data()
        else:
            raise ValueError("Excel 中没有可用数据")

    def save_data(self, file_path):
        if not self.clean_df.empty:
            with open(file_path.replace('.xlsx', '.pkl'), 'wb') as f:
                pickle.dump(self.clean_df, f)

    def check_data(self):
        """所需测点（point_names 的 key）必须都在 clean_df 列中。"""
        col_set = set(self.clean_df.columns)
        for key in self.point_names.keys():
            if key not in col_set:
                raise ElementNotFoundError(f"测点tag： '{key}' 不在数据中")

    def split_train_data(self, det_win_size: int, operating_det, data_type_dict: dict):
        """标注工况列 phase。

        OperatingDet1（阈值型）走向量化快路径：rolling(win).min() > th，
        与逐窗口 operating_class 数值一致；其他工况检测器回退逐窗口循环。
        """
        from src.diagnosis.core.operating_online import OperatingDet1

        n = len(self.clean_df)
        if isinstance(operating_det, OperatingDet1):
            win_mins = [self.clean_df[sensor].rolling(det_win_size).min()
                        for sensor in operating_det.conditions]
            flags = [m.values > th for m, th in zip(win_mins, operating_det.conditions.values())]
            if operating_det.operator == "and":
                is_stable = np.logical_and.reduce(flags)
            else:  # or
                is_stable = np.logical_or.reduce(flags)
            phase_arr = np.where(np.isnan(is_stable) | ~is_stable, "unknown", "stable")
            # 前 win-1 行无完整窗口：沿用首个有效窗口的工况（与源实现垫齐方式一致）
            phase_arr[:det_win_size - 1] = phase_arr[det_win_size - 1]
            self.clean_df['phase'] = phase_arr
        else:
            result_phase = []
            for i in range(det_win_size - 1, n):
                win_df = self.clean_df.iloc[i - det_win_size + 1: i + 1]
                result_phase.append(operating_det.operating_class(win_df))
            result_phase = [result_phase[0]] * (det_win_size - 1) + result_phase
            assert n == len(result_phase), "工况列插入失败！"
            self.clean_df['phase'] = result_phase

        print('工况划分完成: stable=%d, start=%d, stop=%d, barring=%d, unknown=%d' % (
            (self.clean_df['phase'] == 'stable').sum(),
            (self.clean_df['phase'] == 'start').sum(),
            (self.clean_df['phase'] == 'stop').sum(),
            (self.clean_df['phase'] == 'barring').sum(),
            (self.clean_df['phase'] == 'unknown').sum()))


def apply_rule(df, rule):
    """虚拟测点计算规则：'新列名 = 表达式'。"""
    rule_parts = rule.split('=')
    new_column_name = rule_parts[0].strip()
    expression = rule_parts[1].strip()
    df[eval(new_column_name)] = eval(expression)
    return df


def contains_chinese(text):
    return bool(re.search(r'[一-鿿]', text))


def is_datetime_string(series):
    pattern = r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"
    return series.astype(str).str.match(pattern).mean() > 0.9


def find_time_columns(df):
    time_like_columns = []
    for col_idx in range(df.shape[1]):
        temp_series = df.iloc[20:80, col_idx]
        if is_datetime_string(temp_series):
            time_like_columns.append(col_idx)
            break
    return time_like_columns


def get_clean_data(df, vir_point_rules=None):
    """原始宽表清洗：去空行列/中文标签行 → 首行作列名 → 时间列置首 → 数值化 → 排序。"""
    # 0. 删除空值超过阈值的行和列
    new_num_rows, _ = df.shape
    nan_t_h1 = new_num_rows * 0.2
    df = df.dropna(thresh=int(new_num_rows - nan_t_h1), axis=1)

    _, num_columns = df.shape
    nan_t_h2 = num_columns * 0.2
    df = df.dropna(thresh=int(num_columns - nan_t_h2))

    # 1. 删除中文标签名称行（≥5 个中文单元格的行）
    ch_t_h = 5
    df = df[~(df.map(str).apply(lambda row: row.apply(contains_chinese)).sum(axis=1) >= ch_t_h)]

    # 2. 首行作为列名
    df.columns = df.iloc[0]
    df = df[1:]

    # 3. 时间列识别并命名为 date
    time_cols = find_time_columns(df)
    if len(time_cols) == 1:
        df.rename(columns={df.columns[time_cols[0]]: 'date'}, inplace=True)
    else:
        print("Warning: More than one time column found or no time column.")

    # 4. date 移至第一列
    df.insert(0, 'date', df.pop('date'))

    # 5. 去重复列
    df = df.loc[:, ~df.columns.duplicated()]

    # 6. 数值化（pandas 3：Arrow 字符串列不支持整块赋值，逐列转换）
    for col in df.columns[1:]:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    # 7. 删除全 NaN 列与含 NaN 的行（源数据无全 NaN 列；新版数据需先剔除否则整表被清空）
    df = df.dropna(axis=1, how='all')
    df = df.dropna()

    # 8. date 转 datetime 并排序
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    df = df.sort_values(by='date', ascending=True)

    # 9. 虚拟测点
    if vir_point_rules:
        for rule_string in vir_point_rules:
            df = apply_rule(df, rule_string)

    df = df.reset_index(drop=True)
    return df
