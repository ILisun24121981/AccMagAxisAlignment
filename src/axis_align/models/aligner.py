# src/axis_align/models/aligner.py — Часть 1 из 2
import numpy as np
from typing import Tuple, Dict, Any, Optional


class AccAligner:
    """Чистая математическая модель выравнивания осей сенсора (без GUI)."""

    def __init__(self):
        self.raw_sensor_data: Optional[np.ndarray] = None
        self.raw_filter_data: Optional[np.ndarray] = None
        self.sensor_data: Optional[np.ndarray] = None
        self.filter_axis_data: Optional[np.ndarray] = None
        self.pre_snq_data: Optional[np.ndarray] = None

        self.snq_matrix: Optional[np.ndarray] = None
        self.snq_offset: Optional[np.ndarray] = None

        self.gyro_min: Optional[float] = None
        self.gyro_max: Optional[float] = None

    def set_data(
        self,
        x: np.ndarray,
        y: np.ndarray,
        z: np.ndarray,
        filter_axis: Optional[np.ndarray] = None,
    ) -> None:
        """Инициализирует исходные буферы сенсора и опциональной оси фильтрации (гироскопа)."""
        x_arr = np.asarray(x, dtype=np.float64).ravel()
        y_arr = np.asarray(y, dtype=np.float64).ravel()
        z_arr = np.asarray(z, dtype=np.float64).ravel()

        if len(x_arr) != len(y_arr) or len(x_arr) != len(z_arr):
            raise ValueError("Массивы X, Y, Z должны иметь одинаковую длину.")
        if len(x_arr) == 0:
            raise ValueError("Переданы пустые массивы данных.")

        self.raw_sensor_data = np.column_stack((x_arr, y_arr, z_arr))
        self.sensor_data = self.raw_sensor_data.copy()
        self.pre_snq_data = None

        if filter_axis is not None:
            f_arr = np.asarray(filter_axis, dtype=np.float64).ravel()
            if len(f_arr) != len(x_arr):
                raise ValueError("Массив оси фильтрации (гироскопа) должен совпадать по длине с X, Y, Z.")
            self.raw_filter_data = f_arr
            self.filter_axis_data = self.raw_filter_data.copy()
        else:
            self.raw_filter_data = None
            self.filter_axis_data = None

        self.gyro_min = None
        self.gyro_max = None

    def restore_raw_buffers(self) -> None:
        """Восстанавливает исходные необработанные массивы перед повторным прохождением этапов."""
        if self.raw_sensor_data is not None:
            self.sensor_data = self.raw_sensor_data.copy()
        if self.raw_filter_data is not None:
            self.filter_axis_data = self.raw_filter_data.copy()
        self.pre_snq_data = None
        self.gyro_min = None
        self.gyro_max = None

    def estimate_gyro_noise(self, start_idx: int, end_idx: int) -> Tuple[float, float]:
        """Рассчитывает границы статического шума гироскопа на выбранном интервале."""
        if self.filter_axis_data is None:
            raise ValueError("Буфер гироскопа не инициализирован.")

        n = len(self.filter_axis_data)
        s = max(0, min(int(start_idx), n - 1))
        e = max(s + 1, min(int(end_idx), n))

        segment = self.filter_axis_data[s:e]
        if len(segment) < 5:
            raise ValueError("Выбран слишком короткий интервал для оценки шума гироскопа.")

        self.gyro_min = float(np.min(segment))
        self.gyro_max = float(np.max(segment))
        return self.gyro_min, self.gyro_max

    def filter_buffer_by_gyro(self) -> int:
        """Отфильтровывает динамические точки вращения по зафиксированным границам шума."""
        if self.raw_sensor_data is None or self.filter_axis_data is None:
            raise ValueError("Отсутствуют данные для фильтрации по гироскопу.")
        if self.gyro_min is None or self.gyro_max is None:
            raise ValueError("Сначала зафиксируйте границы нуля гироскопа.")

        mask = (self.filter_axis_data >= self.gyro_min) & (self.filter_axis_data <= self.gyro_max)
        if np.sum(mask) < 10:
            raise ValueError("После фильтрации осталось слишком мало статических точек (< 10).")

        self.sensor_data = self.raw_sensor_data[mask].copy()
        self.pre_snq_data = None
        return int(len(self.sensor_data))
