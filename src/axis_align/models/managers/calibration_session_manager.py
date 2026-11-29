# src/axis_align/models/managers/calibration_session_manager.py — Часть 1 из 1
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from PyQt6.QtWidgets import QWidget

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager


class CalibrationSessionManager:
    """Менеджер валидации и сохранения результатов выравнивания осей в JSON-сессию (acc / mag)."""

    def __init__(
        self,
        settings_manager: SettingsManager,
        file_manager: CalibrationFileManager,
        sensor_type: str = "acc",
    ):
        self.settings_manager = settings_manager
        self.file_manager = file_manager
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"
        self.active_session_path: Optional[Path] = None

    def set_sensor_type(self, sensor_type: str) -> None:
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

    def validate_session_file(
        self, file_path: Path, parent: Optional[QWidget] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Проверяет структуру JSON-файла сессии:
          - 'invalid': файл не читается или отсутствует секция прибора.
          - 'blocked': отсутствует завершенная базовая калибровка (acc.calibration / mag.calibration).
          - 'overwrite_needed': базовые данные есть, но axesAlignment уже выполнен ранее.
          - 'ready': файл готов к выравниванию осей.
        """
        data = self.file_manager.load_json(file_path, parent=parent)
        if not isinstance(data, dict):
            return "invalid", None

        sensor_sec = data.get(self.sensor_type)
        if not isinstance(sensor_sec, dict):
            return "blocked", data

        base_calib = sensor_sec.get("calibration")
        if not isinstance(base_calib, dict) or base_calib.get("state") != "Completed":
            return "blocked", data

        result_block = base_calib.get("Result")
        if not isinstance(result_block, dict) or "matrix" not in result_block or "offsets" not in result_block:
            return "blocked", data

        axes_align = sensor_sec.get("axesAlignment")
        if isinstance(axes_align, dict) and axes_align.get("state") == "Completed":
            return "overwrite_needed", data

        return "ready", data

    def bind_session_file(self, file_path: Path, parent: Optional[QWidget] = None) -> None:
        """Привязывает файл сессии и сохраняет путь в AppSettings.json."""
        resolved = Path(file_path).resolve()
        self.active_session_path = resolved
        self.settings_manager.calibration_file_path = resolved
        self.settings_manager.save_setting("Last Calibration File Path", str(resolved), parent=parent)

    def save_final_alignment(
        self,
        matrix: list,
        offsets: list,
        rotation_matrix: list,
        angles_deg: Optional[Dict[str, float]] = None,
        parent: Optional[QWidget] = None,
    ) -> Optional[Path]:
        """Записывает матрицу выравнивания, смещения и углы поворота в JSON-файл сессии."""
        if self.active_session_path is None or not self.active_session_path.is_file():
            return None

        data = self.file_manager.load_json(self.active_session_path, parent=parent)
        if not isinstance(data, dict):
            return None

        sensor_sec = data.setdefault(self.sensor_type, {})
        result_payload: Dict[str, Any] = {
            "matrix": matrix,
            "offsets": offsets,
            "rotation_matrix": rotation_matrix,
        }
        if isinstance(angles_deg, dict):
            result_payload["angle_deg"] = round(float(angles_deg.get("total_deg", 0.0)), 6)
            result_payload["angle_y_deg"] = round(float(angles_deg.get("angle_y_deg", 0.0)), 6)
            result_payload["angle_z_deg"] = round(float(angles_deg.get("angle_z_deg", 0.0)), 6)

        sensor_sec["axesAlignment"] = {
            "state": "Completed",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Result": result_payload,
        }

        if self.file_manager.save_json(self.active_session_path, data, parent=parent):
            return self.active_session_path
        return None
