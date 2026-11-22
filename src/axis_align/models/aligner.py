# src/axis_align/models/aligner.py — Часть 1 из 2
import numpy as np
from scipy.spatial.transform import Rotation as R
from typing import Dict, Any, Tuple, Optional


class AccAligner:
    """Чистая математическая модель выравнивания осей датчика (акселерометра или магнетометра)."""

    def __init__(self):
        self._raw_sensor_data: Optional[np.ndarray] = None
        self._raw_filter_data: Optional[np.ndarray] = None

        self.sensor_data: Optional[np.ndarray] = None
        self.filter_axis_data: Optional[np.ndarray] = None
        self.pre_snq_data: Optional[np.ndarray] = None

        self.gyro_limit_min: float = 0.0
        self.gyro_limit_max: float = 0.0

        self.snq_matrix: np.ndarray = np.eye(3)
        self.snq_offset: np.ndarray = np.zeros(3)

    def set_data(
        self,
        x: np.ndarray,
        y: np.ndarray,
        z: np.ndarray,
        filter_axis: Optional[np.ndarray] = None,
    ) -> None:
        self._raw_sensor_data = np.column_stack((x, y, z)).astype(float, copy=True)
        self.sensor_data = np.copy(self._raw_sensor_data)
        self.pre_snq_data = None

        if filter_axis is not None:
            self._raw_filter_data = np.asarray(filter_axis, dtype=float).flatten().copy()
            self.filter_axis_data = np.copy(self._raw_filter_data)
        else:
            self._raw_filter_data = None
            self.filter_axis_data = None

    def restore_raw_buffers(self) -> None:
        """Восстанавливает исходные неотфильтрованные буферы при возврате на Этап 1 фильтрации."""
        if self._raw_sensor_data is not None:
            self.sensor_data = np.copy(self._raw_sensor_data)
        if self._raw_filter_data is not None:
            self.filter_axis_data = np.copy(self._raw_filter_data)
        self.pre_snq_data = None
        self.snq_matrix = np.eye(3)
        self.snq_offset = np.zeros(3)

    def remove_erroneous_coefficients(self, offset: list, matrix: list) -> None:
        """Исключает ошибочно применённые при сборе данных коэффициенты калибровки."""
        if self.sensor_data is None:
            raise ValueError("Data buffer is empty.")

        offset_np = np.array(offset, dtype=float)
        matrix_np = np.array(matrix, dtype=float)

        try:
            inv_matrix_t = np.linalg.inv(matrix_np.T)
            self.sensor_data = (self.sensor_data @ inv_matrix_t) + offset_np
            self.pre_snq_data = None
        except np.linalg.LinAlgError:
            raise ValueError("Provided calibration matrix is singular (determinant is 0).")

# src/axis_align/models/aligner.py — Часть 2 из 2
    def estimate_gyro_noise(self, start_idx: int, end_idx: int, safety_margin: float = 1.1) -> Tuple[float, float]:
        if self.filter_axis_data is None:
            raise ValueError("Telemetry data not loaded in Aligner.")

        start_idx = max(0, start_idx)
        end_idx = min(len(self.filter_axis_data) - 1, end_idx)

        if start_idx >= end_idx:
            raise ValueError("Invalid quiet interval indices.")

        total_length = end_idx - start_idx + 1
        edge_offset = int(total_length * 0.10)

        if total_length > 20:
            pure_start = start_idx + edge_offset
            pure_end = end_idx - edge_offset
        else:
            pure_start = start_idx
            pure_end = end_idx

        static_chunk = self.filter_axis_data[pure_start : pure_end + 1]

        mean_val = np.mean(static_chunk)
        max_val = np.max(static_chunk)
        min_val = np.min(static_chunk)

        pos_delta = max_val - mean_val
        neg_delta = mean_val - min_val

        self.gyro_limit_max = mean_val + (pos_delta * safety_margin)
        self.gyro_limit_min = mean_val - (neg_delta * safety_margin)

        return self.gyro_limit_min, self.gyro_limit_max

    def filter_buffer_by_gyro(self) -> int:
        if self.sensor_data is None or self.filter_axis_data is None:
            raise ValueError("Data buffers are uninitialized.")

        gyro_mask = (self.filter_axis_data >= self.gyro_limit_min) & (self.filter_axis_data <= self.gyro_limit_max)
        self.sensor_data = np.copy(self.sensor_data[gyro_mask])
        self.pre_snq_data = None
        return len(self.sensor_data)

    def sync_snq_coefficients(self, matrix: list, offsets: list) -> None:
        self.snq_matrix = np.array(matrix, dtype=float)
        self.snq_offset = np.array(offsets, dtype=float)

    def transform_buffer_with_snq(self) -> None:
        if self.sensor_data is None:
            raise ValueError("Data buffer is empty.")
        if self.pre_snq_data is None:
            self.pre_snq_data = np.copy(self.sensor_data)
        self.sensor_data = (self.pre_snq_data - self.snq_offset) @ self.snq_matrix.T

    def calculate_3sigma_mask(self, data: np.ndarray) -> np.ndarray:
        means = np.mean(data, axis=0)
        stds = np.std(data, axis=0)
        return np.all(np.abs(data - means) <= 3.0 * stds, axis=1)

    def run_alignment(self) -> Dict[str, Any]:
        if self.sensor_data is None or len(self.sensor_data) == 0:
            raise ValueError("No data points available for alignment.")

        step1_data = np.copy(self.sensor_data)

        sigma_mask = self.calculate_3sigma_mask(step1_data)
        filtered_data = step1_data[sigma_mask] if np.sum(sigma_mask) > 10 else step1_data

        mean_vector = np.mean(filtered_data, axis=0)
        data_centered = filtered_data - mean_vector

        _, _, vh = np.linalg.svd(data_centered, full_matrices=False)
        orto_vector_unit = vh[-1, :]

        if orto_vector_unit[0] < 0:
            orto_vector_unit = -orto_vector_unit

        target_vector_unit = np.array([1.0, 0.0, 0.0])

        v_cross = np.cross(orto_vector_unit, target_vector_unit)
        v_dot = np.dot(orto_vector_unit, target_vector_unit)
        v_cross_norm = np.linalg.norm(v_cross)

        if v_cross_norm < 1e-6:
            rot_matrix = np.eye(3)
        else:
            axis = v_cross / v_cross_norm
            angle = np.arccos(np.clip(v_dot, -1.0, 1.0))
            rot_matrix = R.from_rotvec(axis * angle).as_matrix()

        final_matrix = rot_matrix @ self.snq_matrix
        corrected_data = step1_data @ rot_matrix.T

        return {
            "step1_data": step1_data,
            "corrected_data": corrected_data,
            "sigma_mask": sigma_mask,
            "rotation_matrix": rot_matrix,
            "final_matrix": final_matrix,
            "final_offset": self.snq_offset,
            "metrics": {
                "x_min_before": float(np.min(step1_data[:, 0])),
                "x_max_before": float(np.max(step1_data[:, 0])),
                "x_min_after": float(np.min(corrected_data[:, 0])),
                "x_max_after": float(np.max(corrected_data[:, 0])),
                "macro_min_before": float(np.min(step1_data[:, 1:3])),
                "macro_max_before": float(np.max(step1_data[:, 1:3])),
                "macro_min_after": float(np.min(corrected_data[:, 1:3])),
                "macro_max_after": float(np.max(corrected_data[:, 1:3])),
            },
        }

    def clear(self) -> None:
        self._raw_sensor_data = None
        self._raw_filter_data = None
        self.sensor_data = None
        self.filter_axis_data = None
        self.pre_snq_data = None
