# src/axis_align/views/logic/manual_matrix_dialog.py — Часть 1 из 1
from PyQt6.QtWidgets import QDialog
from PyQt6.QtGui import QDoubleValidator

from axis_align.views.generated.ui_manual_matrix_dialog import Ui_ManualMatrixDialog


class ManualMatrixInputDialog(QDialog, Ui_ManualMatrixDialog):
    """Окно ручного ввода матрицы 3x3 и вектора смещения осей (в стиле acc_radial)."""

    def __init__(self, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.lang = "Russian" if lang.startswith(("Rus", "rus")) else "English"
        self.matrix_data = None
        self.offset_data = None

        self.setStyleSheet(
            "QDialog { background-color: #1e1e1e; color: #ffffff; }"
            "QLabel { color: #d4d4d4; font-size: 12px; }"
        )
        self.lbl_header.setStyleSheet("color: #4ec9b0; font-weight: bold; font-size: 13px; margin-bottom: 4px;")

        self.loc = {
            "Russian": {
                "title": "Ввод коэффициентов",
                "header": "Введите примененные матрицу преобразования и вектор смещения осей:",
                "matrix_lbl": "Матрица преобразования (3x3):",
                "offset_lbl": "Вектор смещения осей (Offset X, Y, Z):",
                "btn_ok": "Применить",
                "btn_cancel": "Отмена",
            },
            "English": {
                "title": "Enter Coefficients",
                "header": "Enter the applied transformation matrix and axis offset vector:",
                "matrix_lbl": "Transformation matrix (3x3):",
                "offset_lbl": "Axis offset vector (Offset X, Y, Z):",
                "btn_ok": "Apply",
                "btn_cancel": "Cancel",
            },
        }
        lp = self.loc[self.lang]
        self.setWindowTitle(lp["title"])
        self.lbl_header.setText(lp["header"])
        self.lbl_matrix.setText(lp["matrix_lbl"])
        self.lbl_offset.setText(lp["offset_lbl"])
        self.btn_ok.setText(lp["btn_ok"])
        self.btn_cancel.setText(lp["btn_cancel"])

        self.btn_ok.setMinimumHeight(32)
        self.btn_ok.setStyleSheet(
            "QPushButton { background-color: #e67e22; color: white; font-weight: bold; border-radius: 5px; padding: 4px 16px; }"
            "QPushButton:hover { background-color: #d35400; }"
        )
        self.btn_cancel.setMinimumHeight(32)
        self.btn_cancel.setStyleSheet(
            "QPushButton { background-color: #6c757d; color: white; font-weight: bold; border-radius: 5px; padding: 4px 14px; }"
            "QPushButton:hover { background-color: #5a6268; }"
        )

        float_validator = QDoubleValidator(self)
        float_validator.setNotation(QDoubleValidator.Notation.StandardNotation)

        normal_style = (
            "background-color: #ffffff; color: #000000; border: 1px solid #555555; "
            "border-radius: 4px; padding: 4px; font-size: 12px;"
        )

        self.matrix_cells = [
            [self.m_0_0, self.m_0_1, self.m_0_2],
            [self.m_1_0, self.m_1_1, self.m_1_2],
            [self.m_2_0, self.m_2_1, self.m_2_2],
        ]
        for row in self.matrix_cells:
            for cell in row:
                cell.setValidator(float_validator)
                cell.setStyleSheet(normal_style)

        self.offset_cells = [self.le_ox, self.le_oy, self.le_oz]
        for cell in self.offset_cells:
            cell.setValidator(float_validator)
            cell.setStyleSheet(normal_style)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self.validate_and_accept)

    def validate_and_accept(self) -> None:
        all_valid = True
        error_style = (
            "background-color: #5c1d24; color: #ffffff; border: 1px solid #ff4d4d; "
            "border-radius: 4px; padding: 4px; font-size: 12px;"
        )
        normal_style = (
            "background-color: #ffffff; color: #000000; border: 1px solid #555555; "
            "border-radius: 4px; padding: 4px; font-size: 12px;"
        )

        matrix = []
        for row in self.matrix_cells:
            row_vals = []
            for cell in row:
                text = cell.text().strip().replace(",", ".")
                try:
                    val = float(text)
                    cell.setStyleSheet(normal_style)
                    row_vals.append(val)
                except ValueError:
                    cell.setStyleSheet(error_style)
                    all_valid = False
            matrix.append(row_vals)

        offset = []
        for cell in self.offset_cells:
            text = cell.text().strip().replace(",", ".")
            try:
                val = float(text)
                cell.setStyleSheet(normal_style)
                offset.append(val)
            except ValueError:
                cell.setStyleSheet(error_style)
                all_valid = False

        if not all_valid:
            return

        self.matrix_data = matrix
        self.offset_data = offset
        self.accept()
