"""业务规则告警检测（源项目 utils/data_post_processor.py CustomErrorDetector）。

三类业务告警：超传感器量程（custom1）/ 超控制系统限值（custom2）/ 死点（custom3）。
有状态（缓存跨批次的连续段）→ 每次分析新建实例。
"""

import pandas as pd


class CustomErrorDetector:
    def __init__(self, dead_points_th: int = 30, all_point_dict: dict = None):
        self.cached_df = pd.DataFrame()
        self.last_time_stamp = None
        self.th = dead_points_th
        self.all_point_dict = all_point_dict

    def check_dead_point(self, df: pd.DataFrame, dead_tags_list: list):
        """检查指定列中连续 th 个相同值的死点异常。"""
        df = df.sort_values(by='date').reset_index(drop=True)

        if not self.cached_df.empty:
            combined_df = pd.concat([self.cached_df, df]).sort_values(by='date')
            combined_df = combined_df.drop_duplicates(subset='date', keep='last').reset_index(drop=True)
        else:
            combined_df = df

        info_abnormal = []
        for col in dead_tags_list:
            if col not in combined_df.columns:
                continue
            consecutive_counts = (combined_df[col] != combined_df[col].shift()).cumsum()
            group_sizes = consecutive_counts.value_counts().sort_index()

            for group_id, size in group_sizes.items():
                group_indices = combined_df.index[consecutive_counts == group_id]
                start_idx, end_idx = group_indices[0], group_indices[-1]
                if size >= self.th:
                    info_abnormal.append({
                        "time": f"{combined_df.loc[end_idx, 'date']}",
                        "measure_point": col,
                        "msg": "死点异常",
                    })
                else:
                    if end_idx == len(combined_df) - 1:
                        if start_idx > 0 and \
                                combined_df.loc[start_idx - 1, col] != combined_df.loc[start_idx, col]:
                            self.cached_df = combined_df.iloc[start_idx:].copy()
                        else:
                            self.cached_df = pd.DataFrame()
                    else:
                        self.cached_df = pd.DataFrame()
        return info_abnormal

    @staticmethod
    def super_sensor_limits(current_df: pd.DataFrame, tag_dict: dict, msg: str):
        """逐行检查测点是否越上下限。"""
        tag_name_list = list(tag_dict.keys())
        cur_columns = current_df.columns[1:].tolist()
        tag_list_in = list(set(cur_columns).intersection(set(tag_name_list)))

        temp_df = current_df[["date"] + tag_list_in].copy()

        info_abnormal = []
        for _, row in temp_df.iterrows():
            for temp_name in tag_list_in:
                lower_limit, upper_limit = tag_dict[temp_name]
                if row[temp_name] < lower_limit or row[temp_name] > upper_limit:
                    info_abnormal.append({"time": str(row["date"]), "measure_point": temp_name, "msg": msg})
        return info_abnormal

    def process_info_msg(self, clean_df, custom):
        all_tags = list(self.all_point_dict.keys())
        result_list = [{"measure_point": tag,
                        "time": str(clean_df["date"].iloc[-1]),
                        "value": float(clean_df[tag].values[-1]),
                        "msg": []} for tag in all_tags]
        for msg, temp_list in zip(["超传感器正常范围异常", "超控制系统正常范围异常", "死点异常"], custom):
            sensor_list = list({d["measure_point"] for d in temp_list})
            if not sensor_list:
                continue
            for result in result_list:
                if result["measure_point"] in sensor_list:
                    result["msg"].append(msg)
        return {t["measure_point"]: t for t in result_list}

    def abnormal_custom_core(self, current_df, sensor_point_dict: dict, control_point_dict: dict,
                             dead_point_list: list, processed_flag: bool):
        info_abnormal_custom1, info_abnormal_custom2, info_abnormal_custom3 = [], [], []
        if processed_flag:
            if 'date' not in current_df.columns:
                raise ValueError("输入数据必须包含时间列 'date'")
            current_df1 = current_df.copy()
            if self.last_time_stamp is None:
                self.last_time_stamp = pd.to_datetime(current_df['date']).max()
            else:
                current_df1 = current_df[pd.to_datetime(current_df['date']) > self.last_time_stamp]

            info_abnormal_custom1 = self.super_sensor_limits(
                current_df1, msg="超传感器正常范围异常", tag_dict=sensor_point_dict)
            info_abnormal_custom2 = self.super_sensor_limits(
                current_df1, msg="超控制系统正常范围异常", tag_dict=control_point_dict)
            info_abnormal_custom3 = self.check_dead_point(current_df.copy(), dead_tags_list=dead_point_list)

        error_flag = int(bool(info_abnormal_custom1 or info_abnormal_custom2 or info_abnormal_custom3))
        all_info_result = self.process_info_msg(
            current_df, [info_abnormal_custom1, info_abnormal_custom2, info_abnormal_custom3])

        return {"custom": all_info_result, "custom_flag": error_flag, "custom1": info_abnormal_custom1,
                "custom2": info_abnormal_custom2, "custom3": info_abnormal_custom3}
