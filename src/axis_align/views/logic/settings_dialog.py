import os
from typing import Dict, Any
from PyQt6 import QtCore
from PyQt6.QtWidgets import QDialog, QFileDialog, QApplication

from axis_align.views.generated.ui_settings_dialog import Ui_SettingsDialog


class SettingsDialog(QDialog, Ui_SettingsDialog):
    """Единое окно конфигурации параметров среды калибровочных модулей."""

    def __init__(self, current_settings: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.loc = {
            "Russian": {
                "title": "Настройки модуля калибровки",
                "lbl_lang": "Язык интерфейса:",
                "lbl_path": "Папка сохранения результатов:",
                "btn_browse": "Обзор...",
                "btn_save": "Сохранить",
                "btn_cancel": "Отмена",
            },
            "English": {
                "title": "Calibration Module Settings",
                "lbl_lang": "Interface Language:",
                "lbl_path": "Result Storage Directory:",
                "btn_browse": "Browse...",
                "btn_save": "Save Settings",
                "btn_cancel": "Cancel",
            },
        }

        raw_lang = str(current_settings.get("Language", "English")).strip()
        self.lang = "Russian" if raw_lang.startswith(("Rus", "rus")) else "English"
        self.user_decision = "reject"
        self.final_configured_data: Dict[str, Any] = {}

        self.combo_lang.setCurrentText("Russian" if self.lang == "Russian" else "English")
        self.le_path.setText(str(current_settings.get("Calibration result folder", "")))

        self.combo_lang.currentTextChanged.connect(self._handle_language_change)
        self.btn_browse.clicked.connect(self._handle_browse)
        self.btn_save.clicked.connect(self._handle_save)
        self.btn_cancel.clicked.connect(self.reject)

        self._retranslate_ui()

        app = QApplication.instance()
        screen = app.primaryScreen().geometry() if app else None
        if screen:
            self.move((screen.width() - self.width()) // 2, (screen.height() - self.height()) // 2)

    def _retranslate_ui(self) -> None:
        lp = self.loc.get(self.lang, self.loc["English"])
        self.setWindowTitle(lp["title"])
        self.lbl_lang.setText(f"<b>{lp['lbl_lang']}</b>")
        self.lbl_path.setText(f"<b>{lp['lbl_path']}</b>")
        self.btn_browse.setText(lp["btn_browse"])
        self.btn_save.setText(lp["btn_save"])
        self.btn_cancel.setText(lp["btn_cancel"])

    def _handle_language_change(self, selected_text: str) -> None:
        self.lang = selected_text
        self._retranslate_ui()

    def _handle_browse(self) -> None:
        lp = self.loc.get(self.lang, self.loc["English"])
        start_dir = self.le_path.text() if os.path.exists(self.le_path.text()) else os.getcwd()
        selected_dir = QFileDialog.getExistingDirectory(
            self, lp["lbl_path"], start_dir, options=QFileDialog.Option.DontUseNativeDialog
        )
        if selected_dir:
            self.le_path.setText(os.path.abspath(selected_dir))

    def _handle_save(self) -> None:
        self.user_decision = "accept"
        self.final_configured_data = {
            "Language": self.combo_lang.currentText(),
            "Calibration result folder": os.path.abspath(self.le_path.text().strip()),
        }
        self.accept()

    def get_configured_settings(self) -> Dict[str, Any]:
        return self.final_configured_data
