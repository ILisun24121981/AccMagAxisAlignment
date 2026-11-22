from PyQt6.QtWidgets import QDialog
from PyQt6.QtGui import QDoubleValidator

from axis_align.views.generated.ui_manual_matrix_dialog import Ui_ManualMatrixDialog


class ManualMatrixInputDialog(QDialog, Ui_ManualMatrixDialog):
    """Окно ручного ввода матрицы 3x3 и вектора смещения осей с поддержкой языков."""

    def __init__(self, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.lang = "Russian" if lang.startswith(("Rus", "rus")) else "English"
        self.matrix_data = None
        self.offset_data = None

        self.loc = {
            "Russian": {
                "title": "Ввод коэффициентов",
                "header": "Введите примененные матрицу преобразования и вектор смещения осей:",
                "matrix_lbl": "Матрица преобразования (3x3):",
                "offset_lbl": "Вектор смещения осей (Offset X, Y, Z):",
                "btn_ok": "Ок",
                "btn_cancel": "Отмена",
            },
            "English": {
                "title": "Enter Coefficients",
                "header": "Enter the applied transformation matrix and axis offset vector:",
                "matrix_lbl": "Transformation matrix (3x3):",
                "offset_lbl": "Axis offset vector (Offset X, Y, Z):",
                "btn_ok": "Ok",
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

        float_validator = QDoubleValidator(self)
        float_validator.setNotation(QDoubleValidator.Notation.StandardNotation)

        self.matrix_cells = [
            [self.m_0_0, self.m_0_1, self.m_0_2],
            [self.m_1_0, self.m_1_1, self.m_1_2],
            [self.m_2_0, self.m_2_1, self.m_2_2],
        ]
        for row in self.matrix_cells:
            for cell in row:
                cell.setValidator(float_validator)

        self.offset_cells = [self.le_ox, self.le_oy, self.le_oz]
        for cell in self.offset_cells:
            cell.setValidator(float_validator)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self.validate_and_accept)

    def validate_and_accept(self) -> None:
        all_valid = True
        error_style = "background-color: #ffcccc; color: black; padding: 4px;"
        normal_style = "background-color: #2c2c2c; color: white; padding: 4px;"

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