# src/axis_align/models/aligner.py — Часть 2 из 2
    def remove_erroneous_coefficients(self, offset_vec: list, matrix_3x3: list) -> None:
        """Снимает ошибочно применённые при записи телеметрии матрицу и смещение."""
        if self.sensor_data is None:
            raise ValueError("Буфер данных пуст.")

        off = np.asarray(offset_vec, dtype=np.float64).reshape(3)
        mat = np.asarray(matrix_3x3, dtype=np.float64).reshape(3, 3)

        if abs(np.linalg.det(mat)) < 1e-12:
            raise ValueError("Введённая матрица вырождена (определитель равен 0) и не может быть обращена.")

        inv_mat = np.linalg.inv(mat)
        self.sensor_data = (self.sensor_data - off) @ inv_mat.T
        self.pre_snq_data = None

    def sync_snq_coefficients(self, matrix_3x3: list, offset_vec: list) -> None:
        """Сохраняет матрицу и вектор смещения базовой калибровки (acc/mag)."""
        self.snq_matrix = np.asarray(matrix_3x3, dtype=np.float64).reshape(3, 3)
        self.snq_offset = np.asarray(offset_vec, dtype=np.float64).reshape(3)

    def transform_buffer_with_snq(self) -> None:
        """Применяет базовую калибровку к текущему буферу сенсора."""
        if self.sensor_data is None:
            raise ValueError("Буфер данных пуст.")
        if self.snq_matrix is None or self.snq_offset is None:
            raise ValueError("Базовые коэффициенты калибровки не загружены.")

        if self.pre_snq_data is None:
            self.pre_snq_data = self.sensor_data.copy()

        self.sensor_data = self.pre_snq_data @ self.snq_matrix.T + self.snq_offset

    @staticmethod
    def _compute_rotation_angles_deg(rot_mat: np.ndarray) -> Dict[str, float]:
        """Вычисляет общий угол поворота и углы отклонения оси X по осям Y и Z в градусах."""
        cos_theta = float(np.clip((np.trace(rot_mat) - 1.0) / 2.0, -1.0, 1.0))
        total_deg = float(np.degrees(np.arccos(cos_theta)))
        angle_y_deg = float(np.degrees(np.arctan2(-rot_mat[0, 2], rot_mat[0, 0])))
        angle_z_deg = float(np.degrees(np.arctan2(rot_mat[0, 1], rot_mat[0, 0])))
        return {
            "total_deg": total_deg,
            "angle_y_deg": angle_y_deg,
            "angle_z_deg": angle_z_deg,
        }

    def run_alignment(self) -> Dict[str, Any]:
        """Выполняет расчёт матрицы выравнивания осей, итоговой матрицы и углов поворота."""
        if self.sensor_data is None or len(self.sensor_data) < 10:
            raise ValueError("Недостаточно точек для расчёта выравнивания осей.")
        if self.snq_matrix is None or self.snq_offset is None:
            raise ValueError("Не загружены базовые коэффициенты калибровки.")

        step1_data = self.sensor_data.copy()
        n = len(step1_data)

        # Центрируем облако точек
        centroid = np.mean(step1_data, axis=0)
        centered = step1_data - centroid

        # Находим нормаль к плоскости вращения через SVD (наименьшее сингулярное значение)
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        normal = vt[2]
        if normal[0] < 0:
            normal = -normal

        # Строим ортонормированный базис: новая ось X совпадает с normal
        e_x = normal / np.linalg.norm(normal)

        y_proj = np.array([0.0, 1.0, 0.0]) - np.dot(np.array([0.0, 1.0, 0.0]), e_x) * e_x
        if np.linalg.norm(y_proj) < 1e-8:
            y_proj = np.array([0.0, 0.0, 1.0]) - np.dot(np.array([0.0, 0.0, 1.0]), e_x) * e_x
        e_y = y_proj / np.linalg.norm(y_proj)
        e_z = np.cross(e_x, e_y)

        rotation_matrix = np.vstack((e_x, e_y, e_z))

        # Применяем поворот к данным после базовой калибровки
        rotated_all = step1_data @ rotation_matrix.T

        # Отфильтровываем выбросы по оси X по критерию 3 сигм для чистой оценки метрик
        x_vals = rotated_all[:, 0]
        x_mean = float(np.mean(x_vals))
        x_std = float(np.std(x_vals))
        if x_std > 1e-12:
            sigma_mask = np.abs(x_vals - x_mean) <= 3.0 * x_std
            if np.sum(sigma_mask) < max(5, int(0.5 * n)):
                sigma_mask = np.ones(n, dtype=bool)
        else:
            sigma_mask = np.ones(n, dtype=bool)

        corrected_data = rotated_all[sigma_mask]

        # Итоговая комбинированная матрица и смещение: y_final = R * (M_base * x + b_base)
        final_matrix = rotation_matrix @ self.snq_matrix
        final_offset = rotation_matrix @ self.snq_offset

        angles_deg = self._compute_rotation_angles_deg(rotation_matrix)

        yz_before = step1_data[:, 1:3]
        yz_after = corrected_data[:, 1:3]

        metrics = {
            "x_min_before": float(np.min(step1_data[:, 0])),
            "x_max_before": float(np.max(step1_data[:, 0])),
            "x_min_after": float(np.min(corrected_data[:, 0])),
            "x_max_after": float(np.max(corrected_data[:, 0])),
            "macro_min_before": float(np.min(yz_before)),
            "macro_max_before": float(np.max(yz_before)),
            "macro_min_after": float(np.min(yz_after)),
            "macro_max_after": float(np.max(yz_after)),
            "angle_deg": angles_deg["total_deg"],
            "angle_y_deg": angles_deg["angle_y_deg"],
            "angle_z_deg": angles_deg["angle_z_deg"],
        }

        return {
            "step1_data": step1_data,
            "corrected_data": corrected_data,
            "sigma_mask": sigma_mask,
            "rotation_matrix": rotation_matrix,
            "final_matrix": final_matrix,
            "final_offset": final_offset,
            "angles_deg": angles_deg,
            "metrics": metrics,
        }

    def clear(self) -> None:
        """Освобождает все буферы NumPy из оперативной памяти."""
        self.raw_sensor_data = None
        self.raw_filter_data = None
        self.sensor_data = None
        self.filter_axis_data = None
        self.pre_snq_data = None
        self.snq_matrix = None
        self.snq_offset = None
        self.gyro_min = None
        self.gyro_max = None
