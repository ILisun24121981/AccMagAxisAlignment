# src/axis_align/controllers/calibration_controller.py — Часть 1 из 2
import os
from pathlib import Path
from typing import Dict, Any, Optional

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager
from axis_align.models.managers.calibration_session_manager import CalibrationSessionManager
from axis_align.models.aligner import AccAligner
from axis_align.controllers.session_workflow_controller import SessionWorkflowController

from axis_align.views.logic.plot_view import AlignmentPlotView
from axis_align.views.logic.manual_matrix_dialog import ManualMatrixInputDialog


class CalibrationController:
    """Центральный контроллер-дирижер модуля выравнивания осей акселерометра."""

    def __init__(self, project_root: Optional[str] = None, parent_window: Optional[QWidget] = None):
        self.base_dir = Path(project_root) if project_root else Path(os.getcwd())
        self._parent_window = parent_window

        self.settings_manager = SettingsManager(parent=self._parent_window)
        self.file_manager = CalibrationFileManager()
        self.session_manager = CalibrationSessionManager(self.settings_manager, self.file_manager)
        self.workflow_controller = SessionWorkflowController(
            self.settings_manager, self.file_manager, self.session_manager
        )
        self.aligner = AccAligner()

        self.view: Optional[AlignmentPlotView] = None
        self._last_alignment_results: Optional[Dict[str, Any]] = None

    def handle_startup_session(self, force_settings: bool = False) -> bool:
        """Инициализирует окружение."""
        if not self.settings_manager.validate_environment() or force_settings:
            self.show_settings_dialog()
            if force_settings:
                return False
        return True

    def show_settings_dialog(self) -> None:
        """Отображает глобальное окно конфигурации параметров среды."""
        active_win = self._parent_window or QApplication.activeWindow()
        self.workflow_controller.show_settings_dialog(parent=active_win)

    def run_full_cycle(self, data_dict: Dict[str, Any]) -> None:
        """Инициализирует буферы данных и запускает основной графический цикл модуля."""
        self.aligner.set_data(
            acc_x=data_dict["acc_x"],
            acc_y=data_dict["acc_y"],
            acc_z=data_dict["acc_z"],
            gyro_axis=data_dict["gyro_axis"],
        )

        active_win = self._parent_window or QApplication.activeWindow()
        self.view = AlignmentPlotView(parent=active_win)
        self.view.setup_ui(lang=self.settings_manager.current_lang)

        self.view.on_gyro_fix_callback = self.handle_gyro_fix
        self.view.on_finish_step1_callback = self.handle_finish_stage1
        self.view.on_unapply_callback = self.handle_unapply_coefficients
        self.view.on_load_matrix_callback = self.handle_load_calibration_matrix
        self.view.on_finish_step2_callback = self.handle_finish_stage2
        self.view.on_save_callback = self.handle_save_results

        self.view.display_gyro_plot(self.aligner.gyro_axis_data)
        self.view.exec()

    def handle_gyro_fix(self) -> None:
        """Слот-коллбек: Расчет границ шума гироскопа на выделенном интервале."""
        if not self.view:
            return
        start_idx, end_idx = self.view.selected_range
        try:
            g_min, g_max = self.aligner.estimate_gyro_noise(start_idx, end_idx)
            msg = (
                f"Шум зафиксирован. Границы покоя: [{g_min:.4f} : {g_max:.4f}]"
                if self.settings_manager.current_lang == "Russian"
                else f"Gyro noise fixed. Static limits: [{g_min:.4f} : {g_max:.4f}]"
            )
            self.view.append_log(msg)
            self.view.show_finish1_btn(True)
        except Exception as e:
            self.view.append_error(f"Error: {e}")

    def handle_finish_stage1(self) -> None:
        """Слот-коллбек: Фильтрация динамических точек движения и переход на Этап 2."""
        if not self.view:
            return
        try:
            remaining_points = self.aligner.filter_buffer_by_gyro()
            msg = (
                f"Успешно отфильтровано. Статических точек в буфере: {remaining_points}"
                if self.settings_manager.current_lang == "Russian"
                else f"Filtration complete. Static points remaining: {remaining_points}"
            )
            self.view.append_log(msg)

            self.view.set_stage2_ui()
            self.view.display_calibration_plots(step1_data=self.aligner.acc_data)
        except Exception as e:
            self.view.append_error(f"Error: {e}")
