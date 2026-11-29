# src/axis_align/views/logic/errors.py — Часть 1 из 2
import os
import sys
import subprocess
from pathlib import Path
from PyQt6 import QtCore
from PyQt6.QtWidgets import QDialog, QFileDialog

from axis_align.views.generated.ui_errors import Ui_ErrorsDialog
from axis_align.views.generated.ui_select_file_dialog import Ui_SelectFileDialog
from axis_align.views.generated.ui_start_dialog import Ui_StartDialog


class ManagersErrors(QDialog, Ui_ErrorsDialog):
    """Единое окно системных и файловых ошибок менеджеров."""

    def __init__(self, operation: str, details: str, parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)
        self.setWindowFlags(self.windowFlags() & ~QtCore.Qt.WindowType.WindowContextHelpButtonHint)
        self.setWindowTitle("🚨 Критическая ошибка системы")

        self.lbl_header.setStyleSheet("color: #d32f2f; font-weight: bold; font-size: 13px;")
        self.lbl_header.setText(f"Действие: {operation}")
        self.txt_details.setStyleSheet(
            "background-color: #f5f5f5; color: #212529; border: 1px solid #e0e0e0; font-family: 'Courier New', monospace; font-size: 11px;"
        )
        self.txt_details.setPlainText(f"Системное исключение:\n{details}")
        self.btn_ok.setText("Понятно")
        self.btn_ok.setStyleSheet("font-weight: bold; height: 28px;")
        self.btn_ok.clicked.connect(self.accept)


