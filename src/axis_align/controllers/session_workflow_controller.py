# src/axis_align/controllers/session_workflow_controller.py — Часть 1 из 1
from pathlib import Path
from typing import Optional, Dict, Any
from PyQt6.QtWidgets import QDialog, QFileDialog, QMessageBox, QWidget

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager
from axis_align.models.managers.calibration_session_manager import CalibrationSessionManager

from axis_align.views.logic.settings_dialog import SettingsDialog
from axis_align.views.logic.errors import CalibrationBlockedDialog
from axis_align.views.logic.save_success_dialog import SaveSuccessDialog


class SessionWorkflowController:
    """Контроллер диалоговых сценариев сессии, настроек и финального уведомления (acc / mag)."""

    def __init__(
        self,
        settings_manager: SettingsManager,
        file_manager: CalibrationFileManager,
        session_manager: CalibrationSessionManager,
        sensor_type: str = "acc",
    ):
        self.settings_manager = settings_manager
        self.file_manager = file_manager
        self.session_manager = session_manager
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

    def set_sensor_type(self, sensor_type: str) -> None:
        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"
        if self.session_manager:
            self.session_manager.set_sensor_type(self.sensor_type)

    def show_settings_dialog(self, parent: Optional[QWidget] = None) -> None:
        """Отображает глобальное окно конфигурации параметров среды."""
        current_data = {
            "Language": self.settings_manager.current_lang,
            "Calibration result folder": str(self.settings_manager.save_result_dir),
        }

        dialog = SettingsDialog(current_settings=current_data, parent=parent)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_settings = dialog.get_configured_settings()
            raw_lang = new_settings["Language"].strip()
            lang_final = "Russian" if raw_lang.startswith(("Rus", "rus")) else "English"

            self.settings_manager.save_all_settings(
                lang_final,
                new_settings["Calibration result folder"],
                new_settings["Calibration result folder"],
            )

    def select_and_verify_session(
        self, parent: Optional[QWidget] = None
    ) -> tuple[Optional[Path], Optional[Dict[str, Any]]]:
        """Интерактивный выбор и валидация файла сессии с базовой калибровкой acc или mag."""
        is_ru = self.settings_manager.current_lang == "Russian"
        is_mag = self.sensor_type == "mag"
        caption = "Выберите JSON файл калибровочной сессии" if is_ru else "Select Calibration Session JSON File"

        file_path_str, _ = QFileDialog.getOpenFileName(
            parent,
            caption,
            str(self.settings_manager.load_calib_dir),
            "JSON Files (*.json)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not file_path_str:
            return None, None

        current_path = Path(file_path_str).resolve()

        while True:
            status, file_data = self.session_manager.validate_session_file(current_path, parent=parent)

            if status == "invalid" or file_data is None:
                return None, None

            dev_num = file_data.get("fileInfo", {}).get("device_number", "unknown")

            if status == "blocked":
                dialog = CalibrationBlockedDialog(
                    device_number=dev_num,
                    result_path=current_path,
                    lang=self.settings_manager.current_lang,
                    sensor_type=self.sensor_type,
                    parent=parent,
                )
                dialog.exec()

                if getattr(dialog, "is_closed_by_x", False):
                    return "closed_by_x", None

                if dialog.result_mode == "change" and dialog.selected_file_path:
                    current_path = Path(dialog.selected_file_path).resolve()
                    continue
                return None, None

            if status == "overwrite_needed":
                sensor_ru = "магнетометра" if is_mag else "акселерометра"
                sensor_en = "Magnetometer" if is_mag else "Accelerometer"
                w_title = "Предупреждение о перезаписи сессии" if is_ru else "Session Overwrite Warning"
                w_text = (
                    (
                        f"Выравнивание осей {sensor_ru} уже выполнено в рамках текущей сессии калибровок.\n\n"
                        f"Если продолжить, старые результаты будут безвозвратно заменены на результаты текущего выравнивания.\n\n"
                        f"Вы хотите продолжить работу с этим файлом?"
                    )
                    if is_ru
                    else (
                        f"{sensor_en} axis alignment has already been completed within this calibration session.\n\n"
                        f"If you proceed, old results will be permanently replaced by the current alignment results.\n\n"
                        f"Do you want to continue working with this file?"
                    )
                )

                reply = QMessageBox.warning(
                    parent,
                    w_title,
                    w_text,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )

                if reply == QMessageBox.StandardButton.No:
                    next_file, _ = QFileDialog.getOpenFileName(
                        parent,
                        (
                            "Выберите другой файл калибровочной сессии"
                            if is_ru
                            else "Select Another Calibration Session File"
                        ),
                        str(current_path.parent),
                        "JSON Files (*.json)",
                        options=QFileDialog.Option.DontUseNativeDialog,
                    )
                    if next_file:
                        current_path = Path(next_file).resolve()
                        continue
                    return None, None

            self.session_manager.bind_session_file(current_path, parent=parent)
            return current_path, file_data

    def show_save_success(self, filename: str, parent: Optional[QWidget] = None) -> None:
        """Показывает окно успешного сохранения результатов в сессию прибора."""
        success_dlg = SaveSuccessDialog(
            filename=filename,
            folder_path=str(self.settings_manager.save_result_dir),
            lang=self.settings_manager.current_lang,
            sensor_type=self.sensor_type,
            parent=parent,
        )
        success_dlg.exec()

    def shutdown(self) -> None:
        self.settings_manager = None
        self.file_manager = None
        self.session_manager = None
