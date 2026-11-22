import os
import json
import logging
from pathlib import Path
from typing import Dict, Any
from axis_align.views.logic.errors import ManagersErrors

logging.basicConfig(level=logging.INFO, format="%(asctime)s - [%(levelname)s] - %(message)s")


class CalibrationFileManager:
    """Компонент для безопасного атомарного чтения и записи файлов сессий."""

    @staticmethod
    def read_json(path: Path, parent=None) -> Dict[str, Any]:
        if not path or not path.is_file():
            dialog = ManagersErrors(
                f"Поиск файла сессии ({path.name if path else 'None'})",
                f"Файл по указанному пути отсутствует:\n{path}\n\nВозможно, сессия была перемещена.",
                parent,
            )
            dialog.exec()
            return {}

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logging.info(f"✅ Файл сессии прочитан: {path.name}")
            return data
        except Exception as e:
            dialog = ManagersErrors(f"Чтение файла сессии ({path.name})", str(e), parent)
            dialog.exec()
            return {}

    @staticmethod
    def safe_write_json(path: Path, data: Dict[str, Any], parent=None) -> bool:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_suffix(".json.tmp")

            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())

            tmp_path.replace(path)
            logging.info(f"💾 Данные успешно зафиксированы на диске: {path.name}")
            return True
        except Exception as e:
            if "tmp_path" in locals() and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass
            dialog = ManagersErrors(f"Запись в файл сессии ({path.name})", str(e), parent)
            dialog.exec()
            return False

    @staticmethod
    def remove_file(path: Path, parent=None) -> None:
        if path and path.is_file():
            try:
                path.unlink()
                logging.info(f"🗑️ Пустой файл удален: {path.name}")
            except Exception as e:
                dialog = ManagersErrors(f"Удаление файла ({path.name})", str(e), parent)
                dialog.exec()