class SelectFileDialog(QDialog, Ui_SelectFileDialog):
    """Стартовое модальное окно выбора существующего файла сессии при запуске (как в acc_radial)."""

    def __init__(self, lang: str = "Russian", sensor_type: str = "acc", parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)
        self.result_mode = None

        is_mag = sensor_type == "mag"
        sensor_ru = "магнетометра (<b>mag.calibration</b>)" if is_mag else "акселерометра (<b>acc.calibration</b>)"
        sensor_en = "magnetometer (<b>mag.calibration</b>)" if is_mag else "accelerometer (<b>acc.calibration</b>)"

        self.loc = {
            "Russian": {
                "title": "Выбор файла сессии калибровки",
                "msg": (
                    f"<b>Внимание!</b> Для проведения расчётов и фиксации результатов требуется "
                    f"выбрать существующий файл сессии калибровки прибора, в котором уже "
                    f"выполнена базовая калибровка {sensor_ru}."
                ),
                "btn_select": "Выбрать файл",
            },
            "English": {
                "title": "Calibration Session Selection",
                "msg": (
                    f"<b>Attention!</b> To perform calculations and log results, please select an "
                    f"existing device calibration session file that already contains a completed "
                    f"base {sensor_en} calibration."
                ),
                "btn_select": "Select File",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(lp["title"])
        self.lbl_msg.setText(lp["msg"])
        self.btn_select.setText(lp["btn_select"])
        self.btn_select.clicked.connect(self._done)

    def _done(self) -> None:
        self.result_mode = "select"
        self.accept()
# src/axis_align/views/logic/errors.py — Часть 2 из 2
class StartDialog(QDialog, Ui_StartDialog):
    """
    Окно предупреждения и подтверждения при проверке файла сессии (аналог StartDialog из acc_radial).
    Режимы (mode):
      - 'blocked': отсутствует завершенная базовая калибровка (acc или mag).
      - 'overwrite': выравнивание осей (axesAlignment) уже выполнено в этой сессии.
      - 'ready': базовая калибровка завершена, штатное подтверждение старта сессии.
    """

    def __init__(
        self,
        device_number: str,
        result_path: Path,
        lang: str = "Russian",
        sensor_type: str = "acc",
        mode: str = "blocked",
        parent=None,
    ):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.result_mode = "close"
        self.selected_file_path = ""
        self.result_path = Path(result_path).resolve()
        self._device_number = device_number
        self._mode = mode
        self.is_closed_by_x = True

        is_mag = sensor_type == "mag"
        sensor_ru = "магнетометра" if is_mag else "акселерометра"
        module_ru = "MagCalibration" if is_mag else "AccCalibration"
        align_key = "mag.axesAlignment" if is_mag else "acc.axesAlignment"
        sensor_en = "magnetometer" if is_mag else "accelerometer"
        module_en = "MagCalibration" if is_mag else "AccCalibration"

        self.loc = {
            "Russian": {
                "title": "Предупреждение",
                "device_lbl": "Номер прибора:",
                "msg_blocked": (
                    f"<br><b>Калибровка выравнивания осей ({align_key}) заблокирована!</b><br><br>"
                    f"В выбранном файле сессии отсутствует выполненная базовая калибровка {sensor_ru}.<br>"
                    f"Убедитесь, что модуль '{module_ru}' завершил работу со статусом 'Completed'."
                ),
                "msg_overwrite": (
                    f"<br><b>В данной сессии калибровки уже выполнено выравнивание осей {sensor_ru}.</b><br><br>"
                    f"Повторный запуск процесса приведет к перезаписи результатов новыми значениями "
                    f"при нажатии кнопки «Сохранить результат»."
                ),
                "msg_ready": (
                    f"<br><b>Выбран файл сессии для проведения расчётов.</b><br><br>"
                    f"Матрица выравнивания осей {sensor_ru} (<b>{align_key}</b>) будет рассчитана "
                    f"и записана в этот файл при нажатии кнопки «Сохранить результат»."
                ),
                "btn_change": "Сменить файл калибровки",
                "btn_close": "ОК",
                "btn_overwrite": "Перезаписать",
            },
            "English": {
                "title": "Warning",
                "device_lbl": "Device Number:",
                "msg_blocked": (
                    f"<br><b>Axis alignment calibration ({align_key}) is blocked!</b><br><br>"
                    f"The selected session file lacks a completed baseline {sensor_en} calibration.<br>"
                    f"Ensure that the '{module_en}' module has finished with 'Completed' status."
                ),
                "msg_overwrite": (
                    f"<br><b>{sensor_en.capitalize()} axis alignment has already been completed in this session.</b><br><br>"
                    f"Restarting the process will overwrite the existing results with new values "
                    f"when you click Save Result."
                ),
                "msg_ready": (
                    f"<br><b>Device session file selected for execution.</b><br><br>"
                    f"{sensor_en.capitalize()} axis alignment parameters (<b>{align_key}</b>) will be "
                    f"calculated and written to this file when you click Save Result."
                ),
                "btn_change": "Change Calibration File",
                "btn_close": "OK",
                "btn_overwrite": "Overwrite",
            },
        }
        self.lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(self.lp["title"])
        self.lbl_device.setText(
            f"<h2>{self.lp['device_lbl']} <span style='color: #1A237E;'>{self._device_number}</span></h2>"
        )
        filename_only = self.result_path.name if self.result_path.is_file() else "No file selected"
        self.lbl_link.setText(
            f"<center><a href='#' style='color: #3498db; font-weight: bold;'>{filename_only}</a></center>"
        )

        if self._mode == "overwrite":
            msg_html = self.lp["msg_overwrite"]
            confirm_text = self.lp["btn_overwrite"]
        elif self._mode == "ready":
            msg_html = self.lp["msg_ready"]
            confirm_text = self.lp["btn_close"]
        else:
            msg_html = self.lp["msg_blocked"]
            confirm_text = self.lp["btn_close"]

        self.lbl_msg.setText(msg_html)

        self.btn_close.setText(confirm_text)
        if self._mode == "overwrite":
            self.btn_close.setStyleSheet(
                "QPushButton { background-color: #D32F2F; color: white; font-weight: bold; border-radius: 6px; height: 32px; }"
                "QPushButton:hover { background-color: #B71C1C; }"
            )
        else:
            self.btn_close.setStyleSheet(
                "QPushButton { background-color: #198754; color: white; font-weight: bold; border-radius: 6px; height: 32px; }"
                "QPushButton:hover { background-color: #157347; }"
            )

        self.btn_change.setText(self.lp["btn_change"])
        self.btn_change.setStyleSheet("font-weight: bold; height: 30px; padding: 0 12px;")

        self.lbl_link.linkActivated.connect(self._open_containing_folder)
        self.btn_change.clicked.connect(self._handle_change_file)
        self.btn_close.clicked.connect(self._handle_confirm_or_close)

    def showEvent(self, event):
        super().showEvent(event)
        target = self.btn_close if self._mode == "ready" else self.btn_change
        target.setFocus()
        target.setDefault(True)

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

    def _handle_confirm_or_close(self) -> None:
        self.is_closed_by_x = False
        if self._mode in ("overwrite", "ready"):
            self.result_mode = "confirm"
            self.accept()
        else:
            self.result_mode = "close"
            self.reject()