# src/axis_align/controllers/calibration_controller.py — Часть 2 из 2
    def handle_unapply_coefficients(self) -> None:
        """Слот-коллбек: Безопасное исключение старых калибровок из буфера."""
        if not self.view:
            return
        is_ru = self.settings_manager.current_lang == "Russian"
        w_title = "Внимание" if is_ru else "Warning"
        w_text = (
            "Данный шаг выполняется, только если данные были собраны с примененными "
            "по ошибке калибровочными коэффициентами.\n\nХотите продолжить?"
            if is_ru
            else "This step is performed only if the data was collected with erroneously "
            "applied calibration coefficients.\n\nDo you want to continue?"
        )

        reply = QMessageBox.question(
            self.view,
            w_title,
            w_text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        dialog = ManualMatrixInputDialog(lang=self.settings_manager.current_lang, parent=self.view)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.aligner.remove_erroneous_coefficients(dialog.offset_data, dialog.matrix_data)
                self.view.append_log(
                    "Старые коэффициенты исключены из буфера."
                    if is_ru
                    else "Old coefficients removed from buffer."
                )
                self.view.display_calibration_plots(step1_data=self.aligner.acc_data)
                self.view.remove_unapply_btn()
            except Exception as e:
                self.view.append_error(str(e))

    def handle_load_calibration_matrix(self) -> None:
        """Слот-коллбек: Интерактивный выбор и валидация файла калибровочной сессии прибора."""
        if not self.view:
            return
        is_ru = self.settings_manager.current_lang == "Russian"

        try:
            target_path, session_data = self.workflow_controller.select_and_verify_session(parent=self.view)

            if target_path == "closed_by_x":
                print("[Модуль] Окно предупреждения закрыто через 'X'/Esc. Прерывание транзакции.")
                self.view.reject()
                return

            if not target_path or not session_data:
                self.view.append_error(
                    "Выбор файла отменен: файл не соответствует технологической цепочке."
                    if is_ru
                    else "File selection canceled: file does not match workflow."
                )
                self.view.show_finish2_btn(False)
                self.view._clear_session_header()
                return

            result_block = session_data.get("acc", {}).get("calibration", {}).get("Result", {})
            matrix = result_block.get("matrix")
            offsets = result_block.get("offsets")

            if matrix is None or offsets is None:
                raise ValueError("В секции 'acc->calibration->Result' отсутствуют поля 'matrix' или 'offsets'.")

            self.aligner.sync_snq_coefficients(matrix, offsets)
            self.view.append_log(
                "Файл сессии успешно привязан. Коэффициенты базовой калибровки загружены."
                if is_ru
                else "Session file successfully linked. Baseline calibration coefficients loaded."
            )

            dev_num = session_data.get("fileInfo", {}).get("device_number", "unknown")
            self.view.display_session_header(device_number=dev_num, file_path=target_path)
            self.view.show_finish2_btn(True)

        except Exception as e:
            self.view.append_error(f"Ошибка разбора структуры файла: {e}")
            self.view.show_finish2_btn(False)
            self.view._clear_session_header()

    def handle_finish_stage2(self) -> None:
        """Слот-коллбек: Применение SNQ, проведение SVD-ортогонализации и вывод графиков 'После'."""
        if not self.view:
            return
        try:
            self.aligner.transform_buffer_with_snq()
            self._last_alignment_results = self.aligner.run_alignment()

            self.view.display_calibration_plots(
                step1_data=self._last_alignment_results["step1_data"],
                corrected_data=self._last_alignment_results["corrected_data"],
                mask=self._last_alignment_results["sigma_mask"],
            )

            m = self._last_alignment_results["metrics"]
            log_metrics = (
                f"Выравнивание SVD завершено.\n"
                f"  • Масштаб X (до/после): [{m['x_min_before']:.2f} : {m['x_max_before']:.2f}] -> [{m['x_min_after']:.2f} : {m['x_max_after']:.2f}]\n"
                f"  • Разброс YZ (до/после): [{m['macro_min_before']:.2f} : {m['macro_max_before']:.2f}] -> [{m['macro_min_after']:.2f} : {m['macro_max_after']:.2f}]"
            )
            self.view.append_log(log_metrics)
            self.view.set_final_ui()
        except Exception as e:
            self.view.append_error(f"Math Error: {e}")

    def handle_save_results(self) -> None:
        """Слот-коллбек: Автоматическое сохранение финальной матрицы сессии."""
        if not self._last_alignment_results:
            return

        try:
            matrix = self._last_alignment_results["final_matrix"].tolist()
            offsets = self._last_alignment_results["final_offset"].tolist()
            rotation_matrix = self._last_alignment_results["rotation_matrix"].tolist()

            saved_path = self.session_manager.save_final_alignment(
                matrix=matrix,
                offsets=offsets,
                rotation_matrix=rotation_matrix,
                parent=self.view,
            )
            if not saved_path:
                raise ValueError("Не удалось сохранить результаты в файл калибровочной сессии.")

            if self.view:
                self.view.accept()
                self.view = None

            active_host_win = self._parent_window or QApplication.activeWindow()
            self.workflow_controller.show_save_success(filename=saved_path.name, parent=active_host_win)

            self.settings_manager.save_setting("Last Calibration File Path", "", parent=active_host_win)
            self.settings_manager.calibration_file_path = Path("")

        except Exception as e:
            if self.view:
                self.view.append_error(f"Save error: {e}")
            else:
                print(f"[Модуль] Критическая ошибка сохранения: {e}")

    def shutdown_session(self) -> None:
        """Безопасная каскадная деаллокация ресурсов."""
        if self.view:
            try:
                self.view.setParent(None)
            except RuntimeError:
                pass
            self.view = None

        if self.workflow_controller:
            self.workflow_controller.shutdown()
            self.workflow_controller = None

        if self.aligner:
            try:
                self.aligner.clear()
            except Exception:
                pass
            self.aligner = None

        self.settings_manager = None
        self.file_manager = None
        self.session_manager = None
        self._last_alignment_results = None
        print("✨ [Изоляция ОЗУ] Сессия выравнивания осей успешно деаллоцирована, утечки исключены.")
