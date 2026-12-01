# src/axis_align/controllers/session_workflow_controller.py — Часть 1 из 2
from pathlib import Path
from typing import Optional, Dict, Any
from PyQt6.QtWidgets import QDialog, QFileDialog, QWidget

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager
from axis_align.models.managers.calibration_session_manager import CalibrationSessionManager

from axis_align.views.logic.settings_dialog import SettingsDialog
from axis_align.views.logic.errors import SelectFileDialog
from axis_align.views.logic.start_dialog import StartDialog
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
# src/axis_align/controllers/session_workflow_controller.py — Часть 2 из 2
    def run_interactive_file_selection(
        self, parent: Optional[QWidget] = None
    ) -> tuple[Optional[Path | str], Optional[Dict[str, Any]]]:
        """Показывает стартовый SelectFileDialog для выбора файла сессии при запуске."""
        lang = self.settings_manager.current_lang
        is_ru = lang == "Russian"
        caption = "Выбор файла сессии калибровки" if is_ru else "Select Calibration Session File"

        while True:
            dlg = SelectFileDialog(lang=lang, sensor_type=self.sensor_type, parent=parent)
            if dlg.exec() != QDialog.DialogCode.Accepted or dlg.result_mode != "select":
                return "closed_by_x", None

            file_path_str, _ = QFileDialog.getOpenFileName(
                parent,
                caption,
                str(self.settings_manager.load_calib_dir),
                "JSON Files (*.json)",
                options=QFileDialog.Option.DontUseNativeDialog,
            )
            if not file_path_str:
                continue

            res_path, res_data = self.verify_session_path(
                Path(file_path_str), parent=parent, is_startup=True
            )
            if res_path == "closed_by_x":
                return "closed_by_x", None
            if isinstance(res_path, Path) and res_data is not None:
                return res_path, res_data

    def resolve_startup_session(
        self, parent: Optional[QWidget] = None
    ) -> tuple[Optional[Path | str], Optional[Dict[str, Any]]]:
        """
        При старте модуля проверяет файл сессии из настроек (Last Calibration File Path).
        Если в настройках файла нет — открывает стартовый SelectFileDialog.
        """
        saved_path = self.settings_manager.calibration_file_path
        if saved_path and saved_path.is_file():
            res_path, res_data = self.verify_session_path(saved_path, parent=parent, is_startup=True)
            if res_path == "closed_by_x":
                return "closed_by_x", None
            if isinstance(res_path, Path) and res_data is not None:
                return res_path, res_data

        return self.run_interactive_file_selection(parent=parent)

    def verify_session_path(
        self,
        initial_path: Path,
        parent: Optional[QWidget] = None,
        is_startup: bool = False,
    ) -> tuple[Optional[Path | str], Optional[Dict[str, Any]]]:
        """Валидирует выбранный файл сессии и обрабатывает StartDialog (blocked / overwrite / ready)."""
        current_path = Path(initial_path).resolve()

        while True:
            status, file_data = self.session_manager.validate_session_file(current_path, parent=parent)

            if status == "invalid" or file_data is None:
                if is_startup:
                    self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
                    self.settings_manager.calibration_file_path = Path("")
                return None, None

            dev_num = file_data.get("fileInfo", {}).get("device_number", "unknown")

            if status == "blocked":
                dlg_mode = "blocked"
            elif status == "overwrite_needed":
                dlg_mode = "overwrite"
            else:
                dlg_mode = "ready"

            if is_startup or dlg_mode in ("blocked", "overwrite"):
                dialog = StartDialog(
                    device_number=dev_num,
                    result_path=current_path,
                    lang=self.settings_manager.current_lang,
                    sensor_type=self.sensor_type,
                    mode=dlg_mode,
                    parent=parent,
                )
                dialog.exec()

                if getattr(dialog, "is_closed_by_x", False):
                    # if is_startup:
                        # self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
                        # self.settings_manager.calibration_file_path = Path("")
                    return "closed_by_x", None

                if dialog.result_mode == "change" and dialog.selected_file_path:
                    current_path = Path(dialog.selected_file_path).resolve()
                    continue

                if dlg_mode in ("overwrite", "ready") and dialog.result_mode == "confirm":
                    self.session_manager.bind_session_file(current_path, parent=parent)
                    return current_path, file_data

                # if is_startup:
                    # self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
                    # self.settings_manager.calibration_file_path = Path("")
                return None, None

            self.session_manager.bind_session_file(current_path, parent=parent)
            return current_path, file_data

    def select_and_verify_session(
        self, parent: Optional[QWidget] = None
    ) -> tuple[Optional[Path | str], Optional[Dict[str, Any]]]:
        """Интерактивный выбор и валидация файла сессии по кнопке в интерфейсе."""
        is_ru = self.settings_manager.current_lang == "Russian"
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

        return self.verify_session_path(Path(file_path_str), parent=parent, is_startup=False)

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
