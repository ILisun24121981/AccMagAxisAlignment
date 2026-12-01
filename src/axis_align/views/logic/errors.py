from PyQt6 import QtCore
from PyQt6.QtWidgets import QDialog

from axis_align.views.generated.ui_errors import Ui_ErrorsDialog
from axis_align.views.generated.ui_select_file_dialog import Ui_SelectFileDialog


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
