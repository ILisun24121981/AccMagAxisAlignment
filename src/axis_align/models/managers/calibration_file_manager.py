# src/axis_align/models/managers/calibration_file_manager.py
import json
from pathlib import Path
from typing import Optional, Dict, Any
from PyQt6.QtWidgets import QWidget

from axis_align.views.logic.errors import ManagersErrors


class CalibrationFileManager:
    """Низкоуровневый менеджер безопасного чтения и записи JSON-файлов калибровочных сессий."""

    def load_json(self, file_path: Path, parent: Optional[QWidget] = None) -> Optional[Dict[str, Any]]:
        """Считывает JSON-файл сессии и возвращает словарь данных."""
        target = Path(file_path)
        if not target.is_file():
            return None
        try:
            with open(target, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception as e:
            err_dlg = ManagersErrors(
                operation=f"Чтение файла калибровки ({target.name})",
                details=str(e),
                parent=parent,
            )
            err_dlg.exec()
            return None

    def save_json(self, file_path: Path, data: Dict[str, Any], parent: Optional[QWidget] = None) -> bool:
        """Безопасно сохраняет словарь данных в JSON-файл сессии."""
        target = Path(file_path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            return True
        except Exception as e:
            err_dlg = ManagersErrors(
                operation=f"Запись файла калибровки ({target.name})",
                details=str(e),
                parent=parent,
            )
            err_dlg.exec()
            return False
