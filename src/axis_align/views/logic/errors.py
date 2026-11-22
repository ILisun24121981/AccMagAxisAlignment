# src/axis_align/views/logic/errors.py — Часть 1 из 1
import os
import sys
import subprocess
from pathlib import Path
from PyQt6 import QtCore
from PyQt6.QtWidgets import QDialog, QFileDialog

from axis_align.views.generated.ui_errors import Ui_ErrorsDialog
from axis_align.views.generated.ui_calibration_blocked_dialog import Ui_CalibrationBlockedDialog


class ManagersErrors(QDialog, Ui_ErrorsDialog):
    """Единое окно системных и файловых ошибок менеджеров."""

    def __init__(self, operation: str, details: str, parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.lbl_header.setText(f"Ошибка операции: {operation}")
        self.txt_details.setPlainText(str(details))
        self.btn_ok.clicked.connect(self.accept)


class CalibrationBlockedDialog(QDialog, Ui_CalibrationBlockedDialog):
    """Окно предупреждения при отсутствии завершенной базовой калибровки (acc или mag)."""

    def __init__(
        self,
        device_number: str,
        result_path: Path,
        lang: str = "Russian",
        sensor_type: str = "acc",
        parent=None,
    ):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.result_mode = "close"
        self.selected_file_path = ""
        self.result_path = Path(result_path).resolve()
        self._device_number = device_number
        self.is_closed_by_x = True

        is_mag = sensor_type == "mag"
        sensor_ru = "магнетометра" if is_mag else "акселерометра"
        module_ru = "MagCalibration" if is_mag else "AccCalibration"
        sensor_en = "magnetometer" if is_mag else "accelerometer"
        module_en = "MagCalibration" if is_mag else "AccCalibration"

        self.loc = {
            "Russian": {
                "title": "Предупреждение системы калибровки",
                "device_lbl": "Номер прибора:",
                "msg": (
                    f"<br><b>Калибровка выравнивания осей (axesAlignment) заблокирована!</b><br><br>"
                    f"В выбранном файле сессии отсутствует выполненная базовая калибровка {sensor_ru}.<br>"
                    f"Убедитесь, что модуль '{module_ru}' завершил работу со статусом 'Completed'."
                ),
                "btn_change": "Сменить файл калибровки",
                "btn_close": "Закрыть",
            },
            "English": {
                "title": "Calibration System Warning",
                "device_lbl": "Device Number:",
                "msg": (
                    f"<br><b>Axis alignment calibration (axesAlignment) is blocked!</b><br><br>"
                    f"The selected session file lacks a completed baseline {sensor_en} calibration.<br>"
                    f"Ensure that the '{module_en}' module has finished with 'Completed' status."
                ),
                "btn_change": "Change Calibration File",
                "btn_close": "Close",
            },
        }
        self.lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(self.lp["title"])
        self.lbl_device.setText(
            f"<h2>{self.lp['device_lbl']} <span style='color: #1A237E;'>{self._device_number}</span></h2>"
        )
        filename_only = self.result_path.name if self.result_path.is_file() else "No file selected"
        self.lbl_link.setText(f"<center><a href='#'>{filename_only}</a></center>")
        self.lbl_msg.setText(self.lp["msg"])
        self.btn_change.setText(self.lp["btn_change"])
        self.btn_close.setText(self.lp["btn_close"])

        self.lbl_link.linkActivated.connect(self._open_containing_folder)
        self.btn_change.clicked.connect(self._handle_change_file)
        self.btn_close.clicked.connect(self._handle_close)

    def showEvent(self, event):
        super().showEvent(event)
        self.btn_change.setFocus()
        self.btn_change.setDefault(True)

    def _open_containing_folder(self) -> None:
        folder_path = self.result_path.parent
        if folder_path.exists():
            if sys.platform == "win32":
                os.startfile(folder_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder_path])
            else:
                subprocess.Popen(["xdg-open", folder_path])

    def _handle_change_file(self) -> None:
        self.is_closed_by_x = False
        file_filter = "JSON Files (*.json)"
        caption = (
            "Выберите файл калибровочной сессии"
            if self.lp == self.loc["Russian"]
            else "Select Calibration Session File"
        )
        selected_file, _ = QFileDialog.getOpenFileName(
            self,
            caption,
            str(self.result_path.parent),
            file_filter,
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if selected_file:
            self.selected_file_path = selected_file
            self.result_mode = "change"
            self.accept()

    def _handle_close(self) -> None:
        self.is_closed_by_x = False
        self.result_mode = "close"
        self.reject()
