# src/axis_align/models/managers/calibration_session_manager.py — Часть 1 из 1
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager


class CalibrationSessionManager:
    """Управляет жизненным циклом сессии выравнивания осей и проверкой зависимостей (acc / mag)."""

    def __init__(
        self,
        settings: SettingsManager,
        file_manager: CalibrationFileManager,
        sensor_type: str = "acc",
    ):
        self.settings = settings
        self.io = file_manager
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

    def set_sensor_type(self, sensor_type: str) -> None:
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

    @staticmethod
    def _now_ts() -> str:
        return datetime.now().strftime("%Y_%m_%d_%H_%M")

    def count_completed_states(self, data: Any, is_root: bool = True) -> int:
        """Рекурсивно вычисляет количество завершенных калибровочных модулей по всему прибору."""
        count = 0
        if isinstance(data, dict):
            for k, v in data.items():
                if k == "state" and v == "Completed" and not is_root:
                    count += 1
                else:
                    count += self.count_completed_states(v, is_root=False)
        elif isinstance(data, list):
            for item in data:
                count += self.count_completed_states(item, is_root=False)
        return count

    def validate_session_file(self, path: Path, parent=None) -> tuple[str, Optional[Dict[str, Any]]]:
        """Проверяет файл сессии на наличие базовой калибровки (acc или mag) и статус axesAlignment."""
        current_path = Path(path).resolve()
        file_data = self.io.read_json(current_path, parent)
        if not file_data:
            return "invalid", None

        sensor_section = file_data.get(self.sensor_type, {})
        calibration_section = (
            sensor_section.get("calibration", {}) if isinstance(sensor_section, dict) else {}
        )
        calib_state = (
            calibration_section.get("state", "Uncompleted")
            if isinstance(calibration_section, dict)
            else "Uncompleted"
        )

        if calib_state != "Completed":
            return "blocked", file_data

        align_section = sensor_section.get("axesAlignment", {}) if isinstance(sensor_section, dict) else {}
        align_state = (
            align_section.get("state", "Uncompleted") if isinstance(align_section, dict) else "Uncompleted"
        )

        if align_state == "Completed":
            return "overwrite_needed", file_data

        return "ok", file_data

    def bind_session_file(self, path: Path, parent=None) -> None:
        current_path = Path(path).resolve()
        self.settings.calibration_file_path = current_path
        self.settings.save_setting("Last Calibration File Path", current_path, parent=parent)

    def update_session_file(self, data: Dict[str, Any], parent=None) -> Optional[Path]:
        """Обновляет change_TimeStamp в fileInfo без изменения имени файла (по стандарту SessionFileFlow)."""
        current_path = self.settings.calibration_file_path
        if not current_path:
            return None

        if "fileInfo" in data:
            data["fileInfo"]["change_TimeStamp"] = self._now_ts()

        if self.io.safe_write_json(current_path, data, parent):
            return current_path
        return None

    def save_final_alignment(
        self, matrix: list, offsets: list, rotation_matrix: list, parent=None
    ) -> Optional[Path]:
        """Записывает секцию <sensor_type>.axesAlignment и проверяет завершение всех калибровок прибора."""
        current_path = self.settings.calibration_file_path
        file_data = self.io.read_json(current_path, parent)
        if not file_data:
            return None

        file_data.setdefault(self.sensor_type, {})
        file_data[self.sensor_type]["axesAlignment"] = {
            "state": "Completed",
            "timestamp": datetime.now().isoformat(),
            "offsets": offsets,
            "matrix": matrix,
            "rotation_matrix": rotation_matrix,
        }

        file_info = file_data.setdefault("fileInfo", {})
        raw_limit = file_info.get("required_Calibrations_Number", "5")
        try:
            target_limit = int(raw_limit)
        except (ValueError, TypeError):
            target_limit = 5

        if self.count_completed_states(file_data, is_root=True) >= target_limit:
            file_info["state"] = "Completed"

        return self.update_session_file(file_data, parent)
