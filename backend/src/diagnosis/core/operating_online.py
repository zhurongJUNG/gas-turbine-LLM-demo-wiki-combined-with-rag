"""工况检测器（源项目 utils/operating_online.py）。

移植适配：剔除源文件尾部 __main__ 演示；hd1_97 仅使用 OperatingDet1，
OperatingDet2/3 一并移植保持多模型扩展能力。
"""

import pandas as pd


class OperatingDetBase:
    def __init__(self):
        self.operating = "unknown"

    def get_operating(self):
        return self.operating

    def operating_class(self, data_pd):
        pass


class OperatingDet1(OperatingDetBase):
    """阈值型工况判定：conditions {测点: 阈值}，窗口内测点最小值 > 阈值即 stable。"""

    def __init__(self, operating="unknown", conditions: dict = None, operator="and"):
        super().__init__()
        self.operating = operating
        self.conditions = conditions
        self.operator = operator
        self._start_sample_nums = 0

    def operating_class(self, data_pd):
        temp = [self._operating_class(data_pd, sensor_name, th)
                for sensor_name, th in self.conditions.items()]

        if self.operator == "and":
            self.operating = "unknown" if "unknown" in temp else "stable"
        elif self.operator == "or":
            self.operating = "stable" if "stable" in temp else "unknown"
        else:
            raise ValueError("Invalid logical operator. Use 'and' or 'or'.")
        return self.operating

    def _operating_class(self, data_pd, sensor_name, th=5):
        if data_pd[sensor_name].min() > th:
            return "stable"
        return "unknown"


class OperatingDet2(OperatingDetBase):
    """负荷 + 点火信号型工况判定（stable/start/stop/barring/unknown 状态机）。"""

    def __init__(self, operating="unknown", true_size=5 * 60, power_load="R9MK6E:G9.DWATT",
                 ignition_signal="R9MK6E:B5.9GT_S28FDX"):
        super().__init__()
        self.ignition_signal = ignition_signal
        self.power_load = power_load
        self.operating = operating
        self.last_pd = pd.DataFrame()
        self.true_szie = true_size
        self.concat_size = 2 * self.true_szie - 10
        self.load_th = 250

    def operating_class(self, data_pd):
        if data_pd[self.power_load].min() >= self.load_th:
            self.destroy()
            self.operating = "stable"
        elif data_pd[self.power_load].max() < self.load_th and self.operating == "unknown":
            self.init_operating_analyze(data_pd)
        elif data_pd[self.power_load].min() < self.load_th and self.operating == "stable":
            self.destroy()
            self.operating = "stop"
        elif data_pd[self.power_load].max() < self.load_th and self.operating == "start":
            self.destroy()
            if data_pd[self.ignition_signal].min() < 1:
                self.operating = "barring"
            else:
                self.operating = "start"
        elif data_pd[self.power_load].min() < self.load_th and self.operating == "stop":
            self.destroy()
            if self.fire_resting_flag(data_pd):
                pass
            else:
                self.operating = "stop"
        elif data_pd[self.power_load].max() < self.load_th and self.operating == "barring":
            self.destroy()
            if self.fire_resting_flag(data_pd):
                pass
            else:
                self.operating = "start"

        if data_pd[self.power_load].max() < self.load_th:
            self.fire_resting_flag(data_pd)
        return self.operating

    def fire_resting_flag(self, data_pd):
        if data_pd[self.ignition_signal].min() < 1:
            self.operating = "barring"
            return True
        return False

    def init_operating_analyze(self, data_pd):
        if self.fire_resting_flag(data_pd):
            pass
        else:
            self.operating = "unknown"

    def destroy(self):
        self.last_pd = pd.DataFrame()


class OperatingDet3(OperatingDetBase):
    """转速 + 水洗信号型工况判定。"""

    def __init__(self, operating="unknown", power_load="R9MK6E:G9.DWATT", wash="R9MK6E:s9.L83WW_GT",
                 speed="R9MK6E:S9.TNH1_RPM"):
        super().__init__()
        self.power_load = power_load
        self.speed = speed
        self.wash = wash
        self.operating = operating
        self.ratio = 0.5

    def operating_class(self, data_pd):
        if data_pd[self.speed].max() > 10:
            if (data_pd[self.wash] == 1).any():
                self.operating = "barring"
            else:
                if data_pd[self.power_load].min() > 300:
                    self.operating = "stable"
                else:
                    if self.operating == "stable":
                        self.operating = "stop"
                    elif self.operating == "barring":
                        self.operating = "start"
                    elif self.operating == "start":
                        self.operating = "start"
                    elif self.operating == "stop":
                        self.operating = "stop"
                    elif self.operating == "unknown":
                        self.init_operating_analyze(data_pd)
        else:
            self.operating = 3  # 盘机
        return self.operating

    def init_operating_analyze(self, data_pd):
        if data_pd[self.speed].min() > 400 and \
                (is_ascending(data_pd, self.power_load) or is_ascending(data_pd, self.speed)):
            self.operating = "start"
        elif data_pd[self.speed].min() > 1000 and \
                (is_descending(data_pd, self.power_load) or is_descending(data_pd, self.speed)):
            self.operating = "stop"
        else:
            self.operating = "unknown"


def is_descending(df, column_name):
    diff_values = df[column_name].diff()
    return all(diff_values.dropna() < 0)


def is_ascending(df, column_name):
    diff_values = df[column_name].diff()
    return all(diff_values.dropna() > 0)
